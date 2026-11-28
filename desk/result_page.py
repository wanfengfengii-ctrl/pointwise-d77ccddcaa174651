from collections.abc import Iterable
from html import escape
from urllib.parse import urlencode

from colour.ledger import AppliedSample
from colour.palette import get_colour
from paper.grid import Cell


_STYLE = '''
:root { font: 16px/1.55 system-ui, sans-serif; color: #22281f; background: #f5f2e9; }
body { margin: 0; }
header, main { padding: 0.8rem 1.25rem; max-width: 59rem; margin: auto; }
header { border-bottom: 1px solid #a9a18c; }
main { padding-bottom: 3rem; }
h1, h2, h3 { line-height: 1.25; }
a { color: #285580; }
form { display: flex; flex-wrap: wrap; align-items: end; gap: 0.7rem; margin: 1rem 0; }
label { display: grid; gap: 0.25rem; }
input, select, textarea, button { font: inherit; padding: 0.35rem 0.55rem; }
textarea { width: min(28rem, 70vw); }
button { color: white; background: #364c3c; border: 1px solid #364c3c; cursor: pointer; }
section, article { margin: 1rem 0; padding: 0.75rem 1rem; border: 1px solid #c9c0ad; background: #fffdf8; }
.cells { display: flex; gap: 0.4rem; flex-wrap: wrap; padding: 0; list-style: none; }
.cells li { padding: 0.25rem 0.45rem; border: 1px solid #aaa28e; }
.sheet { display: grid; overflow: auto; gap: 1px; padding: 0; list-style: none; background: #d5cdbb; }
.sheet li { padding: 0.35rem; background: white; text-align: center; }
.sheet [data-right-guide] { border-right: 4px solid #252820; }
.sheet [data-bottom-guide] { border-bottom: 4px solid #252820; }
.swatch { display: inline-block; height: 0.85em; width: 0.85em; margin-right: 0.35em; border: 1px solid #665; }
table { border-collapse: collapse; }
th, td { padding: 0.35rem 0.7rem; text-align: left; border-bottom: 1px solid #c9c0ad; }
.notice { border-left: 4px solid #aa7435; padding-left: 0.75rem; }
@media print { :root { background: white; } header, form, .navigation { display: none; } }
'''


def page(title: str, body: str) -> str:
    title = escape(title)
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{title} · 拓印工作坊</title><style>{_STYLE}</style></head><body>'
        '<header><a href="/">拓印工作坊</a></header>'
        f'<main><h1>{title}</h1>{body}</main></body></html>'
    )


def url_for(path: str, **fields: str) -> str:
    return f'{path}?{urlencode(fields)}'


def hidden(name: str, value: str) -> str:
    return f'<input type="hidden" name="{escape(name)}" value="{escape(value)}">'


def cell_text(cell: Cell) -> str:
    return f'{cell[0]},{cell[1]}'


def cell_list(cells: Iterable[Cell], identifier: str) -> str:
    items = ''.join(f'<li data-cell="{cell_text(cell)}">{cell_text(cell)}</li>' for cell in cells)
    return f'<ol class="cells" id="{escape(identifier)}">{items}</ol>'


def swatch(code: str) -> str:
    option = get_colour(code)
    return (f'<span class="swatch" aria-hidden="true" style="background:{option.swatch}"></span>'
            f'{escape(option.label)}（{escape(option.code)}）')


def render_sample_result(sample: AppliedSample) -> str:
    workspace = escape(url_for('/workspace', paper=sample.paper_id))
    sample_url = escape(url_for('/samples', sample=sample.sample_id))
    return page('试色已实行', (
        f'<section id="sample-result" data-state="applied" data-sample="{sample.sample_id}" '
        f'data-colour="{escape(sample.colour)}" data-start="{cell_text(sample.start)}" '
        f'data-receipt="{escape(sample.receipt)}">'
        f'<p>纸样 {escape(sample.paper_id)} · 试色号 {sample.sample_id}</p>'
        f'<p>起格 {cell_text(sample.start)} · {swatch(sample.colour)}</p>'
        f'<p>回执 {escape(sample.receipt)}</p><h2>实际涂色格</h2>'
        f'{cell_list(sample.cells, "applied-cells")}</section>'
        f'<p class="navigation"><a href="{sample_url}">按试色号查回</a> · '
        f'<a href="{workspace}">返回工作台</a></p>'
    ))


def render_rejection(message: str) -> str:
    return page('无法办理', f'<p id="rejection" class="notice" data-state="rejected">{escape(message)}</p>')


def render_sample_not_found(number: int) -> str:
    return render_rejection(f'无此实涂 S-{number}。')
