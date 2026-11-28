from paper.grid import Cell
from paper.stencils import PaintableMask, is_paintable

GuideEdge = tuple[Cell, Cell]


class InvalidGuideEdge(ValueError):
    pass


def canonical_edge(first: Cell, second: Cell) -> GuideEdge:
    if first <= second:
        return first, second
    return second, first


def validate_guide_edge(mask: PaintableMask, first: Cell, second: Cell) -> GuideEdge:
    if not is_paintable(mask, first) or not is_paintable(mask, second):
        raise InvalidGuideEdge('隔线两端必须都是可涂格。')
    a_row, a_column = first
    b_row, b_column = second
    distance = abs(a_row - b_row) + abs(a_column - b_column)
    if distance != 1:
        raise InvalidGuideEdge('隔线两端必须共享一条边。')
    return canonical_edge((a_row, a_column), (b_row, b_column))
