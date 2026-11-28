"""HTTP routes for the workshop reprint desk."""
from http import HTTPStatus
import sqlite3

from materials import DocumentError, cells_value
from desk.result_page import render_rejection
from reprint.pages import (render_inbox, render_reprints_home, render_review,
                           render_review_conflict, render_signature, render_source_download)
from reprint.store import (MaterialConflict, ReviewNotFound, SheetNotReceived,
                           SignatureNotFound, current_review, read_signature, receive,
                           save_review, sign, source_document)
from press.routes import RouteRejected, _field, _document
from proof.archive import ProofNotFound


def route(database: sqlite3.Connection, method: str, path: str,
          fields: dict[str, list[str]]) -> tuple[int, str, str] | None:
    try:
        result = _route(database, method, path, fields)
    except RouteRejected as error:
        return error.status, render_rejection(error.message), 'text/html; charset=utf-8'
    except (SheetNotReceived, ReviewNotFound, SignatureNotFound, ProofNotFound) as error:
        return HTTPStatus.NOT_FOUND, render_rejection(str(error)), 'text/html; charset=utf-8'
    except MaterialConflict as error:
        return HTTPStatus.CONFLICT, render_rejection(str(error)), 'text/html; charset=utf-8'
    except DocumentError as error:
        return HTTPStatus.BAD_REQUEST, render_rejection(str(error)), 'text/html; charset=utf-8'
    return result


def _route(database: sqlite3.Connection, method: str, path: str,
           fields: dict[str, list[str]]) -> tuple[int, str, str] | None:
    html = 'text/html; charset=utf-8'
    if method == 'GET' and path == '/reprints':
        return HTTPStatus.OK, render_reprints_home(), html
    if method == 'GET' and path == '/reprint/source':
        document = source_document(database, _field(fields, 'proof'))
        return HTTPStatus.OK, render_source_download(document), 'application/json; charset=utf-8'
    if method == 'POST' and path == '/reprint/inbox':
        result = receive(database, _document(_field(fields, 'document')))
        return (HTTPStatus.CREATED if result.created else HTTPStatus.OK,
                render_inbox(result), html)
    if method == 'POST' and path == '/reprint/reviews':
        sheet = _field(fields, 'sheet')
        cells = _selected(_field(fields, 'cells'))
        view = save_review(database, current_review(database, sheet, cells))
        return HTTPStatus.OK, render_review(view), html
    if method == 'POST' and path == '/reprint/sign':
        outcome, payload = sign(database, _integer(_field(fields, 'review')))
        if outcome == 'conflict':
            return (HTTPStatus.CONFLICT,
                    render_review_conflict(payload, '所选格已新增实印，请按最新审样重新决定。'),
                    html)
        return (HTTPStatus.CREATED if outcome == 'created' else HTTPStatus.OK,
                render_signature(payload, created=(outcome == 'created')), html)
    if method == 'GET' and path == '/reprint/sign':
        signature = read_signature(database, _number(_field(fields, 'signature'), 'G-'))
        return HTTPStatus.OK, render_signature(signature, created=False), html
    return None


def _integer(text: str) -> int:
    text = text.strip()
    if not text.isascii() or not text.isdecimal():
        raise RouteRejected(HTTPStatus.BAD_REQUEST, '请输入十进制非负整数。')
    return int(text)


def _number(text: str, prefix: str) -> int:
    text = text.strip()
    if text.startswith(prefix):
        text = text[len(prefix):]
    if not text.isascii() or not text.isdecimal():
        raise RouteRejected(HTTPStatus.BAD_REQUEST, '请输入签件号，可为 G- 前缀加十进制数字。')
    return int(text)


def _selected(text: str) -> tuple:
    if not text.strip():
        raise RouteRejected(HTTPStatus.BAD_REQUEST, '请至少选择一个格审样。')
    try:
        values = [[int(part.split(',')[0]), int(part.split(',')[1])]
                  if len(part.split(',')) == 2 else None
                  for part in text.split(';')]
        return cells_value(values, 'cells', allow_empty=False)
    except (ValueError, DocumentError, IndexError):
        raise RouteRejected(HTTPStatus.BAD_REQUEST, '格坐标须写为 行,列 并以分号分隔。') from None
