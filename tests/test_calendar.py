import json
import subprocess
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from paper_deadlines import calendar_sync, store
from paper_deadlines.app import app
from paper_deadlines.milestones import finalize, make


def seed():
    store.upsert_venues([{'id': 'cvpr', 'kind': 'conference', 'abbr': 'CVPR', 'name': 'Computer Vision',
                          'subs': ['CV'], 'ccf': {'rank': 'A', 'category': '人工智能', 'name': 'CVPR'},
                          'editions': {'2099': []}}], lambda v: True)
    milestones = finalize([
        make('Paper Registration Deadline', at='2098-11-11T19:59:59+08:00', original="Nov 10 '98 (Anywhere on Earth)"),
        make('Submission Deadline', at='2098-11-17T19:59:59+08:00', original="Nov 16 '98 (Anywhere on Earth)"),
        make('Final Decisions', day='2099-02-25'),
        make('Main conference', day='2099-06-22', end='2099-06-24', kind_='conference'),
        make('Long ago', at='2000-01-01T00:00:00+08:00')])
    store.save_editions('cvpr', [{'year': 2099, 'link': 'https://cvpr.thecvf.com/Conferences/2099',
                                  'milestones': milestones}])


def test_events_are_future_main_track_and_in_beijing_time():
    seed()
    events = calendar_sync.events()
    assert [e['title'] for e in events] == ['CVPR 2099 · 摘要截止', 'CVPR 2099 · 论文截止', 'CVPR 2099 · 录用通知',
                                            'CVPR 2099 · 会议']
    paper = events[1]
    assert (paper['start'], paper['end'], paper['all_day']) == ('2098-11-17 18:59', '2098-11-17 19:59', False)
    assert paper['alert_minutes'] == 1440 and '北京时间 2098-11-17 19:59 截止' in paper['notes']
    assert paper['notes'].endswith('paper-deadlines:cvpr:2099:submission-deadline')
    conf = events[3]
    assert (conf['start'], conf['end'], conf['all_day'], conf['alert_minutes']) == ('2099-06-22', '2099-06-24', True, None)


def test_ics_uses_utc_instants_and_exclusive_all_day_ends():
    seed()
    text = calendar_sync.ics(calendar_sync.events())
    assert 'DTSTART:20981117T105900Z' in text and 'DTEND:20981117T115900Z' in text
    assert 'DTSTART;VALUE=DATE:20990622' in text and 'DTEND;VALUE=DATE:20990625' in text
    assert 'X-WR-CALNAME:投稿' in text and 'TRIGGER:-PT1440M' in text
    assert all(len(line.encode()) <= 75 for line in text.split('\r\n'))


@pytest.fixture
def shortcut(monkeypatch):
    calls = []

    def run(argv, **kwargs):
        if argv[1] == 'list':
            return subprocess.CompletedProcess(argv, 0, stdout=calendar_sync.SHORTCUT + '\n', stderr='')
        data = json.loads(open(argv[argv.index('--input-path') + 1], encoding='utf-8').read())
        calls.append(data)
        with open(argv[argv.index('--output-path') + 1], 'w') as f: f.write('created\n')
        return subprocess.CompletedProcess(argv, 0, stdout='', stderr='')

    monkeypatch.setattr(calendar_sync, 'sys', SimpleNamespace(platform='darwin'))
    monkeypatch.setattr(calendar_sync, 'subprocess', SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired))
    return calls


def finished(api):
    deadline = time.time() + 5
    while time.time() < deadline:
        job = api.get('/api/calendar/import').json()
        if not job['running']: return job
        time.sleep(0.05)
    raise AssertionError('calendar job did not finish')


def test_shortcut_receives_json_and_unchanged_events_are_skipped(shortcut):
    seed()
    with TestClient(app) as api:
        assert api.get('/api/calendar/status').json()['installed'] is True
        key = 'cvpr:2099:submission-deadline'
        assert api.post('/api/calendar/import', json={'keys': [key]}).status_code == 202
        assert finished(api)['results'][0]['status'] == 'created'
        assert shortcut[0]['calendar'] == '投稿' and shortcut[0]['start'] == '2098-11-17 18:59'
        assert shortcut[0]['previous'] is None
        api.post('/api/calendar/import', json={'keys': [key]})
        assert finished(api)['results'][0]['status'] == 'unchanged' and len(shortcut) == 1
        editions = store.editions('cvpr')
        for m in editions[0]['milestones']:
            if m['key'] == 'submission-deadline': m['at'], m['date'] = '2098-11-18T19:59:59+08:00', '2098-11-18'
        store.save_editions('cvpr', editions)
        api.post('/api/calendar/import', json={'keys': [key]})
        finished(api)
        assert shortcut[1]['previous'] == {'title': 'CVPR 2099 · 论文截止', 'start': '2098-11-17 18:59',
                                           'end': '2098-11-17 19:59'}


def test_import_is_refused_until_the_shortcut_is_installed(monkeypatch):
    seed()
    monkeypatch.setattr(calendar_sync, 'connection_status', lambda: {'installed': False, 'message': '尚未安装'})
    with TestClient(app) as api:
        r = api.post('/api/calendar/import', json={})
        assert r.status_code == 503 and r.json()['detail'] == '尚未安装'
        assert api.get('/api/calendar/deadlines.ics?venue=cvpr').text.count('BEGIN:VEVENT') == 4


def test_calendar_events_strip_aideadlines_urls_and_shortcut_builder_valid():
    seed()
    events = calendar_sync.events()
    assert all('aideadlines' not in e['url'] and 'aideadlines' not in e['notes'] for e in events)
    assert events[0]['url'] == 'https://cvpr.thecvf.com/Conferences/2099'
    from paper_deadlines import shortcut_builder
    wf = shortcut_builder.build_shortcut()
    assert wf['WFWorkflowName'] == calendar_sync.SHORTCUT
    assert len(wf['WFWorkflowActions']) == 3
    page_wf = shortcut_builder.build_open_page_shortcut()
    assert page_wf['WFWorkflowName'] == calendar_sync.OPEN_PAGE_SHORTCUT
    assert '--page-only' in page_wf['WFWorkflowActions'][0]['WFWorkflowActionParameters']['Script']
