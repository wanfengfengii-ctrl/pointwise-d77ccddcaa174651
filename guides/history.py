from dataclasses import dataclass
import json
import sqlite3

from guides.edges import GuideEdge
from paper.records import transaction


@dataclass(frozen=True)
class GuideChange:
    revision: int
    edge: GuideEdge
    present: bool


def init_guide_store(database: sqlite3.Connection) -> None:
    database.execute('''
        CREATE TABLE IF NOT EXISTS guide_changes (
            paper_id TEXT NOT NULL REFERENCES papers (paper_id),
            revision INTEGER NOT NULL CHECK (revision > 0),
            edge TEXT NOT NULL,
            present INTEGER NOT NULL CHECK (present IN (0, 1)),
            PRIMARY KEY (paper_id, revision)
        )
    ''')


def latest_revision(database: sqlite3.Connection, paper_id: str) -> int:
    return database.execute('''
        SELECT COALESCE(MAX(revision), 0) FROM guide_changes WHERE paper_id = ?
    ''', (paper_id,)).fetchone()[0]


def append_guide_change(database: sqlite3.Connection, paper_id: str,
                        edge: GuideEdge, present: bool) -> GuideChange:
    with transaction(database, write=True):
        revision = latest_revision(database, paper_id) + 1
        database.execute('''
            INSERT INTO guide_changes (paper_id, revision, edge, present) VALUES (?, ?, ?, ?)
        ''', (paper_id, revision, json.dumps(edge), int(present)))
        return GuideChange(revision, edge, present)


def read_guide_changes(database: sqlite3.Connection, paper_id: str,
                       through: int | None = None) -> tuple[GuideChange, ...]:
    query = 'SELECT revision, edge, present FROM guide_changes WHERE paper_id = ?'
    params = [paper_id]
    if through is not None:
        query += ' AND revision <= ?'
        params.append(str(through))
    query += ' ORDER BY revision'
    changes = []
    for revision, payload, present in database.execute(query, params):
        first, second = json.loads(payload)
        edge = (tuple(first), tuple(second))
        changes.append(GuideChange(revision, edge, bool(present)))
    return tuple(changes)
