"""Rendered cells of a Textual SVG screenshot: the fill and the text colour of every character cell.

Textual's ``export_screenshot`` writes one ``<rect>`` per run of equal background and one ``<text>`` per run of
equal style. This module reads those back into a grid, so a test can ask what a user sees at a cell instead of
what a CSS variable says. No import from ``src``.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass

_CELL_WIDTH = 12.2
_LINE_HEIGHT = 24.4
_FIRST_LINE_Y = 1.5
_TEXT_BASELINE_Y = 20.0  # y of the first line's text; each next line adds _LINE_HEIGHT
_CLASS_FILL = re.compile(r"\.terminal-\d+-(r\d+) \{ fill: (#[0-9a-fA-F]{6})")
_RECT = re.compile(r'<rect fill="(#[0-9a-fA-F]{6})" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="[\d.]+" shape-rendering')
_TEXT = re.compile(r'<text class="terminal-\d+-(r\d+)" x="([\d.]+)" y="([\d.]+)" textLength="[\d.]+" clip-path[^>]*>([^<]*)</text>')
_PAGE_BACKGROUND = re.compile(r'<rect fill="(#[0-9a-fA-F]{6})" stroke="rgba\(255,255,255,0\.35\)"')


@dataclass(frozen=True)
class Cell:
    """One character cell: its character, text colour and fill colour (lower-case ``#rrggbb``)."""

    char: str
    fg: str
    bg: str


def _line(y: float) -> int:
    return round((y - _FIRST_LINE_Y) / _LINE_HEIGHT)


def _column(x: float) -> int:
    return round(x / _CELL_WIDTH)


def parse_cells(svg: str) -> dict[tuple[int, int], Cell]:
    """Return ``{(line, column): Cell}`` for every cell the SVG paints: a character, or only a fill (then a space)."""
    fills = {name: color.lower() for name, color in _CLASS_FILL.findall(svg)}
    backgrounds: dict[tuple[int, int], str] = {}
    for color, x, y, width in _RECT.findall(svg):
        line = _line(float(y))
        first = _column(float(x))
        for column in range(first, first + max(1, round(float(width) / _CELL_WIDTH))):
            backgrounds[(line, column)] = color.lower()
    page = _PAGE_BACKGROUND.search(svg)
    default_bg = page.group(1).lower() if page else "#000000"
    cells = {position: Cell(" ", "#c5c8c6", color) for position, color in backgrounds.items()}
    for name, x, y, text in _TEXT.findall(svg):
        line = round((float(y) - _TEXT_BASELINE_Y) / _LINE_HEIGHT)
        first = _column(float(x))
        column = first
        for char in html.unescape(text):
            width = 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
            for offset in range(width):  # a wide character fills two cells; the second one holds no character
                position = (line, column + offset)
                cells[position] = Cell(char if offset == 0 else "", fills.get(name, "#c5c8c6"), backgrounds.get(position, default_bg))
            column += width
    return cells


def row_text(cells: dict[tuple[int, int], Cell], line: int, first: int, last: int) -> str:
    """The characters of *line* between columns *first* and *last* (inclusive); a gap reads as a space."""
    chars = (cells[(line, column)].char if (line, column) in cells else " " for column in range(first, last + 1))
    return "".join(chars).replace("\xa0", " ")
