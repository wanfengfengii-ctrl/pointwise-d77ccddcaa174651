"""HTTP routes for the press workstation."""
from http import HTTPStatus
import json
import sqlite3

from materials import DocumentError, cells_value
from press.pages import (render_impression, render_press_home, render_receipt,
                         render_sheet_result, render_source_download, render_source_loaded,
                         render_witness)
from press.store import (ImpressionNotFound, SheetConflict, SheetNotFound, SourceConflict,
                         SourceNotFound, get_source, list_impressions, list_sheets,
                         list_sources, load_source, press_cells, receipt_document,
                         register_sheet, require_impression, witness_document)
from desk.result_page import render_rejection


_HTML = 'text/html; charset=utf-8'


class RouteRejected(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _field(fields: dict[str, list[str]], name: str) -> str:
    values = fields.get(name, [])
    if len(values) != 1:
        raise RouteRejected(HTTPStatus.BAD_REQUEST, f'请提供一个 {name} 字段。')
    return values[0]


def _document(text: str) -> object:
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise RouteRejected(HTTPStatus.BAD_REQUEST, f'材料不是合法 JSON：{error.msg}。') from None


def _cells(text: str) -> tuple:
    if not text.strip():
        raise RouteRejected(HTTPStatus.BAD_REQUEST, '请至少选择一格。')
    try:
        values = [[int(part.split(',')[0]), int(part.split(',')[1])]
                  if len(part.split(',')) == 2 else None
                  for part in text.split(';')]
        return cells_value(values, 'cells', allow_empty=False)
    except (ValueError, DocumentError, IndexError):
        raise RouteRejected(HTTPStatus.BAD_REQUEST, '格坐标须写为 行,列 并以分号分隔。') from None


_JSON = 'application/json; charset=utf-8'


def route(database: sqlite3.Connection, method: str, path: str,
          fields: dict[str, list[str]]) -> tuple[int, str, str] | None:
    try:
        return _route(database, method, path, fields)
    except RouteRejected as error:
        return error.status, render_rejection(error.message), _HTML
    except (SourceNotFound, SheetNotFound, ImpressionNotFound) as error:
        return HTTPStatus.NOT_FOUND, render_rejection(str(error)), _HTML
    except (SourceConflict, SheetConflict) as error:
        return HTTPStatus.CONFLICT, render_rejection(str(error)), _HTML
    except DocumentError as error:
        return HTTPStatus.BAD_REQUEST, render_rejection(str(error)), _HTML


def _route(database: sqlite3.Connection, method: str, path: str,
           fields: dict[str, list[str]]) -> tuple[int, str, str] | None:
    if method == 'GET' and path == '/press':
        sheets = list_sheets(database)
        impressions = {sheet.sheet_id: list_impressions(database, sheet.sheet_id)
                       for sheet in sheets}
        return (HTTPStatus.OK,
                render_press_home(list_sources(database), sheets, impressions), _HTML)
    if method == 'POST' and path == '/press/sources':
        document = _document(_field(fields, 'document'))
        source, created = load_source(database, document)
        return ((HTTPStatus.CREATED if created else HTTPStatus.OK),
                render_source_loaded(source, created), _HTML)
    if method == 'GET' and path == '/press/source':
        document = _source_document(database, _field(fields, 'proof'))
        return HTTPStatus.OK, render_source_download(document), _JSON
    if method == 'POST' and path == '/press/sheets':
        sheet, created = register_sheet(database, _field(fields, 'sheet'),
                                        _field(fields, 'proof'))
        return ((HTTPStatus.CREATED if created else HTTPStatus.OK),
                render_sheet_result(sheet, created), _HTML)
    if method == 'POST' and path == '/press/impressions':
        cells = _cells(_field(fields, 'cells'))
        impression, sheet = press_cells(database, _field(fields, 'sheet'),
                                        _field(fields, 'proof'), cells)
        return HTTPStatus.CREATED, render_impression(impression, sheet), _HTML
    if method == 'GET' and path == '/press/receipt':
        sheet = _field(fields, 'sheet')
        number = require_impression(database, sheet, _integer(_field(fields, 'impression')))
        return HTTPStatus.OK, render_receipt(receipt_document(database, sheet, number)), _JSON
    if method == 'GET' and path == '/press/witness':
        document = witness_document(database, _field(fields, 'sheet'))
        return HTTPStatus.OK, render_witness(document), _JSON
    return None


def _integer(text: str) -> int:
    text = text.strip()
    if not text.isascii() or not text.isdecimal():
        raise RouteRejected(HTTPStatus.BAD_REQUEST, '请输入十进制非负整数。')
    return int(text)


def _source_document(database: sqlite3.Connection, proof_id: str) -> dict:
    source = get_source(database, proof_id)
    return {
        'kind': 'source',
        'proof': source.proof_id,
        'paper': source.paper_id,
        'paintable': [list(cell) for cell in source.paintable],
        'cells': list(source.cells),
    }
