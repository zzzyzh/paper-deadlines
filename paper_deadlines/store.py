import json
import sqlite3
import uuid
from contextlib import contextmanager

from .config import DATA, now

DEFAULT_PREFERENCES = {
    'subs': [],
    'ranks': [],
    'past': False,
    'starred_only': False,
    'starred': [],
    'notes': '',
}


@contextmanager
def connection():
    db = sqlite3.connect(DATA / 'deadlines.sqlite', timeout=30)
    db.row_factory = sqlite3.Row
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db():
    with connection() as db:
        db.executescript('''
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS venues(id TEXT PRIMARY KEY, kind TEXT NOT NULL, meta TEXT NOT NULL,
    tracked INTEGER NOT NULL DEFAULT 0, updated TEXT);
CREATE TABLE IF NOT EXISTS editions(venue_id TEXT NOT NULL, year INTEGER NOT NULL, meta TEXT NOT NULL,
    fetched TEXT, PRIMARY KEY(venue_id, year));
CREATE TABLE IF NOT EXISTS calendar(key TEXT PRIMARY KEY, title TEXT, start TEXT, end TEXT,
    status TEXT, message TEXT, synced TEXT);
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, started TEXT, finished TEXT, status TEXT, report TEXT);
CREATE TABLE IF NOT EXISTS submissions(
    id TEXT PRIMARY KEY,
    venue_id TEXT NOT NULL,
    venue_abbr TEXT NOT NULL,
    year INTEGER NOT NULL,
    paper_title TEXT NOT NULL,
    status TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    updated TEXT NOT NULL
);
''')


def dumps(x):
    return json.dumps(x, ensure_ascii=False)


def put_kv(key, value):
    with connection() as db: db.execute('INSERT OR REPLACE INTO kv VALUES (?,?)', (key, dumps(value)))


def get_kv(key, default=None):
    with connection() as db: r = db.execute('SELECT value FROM kv WHERE key=?', (key,)).fetchone()
    return json.loads(r[0]) if r else default


def upsert_venues(rows, default_tracked):
    """Insert or refresh catalog rows; a venue's tracked flag is only set on first insert."""
    stamp = now().isoformat(timespec='seconds')
    with connection() as db:
        for row in rows:
            db.execute('''INSERT INTO venues(id, kind, meta, tracked, updated) VALUES (?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET kind=excluded.kind, meta=excluded.meta, updated=excluded.updated''',
                       (row['id'], row['kind'], dumps(row), int(default_tracked(row)), stamp))


def venues(kind=None, tracked=None):
    sql, args = 'SELECT * FROM venues WHERE 1=1', []
    if kind: sql, args = sql + ' AND kind=?', args + [kind]
    if tracked is not None: sql, args = sql + ' AND tracked=?', args + [int(tracked)]
    with connection() as db: rows = db.execute(sql, args).fetchall()
    return [{**json.loads(r['meta']), 'tracked': bool(r['tracked'])} for r in rows]


def venue(vid):
    with connection() as db: r = db.execute('SELECT * FROM venues WHERE id=?', (vid,)).fetchone()
    return {**json.loads(r['meta']), 'tracked': bool(r['tracked'])} if r else None


def set_tracked(vid, tracked):
    with connection() as db:
        return db.execute('UPDATE venues SET tracked=? WHERE id=?', (int(tracked), vid)).rowcount


def save_editions(vid, editions):
    """Persist crawled editions per (venue_id, year) without wiping earlier years."""
    stamp = now().isoformat(timespec='seconds')
    with connection() as db:
        for e in editions:
            db.execute('INSERT OR REPLACE INTO editions VALUES (?,?,?,?)', (vid, e['year'], dumps(e), stamp))


def editions(vid):
    with connection() as db:
        rows = db.execute('SELECT meta FROM editions WHERE venue_id=? ORDER BY year', (vid,)).fetchall()
    return [json.loads(r[0]) for r in rows]


def calendar_records():
    with connection() as db: return {r['key']: dict(r) for r in db.execute('SELECT * FROM calendar')}


def save_calendar(event, status, message):
    with connection() as db:
        db.execute('INSERT OR REPLACE INTO calendar VALUES (?,?,?,?,?,?,?)',
                   (event['key'], event['title'], event['start'], event['end'], status, message,
                    now().isoformat(timespec='seconds')))


def delete_venue(vid):
    with connection() as db:
        db.execute('DELETE FROM editions WHERE venue_id=?', (vid,))
        return db.execute('DELETE FROM venues WHERE id=?', (vid,)).rowcount


def custom_venues():
    return get_kv('custom:venues', [])


def save_custom_venues(rows):
    put_kv('custom:venues', rows)


def preferences():
    saved = get_kv('user:preferences', {}) or {}
    return {**DEFAULT_PREFERENCES, **saved}


def save_preferences(data):
    merged = {**DEFAULT_PREFERENCES, **data}
    put_kv('user:preferences', merged)
    return merged


def set_starred(vid, starred):
    prefs = preferences()
    items = [x for x in prefs.get('starred', []) if x != vid]
    if starred:
        items.append(vid)
    prefs['starred'] = items
    return save_preferences(prefs)


def submissions(venue_id=None):
    sql = 'SELECT * FROM submissions'
    args = []
    if venue_id:
        sql += ' WHERE venue_id=?'
        args.append(venue_id)
    sql += ' ORDER BY year DESC, updated DESC'
    with connection() as db:
        rows = db.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def save_submission(data, sid=None):
    row = {
        'id': sid or data.get('id') or uuid.uuid4().hex[:12],
        'venue_id': data['venue_id'],
        'venue_abbr': data['venue_abbr'],
        'year': int(data['year']),
        'paper_title': data['paper_title'],
        'status': data['status'],
        'note': data.get('note', ''),
        'url': data.get('url', ''),
        'updated': now().isoformat(timespec='seconds'),
    }
    with connection() as db:
        db.execute('''INSERT OR REPLACE INTO submissions(id, venue_id, venue_abbr, year, paper_title, status, note, url, updated)
            VALUES (?,?,?,?,?,?,?,?,?)''',
                   (row['id'], row['venue_id'], row['venue_abbr'], row['year'], row['paper_title'],
                    row['status'], row['note'], row['url'], row['updated']))
    return row


def delete_submission(sid):
    with connection() as db:
        return db.execute('DELETE FROM submissions WHERE id=?', (sid,)).rowcount
