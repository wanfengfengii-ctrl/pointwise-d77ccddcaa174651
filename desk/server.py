from collections.abc import Callable
from contextlib import closing
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sqlite3
from urllib.parse import parse_qs, urlsplit

from colour.ledger import SampleNotFound, read_sample
from desk.confirmation import handle_confirmation
from desk.preview_page import PreviewNotFound, create_preview, render_preview
from desk.result_page import page, render_rejection, render_sample_not_found, render_sample_result
from desk.workspace import load_workspace, render_workspace
from guides.edit import edit_guide
from paper.catalog import DuplicatePaper, PaperNotFound, register_paper
from paper.grid import Cell
from paper.lifecycle import PaperClosed
from press import routes as press_routes
from proof.archive import ProofNotFound, read_issued_proof
from proof.eligibility import NoAppliedSamples
from proof.issue import issue_proof
from proof.print_view import render_print_proof, render_proof_not_found
from reprint import routes as reprint_routes


_ROUTE_METHODS = {
    '/': 'GET', '/papers': 'POST', '/workspace': 'GET', '/guides': 'POST',
    '/previews': 'POST', '/confirm': 'POST', '/samples': 'GET', '/proofs': 'GET, POST',
    '/press': 'GET', '/press/sources': 'POST', '/press/source': 'GET',
    '/press/sheets': 'POST', '/press/impressions': 'POST', '/press/receipt': 'GET',
    '/press/witness': 'GET',
    '/reprints': 'GET', '/reprint/source': 'GET', '/reprint/inbox': 'POST',
    '/reprint/reviews': 'POST', '/reprint/sign': 'GET, POST',
}
_HTML = 'text/html; charset=utf-8'
_MAX_BODY = 1024 * 1024


def _value(fields: dict[str, list[str]], name: str) -> str:
    values = fields.get(name, [])
    if len(values) != 1:
        raise ValueError(f'请提供一个 {name} 字段。')
    return values[0]


def _integer(text: str) -> int:
    text = text.strip()
    if not text.isascii() or not text.isdecimal():
        raise ValueError('请输入十进制非负整数。')
    return int(text)


def _coordinate(text: str) -> Cell:
    parts = text.split(',')
    if len(parts) != 2:
        raise ValueError('格坐标须写为 行,列。')
    return _integer(parts[0]), _integer(parts[1])


def _coordinates(text: str) -> tuple[Cell, ...]:
    if not text.strip():
        return ()
    return tuple(_coordinate(part) for part in text.split(';'))


def _number(text: str, prefix: str) -> int:
    if not text.startswith(prefix):
        raise ValueError(f'编号须以 {prefix} 开头。')
    return _integer(text[len(prefix):])


def _home() -> str:
    return page('校样台', '''
      <section><h2>登记纸样</h2><form action="/papers" method="post">
        <label>纸样号<input name="paper" required></label>
        <label>行数<input type="number" min="1" name="rows" required></label>
        <label>列数<input type="number" min="1" name="columns" required></label>
        <label>可涂格（如 1,1;1,2）<textarea name="paintable" rows="2"></textarea></label>
        <button>登记并打开</button>
      </form></section>
      <section><h2>打开或复领</h2>
        <form action="/workspace" method="get"><label>纸样号<input name="paper" required></label>
          <button>打开工作台</button></form>
        <form action="/samples" method="get"><label>试色号<input name="sample" required></label>
          <button>查看实涂</button></form>
        <form action="/proofs" method="get"><label>清样号<input name="proof" required></label>
          <button>复领清样</button></form>
      </section>
    ''')


def _sample_page(database: sqlite3.Connection, number: int) -> tuple[int, str]:
    try:
        sample = read_sample(database, number)
    except SampleNotFound:
        return HTTPStatus.NOT_FOUND, render_sample_not_found(number)
    return HTTPStatus.OK, render_sample_result(sample)


def _proof_page(database: sqlite3.Connection, number: int) -> tuple[int, str]:
    try:
        proof = read_issued_proof(database, number)
    except ProofNotFound:
        return HTTPStatus.NOT_FOUND, render_proof_not_found(number)
    return HTTPStatus.OK, render_print_proof(proof)


def dispatch_request(database: sqlite3.Connection, method: str, path: str,
                     fields: dict[str, list[str]]) -> tuple[int, str, str]:
    routed = press_routes.route(database, method, path, fields)
    if routed is not None:
        return routed
    routed = reprint_routes.route(database, method, path, fields)
    if routed is not None:
        return routed
    status, body = _workshop_request(database, method, path, fields)
    return status, body, _HTML


