"""Where each colour role of a theme is drawn in the rendered views, and how to read it back (DEC-69.3).

``ROLE_CELLS`` maps a role id to a :class:`Cell` locator: the view that shows the role and a function that finds the
character cell in that view's grid. :func:`sample_role` returns the colour a user sees there. The cell positions follow
the fixed 120x40 sample of ``tools.theme_screenshots`` (``build_sample``, the panes, menu and dialogs it opens). No
import from ``src``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from tests.nova_navigator.themes.svg_cells import Cell, parse_cells, row_text

WIDTH = 120
LEFT_PANE = (0, 59)
RIGHT_PANE = (60, 119)
FOOTER_LINE = 39
DIALOG_BUTTON_LINE = 19  # the label row of the sample MessageBox buttons (YES focused, NO unfocused)


class Grid:
    """The cells of one rendered view with text search."""

    def __init__(self, svg: str) -> None:
        self.cells = parse_cells(svg)

    def at(self, line: int, column: int) -> Cell:
        return self.cells[(line, column)]

    def find(self, text: str, *, columns: tuple[int, int] = (0, WIDTH - 1), line: int | None = None) -> tuple[int, int]:
        """Return (line, column) of the first character of *text*, searching the lines top to bottom inside *columns*."""
        first, last = columns
        lines = range(40) if line is None else [line]
        for number in lines:
            index = row_text(self.cells, number, first, last).find(text)
            if index >= 0:
                return number, first + index
        raise LookupError(f"{text!r} not found in columns {first}..{last}")


Locator = Callable[[Grid], tuple[int, int]]


@dataclass(frozen=True)
class RoleCell:
    """The view a role is drawn in, where in it, and whether the text colour or the fill is the role's colour."""

    view: str
    locate: Locator
    part: Literal["fg", "bg"]


def _text(text: str, columns: tuple[int, int] = LEFT_PANE, line: int | None = None) -> Locator:
    return lambda grid: grid.find(text, columns=columns, line=line)


def _at(line: int, column: int) -> Locator:
    def locate(_grid: Grid) -> tuple[int, int]:
        return line, column

    return locate


def _blank(text: str, offset: int, columns: tuple[int, int] = (0, WIDTH - 1)) -> Locator:
    """The cell *offset* columns after the end of the text *text* (a blank cell of the same fill)."""

    def locate(grid: Grid) -> tuple[int, int]:
        line, column = grid.find(text, columns=columns)
        return line, column + len(text) + offset

    return locate


def _button_edge(text: str) -> Locator:
    """The left frame cell of the dialog button labelled *text*: the nearest block glyph left of its label."""

    def locate(grid: Grid) -> tuple[int, int]:
        line, column = grid.find(text, line=DIALOG_BUTTON_LINE)
        for candidate in range(column - 1, -1, -1):
            cell = grid.cells.get((line, candidate))
            if cell is not None and cell.char == "█":
                return line, candidate
        raise LookupError(f"no frame left of {text!r} on line {line}")

    return locate


def _line_start(text: str, columns: tuple[int, int]) -> Locator:
    """The first cell of the line that holds *text* (the left border of a menu row)."""

    def locate(grid: Grid) -> tuple[int, int]:
        return grid.find(text, columns=columns)[0], 0

    return locate


def _terminal_block(index: int) -> Locator:
    """The first cell of ANSI colour block *index* of the ``fg30-37`` line of the terminal view."""

    def locate(grid: Grid) -> tuple[int, int]:
        return grid.find("fg30-37")[0], 8 + 4 * index

    return locate


