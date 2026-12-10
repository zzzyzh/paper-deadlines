"""Catalog refresh, per-venue crawling, sync jobs and the daily scheduler."""
import threading
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

from . import llm, official, sources, store
from .config import now, settings, today
from .milestones import DEADLINES, finalize, make, merge, slug
from .timeutil import date_range

JOB = 'sync:job'
WORKERS = 4
lock = threading.Lock()


class SyncBusy(Exception):
    pass


def stamp():
    return now().isoformat(timespec='seconds')


def default_tracked(venue):
    return bool(venue.get('custom')) or (venue.get('ccf') or {}).get('rank') == 'A'


def refresh_catalog(c):
    errors = []
    try:
        ccf = sources.fetch_ccf(c)
        store.put_kv('source:ccf', ccf)
    except Exception as e:
        errors.append(f'CCF 目录：{e}')
        ccf = store.get_kv('source:ccf', [])
    try:
        conferences = sources.fetch_aideadlines(c)
        store.put_kv('source:aideadlines', conferences)
    except Exception as e:
        errors.append(f'会议目录：{e}')
        conferences = store.get_kv('source:aideadlines', [])
    store.upsert_venues(sources.build_catalog(ccf, conferences, store.custom_venues()), default_tracked)
    store.put_kv('catalog:updated', stamp())
    return errors


def extra_pages(c, vid):
    """Pages the user added for a venue: pasted text is used as is, bare links are fetched."""
    pages, errors = [], []
    for item in store.get_kv(f'extra:{vid}', []):
        if item.get('text'):
            pages.append({'url': item['url'] or '手动粘贴', 'text': item['text'], 'links': []})
            continue
        try:
            pages.append(official.page_of(official.get(c, item['url'])))
        except Exception as e:
            errors.append(f'{item["url"]}：{e}')
    return pages, errors


def edition_years(venue, c):
    """Editions that have not ended yet (the newest one if all have), plus a published next edition."""
    day, years = today(), sorted(int(y) for y in venue['editions'])
    ends = {y: date_range(venue['editions'][str(y)][0]['date'], y)[1] for y in years}
    keep = [y for y in years if (ends[y] or f'{y}-12-31') >= day] or years[-1:]
    entries = venue['editions'][str(keep[-1])]
    cc = official.CC.match(entries[0]['link'] or '')
    if cc:
        # These sites publish next year's Dates page before the aggregators list the edition.
        nxt = keep[-1] + 1
        try:
            if c.get(f'{cc.group(1)}/Conferences/{nxt}/Dates').status_code == 200:
                venue['editions'][str(nxt)] = [{**entries[0], 'year': nxt, 'link': f'{cc.group(1)}/Conferences/{nxt}',
                                                'deadline': None, 'timezone': None, 'date': '', 'note': '',
                                                'place': '', 'probed': True}]
                keep.append(nxt)
        except Exception:
            pass
    return keep


def _is_fresh_edition(cached, cache_hours, current_year):
    if not cached or cached.get('errors'):
        return False
    if cached.get('year', 0) > 0 and cached['year'] < current_year and cached.get('milestones'):
        return True
    if cache_hours <= 0 or not cached.get('fetched'):
        return False
    try:
        fetched = datetime.fromisoformat(cached['fetched'])
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=now().tzinfo)
        return (now() - fetched).total_seconds() < cache_hours * 3600
    except ValueError:
        return False


def crawl_conference(c, venue, s, use_llm, extra, force=False):
    editions, errors = [], []
    years = edition_years(venue, c)
    cached_map = {e['year']: e for e in store.editions(venue['id'])}
    current_year = now().year
    for year in years:
        if not force and not extra and _is_fresh_edition(cached_map.get(year), s.sync_cache_hours, current_year):
            editions.append(cached_map[year])
            continue
        entries = venue['editions'][str(year)]
        link = entries[0]['link']
        # User-supplied pages describe the newest edition.
        r = official.crawl_conference(c, s, venue['abbr'], year, link, use_llm, extra if year == years[-1] else [])
        milestones = merge(r['milestones'], sources.baseline(entries))
        conf = r['conference']
        # The aggregator's date is the main conference; pages often add expo and workshop days around it.
        (start, end), source = date_range(entries[0]['date'], year), 'aideadlines'
        if not start: (start, end), source = date_range(r['conference_text'], year), 'official'
        if not start: start, end = conf.get('start'), conf.get('end')
        if start:
            milestones.append(make('Main conference', day=start, end=end if end and end >= start else start,
                                   kind_='conference', original=entries[0]['date'] or r['conference_text'] or start,
                                   source=source))
        if entries[0].get('probed') and not any(m['kind'] != 'conference' for m in milestones): continue
        errors += [f'{year}：{e}' for e in r['errors']]
        editions.append({'year': year, 'link': link, 'date': entries[0]['date'], 'note': entries[0]['note'],
                         'place': entries[0]['place'] or conf.get('place', ''), 'milestones': finalize(milestones),
                         **{k: r[k] for k in ('guidelines', 'templates', 'submission', 'guides', 'pages', 'method')},
                         'errors': r['errors'], 'fetched': stamp()})
    return editions, errors


