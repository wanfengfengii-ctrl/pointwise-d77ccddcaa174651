from dataclasses import dataclass
from typing import Iterator

Cell = tuple[int, int]


@dataclass(frozen=True)
class GridShape:
    rows: int
    columns: int

    def __post_init__(self) -> None:
        if type(self.rows) is not int or type(self.columns) is not int:
            raise ValueError('行数和列数必须是整数。')
        if self.rows < 1 or self.columns < 1:
            raise ValueError('行数和列数必须大于零。')


def contains_cell(shape: GridShape, cell: object) -> bool:
    if not isinstance(cell, (tuple, list)) or len(cell) != 2:
        return False
    row, column = cell
    return (
        type(row) is int and type(column) is int
        and 1 <= row <= shape.rows and 1 <= column <= shape.columns
    )


def orthogonal_neighbours(shape: GridShape, cell: Cell) -> Iterator[Cell]:
    row, column = cell
    for candidate in ((row - 1, column), (row, column - 1),
                      (row, column + 1), (row + 1, column)):
        if contains_cell(shape, candidate):
            yield candidate
