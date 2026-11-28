from dataclasses import replace
from http import HTTPStatus
import sqlite3

from colour.apply import RangeChanged, confirm_sample
from desk.preview_page import consume_preview, read_preview, render_preview, save_preview
from desk.result_page import render_sample_result
from paper.records import transaction


def handle_confirmation(database: sqlite3.Connection, preview_no: int) -> tuple[int, str]:
    with transaction(database, write=True):
        decision = read_preview(database, preview_no)
        result = confirm_sample(database, decision.paper_id, decision.start,
                                decision.colour, decision.cells)
        if isinstance(result, RangeChanged):
            replacement = save_preview(database, replace(decision, number=None, cells=result.cells))
        else:
            consume_preview(database, preview_no)

    if isinstance(result, RangeChanged):
        return HTTPStatus.CONFLICT, render_preview(replacement, changed=True)
    return HTTPStatus.CREATED, render_sample_result(result)
