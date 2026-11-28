from dataclasses import dataclass
import sqlite3

from guides.edges import GuideEdge, validate_guide_edge
from guides.history import append_guide_change
from guides.view import current_guide_view
from paper.catalog import get_paper
from paper.grid import Cell
from paper.lifecycle import require_open
from paper.records import transaction


@dataclass(frozen=True)
class GuideEditResult:
    edge: GuideEdge
    present: bool
    revision: int
    changed: bool


def edit_guide(database: sqlite3.Connection, paper_id: str, first: Cell,
               second: Cell, action: str) -> GuideEditResult:
    if action not in ('add', 'remove'):
        raise ValueError('隔线操作必须是增线或撤线。')
    present = action == 'add'
    with transaction(database, write=True):
        paper = get_paper(database, paper_id)
        require_open(paper)
        edge = validate_guide_edge(paper.paintable, first, second)
        view = current_guide_view(database, paper_id)
        if (edge in view.edges) == present:
            return GuideEditResult(edge, present, view.revision, False)
        change = append_guide_change(database, paper_id, edge, present)
        return GuideEditResult(edge, present, change.revision, True)
