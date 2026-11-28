from dataclasses import dataclass
from html import escape
import sqlite3

from colour.ledger import AppliedSample, list_applied_samples
from colour.palette import ColourOption, list_colours
from desk.result_page import cell_list, cell_text, hidden, page, swatch, url_for
from guides.edges import canonical_edge
from guides.view import GuideView, current_guide_view
from paper.catalog import get_paper
from paper.lifecycle import OPEN
from paper.records import PaperRecord, transaction


@dataclass(frozen=True)
class WorkspaceView:
    paper: PaperRecord
    guides: GuideView
    palette: tuple[ColourOption, ...]
    samples: tuple[AppliedSample, ...]


def load_workspace(database: sqlite3.Connection, paper_id: str) -> WorkspaceView:
    with transaction(database):
        paper = get_paper(database, paper_id)
        guides = current_guide_view(database, paper_id)
        samples = list_applied_samples(database, paper_id)
    return WorkspaceView(paper, guides, list_colours(), samples)


def _paper_cells(view: WorkspaceView) -> str:
    shape = view.paper.shape
    cells = sorted(view.paper.paintable)
    if not cells:
        return '<p id="paper-cells">模板没有可涂格。</p>'
    if max(shape.rows, shape.columns) > 40:
        return cell_list(cells, 'paper-cells')
    items = []
    for row, column in cells:
        cell = (row, column)
        right = canonical_edge(cell, (row, column + 1))
        below = canonical_edge(cell, (row + 1, column))
        markers = ''
        if right in view.guides.edges:
            markers += ' data-right-guide'
        if below in view.guides.edges:
            markers += ' data-bottom-guide'
        items.append(f'<li data-cell="{cell_text(cell)}"{markers} '
                     f'style="grid-row:{row};grid-column:{column}">{cell_text(cell)}</li>')
    style = (f'grid-template-columns:repeat({shape.columns},minmax(3.25rem,1fr));'
             f'grid-template-rows:repeat({shape.rows},2.4rem)')
    return f'<ol class="sheet" id="paper-cells" style="{style}">{"".join(items)}</ol>'


def _guide_edges(guides: GuideView) -> str:
    items = []
    for first, second in sorted(guides.edges):
        first_text = cell_text(first)
        second_text = cell_text(second)
        items.append(f'<li data-edge="{first_text}|{second_text}">{first_text} 与 {second_text}</li>')
    if not items:
        items.append('<li>现行纸样没有隔线。</li>')
    return f'<ul id="guide-edges">{"".join(items)}</ul>'


def _working_forms(view: WorkspaceView) -> str:
    if view.paper.status != OPEN:
        return '<p>纸样已结样。</p>'
    if not view.paper.paintable:
        return ''
    paper_field = hidden('paper', view.paper.paper_id)
    choices = ''.join(f'<option value="{cell_text(cell)}">{cell_text(cell)}</option>'
                      for cell in sorted(view.paper.paintable))
    colours = ''.join(f'<option value="{escape(option.code)}">{escape(option.label)} '
                      f'({escape(option.code)})</option>' for option in view.palette)
    return (
        '<section><h2>试色</h2><form id="preview-start" action="/previews" method="post">'
        f'{paper_field}<label>起格<select name="start">{choices}</select></label>'
        f'<label>色号<select name="colour">{colours}</select></label>'
        '<button>预览试色</button></form></section>'
        '<section><h2>编辑隔线</h2><form id="edit-guide" action="/guides" method="post">'
        f'{paper_field}<label>第一格（行,列）<input name="first" required></label>'
        '<label>第二格（行,列）<input name="second" required></label>'
        '<label>动作<select name="action"><option value="add">增线</option>'
        '<option value="remove">撤线</option></select></label><button>保存隔线</button></form></section>'
    )


def _sample_history(samples: tuple[AppliedSample, ...]) -> str:
    if not samples:
        return '<p>还没有成立的实涂。</p>'
    articles = []
    for sample in samples:
        url = escape(url_for('/samples', sample=sample.sample_id))
        articles.append(
            f'<article data-sample="{sample.sample_id}" data-receipt="{escape(sample.receipt)}">'
            f'<h3><a href="{url}">{sample.sample_id}</a></h3>'
            f'<p>{swatch(sample.colour)} · 回执 {escape(sample.receipt)}</p>'
            f'{cell_list(sample.cells, sample.sample_id + "-cells")}</article>'
        )
    return ''.join(articles)


def render_workspace(view: WorkspaceView, notice: str = '') -> str:
    paper = view.paper
    body = [f'<section id="workspace" data-paper="{escape(paper.paper_id)}" '
            f'data-status="{paper.status}" data-revision="{view.guides.revision}">']
    if notice:
        body.append(f'<p class="notice">{escape(notice)}</p>')
    status = '开放' if paper.status == OPEN else '已结样'
    body.append(f'<p>{paper.shape.rows} 行 × {paper.shape.columns} 列 · {status} · '
                f'隔线修订 {view.guides.revision}</p>')
    body.extend((_paper_cells(view), '<h2>现行隔线</h2>', _guide_edges(view.guides), '</section>'))
    body.append(_working_forms(view))
    body.extend(('<section><h2>实涂记录</h2>', _sample_history(view.samples)))
    if view.samples:
        body.append('<form id="issue-proof" method="post" action="/proofs">'
                    f'{hidden("paper", paper.paper_id)}<button>签出清样</button></form>')
    body.append('</section>')
    return page(f'纸样 {paper.paper_id} 工作台', ''.join(body))
