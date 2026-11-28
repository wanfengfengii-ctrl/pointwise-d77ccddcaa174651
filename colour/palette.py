from dataclasses import dataclass


@dataclass(frozen=True)
class ColourOption:
    code: str
    label: str
    swatch: str


class UnknownColour(ValueError):
    pass


_COLOURS = (
    ColourOption('blue', '靛蓝', '#30588a'),
    ColourOption('red', '朱红', '#a53b30'),
    ColourOption('yellow', '姜黄', '#d3a032'),
)
_BY_CODE = {colour.code: colour for colour in _COLOURS}


def list_colours() -> tuple[ColourOption, ...]:
    return _COLOURS


def get_colour(code: str) -> ColourOption:
    try:
        return _BY_CODE[code]
    except KeyError:
        raise UnknownColour(f'未知色号 {code}。') from None
