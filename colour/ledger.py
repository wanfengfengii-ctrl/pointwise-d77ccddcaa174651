from dataclasses import dataclass
import json
import sqlite3

from paper.grid import Cell
from paper.records import transaction


class SampleNotFound(LookupError):
    pass


@dataclass(frozen=True)
class AppliedSample:
    application_seq: int
    paper_id: str
    start: Cell
    colour: str
    cells: tuple[Cell, ...]
    receipt: str

    @property
    def sample_id(self) -> str:
        return f'S-{self.application_seq}'


def init_sample_store(database: sqlite3.Connection) -> None:
    database.execute('''
        CREATE TABLE IF NOT EXISTS applied_samples (
            application_seq INTEGER PRIMARY KEY,
            paper_id TEXT NOT NULL REFERENCES papers (paper_id),
            start_cell TEXT NOT NULL,
            colour TEXT NOT NULL,
            covered_cells TEXT NOT NULL,
            receipt TEXT NOT NULL UNIQUE
        )
    ''')
    database.execute('''
        CREATE INDEX IF NOT EXISTS applied_samples_by_paper
        ON applied_samples (paper_id, application_seq)
    ''')


def append_sample(database: sqlite3.Connection, paper_id: str, start: Cell,
                  colour: str, cells: tuple[Cell, ...]) -> AppliedSample:
    coverage = tuple(sorted(set(cells)))
    with transaction(database, write=True):
        sequence = database.execute('''
            SELECT COALESCE(MAX(application_seq), 0) + 1 FROM applied_samples
        ''').fetchone()[0]
        receipt = f'R-{sequence:06d}'
        database.execute('''
            INSERT INTO applied_samples
                (application_seq, paper_id, start_cell, colour, covered_cells, receipt)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (sequence, paper_id, json.dumps(start), colour, json.dumps(coverage), receipt))
        return AppliedSample(sequence, paper_id, tuple(start), colour, coverage, receipt)


_SELECT = '''
    SELECT application_seq, paper_id, start_cell, colour, covered_cells, receipt
    FROM applied_samples
'''


def _record(row: tuple) -> AppliedSample:
    sequence, paper_id, start, colour, cells, receipt = row
    return AppliedSample(sequence, paper_id, tuple(json.loads(start)), colour,
                         tuple(tuple(cell) for cell in json.loads(cells)), receipt)


def read_sample(database: sqlite3.Connection, number: int) -> AppliedSample:
    row = database.execute(_SELECT + ' WHERE application_seq = ?', (str(number),)).fetchone()
    if row is None:
        raise SampleNotFound(f'无此实涂 S-{number}。')
    return _record(row)


def list_applied_samples(database: sqlite3.Connection, paper_id: str) -> tuple[AppliedSample, ...]:
    rows = database.execute(_SELECT + ' WHERE paper_id = ? ORDER BY application_seq', (paper_id,))
    return tuple(_record(row) for row in rows)
