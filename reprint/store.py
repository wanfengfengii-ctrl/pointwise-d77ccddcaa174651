"""Workshop-side inbox, review and signature book for partition reprints."""
from dataclasses import dataclass
import json
import sqlite3

from materials import (DocumentError, canonical, cell_records, cells_value, cell_text,
                       colour_value, origin_value, proof_id_of, proof_number,
                       require_int, require_text)
from paper.grid import Cell
from paper.records import transaction
from proof.archive import ProofNotFound, read_issued_proof


class MaterialConflict(ValueError):
    """Material of the same identity says something else, or contradicts what is held."""


class SheetNotReceived(LookupError):
    pass


class ReviewNotFound(LookupError):
    pass


class SignatureNotFound(LookupError):
    pass


@dataclass(frozen=True)
class ReceiptRecord:
    sheet: str
    paper: str
    proof_id: str
    impression: int
    sequence: int
    cells: tuple[dict, ...]
    digest: str


@dataclass(frozen=True)
class WitnessRecord:
    sheet: str
    paper: str
    proof_id: str
    paintable: tuple[Cell, ...]
    cutoff: int
    layers: dict[Cell, tuple[dict, ...]]
    digest: str

    def layer_map(self) -> dict[tuple[int, Cell], dict]:
        mapping = {}
        for cell, records in self.layers.items():
            for record in records:
                mapping[(record['impression'], cell)] = record
        return mapping


@dataclass(frozen=True)
class ReviewCell:
    cell: Cell
    layers: tuple[dict, ...]
    missing: tuple[int, ...]
    blank: bool

    @property
    def received_layers(self) -> tuple[dict, ...]:
        missing = set(self.missing)
        return tuple(layer for layer in self.layers if layer["impression"] not in missing)


@dataclass(frozen=True)
class ReviewView:
    sheet: str
    paper: str
    proof_id: str
    cutoff: int | None
    state: str
    cells: tuple[ReviewCell, ...]
    review_no: int | None = None


@dataclass(frozen=True)
class InboxResult:
    kind: str
    sheet: str
    created: bool
    cutoff: int | None = None


@dataclass(frozen=True)
class Signature:
    number: int
    sheet: str
    paper: str
    proof_id: str
    cutoff: int
    cells: tuple[ReviewCell, ...]

    @property
    def signature_id(self) -> str:
        return f'G-{self.number}'


def init_reprint_store(database: sqlite3.Connection) -> None:
    database.execute('''
        CREATE TABLE IF NOT EXISTS reprint_bindings (
            sheet TEXT PRIMARY KEY,
            paper TEXT NOT NULL,
            proof_no INTEGER NOT NULL
        )
    ''')
    database.execute('''
        CREATE TABLE IF NOT EXISTS reprint_receipts (
            sheet TEXT NOT NULL,
            impression INTEGER NOT NULL CHECK (impression > 0),
            paper TEXT NOT NULL,
            proof_no INTEGER NOT NULL,
            cells TEXT NOT NULL,
            digest TEXT NOT NULL,
            PRIMARY KEY (sheet, impression)
        )
    ''')
    database.execute('''
        CREATE TABLE IF NOT EXISTS reprint_witnesses (
            sheet TEXT NOT NULL,
            cutoff INTEGER NOT NULL CHECK (cutoff >= 0),
            paper TEXT NOT NULL,
            proof_no INTEGER NOT NULL,
            paintable TEXT NOT NULL,
            evidence TEXT NOT NULL,
            digest TEXT NOT NULL,
            PRIMARY KEY (sheet, cutoff)
        )
    ''')
    database.execute('''
        CREATE TABLE IF NOT EXISTS reprint_reviews (
            review_no INTEGER PRIMARY KEY AUTOINCREMENT,
            sheet TEXT NOT NULL,
            cells TEXT NOT NULL,
            snapshot TEXT NOT NULL,
            cutoff INTEGER,
            signature_no INTEGER
        )
    ''')
    database.execute('''
        CREATE TABLE IF NOT EXISTS reprint_signatures (
            signature_no INTEGER PRIMARY KEY AUTOINCREMENT,
            sheet TEXT NOT NULL,
            paper TEXT NOT NULL,
            proof_no INTEGER NOT NULL,
            cutoff INTEGER NOT NULL,
            cells TEXT NOT NULL
        )
    ''')


