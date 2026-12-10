import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import __version__, llm, service, store
from .config import Settings, api_key, save_key, save_settings, settings

STATIC = Path(__file__).parent / 'static'


@asynccontextmanager
async def lifespan(app):
    store.init_db()
    service.recover()
    stop = threading.Event()
    if os.environ.get('PAPER_DEADLINES_DISABLE_SCHEDULER') != '1':
        threading.Thread(target=service.scheduler, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title='Paper Deadlines', version=__version__, lifespan=lifespan)


@app.middleware('http')
async def local_guard(request: Request, call_next):
    host = request.headers.get('host', '').split(':')[0]
    if host not in ('127.0.0.1', 'localhost', 'testserver'):
        return JSONResponse({'detail': '请通过 localhost 或 127.0.0.1 访问'}, status_code=403)
    origin = request.headers.get('origin')
    if request.method not in ('GET', 'HEAD', 'OPTIONS') and origin and urlparse(origin).netloc != request.headers.get('host'):
        return JSONResponse({'detail': '请求来源不匹配'}, status_code=403)
    return await call_next(request)


@app.get('/')
def home():
    return FileResponse(STATIC / 'index.html')


app.mount('/static', StaticFiles(directory=STATIC), name='static')


@app.get('/api/status')
def status():
    with store.connection() as db:
        counts = dict(db.execute('SELECT kind, COUNT(*) FROM venues GROUP BY kind').fetchall())
        tracked = db.execute('SELECT COUNT(*) FROM venues WHERE tracked=1').fetchone()[0]
    return {'version': __version__, 'job': service.job(), 'catalog_updated': store.get_kv('catalog:updated'),
            'counts': {'conference': counts.get('conference', 0), 'journal': counts.get('journal', 0),
                       'tracked': tracked}, 'settings': settings().model_dump()}


@app.get('/api/venues')
def venues(kind: str = ''):
    prefs = store.preferences()
    starred = set(prefs.get('starred', []))
    sub_counts = {}
    for sub in store.submissions():
        sub_counts[sub['venue_id']] = sub_counts.get(sub['venue_id'], 0) + 1
    out = []
    for v in store.venues(kind or None):
        item = service.summary(v)
        item['starred'] = v['id'] in starred
        item['submissions_count'] = sub_counts.get(v['id'], 0)
        out.append(item)
    return sorted(out, key=lambda v: (0 if v['starred'] else 1,
                                      {'A': 0, 'B': 1, 'C': 2}.get((v.get('ccf') or {}).get('rank'), 3),
                                      v['abbr'].lower()))


class VenueCreateRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: str = Field(pattern='^(conference|journal)$')
    abbr: str = Field(min_length=1, max_length=60)
    name: str = Field(default='', max_length=200)
    subs: list[str] = Field(default=[], max_length=10)
    year: Optional[int] = Field(default=None, ge=2000, le=2100)
    url: str = Field(default='', max_length=2000)
    tracked: bool = True


@app.post('/api/venues', status_code=201)
def create_venue(body: VenueCreateRequest):
    if body.url.strip() and urlparse(body.url.strip()).scheme not in ('http', 'https'):
        raise HTTPException(422, '官网链接必须以 http:// 或 https:// 开头')
    return service.add_custom_venue(
        kind=body.kind, abbr=body.abbr, name=body.name, subs=body.subs,
        year=body.year, url=body.url, tracked=body.tracked,
    )


@app.delete('/api/venues/{vid}')
def delete_venue(vid: str):
    res = service.remove_custom_venue(vid)
    if res == 'not-found':
        raise HTTPException(404, '没有这个会议或期刊')
    if res == 'built-in':
        raise HTTPException(400, '内置目录条目不支持删除，可取消关注')
    return {'id': vid, 'deleted': True}


class StarRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    starred: bool


@app.put('/api/venues/{vid}/star')
def star_venue(vid: str, body: StarRequest):
    if not store.venue(vid):
        raise HTTPException(404, '没有这个会议或期刊')
    prefs = store.set_starred(vid, body.starred)
    return {'id': vid, 'starred': body.starred, 'starred_ids': prefs['starred']}


@app.get('/api/deadlines')
def deadlines():
    return service.overview()


@app.get('/api/venues/{vid}')
def venue(vid: str):
    v = store.venue(vid)
    if not v: raise HTTPException(404, '没有这个会议或期刊')
    prefs = store.preferences()
    return {**service.summary(v), 'editions': store.editions(vid), 'extra': store.get_kv(f'extra:{vid}', []),
            'starred': vid in prefs.get('starred', []), 'submissions': store.submissions(vid)}


class TrackRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    tracked: bool


