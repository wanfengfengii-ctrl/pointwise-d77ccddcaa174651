from dataclasses import dataclass, replace
from html import escape
import json
import sqlite3

from colour.palette import get_colour
from colour.reach import reachable_cells
from desk.result_page import cell_list, cell_text, hidden, page, swatch, url_for
from guides.view import current_guide_view
from paper.catalog import get_paper
from paper.grid import Cell
from paper.lifecycle import require_open
from paper.records import transaction


class PreviewNotFound(LookupError):
    pass


@dataclass(frozen=True)
class PreviewDecision:
    paper_id: str
    start: Cell
    colour: str
    cells: tuple[Cell, ...]
    number: int | None = None


def init_preview_store(database: sqlite3.Connection) -> None:
    database.execute('''
        CREATE TABLE IF NOT EXISTS sample_previews (
            preview_no INTEGER PRIMARY KEY AUTOINCREMENT,
            paper_id TEXT NOT NULL REFERENCES papers (paper_id),
            start_cell TEXT NOT NULL,
            colour TEXT NOT NULL,
            shown_cells TEXT NOT NULL
        )
    ''')


def save_preview(database: sqlite3.Connection, decision: PreviewDecision) -> PreviewDecision:
    cursor = database.execute('''
        INSERT INTO sample_previews (paper_id, start_cell, colour, shown_cells)
        VALUES (?, ?, ?, ?)
    ''', (decision.paper_id, json.dumps(decision.start), decision.colour, json.dumps(decision.cells)))
    return replace(decision, number=cursor.lastrowid)


def create_preview(database: sqlite3.Connection, paper_id: str,
                   start: Cell, colour: str) -> PreviewDecision:
    with transaction(database, write=True):
        paper = get_paper(database, paper_id)
        require_open(paper)
        get_colour(colour)
        guides = current_guide_view(database, paper_id)
        cells = reachable_cells(paper.shape, paper.paintable, guides.edges, start)
        return save_preview(database, PreviewDecision(paper_id, tuple(start), colour, cells))


def read_preview(database: sqlite3.Connection, number: int) -> PreviewDecision:
    row = database.execute('''
        SELECT paper_id, start_cell, colour, shown_cells FROM sample_previews WHERE preview_no = ?
    ''', (str(number),)).fetchone()
    if row is None:
        raise PreviewNotFound('找不到该次待确认预览，请回工作台重新预览。')
    paper_id, start, colour, shown = row
    cells = tuple(tuple(cell) for cell in json.loads(shown))
    return PreviewDecision(paper_id, tuple(json.loads(start)), colour, cells, number)


def consume_preview(database: sqlite3.Connection, number: int) -> None:
    database.execute('DELETE FROM sample_previews WHERE preview_no = ?', (number,))


def render_preview(decision: PreviewDecision, *, changed: bool = False) -> str:
    if decision.number is None:
        raise ValueError('待确认预览须先保存。')
    workspace = escape(url_for('/workspace', paper=decision.paper_id))
    title = '范围已变，请再次确认' if changed else '试色待确认'
    notice = ('<p class="notice">隔线状态已改变。请核对下列格子，再决定是否试色。</p>'
              if changed else '')
    button = '确认新范围并试色' if changed else '确认试色'
    return page(title, (
        f'<section id="preview" data-state="pending" data-paper="{escape(decision.paper_id)}" '
        f'data-start="{cell_text(decision.start)}" data-colour="{escape(decision.colour)}">'
        f'{notice}<p>纸样 {escape(decision.paper_id)} · 起格 {cell_text(decision.start)} · '
        f'{swatch(decision.colour)}</p><h2>本次将涂色的格</h2>'
        f'{cell_list(decision.cells, "preview-cells")}'
        '<form id="confirm" method="post" action="/confirm">'
        f'{hidden("preview", str(decision.number))}<button>{button}</button></form></section>'
        f'<p class="navigation"><a href="{workspace}">返回工作台</a></p>'
    ))
