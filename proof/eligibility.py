import sqlite3

from colour.ledger import AppliedSample, list_applied_samples
from paper.catalog import get_paper
from paper.records import PaperRecord


class NoAppliedSamples(ValueError):
    pass


def eligible_samples(database: sqlite3.Connection, paper_id: str) -> tuple[PaperRecord, tuple[AppliedSample, ...]]:
    paper = get_paper(database, paper_id)
    samples = list_applied_samples(database, paper_id)
    if not samples:
        raise NoAppliedSamples(f'纸样 {paper_id} 尚无成立的实涂，无法签出清样。')
    return paper, samples