def crawl_venue(c, venue, s, use_llm, force=False):
    extra, errors = extra_pages(c, venue['id'])
    if venue['kind'] == 'journal':
        cached = store.editions(venue['id'])
        if not force and not extra and cached and _is_fresh_edition(cached[0], s.sync_cache_hours, now().year):
            return []
        r = official.crawl_journal(c, s, venue, use_llm, extra)
        errors += r['errors']
        editions = [{'year': 0, 'link': venue['links'].get('home', ''), 'milestones': finalize(r['milestones']),
                     **{k: r[k] for k in ('guidelines', 'templates', 'submission', 'guides', 'pages', 'method')},
                     'errors': errors, 'fetched': stamp()}]
    else:
        editions, more = crawl_conference(c, venue, s, use_llm, extra, force=force)
        errors += more
    if editions:
        store.save_editions(venue['id'], editions)
    return errors


def job():
    return store.get_kv(JOB, {'running': False, 'status': 'idle', 'total': 0, 'done': 0, 'errors': []})


def recover():
    j = job()
    if j.get('running') and lock.acquire(blocking=False):
        try:
            store.put_kv(JOB, {**j, 'running': False, 'status': 'interrupted', 'current': []})
        finally:
            lock.release()


def start(ids=None, catalog=True, force=False):
    if not lock.acquire(blocking=False): raise SyncBusy('已有同步任务在运行，请等待完成。')
    j = {'running': True, 'status': 'running', 'stage': 'catalog' if catalog else 'venues', 'started': stamp(),
         'total': 0, 'done': 0, 'current': [], 'errors': [], 'venues': ids or [], 'force': force}
    try:
        store.put_kv(JOB, j)
        threading.Thread(target=run, args=(j, ids, catalog, force), daemon=True).start()
    except Exception:
        lock.release()
        raise
    return j


def run(j, ids=None, catalog=True, force=False):
    """Run a sync with the lock already held; releases it."""
    try:
        s = settings()
        with sources.client() as c:
            if catalog: j['errors'] += refresh_catalog(c)
            venues = [v for v in (store.venue(i) for i in ids) if v] if ids else store.venues(tracked=True)
            use_llm = llm.available(s)
            j.update(stage='venues', total=len(venues), model=use_llm, current=[])
            store.put_kv(JOB, j)
            guard = threading.Lock()

            def one(v):
                with guard:
                    j['current'] = j['current'] + [v['abbr']]
                    store.put_kv(JOB, j)
                try:
                    res = crawl_venue(c, v, s, use_llm, force=True) if force else crawl_venue(c, v, s, use_llm)
                    errors = [f'{v["abbr"]} {e}' for e in res]
                except Exception as e:
                    errors = [f'{v["abbr"]}：{e}']
                with guard:
                    j['errors'] += errors
                    j['done'] += 1
                    j['current'] = [x for x in j['current'] if x != v['abbr']]
                    store.put_kv(JOB, j)

            # Model calls dominate the run time, so venues are read a few at a time.
            with ThreadPoolExecutor(max_workers=WORKERS) as pool: list(pool.map(one, venues))
        j['status'] = 'partial' if j['errors'] else 'completed'
    except Exception as e:
        j.update(status='error', errors=j['errors'] + [str(e)])
    finally:
        j.update(running=False, current=[], finished=stamp())
        store.put_kv(JOB, j)
        with store.connection() as db:
            db.execute('INSERT INTO runs(started, finished, status, report) VALUES (?,?,?,?)',
                       (j['started'], j['finished'], j['status'], store.dumps(j)))
        lock.release()
    return j


def scheduler(stop):
    if not store.venues():
        try:
            start()
        except SyncBusy:
            pass
    while not stop.wait(60):
        s, n = settings(), now()
        if not s.auto_sync or n.hour < s.sync_hour or store.get_kv('sync:last-auto') == n.date().isoformat():
            continue
        try:
            start()
            store.put_kv('sync:last-auto', n.date().isoformat())
        except SyncBusy:
            pass


