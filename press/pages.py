"""Pages for the press workstation (印台)."""
from html import escape
import json

from desk.result_page import cell_text, hidden, page, swatch, url_for
from press.store import PressImpression, PressSheet, PressSource


def _frame(title: str, body: str) -> str:
    return page(title, body)


def render_press_home(sources: tuple[PressSource, ...], sheets: tuple[PressSheet, ...],
                      impressions_by_sheet: dict[str, tuple[PressImpression, ...]] | None = None,
                      notice: str = '') -> str:
    impressions_by_sheet = impressions_by_sheet or {}
    source_items = []
    for source in sources:
        download = escape(url_for('/press/source', proof=source.proof_id))
        source_items.append(
            f'<li data-source="{escape(source.proof_id)}" data-paper="{escape(source.paper_id)}">'
            f'{escape(source.proof_id)} · 纸样 {escape(source.paper_id)} · '
            f'{len(source.cells)} 个有色格 · <a href="{download}">下载装载原样</a></li>')
    if not source_items:
        source_items.append('<li>尚未装入清样。</li>')
    sheet_items = []
    for sheet in sheets:
        witness = escape(url_for('/press/witness', sheet=sheet.sheet_id))
        sheet_form = (
            f'<form action="/press/impressions" method="post">'
            f'{hidden("sheet", sheet.sheet_id)}'
            f'<label>清样<input name="proof" value="{escape(sheet.proof_id)}" required></label>'
            f'<label>格（如 1,1;1,2）<input name="cells" required></label>'
            '<button>实压</button></form>')
        receipt_form = (
            f'<form method="get" action="/press/receipt">'
            f'{hidden("sheet", sheet.sheet_id)}'
            '<label>第几笔<input type="number" min="1" name="impression" required></label>'
            '<button>下载逐次原票</button></form>')
        impressions = ''.join(
            f'<li data-impression="{item.impression_no}">第 {item.impression_no} 笔 · '
            f'{"、".join(cell_text(tuple(record["cell"])) for record in item.cells)}</li>'
            for item in impressions_by_sheet.get(sheet.sheet_id, ()))
        sheet_items.append(
            f'<li data-sheet="{escape(sheet.sheet_id)}" data-paper="{escape(sheet.paper_id)}">'
            f'{escape(sheet.sheet_id)} · 纸样 {escape(sheet.paper_id)} · '
            f'清样 {escape(sheet.proof_id)} · <a href="{witness}">下载当前纸况见证</a>'
            f'{sheet_form}{receipt_form}<ul>{impressions}</ul></li>')
    if not sheet_items:
        sheet_items.append('<li>尚未登记空纸。</li>')
    notice_html = f'<p class="notice">{escape(notice)}</p>' if notice else ''
    return _frame('印台', (
        f'<section id="press">{notice_html}'
        '<h2>装入冻结清样</h2>'
        '<form id="press-source" action="/press/sources" method="post">'
        '<label>document<textarea name="document" rows="5" required></textarea></label>'
        '<button>装入</button></form>'
        f'<ul id="press-sources">{"".join(source_items)}</ul>'
        '<h2>登记空纸</h2>'
        '<form id="press-sheet" action="/press/sheets" method="post">'
        '<label>纸号<input name="sheet" required></label>'
        '<label>清样<input name="proof" required></label>'
        '<button>登记空纸</button></form>'
        f'<ul id="press-sheets">{"".join(sheet_items)}</ul></section>'
    ))


def render_source_loaded(source: PressSource, created: bool) -> str:
    download = escape(url_for('/press/source', proof=source.proof_id))
    return _frame('清样已装入', (
        f'<section id="press-source-result" data-proof="{escape(source.proof_id)}" '
        f'data-paper="{escape(source.paper_id)}" data-state="{"created" if created else "unchanged"}">'
        f'<p>清样 {escape(source.proof_id)} · 纸样 {escape(source.paper_id)} · '
        f'可涂 {len(source.paintable)} 格 · 有色 {len(source.cells)} 格</p>'
        f'<p><a href="{download}">下载原样</a> · <a href="/press">回印台</a></p></section>'
    ))


def render_source_download(document: dict) -> str:
    return json.dumps(document, ensure_ascii=False, indent=2)


def render_sheet_result(sheet: PressSheet, created: bool) -> str:
    return _frame('空纸已登记' if created else '空纸已登记', (
        f'<section id="press-sheet-result" data-sheet="{escape(sheet.sheet_id)}" '
        f'data-paper="{escape(sheet.paper_id)}" data-proof="{escape(sheet.proof_id)}" '
        f'data-state="{"created" if created else "unchanged"}">'
        f'<p>纸 {escape(sheet.sheet_id)} · 纸样 {escape(sheet.paper_id)} · '
        f'清样 {escape(sheet.proof_id)} · 见证截点自 0 起</p>'
        '<p><a href="/press">回印台</a></p></section>'
    ))


def render_impression(impression: PressImpression, sheet: PressSheet) -> str:
    receipt = escape(url_for('/press/receipt', sheet=sheet.sheet_id,
                             impression=str(impression.impression_no)))
    witness = escape(url_for('/press/witness', sheet=sheet.sheet_id))
    cells = ';'.join(cell_text(tuple(record['cell'])) for record in impression.cells)
    layers = ''.join(
        f'<li data-cell="{cell_text(tuple(record["cell"]))}" '
        f'data-colour="{escape(record["colour"])}" '
        f'data-origin="{escape(record["origin"]["sample"])}" '
        f'data-origin-receipt="{escape(record["origin"]["receipt"])}">'
        f'{cell_text(tuple(record["cell"]))} · {swatch(record["colour"])} · '
        f'出处 {escape(record["origin"]["sample"])} / {escape(record["origin"]["receipt"])}</li>'
        for record in impression.cells)
    return _frame('压印已实行', (
        f'<section id="press-result" data-sheet="{escape(sheet.sheet_id)}" '
        f'data-impression="{impression.impression_no}" '
        f'data-sequence="{impression.impression_no}" '
        f'data-proof="{escape(impression.proof_id)}">'
        f'<p>纸 {escape(sheet.sheet_id)} · 第 {impression.impression_no} 笔 · '
        f'清样 {escape(impression.proof_id)}</p>'
        f'<p>本次压印格：{escape(cells)}</p><ol id="impression-cells">{layers}</ol>'
        f'<p><a href="{receipt}">下载逐次原票</a> · <a href="{witness}">下载当前纸况见证</a> · '
        '<a href="/press">回印台</a></p></section>'
    ))


def render_receipt(document: dict) -> str:
    return json.dumps(document, ensure_ascii=False, indent=2)


def render_witness(document: dict) -> str:
    return json.dumps(document, ensure_ascii=False, indent=2)
