"""Parser registry.

A parser handles either *text* (lines extracted from a PDF/TXT statement) or
*rows* (a CSV / XLSX export). Each parser scores how likely it is to understand
an input; the highest score wins.
"""

from __future__ import annotations

from typing import Callable

from ..model import Statement

TextParser = Callable[[str], Statement]
RowsParser = Callable[[list[list[str]]], Statement]

_TEXT: dict[str, tuple[Callable[[str], float], TextParser]] = {}
_ROWS: dict[str, tuple[Callable[[list[list[str]]], float], RowsParser]] = {}
DESCRIPTIONS: dict[str, str] = {}


def text_parser(name: str, detect: Callable[[str], float], description: str = ""):
    def deco(fn: TextParser) -> TextParser:
        _TEXT[name] = (detect, fn)
        DESCRIPTIONS.setdefault(name, description)
        return fn
    return deco


def rows_parser(name: str, detect: Callable[[list[list[str]]], float], description: str = ""):
    def deco(fn: RowsParser) -> RowsParser:
        _ROWS[name] = (detect, fn)
        DESCRIPTIONS.setdefault(name, description)
        return fn
    return deco


def pick(registry: dict, data, bank: str | None):
    if bank:
        if bank not in registry:
            raise ValueError(f"no parser named {bank!r} for this kind of file; "
                             f"available: {', '.join(sorted(registry))}")
        return bank, registry[bank][1]
    scored = sorted(((det(data), name) for name, (det, _) in registry.items()), reverse=True)
    return scored[0][1], registry[scored[0][1]][1]


def parse_text(text: str, bank: str | None = None) -> Statement:
    _, fn = pick(_TEXT, text, bank)
    return fn(text)


def parse_rows(rows: list[list[str]], bank: str | None = None) -> Statement:
    _, fn = pick(_ROWS, rows, bank)
    return fn(rows)


def available() -> dict[str, list[str]]:
    return {"pdf/text": sorted(_TEXT), "csv/xlsx": sorted(_ROWS)}