# ---------------------------------------------------------------- source archive

def source_document(database: sqlite3.Connection, proof_id: object) -> dict:
    number = proof_number(proof_id)
    try:
        proof = read_issued_proof(database, number)
    except ProofNotFound:
        raise ProofNotFound(f'无此清样 Q-{number}。') from None
    origin_by_cell = _proof_origins(proof)
    cells = []
    for entry in proof.colours:
        origin = origin_by_cell.get(entry.cell)
        cells.append({
            'cell': list(entry.cell),
            'colour': entry.colour,
            'origin': dict(origin) if origin else None,
        })
    return {
        'kind': 'source',
        'proof': proof.proof_id,
        'paper': proof.paper_id,
        'paintable': [list(cell) for cell in proof.paintable],
        'cells': cells,
    }


def _proof_origins(proof) -> dict[Cell, dict[str, str]]:
    origins: dict[Cell, dict[str, str]] = {}
    for item in proof.origins:
        for cell in item.cells:
            origins[tuple(cell)] = {'sample': item.sample_id, 'receipt': item.receipt}
    return origins


def _proof_snapshot(database: sqlite3.Connection, proof_id: str) -> tuple:
    try:
        proof = read_issued_proof(database, proof_number(proof_id))
    except ProofNotFound:
        raise MaterialConflict(f'工作坊没有清样 {proof_id}，材料无法核对。') from None
    colours = {entry.cell: entry.colour for entry in proof.colours}
    origins = _proof_origins(proof)
    return proof, colours, origins


# ---------------------------------------------------------------- material parsing

def _parse_receipt(document: dict) -> ReceiptRecord:
    if document.get('kind') != 'receipt':
        raise DocumentError('材料 kind 必须是 receipt。')
    sheet = require_text(document.get('sheet'), 'sheet')
    paper = require_text(document.get('paper'), 'paper')
    impression = require_int(document.get('impression'), 'impression', minimum=1)
    sequence = require_int(document.get('sequence'), 'sequence', minimum=1)
    if sequence != impression:
        raise DocumentError('同纸的印号和实印顺序必须一致。')
    proof_number(document.get('proof'))
    cells = cell_records(document.get('cells'), 'cells')
    payload = {
        'kind': 'receipt', 'sheet': sheet, 'paper': paper, 'impression': impression,
        'sequence': sequence, 'proof': proof_id_of(proof_number(document.get('proof'))),
        'cells': cells,
    }
    return ReceiptRecord(sheet, paper, proof_id_of(proof_number(document.get('proof'))),
                         impression, sequence, tuple(cells), canonical(payload))


def _parse_witness(document: dict) -> WitnessRecord:
    if document.get('kind') != 'witness':
        raise DocumentError('材料 kind 必须是 witness。')
    sheet = require_text(document.get('sheet'), 'sheet')
    paper = require_text(document.get('paper'), 'paper')
    paintable = cells_value(document.get('paintable'), 'paintable')
    cutoff = require_int(document.get('cutoff'), 'cutoff', minimum=0)
    evidence = document.get('evidence')
    if not isinstance(evidence, dict):
        raise DocumentError('evidence 必须是 JSON 对象。')
    proof_text = require_text(evidence.get('proof'), 'evidence.proof')
    proof_number(proof_text)
    raw_cells = evidence.get('cells')
    if not isinstance(raw_cells, list):
        raise DocumentError('evidence.cells 必须是数组。')
    layers: dict[Cell, tuple[dict, ...]] = {}
    for item in raw_cells:
        if not isinstance(item, dict) or set(item) != {'cell', 'layers'}:
            raise DocumentError('evidence.cells 每项须只含 cell 和 layers。')
        cell = tuple(cells_value([item['cell']], 'evidence.cell')[0])
        if cell in layers:
            raise DocumentError('evidence.cells 的格不可重复。')
        raw_layers = item['layers']
        if not isinstance(raw_layers, list):
            raise DocumentError('evidence 的 layers 必须是数组。')
        records = []
        for raw in raw_layers:
            if not isinstance(raw, dict) or set(raw) != {
                    'impression', 'sequence', 'proof', 'colour', 'origin'}:
                raise DocumentError('见证印层须含 impression、sequence、proof、colour、origin。')
            number = require_int(raw['impression'], '印层 impression', minimum=1)
            sequence = require_int(raw['sequence'], '印层 sequence', minimum=1)
            if sequence != number:
                raise DocumentError('同纸的印号和实印顺序必须一致。')
            record = {
                'impression': number,
                'sequence': sequence,
                'proof': require_text(raw['proof'], '印层 proof'),
                'colour': colour_value(raw['colour']),
                'origin': origin_value(raw['origin']),
            }
            records.append(record)
        layers[cell] = tuple(records)
    digest_payload = {
        'kind': 'witness', 'sheet': sheet, 'paper': paper,
        'paintable': [list(cell) for cell in paintable], 'proof': proof_id_of(proof_number(proof_text)),
        'cutoff': cutoff,
        'layers': [[list(cell), list(records)] for cell, records in sorted(layers.items())],
    }
    return WitnessRecord(sheet, paper, proof_id_of(proof_number(proof_text)), paintable,
                         cutoff, layers, canonical(digest_payload))


