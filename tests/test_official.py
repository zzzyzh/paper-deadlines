from types import SimpleNamespace

import httpx

from paper_deadlines import official
from paper_deadlines.config import Settings

DATES = '''
<table><tbody><tr><td>Workshops and Tutorials</td><td><p>June 20-21, 2027</p></td></tr>
<tr><td>Main Conference Sessions</td><td>June 22-24, 2027</td></tr></tbody></table>
<table class="table">
<tr><td>Name</td><td>Date (America/Los_Angeles)</td><td>Countdown</td></tr>
<tr><td>Registration Open</td><td>Dec 23 '26 10:00 AM PST</td><td><script>var a = "2026/12/23 18:00:00 UTC";</script></td></tr>
<tr><td colspan="5"> Paper Submissions </td></tr>
<tr><td class="borderNone"></td><td><a href="/Conferences/2027/CallForPapers">Paper Registration Deadline</a></td>
  <td><span>Nov 10 '26 (Anywhere on Earth)</span></td><td><script>var b = "2026/11/11 11:59:59 UTC";</script></td></tr>
<tr><td></td><td>Submission Deadline</td><td>Nov 16 '26 (Anywhere on Earth)</td><td><script>var c = "2026/11/17 11:59:59 UTC";</script></td></tr>
<tr><td></td><td>Reviews Released</td><td>Nov 05 '26</td><td></td></tr>
<tr><td colspan="5"> Workshops </td></tr>
<tr><td></td><td>Workshop Proposal Submission Deadline</td><td>Feb 17 '27 (Anywhere on Earth)</td><td></td></tr>
</table>'''


def test_dates_page_keeps_paper_rows_with_exact_times():
    rows, conference = official.parse_cc_dates(DATES)
    assert conference == 'June 22-24, 2027'
    assert [(m['label'], m['kind'], m['at'], m['date']) for m in rows] == [
        ('Paper Registration Deadline', 'abstract', '2026-11-11T19:59:59+08:00', '2026-11-11'),
        ('Submission Deadline', 'paper', '2026-11-17T19:59:59+08:00', '2026-11-17'),
        ('Reviews Released', 'review', None, '2026-11-05')]
    assert rows[1]['original'] == "Nov 16 '26 (Anywhere on Earth)"


def page(url, body):
    return {'url': url, 'text': body, 'links': []}


def test_discovery_follows_same_site_date_and_call_pages():
    home = {'url': 'https://2027.aclweb.org/', 'links': [
        {'text': 'Important Dates', 'url': 'https://2027.aclweb.org/dates/'},
        {'text': 'Call for Main Conference Papers', 'url': 'https://2027.aclweb.org/calls/main_conference_papers/'},
        {'text': 'Sponsors', 'url': 'https://2027.aclweb.org/sponsors/'},
        {'text': 'Important Dates', 'url': 'https://example.org/dates'},
        {'text': 'Template', 'url': 'https://2027.aclweb.org/files/template.zip'}]}
    assert official.discover(home) == ['https://2027.aclweb.org/dates/',
                                       'https://2027.aclweb.org/calls/main_conference_papers/']


def test_link_hints_without_a_model():
    links = [{'text': 'OpenReview', 'url': 'https://openreview.net/group?id=ICML.cc/2027/Conference'},
             {'text': 'Author kit (LaTeX)', 'url': 'https://media.icml.cc/Conferences/ICML2027/Styles/icml2027.zip'},
             {'text': 'Workshop template', 'url': 'https://x.org/workshop-template.zip'},
             {'text': 'Call for Papers', 'url': 'https://icml.cc/Conferences/2027/CallForPapers'}]
    hints = official.hints(links)
    assert [x['text'] for x in hints['submission']] == ['OpenReview']
    assert [x['text'] for x in hints['templates']] == ['Author kit (LaTeX)']
    assert [x['text'] for x in hints['guides']] == ['Call for Papers']


def test_model_dates_are_converted_and_unknown_zones_stay_date_only():
    rows = official.model_milestones([
        {'label': 'Full paper submission', 'date': '2027-01-29', 'time': '23:59', 'timezone': 'AoE'},
        {'label': 'Abstract submission', 'date': '2027-01-22', 'time': None, 'timezone': 'AoE'},
        {'label': 'Notification', 'date': '2027-04-29', 'time': '12:00', 'timezone': None},
        {'label': 'Camera-ready', 'date': '2027-05-07', 'time': None, 'timezone': 'UTC-12'},
        {'label': 'Rebuttal', 'date': '2027-03-30', 'time': None, 'timezone': 'PST'},
        {'label': 'Broken', 'date': 'soon'}])
    assert [(m['label'], m['at'], m['date']) for m in rows] == [
        ('Full paper submission', '2027-01-30T19:59:00+08:00', '2027-01-30'),
        ('Abstract submission', '2027-01-23T19:59:00+08:00', '2027-01-23'),
        ('Notification', None, '2027-04-29'),
        ('Camera-ready', '2027-05-08T19:59:00+08:00', '2027-05-08'),
        ('Rebuttal', None, '2027-03-30')]


class FakeClient:
    def __init__(self, pages):
        self.pages = pages

    def get(self, url):
        if url not in self.pages:
            request = httpx.Request('GET', url)
            raise httpx.HTTPStatusError('404', request=request, response=httpx.Response(404, request=request))
        return SimpleNamespace(text=self.pages[url], url=url, raise_for_status=lambda: None,
                               status_code=200)


def test_conference_crawl_uses_dates_page_and_model_only_for_guidelines(monkeypatch):
    client = FakeClient({'https://cvpr.thecvf.com/Conferences/2027/Dates': DATES,
                         'https://cvpr.thecvf.com/Conferences/2027/CallForPapers':
                             '<p>Papers are limited to eight pages.</p><a href="https://openreview.net/cvpr">Submit</a>'})
    calls = []

    def fake_model(settings, system, user):
        calls.append(user)
        return {'dates': [{'label': 'Made up', 'date': '2026-01-01'}], 'guidelines': ['正文不超过 8 页'],
                'submission': [], 'conference': {'start': '2027-06-22', 'end': '2027-06-24', 'place': 'Seattle'}}

    monkeypatch.setattr(official.llm, 'complete_json', fake_model)
    r = official.crawl_conference(client, Settings(), 'CVPR', 2027, 'https://cvpr.thecvf.com/Conferences/2027', True)
    assert r['method'] == 'dates-page+model'
    assert [m['label'] for m in r['milestones']][:2] == ['Paper Registration Deadline', 'Submission Deadline']
    assert r['guidelines'] == ['正文不超过 8 页'] and r['submission'][0]['url'] == 'https://openreview.net/cvpr'
    assert 'eight pages' in calls[0] and r['errors'] == []


def test_pasted_text_is_read_even_when_the_site_blocks_us(monkeypatch):
    monkeypatch.setattr(official.llm, 'complete_json', lambda *a: {'guidelines': ['单盲评审'], 'special_issues': [
        {'title': 'SI on Robot Learning', 'deadline': '2027-03-01', 'link': None}]})
    venue = {'abbr': 'PR', 'links': {'guide': 'https://www.sciencedirect.com/x'}, 'fetch': ['guide']}
    r = official.crawl_journal(FakeClient({}), Settings(), venue, True,
                               [page('手动粘贴', 'Guide for authors ... single-blind review')])
    assert r['guidelines'] == ['单盲评审']
    assert [(m['kind'], m['date'], m['all_day']) for m in r['milestones']] == [('special', '2027-03-01', True)]
    assert r['errors'][0].startswith('https://www.sciencedirect.com/x')
