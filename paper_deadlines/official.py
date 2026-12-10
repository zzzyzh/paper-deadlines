"""Read important dates, guidelines, templates and submission links from official venue pages."""
import re
from datetime import date, timedelta
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from . import llm
from .milestones import make
from .timeutil import from_utc, localize, month_number, zone

# NeurIPS, ICML, ICLR, CVPR, ICCV and ECCV run the same conference software with a structured Dates page.
CC = re.compile(r'^(https?://[^/]+)/Conferences/(\d{4})', re.I)
PAPER_GROUP = re.compile(r'paper|submission', re.I)
SIDE_GROUP = re.compile(r'workshop|tutorial|demo|sponsor|\bart\b|competition|expo|career|social|affinity|'
                        r'volunteer|financial|dataset|position|creative|journal|doctoral', re.I)
CC_DATE = re.compile(r"([A-Z][a-z]{2}) (\d{1,2}) '(\d{2})(?:\s+(\d{1,2}):(\d{2})\s*([AP]M)\s*([A-Za-z]+))?")
UTC_STAMP = re.compile(r'"(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) UTC"')
FOLLOW = re.compile(r'important.?dates|\bdates\b|deadlines?|call.?for.?(main.?)?papers?|\bcfp\b|\bcalls?\b|author|'
                    r'submission|guideline|instruction|polic', re.I)
TEMPLATE = re.compile(r'template|author.?kit|latex|overleaf|style.?files?|\.sty\b', re.I)
GUIDE = re.compile(r'call for (main )?papers|\bcfp\b|author.{0,3}(guide|instruction)|submission (guide|polic|instruction)|'
                   r'(instructions|guide|information) for authors|reviewer guide|paper guidelines', re.I)
SUBMIT_HOSTS = ('openreview.net', 'cmt3.research.microsoft.com', 'easychair.org', 'softconf.com', 'papercept.net',
                'conftool', 'manuscriptcentral.com', 'editorialmanager.com', 'precisionconference.com', 'hotcrp.com')
PAGE_CHARS, TOTAL_CHARS = 14000, 48000

CONFERENCE_PROMPT = '''You read official conference web pages and report facts as JSON. Use only the supplied text and never guess.
Return exactly one JSON object:
{"dates": [{"label": "...", "date": "YYYY-MM-DD", "time": "HH:MM" or null, "timezone": "..." or null}],
 "conference": {"start": "YYYY-MM-DD" or null, "end": "YYYY-MM-DD" or null, "place": "..." or null},
 "guidelines": ["..."], "templates": [0], "submission": [0], "guides": [0]}
Rules:
- dates: only the main research-paper track: abstract or paper registration, full paper, supplementary material, rebuttal or author response, reviews released, notification, camera-ready. Skip workshops, tutorials, demos, sponsors, attendee registration and other tracks. Keep each label in English as written. timezone exactly as written (AoE, UTC-12, PST, ...), null when the page states none.
- guidelines: at most 8 short bullet points in Simplified Chinese about page limit, anonymity, supplementary material, dual submission, LLM use, checklists, formatting and reviewing duties, only when stated.
- templates, submission, guides: indices into LINKS for the paper template or author kit, the submission system, and the call-for-papers or author-guideline pages.'''

JOURNAL_PROMPT = '''You read official journal web pages and report facts as JSON. Use only the supplied text and never guess.
Return exactly one JSON object:
{"guidelines": ["..."], "special_issues": [{"title": "...", "deadline": "YYYY-MM-DD", "link": 0 or null}],
 "templates": [0], "submission": [0]}
Rules:
- guidelines: at most 8 short bullet points in Simplified Chinese about manuscript length, template and format, review model, open access or fees and other submission requirements, only when stated.
- special_issues: calls for papers that are still open and state a submission deadline; link is an index into LINKS or null.
- templates, submission: indices into LINKS for the manuscript template and the submission system.'''


def get(c, url):
    r = c.get(url)
    r.raise_for_status()
    return r


def page_of(response):
    soup = BeautifulSoup(response.text, 'html.parser')
    base, links = str(response.url), []
    for a in soup.find_all('a', href=True):
        url = urljoin(base, a['href'].strip()).split('#')[0]
        if url.startswith('http'): links.append({'text': ' '.join(a.get_text(' ').split())[:120], 'url': url})
    for tag in soup(['script', 'style', 'noscript', 'svg', 'header', 'footer']): tag.decompose()
    text = re.sub(r'\n\s*\n+', '\n', '\n'.join(line.strip() for line in soup.get_text('\n').splitlines()))
    return {'url': base, 'text': text.strip(), 'links': links}


