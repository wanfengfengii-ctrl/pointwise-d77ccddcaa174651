from collections.abc import Iterable
from dataclasses import dataclass

from colour.ledger import AppliedSample
from paper.grid import Cell


@dataclass(frozen=True)
class CellColour:
    cell: Cell
    colour: str


@dataclass(frozen=True)
class CompositeResult:
    colours: tuple[CellColour, ...]
    applications: tuple[AppliedSample, ...]


def compose_samples(samples: Iterable[AppliedSample]) -> CompositeResult:
    ordered = tuple(sorted(samples, key=lambda sample: sample.application_seq))
    colours: dict[Cell, str] = {}
    for sample in ordered:
        for cell in sample.cells:
            colours[cell] = sample.colour
    final = tuple(CellColour(cell, colour) for cell, colour in sorted(colours.items()))
    return CompositeResult(final, ordered)