# ---------------------------------------------------------------- bindings

def _bind(database: sqlite3.Connection, sheet: str, paper: str, proof_id: str) -> None:
    row = database.execute(
        'SELECT paper, proof_no FROM reprint_bindings WHERE sheet = ?', (sheet,)).fetchone()
    if row is None:
        database.execute('INSERT INTO reprint_bindings (sheet, paper, proof_no) VALUES (?, ?, ?)',
                         (sheet, paper, proof_number(proof_id)))
        return
    if row[0] != paper or proof_id_of(row[1]) != proof_id:
        raise MaterialConflict(f'纸 {sheet} 已按纸样 {row[0]} 的清样 {proof_id_of(row[1])} 收件。')


def _binding(database: sqlite3.Connection, sheet: str) -> tuple[str, str] | None:
    row = database.execute(
        'SELECT paper, proof_no FROM reprint_bindings WHERE sheet = ?', (sheet,)).fetchone()
    if row is None:
        return None
    return row[0], proof_id_of(row[1])


# ---------------------------------------------------------------- inbox

def receive(database: sqlite3.Connection, document: object) -> InboxResult:
    if not isinstance(document, dict):
        raise DocumentError('交回材料必须是 JSON 对象。')
    kind = document.get('kind')
    if kind == 'receipt':
        return _receive_receipt(database, _parse_receipt(document))
    if kind == 'witness':
        return _receive_witness(database, _parse_witness(document))
    raise DocumentError('材料 kind 必须是 receipt 或 witness。')


