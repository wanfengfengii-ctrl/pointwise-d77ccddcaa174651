"""Press-side storage: frozen sources, blank sheets, impressed tickets, witnesses."""
from dataclasses import dataclass
import json
import sqlite3

from materials import (DocumentError, canonical, cell_records, proof_id_of, proof_number,
                       require_int, require_text, unique_paintable)
from paper.grid import Cell
from paper.records import transaction


class SourceNotFound(LookupError):
    pass


class SheetNotFound(LookupError):
    pass


class ImpressionNotFound(LookupError):
    pass


class SourceConflict(ValueError):
    pass


class SheetConflict(ValueError):
    pass


@dataclass(frozen=True)
class PressSource:
    proof_id: str
    paper_id: str
    paintable: tuple[Cell, ...]
    cells: tuple[dict, ...]

    @property
    def colour_cells(self) -> dict[Cell, dict]:
        return {tuple(record['cell']): record for record in self.cells}


@dataclass(frozen=True)
class PressSheet:
    sheet_id: str
    paper_id: str
    proof_id: str


@dataclass(frozen=True)
class PressImpression:
    sheet_id: str
    impression_no: int
    proof_id: str
    cells: tuple[dict, ...]


def init_press_store(database: sqlite3.Connection) -> None:
    database.execute('''
        CREATE TABLE IF NOT EXISTS press_sources (
            proof_no INTEGER PRIMARY KEY,
            paper_id TEXT NOT NULL,
            paintable TEXT NOT NULL,
            cells TEXT NOT NULL,
            digest TEXT NOT NULL
        )
    ''')
    database.execute('''
        CREATE TABLE IF NOT EXISTS press_sheets (
            sheet_id TEXT PRIMARY KEY,
            paper_id TEXT NOT NULL,
            proof_no INTEGER NOT NULL
        )
    ''')
    database.execute('''
        CREATE TABLE IF NOT EXISTS press_impressions (
            sheet_id TEXT NOT NULL,
            impression_no INTEGER NOT NULL CHECK (impression_no > 0),
            proof_no INTEGER NOT NULL,
            cells TEXT NOT NULL,
            PRIMARY KEY (sheet_id, impression_no)
        )
    ''')


def parse_source(document: object) -> PressSource:
    if not isinstance(document, dict):
        raise DocumentError('清样文件必须是 JSON 对象。')
    if document.get('kind') != 'source':
        raise DocumentError('清样文件的 kind 必须是 source。')
    number = proof_number(document.get('proof'))
    paper_id = require_text(document.get('paper'), 'paper')
    paintable = unique_paintable(document.get('paintable'))
    cells = cell_records(document.get('cells'), 'cells', allow_empty=True)
    coordinate_set = set(paintable)
    seen = set()
    for record in cells:
        cell = tuple(record['cell'])
        if cell not in coordinate_set:
            raise DocumentError(f'格 {cell[0]},{cell[1]} 不在清样可涂掩膜内。')
        if cell in seen:
            raise DocumentError('清样逐格材料不可重复。')
        seen.add(cell)
    return PressSource(proof_id_of(number), paper_id, paintable, cells)


def _source_digest(source: PressSource) -> str:
    return canonical({
        'proof': source.proof_id,
        'paper': source.paper_id,
        'paintable': [list(cell) for cell in source.paintable],
        'cells': source.cells,
    })


def load_source(database: sqlite3.Connection, document: object) -> tuple[PressSource, bool]:
    source = parse_source(document)
    digest = _source_digest(source)
    with transaction(database, write=True):
        row = database.execute(
            'SELECT digest FROM press_sources WHERE proof_no = ?',
            (proof_number(source.proof_id),)).fetchone()
        if row is not None:
            if row[0] != digest:
                raise SourceConflict(f'清样 {source.proof_id} 已装入，但内容不同。')
            return source, False
        database.execute('''
            INSERT INTO press_sources (proof_no, paper_id, paintable, cells, digest)
            VALUES (?, ?, ?, ?, ?)
        ''', (proof_number(source.proof_id), source.paper_id,
              json.dumps([list(cell) for cell in source.paintable]),
              json.dumps(source.cells), digest))
        return source, True


def _source_row(row: tuple) -> PressSource:
    proof_no, paper_id, paintable, cells = row
    return PressSource(proof_id_of(proof_no), paper_id,
                       tuple(tuple(cell) for cell in json.loads(paintable)),
                       tuple(json.loads(cells)))


def get_source(database: sqlite3.Connection, proof_id: str) -> PressSource:
    row = database.execute(
        'SELECT proof_no, paper_id, paintable, cells FROM press_sources WHERE proof_no = ?',
        (proof_number(proof_id),)).fetchone()
    if row is None:
        raise SourceNotFound(f'印台尚未装入清样 {proof_id}。')
    return _source_row(row)


def list_sources(database: sqlite3.Connection) -> tuple[PressSource, ...]:
    rows = database.execute(
        'SELECT proof_no, paper_id, paintable, cells FROM press_sources ORDER BY proof_no')
    return tuple(_source_row(row) for row in rows)


