from dataclasses import asdict, dataclass
import json
import sqlite3

from colour.composite import CellColour, CompositeResult
from colour.ledger import AppliedSample
from paper.grid import Cell
from paper.records import PaperRecord


class ProofNotFound(LookupError):
    pass


@dataclass(frozen=True)
class ProofOrigin:
    sample_id: str
    order: int
    start: Cell
    colour: str
    cells: tuple[Cell, ...]
    receipt: str


@dataclass(frozen=True)
class IssuedProof:
    number: int
    paper_id: str
    paintable: tuple[Cell, ...]
    colours: tuple[CellColour, ...]
    origins: tuple[ProofOrigin, ...]

    @property
    def proof_id(self) -> str:
        return f'Q-{self.number}'


def init_proof_store(database: sqlite3.Connection) -> None:
    database.execute('''
        CREATE TABLE IF NOT EXISTS issued_proofs (
            proof_no INTEGER PRIMARY KEY,
            paper_id TEXT NOT NULL REFERENCES papers (paper_id),
            paintable TEXT NOT NULL,
            colours TEXT NOT NULL,
            origins TEXT NOT NULL
        )
    ''')


def _origin(sample: AppliedSample) -> ProofOrigin:
    return ProofOrigin(sample.sample_id, sample.application_seq, sample.start,
                       sample.colour, sample.cells, sample.receipt)


def save_issued_proof(database: sqlite3.Connection, paper: PaperRecord,
                      composite: CompositeResult) -> IssuedProof:
    paintable = tuple(sorted(paper.paintable))
    origins = tuple(_origin(sample) for sample in composite.applications)
    colour_pairs = [(entry.cell, entry.colour) for entry in composite.colours]
    cursor = database.execute('''
        INSERT INTO issued_proofs (paper_id, paintable, colours, origins) VALUES (?, ?, ?, ?)
    ''', (paper.paper_id, json.dumps(paintable), json.dumps(colour_pairs),
          json.dumps([asdict(origin) for origin in origins])))
    return IssuedProof(cursor.lastrowid, paper.paper_id, paintable, composite.colours, origins)


def read_issued_proof(database: sqlite3.Connection, number: int) -> IssuedProof:
    row = database.execute('''
        SELECT paper_id, paintable, colours, origins FROM issued_proofs WHERE proof_no = ?
    ''', (str(number),)).fetchone()
    if row is None:
        raise ProofNotFound(f'无此清样 Q-{number}。')
    paper_id, paintable, colours, origins = row
    return IssuedProof(
        number, paper_id, tuple(tuple(cell) for cell in json.loads(paintable)),
        tuple(CellColour(tuple(cell), code) for cell, code in json.loads(colours)),
        tuple(ProofOrigin(item['sample_id'], item['order'], tuple(item['start']), item['colour'],
                          tuple(tuple(cell) for cell in item['cells']), item['receipt'])
              for item in json.loads(origins)),
    )
