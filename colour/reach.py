from collections import deque
from collections.abc import Set

from guides.edges import GuideEdge, canonical_edge
from paper.grid import Cell, GridShape, orthogonal_neighbours
from paper.stencils import PaintableMask, is_paintable


class InvalidStartCell(ValueError):
    pass


def reachable_cells(shape: GridShape, paintable: PaintableMask,
                    guides: Set[GuideEdge], start: Cell) -> tuple[Cell, ...]:
    if not is_paintable(paintable, start):
        raise InvalidStartCell('起格不可涂。请选择模板上的可涂格。')

    start = tuple(start)
    visited = {start}
    frontier = deque([start])
    while frontier:
        cell = frontier.popleft()
        for neighbour in orthogonal_neighbours(shape, cell):
            if neighbour not in paintable or neighbour in visited:
                continue
            if canonical_edge(cell, neighbour) in guides:
                continue
            visited.add(neighbour)
            frontier.append(neighbour)
    return tuple(sorted(visited))
