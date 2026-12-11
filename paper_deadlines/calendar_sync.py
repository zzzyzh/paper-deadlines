"""Calendar events for tracked venues: .ics export and the macOS Shortcuts bridge.

The shortcut itself is specified in docs/calendar-shortcut.md; this module only defines its input and output.
"""
import json
import subprocess
import sys
import tempfile
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import shortcut_builder, store
from .config import BEIJING, DATA, now
from .milestones import DEADLINES, title

SHORTCUT = 'Paper Deadlines - Add Event'
SHORTCUT_ALIASES = ('Paper Deadlines - Add Event', 'Paper-Deadlines-Add-Event')
OPEN_PAGE_SHORTCUT = shortcut_builder.OPEN_PAGE_NAME
OPEN_PAGE_ALIASES = (OPEN_PAGE_SHORTCUT, 'Paper-Deadlines-Open-Page')
RESEARCH_FOLDER = 'Research'
CALENDAR = '投稿'
JOB = 'calendar:job'
ALERT_MINUTES = 24 * 60
SOURCES = {'official': '官网', 'aideadlines': '补充来源', 'manual': '手动补充'}
RESULTS = {'created': ('created', '已添加到「投稿」日历'), 'updated': ('updated', '已把日历中的旧时间更新为新时间'),
           'existing': ('existing', '日历中已有相同事件，未重复添加'),
           'calendar-missing': ('failed', '没有找到名为「投稿」的日历，请先在日历应用中创建'),
           'invalid': ('failed', '快捷指令认为输入不完整')}
_lock = threading.Lock()


class CalendarError(Exception):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def event(venue, edition, milestone, siblings):
    name = venue['abbr'] + (f' {edition["year"]}' if edition['year'] else '')
    lines = []
    if milestone['at']:
        end = datetime.fromisoformat(milestone['at'])
        start = end - timedelta(hours=1)
        span = (start.strftime('%Y-%m-%d %H:%M'), end.strftime('%Y-%m-%d %H:%M'))
        lines.append(f'北京时间 {end.strftime("%Y-%m-%d %H:%M")} 截止' if milestone['kind'] in DEADLINES
                     else f'北京时间 {end.strftime("%Y-%m-%d %H:%M")}')
    else:
        span = (milestone['date'], milestone.get('end') or milestone['date'])
        lines.append('日期 ' + (span[0] if span[0] == span[1] else f'{span[0]} 至 {span[1]}') + '（全天）')
    if milestone['original']: lines.append(f'原始时间：{milestone["original"]}')
    lines.append(f'来源：{SOURCES.get(milestone["source"], milestone["source"])}')
    raw_url = milestone.get('url') or edition.get('link') or (venue.get('links') or {}).get('home', '')
    url = '' if 'aideadlines.org' in raw_url or 'aideadlin.es' in raw_url else raw_url
    if url: lines.append(url)
    key = f'{venue["id"]}:{edition["year"]}:{milestone["key"]}'
    lines.append(f'paper-deadlines:{key}')
    return {'key': key, 'venue': venue['id'], 'kind': milestone['kind'], 'title': f'{name} · {title(milestone, siblings)}',
            'all_day': milestone['at'] is None, 'start': span[0], 'end': span[1], 'notes': '\n'.join(lines),
            'url': url, 'alert_minutes': ALERT_MINUTES if milestone['kind'] in DEADLINES else None}


def events(venue_ids=None):
    moment, out = now().isoformat(timespec='seconds'), []
    for v in store.venues(tracked=True):
        if venue_ids and v['id'] not in venue_ids: continue
        for e in store.editions(v['id']):
            main = [m for m in e['milestones'] if m['track'] == 'main']
            for m in main:
                if (m['at'] or (m.get('end') or m['date']) + 'T23:59:59+08:00') >= moment:
                    out.append(event(v, e, m, main))
    return sorted(out, key=lambda x: (x['start'], x['title']))


def _escape(text):
    return text.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,').replace('\n', '\\n')


def _fold(line):
    out, cur = [], ''
    for ch in line:
        if len((cur + ch).encode()) > 74:
            out.append(cur)
            cur = ' '
        cur += ch
    return '\r\n'.join(out + [cur])


