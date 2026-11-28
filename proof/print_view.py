from html import escape

from desk.result_page import cell_list, cell_text, page, render_rejection, swatch, url_for
from proof.archive import IssuedProof


def render_print_proof(proof: IssuedProof) -> str:
    workspace = escape(url_for('/workspace', paper=proof.paper_id))
    original = escape(url_for('/proofs', proof=proof.proof_id))
    rows = []
    for entry in proof.colours:
        coordinate = cell_text(entry.cell)
        rows.append(f'<tr data-cell="{coordinate}" data-colour="{escape(entry.colour)}">'
                    f'<td>{coordinate}</td><td>{swatch(entry.colour)}</td></tr>')
    painted = {entry.cell for entry in proof.colours}
    blank = tuple(cell for cell in proof.paintable if cell not in painted)
    origins = []
    for item in proof.origins:
        sample_url = escape(url_for('/samples', sample=item.sample_id))
        origins.append(
            f'<li data-origin="{item.sample_id}" data-order="{item.order}" '
            f'data-colour="{escape(item.colour)}" data-receipt="{escape(item.receipt)}">'
            f'<a href="{sample_url}">{item.sample_id}</a> · 回执 {escape(item.receipt)} · '
            f'起格 {cell_text(item.start)} · {swatch(item.colour)}'
            f'{cell_list(item.cells, "origin-" + item.sample_id + "-cells")}</li>'
        )
    blank_text = cell_list(blank, 'blank-cells') if blank else '<p id="blank-cells">无留白。</p>'
    return page(f'清样 {proof.proof_id}', (
        f'<section id="proof-result" data-proof="{proof.proof_id}" data-paper="{escape(proof.paper_id)}">'
        f'<p>纸样 {escape(proof.paper_id)}</p><h2>最终格色</h2>'
        '<table id="proof-colours"><thead><tr><th scope="col">格（行,列）</th>'
        f'<th scope="col">色号</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
        f'<h2>留白格</h2>{blank_text}<h2>实涂出处（按应用序）</h2>'
        f'<ol id="proof-origins">{"".join(origins)}</ol></section>'
        f'<p class="navigation"><a href="{original}">按清样号复领</a> · '
        f'<a href="{workspace}">返回工作台</a></p>'
    ))


def render_proof_not_found(number: int) -> str:
    return render_rejection(f'无此清样 Q-{number}。')