def _receive_receipt(database: sqlite3.Connection, receipt: ReceiptRecord) -> InboxResult:
    with transaction(database, write=True):
        proof, colours, origins = _proof_snapshot(database, receipt.proof_id)
        if receipt.paper != proof.paper_id:
            raise MaterialConflict(f'清样 {receipt.proof_id} 属于纸样 {proof.paper_id}。')
        seen = set()
        for record in receipt.cells:
            cell = tuple(record['cell'])
            if cell not in colours:
                raise MaterialConflict(f'格 {cell_text(cell)} 不在清样 {receipt.proof_id} 的格色内。')
            if record['colour'] != colours[cell]:
                raise MaterialConflict(f'格 {cell_text(cell)} 的印色与清样不符。')
            if record['origin'] != origins.get(cell):
                raise MaterialConflict(f'格 {cell_text(cell)} 的出处与清样不符。')
            if cell in seen:
                raise MaterialConflict('同一原票的格不可重复。')
            seen.add(cell)

        _bind(database, receipt.sheet, receipt.paper, receipt.proof_id)

        for witness in _read_witnesses(database, receipt.sheet):
            if witness.cutoff < receipt.impression:
                continue
            expected = {}
            for cell, records in witness.layers.items():
                for record in records:
                    if record['impression'] == receipt.impression:
                        expected[cell] = (record['colour'], record['origin'])
            actual = {tuple(record['cell']): (record['colour'], record['origin'])
                      for record in receipt.cells}
            if expected != actual:
                raise MaterialConflict(
                    f'原票 I{receipt.impression} 与已收纸况见证矛盾。')

        row = database.execute('''
            SELECT digest FROM reprint_receipts WHERE sheet = ? AND impression = ?
        ''', (receipt.sheet, receipt.impression)).fetchone()
        if row is not None:
            if row[0] != receipt.digest:
                raise MaterialConflict(
                    f'纸 {receipt.sheet} 第 {receipt.impression} 笔原票已有异文。')
            return InboxResult('receipt', receipt.sheet, created=False)
        database.execute('''
            INSERT INTO reprint_receipts (sheet, impression, paper, proof_no, cells, digest)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (receipt.sheet, receipt.impression, receipt.paper,
              proof_number(receipt.proof_id),
              json.dumps([_layer_payload(record) for record in receipt.cells]),
              receipt.digest))
        return InboxResult('receipt', receipt.sheet, created=True)


def _layer_payload(record: dict) -> dict:
    return {
        'cell': list(record['cell']),
        'colour': record['colour'],
        'origin': dict(record['origin']),
    }


def _receive_witness(database: sqlite3.Connection, witness: WitnessRecord) -> InboxResult:
    with transaction(database, write=True):
        proof, colours, origins = _proof_snapshot(database, witness.proof_id)
        if witness.paper != proof.paper_id:
            raise MaterialConflict(f'清样 {witness.proof_id} 属于纸样 {proof.paper_id}。')
        if set(witness.paintable) != set(proof.paintable):
            raise MaterialConflict(f'清样 {witness.proof_id} 的可涂掩膜与见证不符。')
        if set(witness.layers) != set(witness.paintable):
            raise MaterialConflict('见证须逐一列出每个可涂格，含可证为空的格。')

        impressions = set()
        for cell, records in witness.layers.items():
            previous = 0
            for record in records:
                if record['impression'] <= previous:
                    raise MaterialConflict(f'格 {cell_text(cell)} 的印层须按实印顺序列出。')
                previous = record['impression']
                if record['impression'] > witness.cutoff:
                    raise MaterialConflict('见证印层超出截点。')
                if record['proof'] != witness.proof_id:
                    raise MaterialConflict('见证印层的清样号与材料不符。')
                if record['colour'] != colours.get(cell):
                    raise MaterialConflict(f'格 {cell_text(cell)} 的印色与冻稿不符。')
                if record['origin'] != origins.get(cell):
                    raise MaterialConflict(f'格 {cell_text(cell)} 的出处与冻稿不符。')
                impressions.add(record['impression'])
        expected_impressions = set(range(1, witness.cutoff + 1))
        if impressions != expected_impressions:
            raise MaterialConflict('截点内各笔实印须在见证中完整出现。')

        _bind(database, witness.sheet, witness.paper, witness.proof_id)

        witness_map = witness.layer_map()
        for receipt in _read_receipts(database, witness.sheet):
            if receipt.impression > witness.cutoff:
                continue
            expected = {(cell, record['colour'], canonical(record['origin']))
                        for cell, records in _layers_at(witness, receipt.impression).items()
                        for record in records}
            actual = {(tuple(record['cell']), record['colour'], canonical(record['origin']))
                      for record in receipt.cells}
            if expected != actual:
                raise MaterialConflict(
                    f'纸况见证与已收原票 I{receipt.impression} 矛盾。')

        for other in _read_witnesses(database, witness.sheet):
            overlap = min(other.cutoff, witness.cutoff)
            left = {key: (value['colour'], canonical(value['origin']))
                    for key, value in other.layer_map().items() if key[0] <= overlap}
            right = {key: (value['colour'], canonical(value['origin']))
                     for key, value in witness_map.items() if key[0] <= overlap}
            if left != right:
                raise MaterialConflict(
                    f'纸 {witness.sheet} 截点 {witness.cutoff} 的见证与已收见证矛盾。')

        row = database.execute('''
            SELECT digest FROM reprint_witnesses WHERE sheet = ? AND cutoff = ?
        ''', (witness.sheet, witness.cutoff)).fetchone()
        if row is not None:
            if row[0] != witness.digest:
                raise MaterialConflict(
                    f'纸 {witness.sheet} 截点 {witness.cutoff} 的见证已有异文。')
            return InboxResult('witness', witness.sheet, created=False, cutoff=witness.cutoff)
        evidence = {
            'proof': witness.proof_id,
            'cells': [{'cell': list(cell),
                       'layers': [dict(record) for record in records]}
                      for cell, records in sorted(witness.layers.items())],
        }
        database.execute('''
            INSERT INTO reprint_witnesses
                (sheet, cutoff, paper, proof_no, paintable, evidence, digest)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (witness.sheet, witness.cutoff, witness.paper, proof_number(witness.proof_id),
              json.dumps([list(cell) for cell in witness.paintable]),
              json.dumps(evidence), witness.digest))
        return InboxResult('witness', witness.sheet, created=True, cutoff=witness.cutoff)


