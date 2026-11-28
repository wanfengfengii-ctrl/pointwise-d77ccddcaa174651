from collections.abc import Iterable

from paper.grid import Cell, GridShape, contains_cell

PaintableMask = frozenset[Cell]


def build_mask(shape: GridShape, cells: Iterable[Cell]) -> PaintableMask:
    paintable = set()
    for cell in cells:
        if not contains_cell(shape, cell):
            raise ValueError(f'可涂格 {cell!r} 不在纸样内或坐标无效。')
        row, column = cell
        paintable.add((row, column))
    return frozenset(paintable)


def is_paintable(mask: PaintableMask, cell: object) -> bool:
    if not isinstance(cell, (tuple, list)) or len(cell) != 2:
        return False
    row, column = cell
    return type(row) is int and type(column) is int and (row, column) in mask