@app.put('/api/venues/{vid}/tracked')
def track(vid: str, body: TrackRequest):
    if not store.set_tracked(vid, body.tracked): raise HTTPException(404, '没有这个会议或期刊')
    crawling = False
    if body.tracked and not store.editions(vid):
        try:
            service.start([vid], catalog=False)
            crawling = True
        except service.SyncBusy:
            pass
    return {'id': vid, 'tracked': body.tracked, 'crawling': crawling}


class ExtraPage(BaseModel):
    model_config = ConfigDict(extra='forbid')
    url: str = Field(default='', max_length=2000)
    text: str = Field(default='', max_length=200_000)


@app.put('/api/venues/{vid}/extra')
def set_extra(vid: str, body: list[ExtraPage]):
    if not store.venue(vid): raise HTTPException(404, '没有这个会议或期刊')
    pages = [p.model_dump() for p in body if p.url.strip() or p.text.strip()]
    for p in pages:
        if not p['text'] and urlparse(p['url']).scheme not in ('http', 'https'):
            raise HTTPException(422, '链接必须以 http:// 或 https:// 开头')
    store.put_kv(f'extra:{vid}', pages)
    return pages


class SyncRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    venues: list[str] = Field(default=[], max_length=200)
    catalog: bool = True
    force: bool = False


@app.post('/api/sync', status_code=202)
def sync(body: SyncRequest):
    try:
        return service.start(body.venues or None, body.catalog, force=body.force)
    except service.SyncBusy as e:
        raise HTTPException(409, str(e)) from e


@app.get('/api/sync')
def sync_status():
    return service.job()


@app.get('/api/settings')
def get_settings():
    s = settings()
    return {**s.model_dump(), 'has_key': bool(api_key()), 'model_ready': llm.available(s)}


class SettingsRequest(Settings):
    model_config = ConfigDict(extra='forbid')
    api_key: str = Field(default='', max_length=500)


@app.put('/api/settings')
def put_settings(body: SettingsRequest):
    data = body.model_dump()
    key = data.pop('api_key')
    save_settings(Settings(**data))
    if key: save_key(key)
    return get_settings()


class PreferencesRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    subs: list[str] = Field(default=[], max_length=20)
    ranks: list[str] = Field(default=[], max_length=10)
    past: bool = False
    starred_only: bool = False
    starred: list[str] = Field(default=[], max_length=500)
    notes: str = Field(default='', max_length=4000)


@app.get('/api/preferences')
def get_preferences():
    return store.preferences()


@app.put('/api/preferences')
def put_preferences(body: PreferencesRequest):
    return store.save_preferences(body.model_dump())


class SubmissionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    venue_id: str = Field(min_length=1, max_length=80)
    venue_abbr: str = Field(default='', max_length=60)
    year: int = Field(ge=2000, le=2100)
    paper_title: str = Field(min_length=1, max_length=300)
    status: str = Field(pattern='^(planned|submitted|accepted|rejected)$')
    note: str = Field(default='', max_length=1000)
    url: str = Field(default='', max_length=2000)


@app.get('/api/submissions')
def list_submissions(venue_id: str = ''):
    return store.submissions(venue_id or None)


@app.post('/api/submissions', status_code=201)
def create_submission(body: SubmissionRequest):
    v = store.venue(body.venue_id)
    if body.url.strip() and urlparse(body.url.strip()).scheme not in ('http', 'https'):
        raise HTTPException(422, '链接必须以 http:// 或 https:// 开头')
    data = body.model_dump()
    if not data['venue_abbr']:
        data['venue_abbr'] = v['abbr'] if v else body.venue_id.upper()
    return store.save_submission(data)


@app.put('/api/submissions/{sid}')
def update_submission(sid: str, body: SubmissionRequest):
    if body.url.strip() and urlparse(body.url.strip()).scheme not in ('http', 'https'):
        raise HTTPException(422, '链接必须以 http:// 或 https:// 开头')
    existing = [s for s in store.submissions() if s['id'] == sid]
    if not existing:
        raise HTTPException(404, '没有这条投稿记录')
    v = store.venue(body.venue_id)
    data = body.model_dump()
    if not data['venue_abbr']:
        data['venue_abbr'] = v['abbr'] if v else body.venue_id.upper()
    return store.save_submission(data, sid=sid)


@app.delete('/api/submissions/{sid}')
def remove_submission(sid: str):
    if not store.delete_submission(sid):
        raise HTTPException(404, '没有这条投稿记录')
    return {'id': sid, 'deleted': True}


# Feature routers share the same local-origin guard and SQLite state.
from .calendar_routes import router as calendar_router  # noqa: E402

app.include_router(calendar_router)