def register_sheet(database: sqlite3.Connection, sheet_id: object,
                   proof_id: object) -> tuple[PressSheet, bool]:
    sheet = require_text(sheet_id, 'sheet')
    source = get_source(database, require_text(proof_id, 'proof'))
    with transaction(database, write=True):
        row = database.execute(
            'SELECT paper_id, proof_no FROM press_sheets WHERE sheet_id = ?', (sheet,)).fetchone()
        if row is not None:
            existing = PressSheet(sheet, row[0], proof_id_of(row[1]))
            if existing.proof_id != source.proof_id:
                raise SheetConflict(f'纸 {sheet} 已按清样 {existing.proof_id} 登记。')
            return existing, False
        database.execute(
            'INSERT INTO press_sheets (sheet_id, paper_id, proof_no) VALUES (?, ?, ?)',
            (sheet, source.paper_id, proof_number(source.proof_id)))
        return PressSheet(sheet, source.paper_id, source.proof_id), True


def get_sheet(database: sqlite3.Connection, sheet_id: str) -> PressSheet:
    row = database.execute(
        'SELECT paper_id, proof_no FROM press_sheets WHERE sheet_id = ?', (sheet_id,)).fetchone()
    if row is None:
        raise SheetNotFound(f'印台没有登记纸 {sheet_id}。')
    return PressSheet(sheet_id, row[0], proof_id_of(row[1]))


def list_sheets(database: sqlite3.Connection) -> tuple[PressSheet, ...]:
    rows = database.execute('SELECT sheet_id, paper_id, proof_no FROM press_sheets ORDER BY sheet_id')
    return tuple(PressSheet(sheet_id, paper_id, proof_id_of(proof_no))
                 for sheet_id, paper_id, proof_no in rows)


def require_impression(database: sqlite3.Connection, sheet_id: str,
                       impression_no: object) -> int:
    number = require_int(impression_no, 'impression', minimum=1)
    row = database.execute(
        'SELECT 1 FROM press_impressions WHERE sheet_id = ? AND impression_no = ?',
        (sheet_id, number)).fetchone()
    if row is None:
        raise ImpressionNotFound(f'纸 {sheet_id} 没有第 {number} 笔压印。')
    return number


def press_cells(database: sqlite3.Connection, sheet_id: object, proof_id: object,
                cells: tuple[Cell, ...]) -> tuple[PressImpression, PressSheet]:
    sheet = get_sheet(database, require_text(sheet_id, 'sheet'))
    if not cells:
        raise DocumentError('每次压印至少要选择一格。')
    proof_text = require_text(proof_id, 'proof')
    if proof_text != sheet.proof_id:
        raise SheetConflict(f'纸 {sheet.sheet_id} 是按清样 {sheet.proof_id} 登记的。')
    source = get_source(database, proof_text)
    coloured = source.colour_cells
    if any(cell not in coloured for cell in cells):
        raise DocumentError('只能压所选清样中已有色的格。')
    records = tuple(sorted((coloured[cell] for cell in cells),
                           key=lambda record: tuple(record['cell'])))
    with transaction(database, write=True):
        number = database.execute('''
            SELECT COALESCE(MAX(impression_no), 0) + 1 FROM press_impressions WHERE sheet_id = ?
        ''', (sheet.sheet_id,)).fetchone()[0]
        database.execute('''
            INSERT INTO press_impressions (sheet_id, impression_no, proof_no, cells)
            VALUES (?, ?, ?, ?)
        ''', (sheet.sheet_id, number, proof_number(source.proof_id), json.dumps(records)))
        return PressImpression(sheet.sheet_id, number, source.proof_id, records), sheet


def list_impressions(database: sqlite3.Connection, sheet_id: str) -> tuple[PressImpression, ...]:
    rows = database.execute('''
        SELECT impression_no, proof_no, cells FROM press_impressions
        WHERE sheet_id = ? ORDER BY impression_no
    ''', (sheet_id,))
    return tuple(PressImpression(sheet_id, number, proof_id_of(proof_no), tuple(json.loads(cells)))
                 for number, proof_no, cells in rows)


def receipt_document(database: sqlite3.Connection, sheet_id: str, impression_no: int) -> dict:
    sheet = get_sheet(database, sheet_id)
    row = database.execute('''
        SELECT proof_no, cells FROM press_impressions
        WHERE sheet_id = ? AND impression_no = ?
    ''', (sheet_id, impression_no)).fetchone()
    if row is None:
        raise ImpressionNotFound(f'纸 {sheet_id} 没有第 {impression_no} 笔压印。')
    proof_no, cells = row
    return {
        'kind': 'receipt',
        'sheet': sheet.sheet_id,
        'paper': sheet.paper_id,
        'impression': impression_no,
        'sequence': impression_no,
        'proof': proof_id_of(proof_no),
        'cells': json.loads(cells),
    }


def witness_document(database: sqlite3.Connection, sheet_id: str) -> dict:
    sheet = get_sheet(database, sheet_id)
    source = get_source(database, sheet.proof_id)
    impressions = list_impressions(database, sheet_id)
    cutoff = impressions[-1].impression_no if impressions else 0
    evidence_cells = []
    for cell in source.paintable:
        layers = []
        for impression in impressions:
            for record in impression.cells:
                if tuple(record['cell']) == cell:
                    layers.append({
                        'impression': impression.impression_no,
                        'sequence': impression.impression_no,
                        'proof': impression.proof_id,
                        'colour': record['colour'],
                        'origin': record['origin'],
                    })
        evidence_cells.append({'cell': list(cell), 'layers': layers})
    return {
        'kind': 'witness',
        'sheet': sheet.sheet_id,
        'paper': sheet.paper_id,
        'paintable': [list(cell) for cell in source.paintable],
        'cutoff': cutoff,
        'evidence': {'proof': source.proof_id, 'cells': evidence_cells},
    }


def parse_origin(value: object) -> dict[str, str]:
    return origin_value(value)


def parse_colour(value: object) -> str:
    return colour_value(value)