def _utc(local):
    moment = datetime.strptime(local, '%Y-%m-%d %H:%M').replace(tzinfo=BEIJING)
    return moment.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def ics(items):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Paper Deadlines//ZH', 'CALSCALE:GREGORIAN',
             'METHOD:PUBLISH', f'X-WR-CALNAME:{CALENDAR}', 'X-WR-TIMEZONE:Asia/Shanghai']
    for ev in items:
        lines += ['BEGIN:VEVENT', f'UID:{ev["key"].replace(":", "-")}@paper-deadlines', f'DTSTAMP:{stamp}']
        if ev['all_day']:
            after = (date.fromisoformat(ev['end']) + timedelta(days=1)).strftime('%Y%m%d')
            lines += [f'DTSTART;VALUE=DATE:{ev["start"].replace("-", "")}', f'DTEND;VALUE=DATE:{after}']
        else:
            lines += [f'DTSTART:{_utc(ev["start"])}', f'DTEND:{_utc(ev["end"])}']
        lines += ['SUMMARY:' + _escape(ev['title']), 'DESCRIPTION:' + _escape(ev['notes'])]
        if ev['url']: lines.append('URL:' + ev['url'])
        if ev['alert_minutes']:
            lines += ['BEGIN:VALARM', 'ACTION:DISPLAY', 'DESCRIPTION:' + _escape(ev['title']),
                      f'TRIGGER:-PT{ev["alert_minutes"]}M', 'END:VALARM']
        lines.append('END:VEVENT')
    lines.append('END:VCALENDAR')
    return '\r\n'.join(_fold(line) for line in lines) + '\r\n'


def _installed_name(names, aliases):
    return next((a for a in aliases if a in names), None)


def connection_status():
    result = {'available': sys.platform == 'darwin', 'installed': False, 'open_page_installed': False,
              'in_research': False, 'shortcut': SHORTCUT, 'open_page_shortcut': OPEN_PAGE_SHORTCUT,
              'folder': RESEARCH_FOLDER, 'calendar': CALENDAR}
    if not result['available']:
        return {**result, 'message': '快捷指令导入需要在 macOS 本机运行；可以下载 .ics 文件导入日历。'}
    try:
        check = subprocess.run(['/usr/bin/shortcuts', 'list'], capture_output=True, text=True, timeout=15)
        names = set(check.stdout.splitlines()) if check.returncode == 0 else set()
        add_name = _installed_name(names, SHORTCUT_ALIASES)
        open_name = _installed_name(names, OPEN_PAGE_ALIASES)
        result['installed'] = add_name is not None
        result['open_page_installed'] = open_name is not None
        if add_name:
            result['shortcut'] = add_name
        if open_name:
            result['open_page_shortcut'] = open_name
        r_check = subprocess.run(['/usr/bin/shortcuts', 'list', '-f', RESEARCH_FOLDER],
                                 capture_output=True, text=True, timeout=15)
        r_names = set(r_check.stdout.splitlines()) if r_check.returncode == 0 else set()
        result['in_research'] = (not add_name or add_name in r_names) and (
            not open_name or open_name in r_names
        ) and bool(add_name or open_name)
        result['message'] = ('已就绪，事件将写入「投稿」日历（附带会议/期刊官网链接）' if result['installed']
                             else f'尚未安装「{SHORTCUT}」快捷指令，可点击下方「安装写入快捷指令」一键导入或先下载 .ics。')
    except (OSError, subprocess.TimeoutExpired):
        result['message'] = '暂时无法读取快捷指令列表，请打开「快捷指令」应用后重试。'
    return result


def shortcut_file(kind='add-event'):
    if sys.platform != 'darwin':
        raise CalendarError('生成 macOS 快捷指令需要在 macOS 本机运行。', 400)
    if kind == 'open-page':
        target = DATA / f'{OPEN_PAGE_SHORTCUT}.shortcut'
        try:
            return shortcut_builder.write_open_page_shortcut(target)
        except (OSError, subprocess.SubprocessError) as exc:
            raise CalendarError(f'生成打开网页快捷指令失败：{exc}', 500) from exc
    target = DATA / f'{SHORTCUT}.shortcut'
    try:
        return shortcut_builder.write_signed_shortcut(target)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CalendarError(f'生成快捷指令失败：{exc}', 500) from exc


