from dataclasses import replace
import sqlite3

from paper.records import (PaperNotFound, PaperRecord, read_paper, transaction,
                           update_paper_status)

OPEN = 'open'
CLOSED = 'closed'


class PaperClosed(ValueError):
    pass


def require_open(paper: PaperRecord) -> None:
    if paper.status != OPEN:
        raise PaperClosed(f'纸样 {paper.paper_id} 已结样。')


def close_paper(database: sqlite3.Connection, paper_id: str) -> PaperRecord:
    with transaction(database, write=True):
        paper = read_paper(database, paper_id)
        if paper is None:
            raise PaperNotFound(f'无法打开纸样 {paper_id}。')
        if paper.status == CLOSED:
            return paper
        update_paper_status(database, paper_id, CLOSED)
        return replace(paper, status=CLOSED)
