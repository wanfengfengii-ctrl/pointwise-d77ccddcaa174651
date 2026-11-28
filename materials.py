"""Shared helpers for the JSON files exchanged between workshop and press."""
import json

from colour.palette import get_colour
from paper.grid import Cell


class DocumentError(ValueError):
    """A document is malformed or does not belong to this exchange."""


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def require_text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise DocumentError(f'{field} 必须是非空可显示文本。')
    return value


def require_int(value: object, field: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise DocumentError(f'{field} 必须是不小于 {minimum} 的整数。')
    return value


def cell_value(value: object, field: str = '格坐标') -> Cell:
    if (not isinstance(value, (list, tuple)) or len(value) != 2
            or type(value[0]) is not int or type(value[1]) is not int
            or value[0] < 1 or value[1] < 1):
        raise DocumentError(f'{field} 必须写成 [行,列] 两个正整数。')
    return value[0], value[1]


def cell_text(cell: Cell) -> str:
    return f'{cell[0]},{cell[1]}'


def cells_value(value: object, field: str, *, allow_empty: bool = True) -> tuple[Cell, ...]:
    if not isinstance(value, list):
        raise DocumentError(f'{field} 必须是数组。')
    cells = tuple(cell_value(item, field) for item in value)
    if len(set(cells)) != len(cells):
        raise DocumentError(f'{field} 不可重复。')
    if not allow_empty and not cells:
        raise DocumentError(f'{field} 不可为空。')
    return tuple(sorted(cells))


def colour_value(value: object) -> str:
    code = require_text(value, '色号')
    get_colour(code)
    return code


def origin_value(value: object) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) != {'sample', 'receipt'}:
        raise DocumentError('origin 必须只含 sample 和 receipt。')
    return {'sample': require_text(value['sample'], 'origin.sample'),
            'receipt': require_text(value['receipt'], 'origin.receipt')}


def cell_record(value: object) -> dict:
    if not isinstance(value, dict) or set(value) != {'cell', 'colour', 'origin'}:
        raise DocumentError('逐格材料必须只含 cell、colour 和 origin。')
    return {
        'cell': list(cell_value(value['cell'])),
        'colour': colour_value(value['colour']),
        'origin': origin_value(value['origin']),
    }


def cell_records(value: object, field: str, *, allow_empty: bool = False) -> tuple[dict, ...]:
    if not isinstance(value, list):
        raise DocumentError(f'{field} 必须是数组。')
    records = tuple(cell_record(item) for item in value)
    coordinates = tuple(tuple(record['cell']) for record in records)
    if len(set(coordinates)) != len(coordinates):
        raise DocumentError(f'{field} 的格不可重复。')
    if not allow_empty and not records:
        raise DocumentError(f'{field} 不可为空。')
    return tuple(sorted(records, key=lambda record: tuple(record['cell'])))


def proof_number(proof_id: object) -> int:
    text = require_text(proof_id, '清样号')
    if not text.startswith('Q-'):
        raise DocumentError('清样号须以 Q- 开头。')
    digits = text[2:]
    if not digits.isascii() or not digits.isdecimal():
        raise DocumentError('清样号须以 Q- 开头并接十进制数字。')
    return int(digits)


def proof_id_of(number: int) -> str:
    return f'Q-{number}'


def unique_paintable(value: object) -> tuple[Cell, ...]:
    return cells_value(value, 'paintable')