ROLE_CELLS: dict[str, RoleCell] = {
    "pane-bg": RoleCell("main", _at(20, 100), "bg"),  # the unfocused pane: no focus tint
    "pane-text": RoleCell("main", _text("link_to_hello"), "fg"),
    "cur-f": RoleCell("main", _text(".."), "bg"),
    "cur-f-t": RoleCell("main", _text(".."), "fg"),
    "cur-b": RoleCell("main", _text("..", RIGHT_PANE), "bg"),
    "sel": RoleCell("marked", _text("hello.py"), "bg"),
    "sel-t": RoleCell("marked", _text("hello.py"), "fg"),
    "brd-b": RoleCell("main", _at(20, 119), "fg"),
    "brd-f": RoleCell("main", _at(20, 0), "fg"),
    "hdr": RoleCell("main", _text("Name"), "fg"),
    "bar": RoleCell("main", _at(0, 100), "bg"),
    "bar-t": RoleCell("main", _text("File", (0, 20)), "fg"),
    "bar-a": RoleCell("menu-highlight", _at(0, 1), "bg"),
    "bar-a-t": RoleCell("menu-highlight", _at(0, 1), "fg"),
    "menu": RoleCell("menu-highlight", _blank("About", 3, (0, 26)), "bg"),
    "menu-t": RoleCell("menu-highlight", _text("About", (0, 26)), "fg"),
    "menu-fr": RoleCell("menu-highlight", _at(1, 0), "fg"),
    "menu-sc": RoleCell("menu-highlight", _text("Ctrl+Q", (0, 26)), "fg"),
    "menu-hl": RoleCell("menu-highlight", _blank("Theme", 6, (0, 26)), "bg"),
    "menu-hl-t": RoleCell("menu-highlight", _text("Theme", (0, 26)), "fg"),
    "menu-hl-fr": RoleCell("menu-highlight", _line_start("Theme", (0, 26)), "fg"),
    "dlg": RoleCell("dialog", _blank("Delete 2 items?", 10), "bg"),
    "dlg-fr": RoleCell("dialog", _text("╭─ Confirm"), "fg"),
    "dlg-ti": RoleCell("dialog", _text("Confirm"), "fg"),
    "in": RoleCell("input-blurred", _blank("new-folder", 8), "bg"),
    "in-t": RoleCell("input-blurred", _text("new-folder"), "fg"),
    "in-f": RoleCell("menu-input", _text("▎", (30, 90)), "fg"),
    "in-e": RoleCell("input-blurred", _text("▗", (30, 90)), "fg"),
    "in-sel": RoleCell("menu-input", _text("new-folder", (30, 90)), "bg"),
    "in-sel-t": RoleCell("menu-input", _text("new-folder", (30, 90)), "fg"),
    "in-f-bg": RoleCell("menu-input", _blank("new-folder", 8), "bg"),
    "btn-f": RoleCell("dialog", _text("Yes"), "bg"),
    "btn-f-t": RoleCell("dialog", _text("Yes"), "fg"),
    "btn-f-e": RoleCell("dialog", _button_edge("Yes"), "fg"),
    "btn-n": RoleCell("dialog", _text("No", (0, WIDTH - 1), DIALOG_BUTTON_LINE), "bg"),
    "btn-n-t": RoleCell("dialog", _text("No", (0, WIDTH - 1), DIALOG_BUTTON_LINE), "fg"),
    "btn-n-e": RoleCell("dialog", _button_edge("No"), "fg"),
    "err": RoleCell("response", _blank("Do you want to proceed", 30), "bg"),
    "err-fr": RoleCell("error", _text("╭─ Error"), "fg"),
    "errbox": RoleCell("error", _blank("The folder could not be created.", 4), "bg"),
    "errbox-t": RoleCell("error", _text("The folder"), "fg"),
    "foot": RoleCell("main", _at(39, 118), "bg"),
    "foot-t": RoleCell("main", _text("User", (0, 30), FOOTER_LINE), "fg"),
    "foot-k": RoleCell("main", _text("F2", (0, 20), FOOTER_LINE), "fg"),
    "foot-k-bg": RoleCell("main", _text("F2", (0, 20), FOOTER_LINE), "bg"),
    "ft-default": RoleCell("main", _text("link_to_hello"), "fg"),
    "ft-exe": RoleCell("main", _text("run.sh"), "fg"),
    "ft-broken": RoleCell("main", _text("broken_link"), "fg"),
    "ft-archive": RoleCell("main", _text("archive.tar.gz"), "fg"),
    "ft-text": RoleCell("main", _text("notes.txt"), "fg"),
    "ft-py": RoleCell("main", _text("hello.py"), "fg"),
    "ft-img": RoleCell("main", _text("pixel.png"), "fg"),
    "term-bg": RoleCell("terminal", _at(7, 60), "bg"),
    "term-blue": RoleCell("terminal", _terminal_block(4), "fg"),
    "term-cyan": RoleCell("terminal", _terminal_block(6), "fg"),
}

# Roles of the compare sheets that no shipped view draws as a cell of their own (their variable is shared or only
# derived), with the reason; the compare sheets import this table (evidence/act15-compare/index.md lists it).
UNRENDERED: dict[str, str] = {
    "menu-dis": "no shipped menu has a disabled item",
    "scroll": "the scrollbar thumb is not on the sample screens (its colour is derived)",
    "link": "no cell draws the secondary colour as a text link",
    "warn": "the warning colour is drawn only by the warning box, which no shipped dialog opens",
    "errc": "the error colour is drawn only by messages that no sample screen shows",
    "ok": "the success colour is drawn only by messages that no sample screen shows",
    "ft-media": "the sample directory has no audio or video file",
}


def sample_role(role: str, grids: dict[str, Grid]) -> str:
    """The colour (``#rrggbb``, upper case) a user sees for *role*, read from the grid of the role's view."""
    spec = ROLE_CELLS[role]
    cell = grids[spec.view].at(*spec.locate(grids[spec.view]))
    return (cell.fg if spec.part == "fg" else cell.bg).upper()
