from collections.abc import Iterable
import sqlite3

from paper.grid import Cell, GridShape
from paper.lifecycle import OPEN
from paper.records import PaperNotFound as PaperNotFound
from paper.records import PaperRecord, insert_paper, read_paper, transaction
from paper.stencils import build_mask


class RegistrationError(ValueError):
    pass


class DuplicatePaper(RegistrationError):
    pass


def register_paper(database: sqlite3.Connection, paper_id: str, rows: int,
                   columns: int, paintable: Iterable[Cell]) -> PaperRecord:
    if not isinstance(paper_id, str) or not paper_id.strip() or not paper_id.isprintable():
        raise RegistrationError('请输入可显示的纸样号。')
    try:
        shape = GridShape(rows, columns)
        mask = build_mask(shape, paintable)
    except (ValueError, TypeError) as error:
        raise RegistrationError(str(error)) from error

    paper = PaperRecord(paper_id, shape, mask, OPEN)
    with transaction(database, write=True):
        if not insert_paper(database, paper):
            raise DuplicatePaper(f'纸样号 {paper_id} 已登记。')
    return paper


def get_paper(database: sqlite3.Connection, paper_id: str) -> PaperRecord:
    paper = read_paper(database, paper_id)
    if paper is None:
        raise PaperNotFound(f'无法打开纸样 {paper_id}。')
    return paper