def _workshop_request(database: sqlite3.Connection, method: str, path: str,
                      fields: dict[str, list[str]]) -> tuple[int, str]:
    methods = _ROUTE_METHODS.get(path)
    if methods is None:
        return HTTPStatus.NOT_FOUND, render_rejection('没有这个工作坊入口。')
    if method not in methods.split(', '):
        return HTTPStatus.METHOD_NOT_ALLOWED, render_rejection('此入口不支持该请求方法。')
    try:
        match method, path:
            case 'GET', '/':
                return HTTPStatus.OK, _home()
            case 'POST', '/papers':
                paper_id = _value(fields, 'paper')
                register_paper(database, paper_id, _integer(_value(fields, 'rows')),
                               _integer(_value(fields, 'columns')),
                               _coordinates(_value(fields, 'paintable')))
                view = load_workspace(database, paper_id)
                return HTTPStatus.CREATED, render_workspace(view, '纸样已登记。')
            case 'GET', '/workspace':
                view = load_workspace(database, _value(fields, 'paper'))
                return HTTPStatus.OK, render_workspace(view)
            case 'POST', '/guides':
                paper_id = _value(fields, 'paper')
                change = edit_guide(database, paper_id, _coordinate(_value(fields, 'first')),
                                    _coordinate(_value(fields, 'second')), _value(fields, 'action'))
                notice = (f'隔线已更新至修订 {change.revision}。' if change.changed
                          else f'隔线状态已符合请求，维持修订 {change.revision}。')
                return HTTPStatus.OK, render_workspace(load_workspace(database, paper_id), notice)
            case 'POST', '/previews':
                decision = create_preview(database, _value(fields, 'paper'),
                                          _coordinate(_value(fields, 'start')), _value(fields, 'colour'))
                return HTTPStatus.OK, render_preview(decision)
            case 'POST', '/confirm':
                return handle_confirmation(database, _integer(_value(fields, 'preview')))
            case 'GET', '/samples':
                return _sample_page(database, _number(_value(fields, 'sample'), 'S-'))
            case 'POST', '/proofs':
                proof = issue_proof(database, _value(fields, 'paper'))
                return HTTPStatus.CREATED, render_print_proof(proof)
            case 'GET', '/proofs':
                return _proof_page(database, _number(_value(fields, 'proof'), 'Q-'))
    except (PaperNotFound, PreviewNotFound) as error:
        return HTTPStatus.NOT_FOUND, render_rejection(str(error))
    except (DuplicatePaper, PaperClosed, NoAppliedSamples) as error:
        return HTTPStatus.CONFLICT, render_rejection(str(error))
    except ValueError as error:
        return HTTPStatus.BAD_REQUEST, render_rejection(str(error))
    raise RuntimeError('工作坊路由未配置。')


class WorkshopRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()

    def _handle(self) -> None:
        try:
            target = urlsplit(self.path)
            encoded = target.query
            if self.command == 'POST':
                if self.headers.get_content_type() != 'application/x-www-form-urlencoded':
                    self._send(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, render_rejection('请使用工作台表单。'))
                    return
                length = _integer(self.headers.get('Content-Length', ''))
                if length > _MAX_BODY:
                    self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, render_rejection('表单内容过大。'))
                    return
                encoded = self.rfile.read(length).decode('utf-8')
            fields = parse_qs(encoded, keep_blank_values=True, strict_parsing=True,
                              errors='strict', max_num_fields=32)
        except ValueError:
            self._send(HTTPStatus.BAD_REQUEST, render_rejection('表单或查询参数格式错误。'))
            return

        try:
            with closing(self.server.open_database()) as database:
                status, body, content_type = dispatch_request(
                    database, self.command, target.path, fields)
        except sqlite3.Error as error:
            self.log_error('Database request failed: %s', error)
            status = HTTPStatus.INTERNAL_SERVER_ERROR
            body = render_rejection('暂时无法办理，请从工作台查回办理结果。')
            content_type = _HTML
        self._send(status, body, _ROUTE_METHODS.get(target.path), content_type)

    def _send(self, status: int, body: str, allow: str | None = None,
              content_type: str = _HTML) -> None:
        payload = body.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        if status == HTTPStatus.METHOD_NOT_ALLOWED and allow:
            self.send_header('Allow', allow)
        self.end_headers()
        self.wfile.write(payload)


class _WorkshopServer(ThreadingHTTPServer):
    def __init__(self, address: tuple[str, int],
                 open_database: Callable[[], sqlite3.Connection]) -> None:
        self.open_database = open_database
        super().__init__(address, WorkshopRequestHandler)


def make_server(open_database: Callable[[], sqlite3.Connection], port: int = 8000) -> ThreadingHTTPServer:
    return _WorkshopServer(('127.0.0.1', port), open_database)
