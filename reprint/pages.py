"""Pages for the workshop review desk (工作坊审签)."""
from html import escape
import json

from desk.result_page import cell_text, hidden, page, swatch
from reprint.store import ReviewCell, ReviewView, Signature


def render_reprints_home() -> str:
    hint = (f'<p class="notice">已收到 {escape(proof_hint)} 的材料。</p>'
            if proof_hint else '')
    return page('工作坊审签', (
        f'<section id="reprints">{hint}'
        '<h2>下载冻结清样</h2>'
        '<form action="/reprint/source" method="get"><label>清样号<input name="proof" required></label>'
        '<button>下载</button></form>'
        '<h2>收件</h2>'
        '<form id="reprint-inbox" action="/reprint/inbox" method="post">'
        '<label>document<textarea name="document" rows="6" required></textarea></label>'
        '<button>收件</button></form>'
        '<h2>按所选格审样</h2>'
        '<form id="reprint-review" action="/reprint/reviews" method="post">'
        '<label>纸号<input name="sheet" required></label>'
        '<label>格（如 1,1;1,2）<input name="cells" required></label>'
        '<button>审样</button></form>'
        '<h2>按签件号查回</h2>'
        '<form action="/reprint/sign" method="get"><label>签件号<input name="signature" required></label>'
        '<button>查回</button></form></section>'
    ))


def _cell_html(item: ReviewCell, *, witnessed: bool = True) -> str:
    coordinate = cell_text(item.cell)
    markers = ' data-blank' if item.blank else ''
    layers = []
    for layer in item.received_layers:
        origin = layer['origin']
        layers.append(
            f'<li data-impression="{layer["impression"]}" data-sequence="{layer["sequence"]}" '
            f'data-colour="{escape(layer["colour"])}" data-proof="{escape(layer["proof"])}" '
            f'data-origin="{escape(origin["sample"])}" '
            f'data-origin-receipt="{escape(origin["receipt"])}">'
            f'第 {layer["impression"]} 笔 · {swatch(layer["colour"])} · '
            f'出处 {escape(origin["sample"])} / {escape(origin["receipt"])}</li>')
    missing = ''.join(f'<li data-missing="{number}">欠原票 I{number}</li>'
                      for number in item.missing)
    if not witnessed:
        summary = '<p>尚无纸况见证。</p>'
    elif item.blank:
        summary = '<p>见证可证为空。</p>'
    elif item.missing:
        summary = '<p>尚欠原票。</p>'
    else:
        summary = '<p>各层原票已齐。</p>'
    return (f'<article data-cell="{coordinate}"{markers}><h3>{coordinate}</h3>{summary}'
            f'<ol class="layers">{layers}</ol><ul class="missing">{missing}</ul></article>')


def render_review(view: ReviewView, *, conflict: bool = False) -> str:
    witnessed = view.state != 'no-witness'
    cells = ''.join(_cell_html(item, witnessed=witnessed) for item in view.cells)
    cutoff = f' data-cutoff="{view.cutoff}"' if view.cutoff is not None else ''
    labels = {'no-witness': '待见证', 'missing': '尚欠原票', 'ready': '齐证可签',
              'signed': '已签出'}
    sign_form = ''
    if view.state == 'ready' and view.review_no is not None and not conflict:
        sign_form = ('<form id="region-sign" action="/reprint/sign" method="post">'
                     f'{hidden("review", str(view.review_no))}<button>签出所选格</button></form>')
    return page('分区审样', (
        f'<section id="region-result" data-sheet="{escape(view.sheet)}"{cutoff} '
        f'data-state="{view.state}" data-proof="{escape(view.proof_id)}">'
        f'<p>纸 {escape(view.sheet)} · 清样 {escape(view.proof_id)} · 结论：{labels[view.state]}</p>'
        f'{cells}{sign_form}</section>'
        '<p class="navigation"><a href="/reprints">回审签首页</a></p>'
    ))


def render_review_conflict(view: ReviewView, reason: str) -> str:
    body = render_review(view, conflict=True)
    marker = f'<p class="notice" data-conflict="1">{escape(reason)}</p>'
    return body.replace('<section id="region-result"',
                        '<section id="region-result" data-conflict="1"', 1) \
               .replace('</h1>', f'</h1>{marker}', 1)


def render_signature(signature: Signature, *, created: bool) -> str:
    cells = ''.join(_cell_html(ReviewCell(item.cell, item.layers, (), item.blank))
                    for item in signature.cells)
    return page('分区签件', (
        f'<section id="region-result" data-sheet="{escape(signature.sheet)}" '
        f'data-cutoff="{signature.cutoff}" data-state="signed" '
        f'data-signature="{escape(signature.signature_id)}" '
        f'data-proof="{escape(signature.proof_id)}">'
        f'<p>签件 {escape(signature.signature_id)} · 纸 {escape(signature.sheet)} · '
        f'清样 {escape(signature.proof_id)} · 签出截点 {signature.cutoff}</p>'
        f'{cells}</section>'
        f'<p class="navigation">{"签件已签出。" if created else "按号领回冻结签件。"} '
        '<a href="/reprints">回审签首页</a></p>'
    ))


def render_inbox(result) -> str:
    cutoff = f' data-cutoff="{result.cutoff}"' if result.cutoff is not None else ''
    state = 'created' if result.created else 'duplicate'
    return page('收件已登记', (
        f'<section id="inbox-result" data-sheet="{escape(result.sheet)}" '
        f'data-kind="{escape(result.kind)}"{cutoff} data-state="{state}">'
        f'<p>纸 {escape(result.sheet)} · {escape(result.kind)} · '
        f'{"首次收件" if result.created else "相同原件重投"}</p></section>'
        '<p class="navigation"><a href="/reprints">回审签首页</a></p>'
    ))


def render_source_download(document: dict) -> str:
    return json.dumps(document, ensure_ascii=False, indent=2)