def _layers_at(witness: WitnessRecord, impression: int) -> dict[Cell, tuple[dict, ...]]:
    found = {}
    for cell, records in witness.layers.items():
        selected = tuple(record for record in records if record['impression'] == impression)
        if selected:
            found[cell] = selected
    return found


# ---------------------------------------------------------------- reads

def _record_witness(row: tuple) -> WitnessRecord:
    sheet, cutoff, paper, proof_no, paintable, evidence, digest = row
    payload = json.loads(evidence)
    layers = {}
    for item in payload['cells']:
        cell = tuple(item['cell'])
        layers[cell] = tuple({
            'impression': record['impression'],
            'sequence': record['sequence'],
            'proof': record['proof'],
            'colour': record['colour'],
            'origin': record['origin'],
        } for record in item['layers'])
    return WitnessRecord(sheet, paper, proof_id_of(proof_no),
                         tuple(tuple(cell) for cell in json.loads(paintable)),
                         cutoff, layers, digest)


def _read_witnesses(database: sqlite3.Connection, sheet: str) -> tuple[WitnessRecord, ...]:
    rows = database.execute('''
        SELECT sheet, cutoff, paper, proof_no, paintable, evidence, digest
        FROM reprint_witnesses WHERE sheet = ? ORDER BY cutoff
    ''', (sheet,))
    return tuple(_record_witness(row) for row in rows)


def _read_receipts(database: sqlite3.Connection, sheet: str) -> tuple[ReceiptRecord, ...]:
    rows = database.execute('''
        SELECT sheet, impression, paper, proof_no, cells, digest
        FROM reprint_receipts WHERE sheet = ? ORDER BY impression
    ''', (sheet,))
    return tuple(ReceiptRecord(sheet, paper, proof_id_of(proof_no), impression, impression,
                               tuple(json.loads(cells)), digest)
                 for sheet, impression, paper, proof_no, cells, digest in rows)


def _receipt_held(database: sqlite3.Connection, sheet: str, impression: int,
                  cell: Cell, layer: dict) -> bool:
    row = database.execute('''
        SELECT cells FROM reprint_receipts WHERE sheet = ? AND impression = ?
    ''', (sheet, impression)).fetchone()
    if row is None:
        return False
    for record in json.loads(row[0]):
        if (tuple(record['cell']) == cell and record['colour'] == layer['colour']
                and record['origin'] == layer['origin']):
            return True
    return False


# ---------------------------------------------------------------- review

