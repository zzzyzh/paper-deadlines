import time

from fastapi.testclient import TestClient

from paper_deadlines import service, store
from paper_deadlines.app import app
from paper_deadlines.milestones import finalize, make


def catalog():
    store.upsert_venues([
        {'id': 'cvpr', 'kind': 'conference', 'abbr': 'CVPR', 'name': 'CV', 'subs': ['CV'],
         'ccf': {'rank': 'A', 'category': '人工智能', 'name': 'CVPR'}, 'editions': {'2099': []}},
        {'id': 'corl', 'kind': 'conference', 'abbr': 'CoRL', 'name': 'Robot Learning', 'subs': ['RO'], 'ccf': None,
         'editions': {'2099': []}}], service.default_tracked)


def test_ccf_a_is_tracked_by_default_and_the_choice_survives_catalog_refresh():
    catalog()
    assert {v['id']: v['tracked'] for v in store.venues()} == {'cvpr': True, 'corl': False}
    store.set_tracked('cvpr', False)
    catalog()
    assert store.venue('cvpr')['tracked'] is False


def test_tracking_a_new_venue_starts_a_crawl_for_it(monkeypatch):
    catalog()
    started = []
    monkeypatch.setattr(service, 'start', lambda ids, catalog=True: started.append((ids, catalog)))
    with TestClient(app) as api:
        r = api.put('/api/venues/corl/tracked', json={'tracked': True})
        assert r.json() == {'id': 'corl', 'tracked': True, 'crawling': True} and started == [(['corl'], False)]
        assert api.put('/api/venues/nope/tracked', json={'tracked': True}).status_code == 404


def test_overview_reports_the_next_main_deadline():
    catalog()
    store.save_editions('cvpr', [{'year': 2099, 'milestones': finalize([
        make('Submission Deadline', at='2098-11-17T19:59:59+08:00'),
        make('Workshop Paper Deadline', at='2098-10-01T19:59:59+08:00', track='other'),
        make('Main conference', day='2099-06-22', kind_='conference')])}])
    with TestClient(app) as api:
        rows = api.get('/api/deadlines').json()
        assert [r['id'] for r in rows] == ['cvpr'] and rows[0]['next']['label'] == 'Submission Deadline'
        assert [v['id'] for v in api.get('/api/venues?kind=conference').json()] == ['cvpr', 'corl']


def test_extra_pages_validate_links_and_keep_pasted_text():
    catalog()
    with TestClient(app) as api:
        assert api.put('/api/venues/cvpr/extra', json=[{'url': 'file:///etc/passwd'}]).status_code == 422
        r = api.put('/api/venues/cvpr/extra', json=[{'url': '', 'text': 'Important dates ...'}, {'url': ' '}])
        assert r.json() == [{'url': '', 'text': 'Important dates ...'}]
        assert api.get('/api/venues/cvpr').json()['extra'] == r.json()


def test_settings_validation_and_secret_is_not_echoed():
    with TestClient(app) as api:
        assert api.put('/api/settings', json={'llm_base_url': 'ftp://x'}).status_code == 422
        r = api.put('/api/settings', json={'llm_enabled': False, 'api_key': 'sk-test'}).json()
        assert r['has_key'] is True and 'sk-test' not in str(r) and r['model_ready'] is False


def test_requests_from_other_hosts_are_rejected():
    with TestClient(app) as api:
        assert api.get('/api/status', headers={'host': 'evil.example'}).status_code == 403
        assert api.post('/api/sync', json={}, headers={'origin': 'http://evil.example'}).status_code == 403


def test_sync_job_crawls_tracked_venues_and_records_errors(monkeypatch):
    catalog()
    monkeypatch.setattr(service, 'refresh_catalog', lambda c: ['aideadlines：timeout'])
    monkeypatch.setattr(service, 'crawl_venue', lambda c, v, s, use_llm: [f'{v["id"]} ok'])
    monkeypatch.setattr(service.llm, 'available', lambda s: False)
    with TestClient(app) as api:
        assert api.post('/api/sync', json={}).status_code == 202
        deadline = time.time() + 5
        while api.get('/api/sync').json()['running'] and time.time() < deadline: time.sleep(0.05)
        job = api.get('/api/sync').json()
    assert job['status'] == 'partial' and job['done'] == 1 and job['model'] is False
    assert job['errors'] == ['aideadlines：timeout', 'CVPR cvpr ok']