def cc_moment(text, utc=None):
    """(Beijing ISO time or None, date or None) for a cell such as "Nov 16 '26 (Anywhere on Earth)"."""
    m = CC_DATE.search(text)
    if not m: return None, None
    if utc: return from_utc(utc), None
    day = date(2000 + int(m[3]), month_number(m[1]), int(m[2])).isoformat()
    if 'Anywhere on Earth' in text: return localize(day, '23:59:59', 'AoE'), day
    if m[4]:
        at = localize(day, f'{int(m[4]) % 12 + (12 if m[6] == "PM" else 0)}:{m[5]}', m[7])
        if at: return at, day
    return None, day


def parse_cc_dates(page_html):
    soup = BeautifulSoup(page_html, 'html.parser')
    out, conference, group = [], '', ''
    for tr in soup.find_all('tr'):
        stamp = UTC_STAMP.search(str(tr))
        for tag in tr(['script', 'style']): tag.decompose()
        cells = [' '.join(td.get_text(' ').split()) for td in tr.find_all(['td', 'th'])]
        filled = [t for t in cells if t]
        if len(filled) == 1:
            group = filled[0]
            continue
        if len(filled) < 2: continue
        label, when = filled[0], filled[1]
        if not conference and re.search(r'^main conference', label, re.I): conference = when
        if not PAPER_GROUP.search(group) or SIDE_GROUP.search(group): continue
        at, day = cc_moment(when, stamp.group(1) if stamp else None)
        if at or day: out.append(make(label, at=at, day=day, original=when))
    return out, conference


def site(url):
    return '.'.join((urlparse(url).hostname or '').split('.')[-2:])


def discover(home, limit=5):
    """Same-site pages worth reading for dates and author instructions, best first."""
    scores = {}
    for link in home['links']:
        url = link['url']
        if site(url) != site(home['url']) or url.rstrip('/') == home['url'].rstrip('/'): continue
        if re.search(r'\.(pdf|zip|png|jpe?g|docx?)$', url, re.I): continue
        hay = link['text'] + ' ' + urlparse(url).path
        if not FOLLOW.search(hay): continue
        score = 3 if re.search(r'date|deadline', hay, re.I) else 2 if re.search(r'call|cfp', hay, re.I) else 1
        scores[url] = max(score, scores.get(url, 0))
    return sorted(scores, key=lambda u: -scores[u])[:limit]


def unique(links):
    seen, out = set(), []
    for link in links:
        if link['url'] not in seen:
            seen.add(link['url'])
            out.append(link)
    return out


def candidate_links(pages, limit=80):
    out = []
    for p in pages:
        for link in p['links']:
            host, hay = urlparse(link['url']).hostname or '', link['text'] + ' ' + link['url']
            if any(h in host for h in SUBMIT_HOSTS) or TEMPLATE.search(hay) or GUIDE.search(link['text']) or \
                    (site(link['url']) == site(p['url']) and FOLLOW.search(hay)):
                out.append(link)
    return unique(out)[:limit]


def hints(links):
    """Template, submission and guideline links by pattern, used when no model is available."""
    submission = [x for x in links if any(h in (urlparse(x['url']).hostname or '') for h in SUBMIT_HOSTS)]
    templates = [x for x in links if TEMPLATE.search(x['text'] + ' ' + x['url']) and x not in submission
                 and not re.search(r'workshop|tutorial', x['text'] + ' ' + x['url'], re.I)]
    guides = [x for x in links if GUIDE.search(x['text']) and x not in templates + submission]
    return {'templates': templates[:6], 'submission': submission[:4], 'guides': guides[:6]}


def corpus(name, links, pages):
    listing = '\n'.join(f'[{i}] {x["text"] or "(no text)"} — {x["url"]}' for i, x in enumerate(links))
    texts, used = [], 0
    for p in pages:
        chunk = p['text'][:min(PAGE_CHARS, TOTAL_CHARS - used)]
        if not chunk: break
        texts.append(f'### {p["url"]}\n{chunk}')
        used += len(chunk)
    return f'Venue: {name}\n\nLINKS:\n{listing}\n\nPAGES:\n' + '\n\n'.join(texts)


def picks(data, key, links):
    return unique([links[i] for i in data.get(key) or [] if isinstance(i, int) and 0 <= i < len(links)])


