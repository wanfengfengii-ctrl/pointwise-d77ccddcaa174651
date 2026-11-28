import argparse
from contextlib import closing
from functools import partial
import json
from pathlib import Path
import sqlite3
import sys

from colour.ledger import init_sample_store
from desk.preview_page import init_preview_store
from desk.server import make_server
from guides.edit import edit_guide
from guides.history import init_guide_store
from paper.catalog import register_paper
from paper.lifecycle import close_paper
from paper.records import init_paper_store, transaction
from press.store import init_press_store
from proof.archive import init_proof_store
from reprint.store import init_reprint_store


def connect_database(path: str | Path) -> sqlite3.Connection:
    database = sqlite3.connect(path, timeout=5.0, isolation_level=None)
    database.execute('PRAGMA foreign_keys = ON')
    return database


def initialize_database(database: sqlite3.Connection) -> None:
    with transaction(database, write=True):
        init_paper_store(database)
        init_guide_store(database)
        init_sample_store(database)
        init_preview_store(database)
        init_proof_store(database)
        init_press_store(database)
        init_reprint_store(database)


def _load_sample(database: sqlite3.Connection, path: Path) -> None:
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('纸样文件必须是 JSON 对象。')
    try:
        paper_id = data['paper']
        rows = data['rows']
        columns = data['columns']
        paintable = data['paintable']
        guides = data['guides']
    except KeyError as error:
        raise ValueError(f'纸样文件缺少字段 {error.args[0]}。') from None
    if not isinstance(paintable, list) or not isinstance(guides, list):
        raise ValueError('可涂格和隔线必须用数组表示。')

    with transaction(database, write=True):
        register_paper(database, paper_id, rows, columns, paintable)
        for edge in guides:
            if not isinstance(edge, list) or len(edge) != 2:
                raise ValueError('每条隔线必须提供两个端点。')
            edit_guide(database, paper_id, edge[0], edge[1], 'add')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='社区拓印工作坊校样台')
    parser.add_argument('--db', required=True, type=Path, help='SQLite 数据库路径')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('init', help='初始化或重开工作坊')
    load = commands.add_parser('load', help='登记文件内的纸样及隔线')
    load.add_argument('sample', type=Path)
    close = commands.add_parser('close', help='结样并保留已成立的成果')
    close.add_argument('paper')
    serve = commands.add_parser('serve', help='打开本地浏览器工作台')
    serve.add_argument('--port', type=int, default=8000)
    args = parser.parse_args(argv)
    if args.command == 'serve' and not 0 <= args.port <= 65535:
        parser.error('端口必须介于 0 和 65535 之间。')

    open_database = partial(connect_database, args.db)
    try:
        with closing(open_database()) as database:
            initialize_database(database)
            if args.command == 'load':
                _load_sample(database, args.sample)
            elif args.command == 'close':
                close_paper(database, args.paper)
        if args.command == 'serve':
            with make_server(open_database, args.port) as server:
                host, port = server.server_address
                print(f'拓印工作坊 http://{host}:{port}/', flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
    except (LookupError, ValueError, OSError, sqlite3.Error) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
