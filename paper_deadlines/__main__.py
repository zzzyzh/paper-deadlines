import argparse
import json

from .config import PORT


def main():
    parser = argparse.ArgumentParser(description='Paper Deadlines · CCF 顶会顶刊投稿日期追踪')
    sub = parser.add_subparsers(dest='command')
    serve = sub.add_parser('serve', help='启动本地网页')
    serve.add_argument('--port', type=int, default=PORT)
    sync = sub.add_parser('sync', help='刷新目录并抓取已关注会议与期刊的官网')
    sync.add_argument('--venue', action='append', default=[], help='只抓取指定 id，可重复')
    sync.add_argument('--no-catalog', action='store_true', help='跳过 CCF 与 aideadlines 目录刷新')
    sub.add_parser('ics', help='把关注列表的未来日期输出为 .ics 文本')
    args = parser.parse_args()

    from . import store
    store.init_db()
    if args.command == 'sync':
        from . import service
        if not service.lock.acquire(blocking=False): raise SystemExit('已有同步任务在运行')
        job = service.run({'started': service.stamp(), 'total': 0, 'done': 0, 'errors': []},
                          args.venue or None, not args.no_catalog)
        print(json.dumps(job, ensure_ascii=False, indent=2))
        raise SystemExit(1 if job['status'] == 'error' else 0)
    if args.command == 'ics':
        from . import calendar_sync
        print(calendar_sync.ics(calendar_sync.events()), end='')
        return
    import uvicorn
    uvicorn.run('paper_deadlines.app:app', host='127.0.0.1', port=getattr(args, 'port', PORT))


if __name__ == '__main__':
    main()