def model_milestones(items):
    out = []
    for d in items or []:
        label, day = str(d.get('label') or '').strip(), str(d.get('date') or '')
        try:
            date.fromisoformat(day)
        except ValueError:
            continue
        clock = d.get('time') if re.fullmatch(r'\d{1,2}:\d{2}', str(d.get('time') or '')) else None
        tz = str(d.get('timezone') or '') or None
        at = localize(day, clock, tz) if clock and tz else None
        if not at and not clock and tz and zone(tz) and zone(tz).utcoffset(None) == timedelta(hours=-12):
            at = localize(day, '23:59', 'AoE')  # A bare AoE / UTC-12 date means the end of that day.
        original = ' '.join(x for x in (day, clock, tz) if x)
        if label: out.append(make(label, at=at, day=day, original=original))
    return out


def iso_or_none(value):
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        return None


def crawl_conference(c, settings, name, year, link, use_llm, extra=()):
    """`extra` holds pages the user supplied (fetched links or pasted text) for this edition."""
    result = {'method': '', 'pages': [], 'milestones': [], 'conference_text': '', 'conference': {},
              'guidelines': [], 'templates': [], 'submission': [], 'guides': [], 'errors': []}
    pages = list(extra)
    cc = CC.match(link or '')
    if cc:
        base = f'{cc.group(1)}/Conferences/{year}'
        try:
            r = get(c, base + '/Dates')
            result['milestones'], result['conference_text'] = parse_cc_dates(r.text)
            result['method'] = 'dates-page'
            pages.append(page_of(r))
        except Exception as e:
            result['errors'].append(f'{base}/Dates：{e}')
        for extra in ('CallForPapers', 'AuthorGuidelines'):
            try:
                pages.append(page_of(get(c, f'{base}/{extra}')))
            except Exception:
                pass  # Not every edition publishes both pages.
    elif link:
        try:
            home = page_of(get(c, link))
            pages.append(home)
            for url in discover(home):
                try:
                    pages.append(page_of(get(c, url)))
                except Exception as e:
                    result['errors'].append(f'{url}：{e}')
            result['method'] = 'pages'
        except Exception as e:
            result['errors'].append(f'{link}：{e}')
    if extra and not result['method']: result['method'] = 'manual'
    result['pages'] = [p['url'] for p in pages]
    links = candidate_links(pages)
    result.update(hints(links))
    if use_llm and pages:
        try:
            data = llm.complete_json(settings, CONFERENCE_PROMPT, corpus(f'{name} {year}', links, pages))
            if not result['milestones']: result['milestones'] = model_milestones(data.get('dates'))
            conf = data.get('conference') or {}
            result['conference'] = {'start': iso_or_none(conf.get('start')), 'end': iso_or_none(conf.get('end')),
                                    'place': str(conf.get('place') or '')}
            result['guidelines'] = [str(x) for x in data.get('guidelines') or []][:8]
            for key in ('templates', 'submission', 'guides'): result[key] = picks(data, key, links) or result[key]
            result['method'] += '+model'
        except Exception as e:
            result['errors'].append(f'模型解析失败：{str(e)[:200]}')
    return result


def crawl_journal(c, settings, venue, use_llm, extra=()):
    result = {'method': 'links', 'pages': [], 'milestones': [], 'guidelines': [], 'templates': [], 'submission': [],
              'guides': [], 'errors': []}
    pages = list(extra)
    for key in venue.get('fetch', []):
        url = venue['links'][key]
        try:
            pages.append(page_of(get(c, url)))
        except Exception as e:
            result['errors'].append(f'{url}：{e}')
    result['pages'] = [p['url'] for p in pages]
    if not (use_llm and pages): return result
    links = candidate_links(pages)
    try:
        data = llm.complete_json(settings, JOURNAL_PROMPT, corpus(venue['abbr'], links, pages))
    except Exception as e:
        result['errors'].append(f'模型解析失败：{str(e)[:200]}')
        return result
    result['method'] = 'pages+model'
    result['guidelines'] = [str(x) for x in data.get('guidelines') or []][:8]
    result['templates'], result['submission'] = picks(data, 'templates', links), picks(data, 'submission', links)
    for item in data.get('special_issues') or []:
        day = iso_or_none(item.get('deadline'))
        if not day or not item.get('title'): continue
        m = make(str(item['title'])[:160], day=day, kind_='special', original=day)
        link = item.get('link')
        if isinstance(link, int) and 0 <= link < len(links): m['url'] = links[link]['url']
        result['milestones'].append(m)
    return result