def next_deadline(editions):
    moment = now().isoformat(timespec='seconds')
    upcoming = [m for e in editions for m in e['milestones'] if m['track'] == 'main' and m['kind'] in DEADLINES
                and (m['at'] or m['date'] + 'T23:59:59+08:00') >= moment]
    return min(upcoming, key=lambda m: m['at'] or m['date'] + 'T23:59:59+08:00', default=None)


def summary(venue):
    keep = ('id', 'kind', 'abbr', 'name', 'subs', 'ccf', 'tracked', 'links', 'custom')
    out = {k: venue[k] for k in keep if k in venue}
    out['custom'] = bool(venue.get('custom'))
    if venue['kind'] == 'conference': out['years'] = sorted(int(y) for y in venue['editions'])
    return out


def add_custom_venue(kind, abbr, name='', subs=None, year=None, url='', tracked=True):
    abbr = abbr.strip()
    vid = slug(abbr)
    subs = [s.strip() for s in (subs or []) if s.strip()] or ['ML']
    full_name = (name or '').strip() or abbr
    url = (url or '').strip()
    ccf_rows = store.get_kv('source:ccf', [])
    lookup = sources.ccf_lookup(ccf_rows)
    badge = sources.ccf_badge(lookup(kind, full_name, sources.CCF_ALIASES.get(abbr, abbr)))

    customs = [c for c in store.custom_venues() if c['id'] != vid]
    existing = store.venue(vid)
    yr = int(year or (now().year + 1))

    if kind == 'conference':
        entry = {'id': f'{vid}{str(yr)[-2:]}', 'name': abbr, 'year': yr, 'subs': subs, 'link': url,
                 'full_name': full_name, 'date': '', 'place': '', 'note': '', 'deadline': None, 'timezone': None}
        if existing and existing['kind'] == 'conference':
            editions = {**existing.get('editions', {})}
            editions[str(yr)] = [entry]
            row = {**existing, 'name': existing.get('name') or full_name,
                   'subs': list(dict.fromkeys(existing.get('subs', []) + subs)),
                   'editions': editions, 'ccf': existing.get('ccf') or badge}
            custom_row = {'id': vid, 'kind': 'conference', 'abbr': existing['abbr'], 'name': row['name'],
                          'subs': subs, 'editions': {str(yr): [entry]}, 'custom': bool(existing.get('custom'))}
        else:
            row = {'id': vid, 'kind': 'conference', 'abbr': abbr, 'name': full_name, 'subs': subs,
                   'ccf': badge, 'editions': {str(yr): [entry]}, 'custom': True}
            custom_row = {**row}
    else:
        links = {'home': url} if url else {}
        fetch = ['home'] if url else []
        if existing and existing['kind'] == 'journal':
            row = {**existing, 'name': existing.get('name') or full_name,
                   'subs': list(dict.fromkeys(existing.get('subs', []) + subs)),
                   'links': {**existing.get('links', {}), **links},
                   'fetch': list(dict.fromkeys(existing.get('fetch', []) + fetch)),
                   'ccf': existing.get('ccf') or badge}
            custom_row = {'id': vid, 'kind': 'journal', 'abbr': existing['abbr'], 'name': row['name'],
                          'subs': subs, 'links': links, 'fetch': fetch, 'custom': bool(existing.get('custom'))}
        else:
            row = {'id': vid, 'kind': 'journal', 'abbr': abbr, 'name': full_name, 'subs': subs,
                   'ccf': badge, 'links': links, 'fetch': fetch, 'custom': True}
            custom_row = {**row}

    customs.append(custom_row)
    store.save_custom_venues(customs)
    store.upsert_venues([row], lambda _: tracked)
    store.set_tracked(vid, tracked)

    crawling = False
    if tracked and url:
        try:
            start([vid], catalog=False)
            crawling = True
        except SyncBusy:
            pass
    return {'venue': summary(store.venue(vid)), 'crawling': crawling}


def remove_custom_venue(vid):
    v = store.venue(vid)
    if not v:
        return 'not-found'
    if not v.get('custom'):
        return 'built-in'
    store.save_custom_venues([c for c in store.custom_venues() if c['id'] != vid])
    store.delete_venue(vid)
    return 'deleted'


def overview():
    prefs = store.preferences()
    starred = set(prefs.get('starred', []))
    subs_by_venue = {}
    for sub in store.submissions():
        subs_by_venue.setdefault(sub['venue_id'], []).append(sub)
    rows = []
    for v in store.venues(tracked=True):
        editions = store.editions(v['id'])
        rows.append({**summary(v), 'editions': editions, 'next': next_deadline(editions),
                     'starred': v['id'] in starred, 'submissions': subs_by_venue.get(v['id'], [])})
    return rows