def test_custom_venues_survive_catalog_refresh_and_can_be_deleted(monkeypatch):
    catalog()
    monkeypatch.setattr(service, 'start', lambda ids, catalog=True: None)
    with TestClient(app) as api:
        assert api.post('/api/venues', json={'kind': 'conference', 'abbr': 'ISBI', 'url': 'ftp://bad'}).status_code == 422
        r = api.post('/api/venues', json={
            'kind': 'conference', 'abbr': 'ISBI',
            'name': 'IEEE International Symposium on Biomedical Imaging',
            'subs': ['CV'], 'year': 2027, 'url': 'https://biomedicalimaging.org/2027/', 'tracked': True,
        })
        assert r.status_code == 201 and r.json()['venue']['custom'] is True
        from paper_deadlines import sources
        merged = sources.build_catalog([], [], store.custom_venues())
        assert any(v['id'] == 'isbi' and v['custom'] is True for v in merged)
        assert api.delete('/api/venues/cvpr').status_code == 400
        assert api.delete('/api/venues/isbi').json() == {'id': 'isbi', 'deleted': True}


def test_preferences_starring_and_submissions_crud():
    catalog()
    with TestClient(app) as api:
        r = api.put('/api/venues/cvpr/star', json={'starred': True})
        assert r.status_code == 200 and 'cvpr' in r.json()['starred_ids']
        prefs = api.put('/api/preferences', json={
            'subs': ['CV', 'ML'], 'ranks': ['A'], 'past': True,
            'starred_only': False, 'starred': ['cvpr'], 'notes': 'Embodied AI',
        }).json()
        assert prefs['subs'] == ['CV', 'ML'] and prefs['notes'] == 'Embodied AI'
        created = api.post('/api/submissions', json={
            'venue_id': 'cvpr', 'year': 2027, 'paper_title': 'ManiVid',
            'status': 'submitted', 'note': 'CVPR27 submission', 'url': 'https://cvpr.thecvf.com/Conferences/2027',
        }).json()
        assert created['venue_abbr'] == 'CVPR' and created['status'] == 'submitted'
        ov = api.get('/api/deadlines').json()
        assert ov[0]['starred'] is True and ov[0]['submissions'][0]['paper_title'] == 'ManiVid'
        upd = api.put(f'/api/submissions/{created["id"]}', json={
            'venue_id': 'cvpr', 'year': 2027, 'paper_title': 'ManiVid',
            'status': 'accepted', 'note': 'Accepted!', 'url': '',
        }).json()
        assert upd['status'] == 'accepted'
        assert api.delete(f'/api/submissions/{created["id"]}').json()['deleted'] is True


def test_editions_persist_across_years_and_fresh_cache_skips_recrawl(monkeypatch):
    catalog()
    old_ed = {'year': 2098, 'link': 'https://cvpr.thecvf.com/Conferences/2098', 'date': '', 'note': '',
              'place': '', 'milestones': finalize([make('Submission Deadline', at='2097-11-17T19:59:59+08:00')]),
              'guidelines': [], 'templates': [], 'submission': [], 'guides': [], 'pages': [], 'method': 'dates-page',
              'errors': [], 'fetched': service.stamp()}
    fresh_ed = {**old_ed, 'year': 2099, 'link': 'https://cvpr.thecvf.com/Conferences/2099',
                'milestones': finalize([make('Submission Deadline', at='2098-11-17T19:59:59+08:00')])}
    store.save_editions('cvpr', [old_ed])
    store.save_editions('cvpr', [fresh_ed])
    assert [e['year'] for e in store.editions('cvpr')] == [2098, 2099]

    v = store.venue('cvpr')
    v['editions'] = {'2099': [{'link': 'https://cvpr.thecvf.com/Conferences/2099', 'date': '', 'note': '', 'place': ''}]}
    calls = []
    monkeypatch.setattr(service.official, 'crawl_conference', lambda *a, **kw: calls.append(a))
    errs = service.crawl_venue(None, v, service.settings(), False, force=False)
    assert errs == [] and calls == []
