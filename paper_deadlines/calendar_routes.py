from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from . import calendar_sync

router = APIRouter(prefix='/api/calendar')


class ImportRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    keys: list[str] = Field(default=[], max_length=2000)


@router.get('/status')
def status():
    return calendar_sync.connection_status()


@router.get('/events')
def events(venue: list[str] = Query(default=[])):
    return calendar_sync.events(set(venue) or None)


@router.get('/deadlines.ics')
def download(venue: list[str] = Query(default=[])):
    body = calendar_sync.ics(calendar_sync.events(set(venue) or None))
    return Response(body, media_type='text/calendar; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="paper-deadlines.ics"'})


@router.post('/import', status_code=202)
def start_import(body: ImportRequest):
    try:
        return calendar_sync.start(body.keys or None)
    except calendar_sync.CalendarError as exc:
        raise HTTPException(exc.code, str(exc)) from exc


@router.get('/import')
def import_status():
    return calendar_sync.job_status()


@router.get('/shortcut')
def download_shortcut(kind: str = Query(default='add-event', pattern='^(add-event|open-page)$')):
    try:
        path = calendar_sync.shortcut_file(kind)
        filename = 'Paper-Deadlines-Open-Page.shortcut' if kind == 'open-page' else 'Paper-Deadlines-Add-Event.shortcut'
        return FileResponse(path, media_type='application/octet-stream', filename=filename)
    except calendar_sync.CalendarError as exc:
        raise HTTPException(exc.code, str(exc)) from exc


@router.post('/shortcut/install')
def install_shortcut(kind: str = Query(default='add-event', pattern='^(add-event|open-page)$')):
    try:
        return calendar_sync.open_shortcut(kind)
    except calendar_sync.CalendarError as exc:
        raise HTTPException(exc.code, str(exc)) from exc


@router.post('/shortcuts/research')
def move_to_research():
    try:
        return calendar_sync.move_shortcuts_to_research()
    except calendar_sync.CalendarError as exc:
        raise HTTPException(exc.code, str(exc)) from exc
