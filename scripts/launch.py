#!/usr/bin/env python3
"""One-click local start: prepare the virtualenv, start the model gateway and the web server, open the page."""
import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get('PAPER_DEADLINES_DATA', ROOT / 'data')).expanduser().resolve()
PYTHON = ROOT / '.venv/bin/python'
URL = 'http://localhost:8788'
LOCAL_API = 'http://127.0.0.1:8788'
DEFAULT_GATEWAY = 'http://127.0.0.1:8003/v1'
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def say(text):
    print(text, flush=True)


def http_json(url, timeout=3):
    with OPENER.open(url, timeout=timeout) as r:
        return json.loads(r.read().decode())


def ensure_environment():
    if not PYTHON.exists():
        say('正在创建 Python 虚拟环境…')
        subprocess.run([sys.executable, '-m', 'venv', str(ROOT / '.venv')], check=True)
        subprocess.run([str(PYTHON), '-m', 'pip', 'install', '-q', '--upgrade', 'pip'], check=True)
    probe = subprocess.run([str(PYTHON), '-c', 'import fastapi, uvicorn, httpx, bs4'], capture_output=True)
    if probe.returncode:
        say('正在安装依赖…')
        subprocess.run([str(PYTHON), '-m', 'pip', 'install', '-q', '-r', str(ROOT / 'requirements.txt')], check=True)


def ensure_gateway():
    path = DATA / 'settings.json'
    config = json.loads(path.read_text()) if path.exists() else {}
    if not config.get('llm_enabled', True) or config.get('llm_base_url', DEFAULT_GATEWAY) != DEFAULT_GATEWAY: return
    log = DATA / 'launcher.log'
    with log.open('a') as out:
        result = subprocess.run(['sh', str(ROOT / 'scripts/start-cli2api.sh')], stdout=out, stderr=out)
    log.chmod(0o600)
    if result.returncode:
        say('模型网关未启动，官网页面将只做结构化解析；详情见 data/launcher.log。')


def get_status():
    try:
        status = http_json(LOCAL_API + '/api/status')
    except (urllib.error.URLError, OSError, ValueError):
        return None
    if not {'version', 'job', 'counts'} <= set(status):
        raise RuntimeError('端口 8788 已被其他服务占用')
    return status


def ensure_server(disable_scheduler=False):
    if get_status():
        say('复用已在运行的本地服务')
        return
    say('正在启动本地服务…')
    env = {**os.environ}
    if disable_scheduler:
        env['PAPER_DEADLINES_DISABLE_SCHEDULER'] = '1'
    log = (DATA / 'server.log').open('a')
    process = subprocess.Popen([str(PYTHON), '-m', 'paper_deadlines', 'serve'], cwd=ROOT, stdin=subprocess.DEVNULL,
                               stdout=log, stderr=log, env=env, start_new_session=True)
    (DATA / 'server.pid').write_text(str(process.pid))
    deadline = time.time() + 45
    while time.time() < deadline:
        if process.poll() is not None: raise RuntimeError('服务启动后立即退出，详情见 data/server.log')
        if get_status(): return
        time.sleep(0.5)
    raise RuntimeError('服务在 45 秒内没有就绪，详情见 data/server.log')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-open', action='store_true', help='不自动打开浏览器')
    parser.add_argument('--page-only', action='store_true', help='仅启动网页服务并打开页面，不启动模型网关')
    args = parser.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    try:
        with (DATA / 'launcher.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            ensure_environment()
            if not args.page_only:
                ensure_gateway()
            ensure_server(disable_scheduler=args.page_only)
        say('投稿日历：' + URL)
        if not args.no_open: webbrowser.open(URL)
    except Exception as error:
        say('启动失败：' + str(error))
        if sys.stdin.isatty(): input('按回车关闭…')
        raise SystemExit(1)


if __name__ == '__main__':
    main()
