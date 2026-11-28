from collections.abc import Iterable
from dataclasses import dataclass
import sqlite3

from colour.ledger import AppliedSample, append_sample
from colour.palette import get_colour
from colour.reach import reachable_cells
from guides.view import current_guide_view
from paper.catalog import get_paper
from paper.grid import Cell
from paper.lifecycle import require_open
from paper.records import transaction
from paper.stencils import is_paintable


@dataclass(frozen=True)
class RangeChanged:
    cells: tuple[Cell, ...]


def confirm_sample(database: sqlite3.Connection, paper_id: str, start: Cell,
                   colour: str, shown: Iterable[Cell]) -> AppliedSample | RangeChanged:
    with transaction(database, write=True):
        paper = get_paper(database, paper_id)
        require_open(paper)
        get_colour(colour)
        shown_cells = tuple(shown)
        if not shown_cells or any(not is_paintable(paper.paintable, cell) for cell in shown_cells):
            raise ValueError('所提交的预览范围无效。')
        view = current_guide_view(database, paper_id)
        coverage = reachable_cells(paper.shape, paper.paintable, view.edges, start)
        if set(coverage) != {tuple(cell) for cell in shown_cells}:
            return RangeChanged(coverage)
        return append_sample(database, paper_id, start, colour, coverage)