def current_review(database: sqlite3.Connection, sheet: str,
                   selected: tuple[Cell, ...]) -> ReviewView:
    if not selected:
        raise DocumentError('请选择至少一个格审样。')
    binding = _binding(database, sheet)
    witnesses = _read_witnesses(database, sheet)
    if binding is None:
        raise SheetNotReceived(f'工作坊尚未收到纸 {sheet} 的材料。')
    paper, proof_id = binding
    proof, colours, origins = _proof_snapshot(database, proof_id)
    for cell in selected:
        if cell not in set(proof.paintable):
            raise DocumentError(f'格 {cell_text(cell)} 不在清样 {proof_id} 的可涂掩膜内。')

    latest = witnesses[-1] if witnesses else None
    if latest is None:
        cells = tuple(ReviewCell(cell, (), (), False) for cell in selected)
        return ReviewView(sheet, paper, proof_id, None, 'no-witness', cells)

    cells = []
    missing_any = False
    for cell in selected:
        layers = latest.layers.get(cell, ())
        missing = tuple(layer['impression'] for layer in layers
                        if not _receipt_held(database, sheet, layer['impression'], cell, layer))
        if missing:
            missing_any = True
        cells.append(ReviewCell(cell, layers, missing, not layers))
    state = 'missing' if missing_any else 'ready'
    return ReviewView(sheet, paper, proof_id, latest.cutoff, state, tuple(cells))


def save_review(database: sqlite3.Connection, view: ReviewView) -> ReviewView:
    string_cells = ';'.join(cell_text(cell) for cell in (item.cell for item in view.cells))
    snapshot = [[list(item.cell), [dict(layer) for layer in item.layers]]
                for item in view.cells]
    cursor = database.execute('''
        INSERT INTO reprint_reviews (sheet, cells, snapshot, cutoff) VALUES (?, ?, ?, ?)
    ''', (view.sheet, string_cells, canonical(snapshot), view.cutoff))
    return ReviewView(view.sheet, view.paper, view.proof_id, view.cutoff, view.state,
                      view.cells, cursor.lastrowid)


def _load_review(database: sqlite3.Connection, number: int) -> tuple:
    row = database.execute('''
        SELECT sheet, cells, snapshot, cutoff, signature_no
        FROM reprint_reviews WHERE review_no = ?
    ''', (number,)).fetchone()
    if row is None:
        raise ReviewNotFound(f'无此审样 {number}，请重新按格审样。')
    sheet, text, snapshot, cutoff, signature_no = row
    selected = tuple(tuple(int(part) for part in item.split(',')) for item in text.split(';') if item)
    return sheet, selected, json.loads(snapshot), cutoff, signature_no


def sign(database: sqlite3.Connection, number: object) -> tuple[str, ReviewView | Signature]:
    review_no = require_int(number, 'review', minimum=1)
    with transaction(database, write=True):
        sheet, selected, snapshot, reviewed_cutoff, signature_no = _load_review(database, review_no)
        if signature_no is not None:
            existing = _read_signature(database, signature_no)
            return 'signed', existing
        view = current_review(database, sheet, selected)
        if view.state != 'ready':
            return 'conflict', view
        current = [[list(item.cell), [dict(layer) for layer in item.layers]]
                   for item in view.cells]
        if canonical(current) != canonical(snapshot):
            return 'conflict', view
        cursor = database.execute('''
            INSERT INTO reprint_signatures (sheet, paper, proof_no, cutoff, cells)
            VALUES (?, ?, ?, ?, ?)
        ''', (view.sheet, view.paper, proof_number(view.proof_id), view.cutoff,
              canonical(current)))
        database.execute('UPDATE reprint_reviews SET signature_no = ? WHERE review_no = ?',
                         (cursor.lastrowid, review_no))
        signature = Signature(cursor.lastrowid, view.sheet, view.paper, view.proof_id,
                              view.cutoff, view.cells)
        return 'created', signature


def _read_signature(database: sqlite3.Connection, number: int) -> Signature:
    row = database.execute('''
        SELECT signature_no, sheet, paper, proof_no, cutoff, cells
        FROM reprint_signatures WHERE signature_no = ?
    ''', (number,)).fetchone()
    if row is None:
        raise SignatureNotFound(f'无此签件 G-{number}。')
    signature_no, sheet, paper, proof_no, cutoff, cells = row
    items = []
    for cell, layers in json.loads(cells):
        items.append(ReviewCell(tuple(cell), tuple(dict(layer) for layer in layers), (), not layers))
    return Signature(signature_no, sheet, paper, proof_id_of(proof_no), cutoff, tuple(items))


def read_signature(database: sqlite3.Connection, number: int) -> Signature:
    return _read_signature(database, number)
