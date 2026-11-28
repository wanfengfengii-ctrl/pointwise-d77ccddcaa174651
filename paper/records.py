from contextlib import contextmanager
from dataclasses import dataclass
import json
import sqlite3
from typing import Iterator

from paper.grid import GridShape
from paper.stencils import PaintableMask, build_mask


class PaperNotFound(LookupError):
    pass


@dataclass(frozen=True)
class PaperRecord:
    paper_id: str
    shape: GridShape
    paintable: PaintableMask
    status: str


@contextmanager
def transaction(database: sqlite3.Connection, *, write: bool = False) -> Iterator[None]:
    """Allow a public service to run alone or within a larger workshop operation."""
    if database.in_transaction:
        database.execute('SAVEPOINT workshop_operation')
        try:
            yield
        except BaseException:
            database.execute('ROLLBACK TO SAVEPOINT workshop_operation')
            database.execute('RELEASE SAVEPOINT workshop_operation')
            raise
        else:
            database.execute('RELEASE SAVEPOINT workshop_operation')
        return

    database.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield
        database.commit()
    except BaseException:
        database.rollback()
        raise


def init_paper_store(database: sqlite3.Connection) -> None:
    database.execute('''
        CREATE TABLE IF NOT EXISTS papers (
            paper_id TEXT PRIMARY KEY NOT NULL,
            grid_rows TEXT NOT NULL,
            grid_columns TEXT NOT NULL,
            paintable TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('open', 'closed'))
        )
    ''')


def insert_paper(database: sqlite3.Connection, paper: PaperRecord) -> bool:
    result = database.execute('''
        INSERT INTO papers (paper_id, grid_rows, grid_columns, paintable, status)
        VALUES (?, ?, ?, ?, ?) ON CONFLICT (paper_id) DO NOTHING
    ''', (paper.paper_id, str(paper.shape.rows), str(paper.shape.columns),
          json.dumps(sorted(paper.paintable)), paper.status))
    return result.rowcount == 1


def read_paper(database: sqlite3.Connection, paper_id: str) -> PaperRecord | None:
    result = database.execute('''
        SELECT grid_rows, grid_columns, paintable, status FROM papers WHERE paper_id = ?
    ''', (paper_id,)).fetchone()
    if result is None:
        return None
    rows, columns, paintable, status = result
    shape = GridShape(int(rows), int(columns))
    return PaperRecord(paper_id, shape, build_mask(shape, json.loads(paintable)), status)


def update_paper_status(database: sqlite3.Connection, paper_id: str, status: str) -> None:
    result = database.execute('UPDATE papers SET status = ? WHERE paper_id = ?',
                              (status, paper_id))
    if result.rowcount != 1:
        raise PaperNotFound(f'无法打开纸样 {paper_id}。')