def open_shortcut(kind='add-event'):
    path = shortcut_file(kind)
    name = OPEN_PAGE_SHORTCUT if kind == 'open-page' else SHORTCUT
    try:
        subprocess.run(['/usr/bin/open', str(path)], check=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CalendarError(f'无法打开快捷指令安装界面：{exc}', 500) from exc
    return {'path': str(path), 'shortcut': name,
            'message': f'已在系统「快捷指令」中打开「{name}」安装窗口，确认添加后可点击「移入 Research 分组」。'}


def move_shortcuts_to_research():
    if sys.platform != 'darwin':
        raise CalendarError('需要在 macOS 本机运行。', 400)
    all_names = ', '.join(f'"{n}"' for n in (*SHORTCUT_ALIASES, *OPEN_PAGE_ALIASES))
    script = f'''tell application "Shortcuts"
    if not (exists folder "{RESEARCH_FOLDER}") then
        make new folder with properties {{name:"{RESEARCH_FOLDER}"}}
    end if
    set targetFolder to first folder whose name is "{RESEARCH_FOLDER}"
    set movedList to {{}}
    repeat with sName in {{{all_names}}}
        if exists shortcut (contents of sName) then
            set folder of shortcut (contents of sName) to targetFolder
            set end of movedList to (contents of sName)
        end if
    end repeat
    set AppleScript's text item delimiters to ", "
    return movedList as text
end tell'''
    try:
        res = subprocess.run(['/usr/bin/osascript', '-e', script], capture_output=True, text=True, timeout=20)
        if res.returncode != 0:
            raise CalendarError(res.stderr.strip() or '移动失败', 500)
        moved = [x.strip() for x in res.stdout.strip().split(',') if x.strip()]
        if not moved:
            raise CalendarError('尚未安装 Paper Deadlines 快捷指令，请先安装后再移入 Research 分组。', 400)
        return {'moved': moved, 'folder': RESEARCH_FOLDER,
                'message': f'已将 {"、".join(moved)} 移入「{RESEARCH_FOLDER}」分组。'}
    except subprocess.TimeoutExpired as exc:
        raise CalendarError('操作超时，请在「快捷指令」中手动拖入 Research 分组。', 504) from exc


def payload(ev, previous):
    keys = ('key', 'title', 'start', 'end', 'all_day', 'notes', 'url', 'alert_minutes')
    return {'version': 1, 'calendar': CALENDAR, 'timezone': 'Asia/Shanghai', **{k: ev[k] for k in keys},
            'previous': {k: previous[k] for k in ('title', 'start', 'end')} if previous else None}


def run_shortcut(data, shortcut_name=None):
    """Event data travels as a JSON file, never interpolated into shell or script code."""
    name = shortcut_name or SHORTCUT
    with tempfile.TemporaryDirectory(prefix='paper-deadlines-') as folder:
        source, output = Path(folder) / 'event.json', Path(folder) / 'result.txt'
        source.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        try:
            result = subprocess.run(['/usr/bin/shortcuts', 'run', name, '--input-path', str(source),
                                     '--output-path', str(output), '--output-type', 'public.plain-text'],
                                    capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            return 'uncertain', '快捷指令超时，结果未确认，请在「投稿」日历中核对。'
        except OSError:
            return 'failed', '无法启动系统快捷指令。'
        status = output.read_text(encoding='utf-8').strip() if output.exists() else ''
    if result.returncode == 0 and status in RESULTS: return RESULTS[status]
    return 'uncertain', '快捷指令没有返回约定结果，请检查授权提示并在「投稿」日历中核对。'


def job_status():
    return store.get_kv(JOB, {'running': False, 'status': 'idle', 'total': 0, 'processed': 0, 'results': []})


def start(keys=None):
    if not _lock.acquire(blocking=False): raise CalendarError('已有日历导入任务在运行，请等待完成。', 409)
    try:
        status = connection_status()
        if not status['installed']: raise CalendarError(status['message'], 503)
        items = events()
        if keys: items = [e for e in items if e['key'] in set(keys)]
        if not items: raise CalendarError('没有需要导入的未来日期。', 404)
        job = {'id': uuid.uuid4().hex, 'running': True, 'status': 'running', 'total': len(items), 'processed': 0,
               'started': now().isoformat(timespec='seconds'), 'message': '准备写入日历',
               'results': [{'key': e['key'], 'title': e['title'], 'start': e['start'], 'status': 'pending',
                            'message': ''} for e in items]}
        store.put_kv(JOB, job)
        threading.Thread(target=_run, args=(job, items), daemon=True).start()
        return job
    except Exception:
        _lock.release()
        raise


def _run(job, items):
    try:
        shortcut_name = connection_status().get('shortcut') or SHORTCUT
        records = store.calendar_records()
        for row, ev in zip(job['results'], items):
            old = records.get(ev['key'])
            done = old and old['status'] in ('created', 'updated', 'existing')
            if done and (old['title'], old['start'], old['end']) == (ev['title'], ev['start'], ev['end']):
                row.update(status='unchanged', message='上次已写入，时间没有变化')
            else:
                job['message'] = f'正在写入 {job["processed"] + 1}/{job["total"]}：{ev["title"]}'
                store.put_kv(JOB, job)
                status, message = run_shortcut(payload(ev, old if done else None), shortcut_name=shortcut_name)
                row.update(status=status, message=message)
                if status in ('created', 'updated', 'existing'): store.save_calendar(ev, status, message)
            job['processed'] += 1
            store.put_kv(JOB, job)
    except Exception as e:
        job['message'] = f'导入中断：{e}'
        for row in job['results']:
            if row['status'] == 'pending': row.update(status='failed', message='尚未写入，可以重试。')
    finally:
        failed = any(r['status'] in ('failed', 'uncertain', 'pending') for r in job['results'])
        job.update(running=False, status='partial' if failed else 'completed',
                   finished=now().isoformat(timespec='seconds'))
        if not job['message'].startswith('导入中断'):
            job['message'] = '部分事件未写入，请查看结果' if failed else '日历已同步'
        store.put_kv(JOB, job)
        _lock.release()
