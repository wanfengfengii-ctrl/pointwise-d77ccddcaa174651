from dataclasses import dataclass
import sqlite3

from guides.edges import GuideEdge
from guides.history import GuideChange, read_guide_changes
from paper.catalog import get_paper


class GuideRevisionNotFound(LookupError):
    pass


@dataclass(frozen=True)
class GuideView:
    revision: int
    edges: frozenset[GuideEdge]


def _build_view(changes: tuple[GuideChange, ...]) -> GuideView:
    edges = set()
    revision = 0
    for change in changes:
        if change.present:
            edges.add(change.edge)
        else:
            edges.discard(change.edge)
        revision = change.revision
    return GuideView(revision, frozenset(edges))


def current_guide_view(database: sqlite3.Connection, paper_id: str) -> GuideView:
    get_paper(database, paper_id)
    return _build_view(read_guide_changes(database, paper_id))


def guide_view_at(database: sqlite3.Connection, paper_id: str, revision: int) -> GuideView:
    get_paper(database, paper_id)
    if type(revision) is not int or revision < 0:
        raise GuideRevisionNotFound('隔线修订号无效。')
    view = _build_view(read_guide_changes(database, paper_id, through=revision))
    if view.revision != revision:
        raise GuideRevisionNotFound(f'纸样 {paper_id} 没有隔线修订 {revision}。')
    return view
