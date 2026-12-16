"""Tests for the compact scrollback store: style cache, compact rows and on-demand Text."""

from __future__ import annotations

from collections.abc import Mapping

import pytest
from pyte.screens import Char
from rich.style import Style
from textual.geometry import Offset
from textual.selection import Selection

from nova_navigator.terminal import terminal as terminal_module
from nova_navigator.terminal.terminal import Terminal, _ScrollbackRow
from tests._utils.terminal_workloads import fullscreen, plain, sgr, unicode

COLS = 118
ROWS = 40
ESC = "\x1b"


def _fed_terminal(data: str, *, scrollback: int = 0) -> Terminal:
    """Return an unmounted terminal at COLS x ROWS that has parsed ``data``."""
    terminal = Terminal("/bin/sh", scrollback_lines=scrollback)
    terminal._screen.resize(ROWS, COLS)
    terminal._feed_stdout(data)
    return terminal


def _rows(terminal: Terminal) -> list[Mapping[int, Char]]:
    """Return the live pyte rows of ``terminal``."""
    return [terminal._screen.buffer[y] for y in range(terminal._screen.lines)]


@pytest.mark.parametrize(
    "char",
    [
        Char("a"),
        Char(
            "b",
            fg="red",
            bg="blue",
            bold=True,
            italics=True,
            underscore=True,
            strikethrough=True,
            reverse=True,
            blink=True,
        ),
    ],
)
def test_style_key_getter_matches_char_style_key(char: Char) -> None:
    assert terminal_module._STYLE_KEY_OF(char) == Terminal("/bin/sh")._char_style_key(char)


def test_style_for_key_is_cached_per_key() -> None:
    terminal = Terminal("/bin/sh")
    key = terminal._char_style_key(Char("a", fg="red", bold=True))
    assert terminal._style_for_key(key) is terminal._style_for_key(key)
    assert terminal.char_rich_style(Char("z", fg="red", bold=True)) is terminal._style_for_key(key)


def test_unparseable_colour_falls_back_to_null_style() -> None:
    terminal = _fed_terminal(f"{ESC}[91mX")
    key = terminal._char_style_key(_rows(terminal)[0][0])
    assert terminal._style_for_key(key) == Style()


def test_style_tables_reset_when_limit_reached(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_STYLE_TABLE_LIMIT", 2)
    terminal = Terminal("/bin/sh")
    keys = [
        ("default", "default", False, False, False, False, False, False),
        ("default", "default", True, False, False, False, False, False),
        ("default", "default", False, True, False, False, False, False),
    ]
    for key in keys:
        terminal._style_for_key(key)
    assert len(terminal._styles) <= 2
    assert keys[2] in terminal._styles


TARGETED: dict[str, str] = {
    "attributes": f"{ESC}[1;3;4;9;7;5;31;42mall{ESC}[0m plain",
    "bright-fallback": f"{ESC}[91mfg{ESC}[0m {ESC}[101mbg{ESC}[0m",
    "256-and-truecolor": f"{ESC}[38;5;196mI{ESC}[48;2;10;20;30mT{ESC}[0m",
    "wide-cjk-emoji": f"ab日本語{ESC}[32m😀x{ESC}[0m",
    "combining": f"é{ESC}[33mé{ESC}[0m",
    "last-column": "x" * (COLS - 1) + f"{ESC}[31mZ{ESC}[0m",
    "reverse-mode": f"{ESC}[?5hinverted screen",
    "empty": "",
}

WORKLOADS: dict[str, str] = {
    "plain": plain(60),
    "sgr": sgr(60),
    "unicode": unicode(60),
    "fullscreen": fullscreen(2, ROWS, COLS),
}


def _assert_same_text(terminal: Terminal, line: Mapping[int, Char]) -> None:
    """Assert the compact round trip equals ``_row_to_text`` exactly (plain and span list by value)."""
    expected = terminal._row_to_text(line, COLS)
    row = terminal._compact_row(line, COLS)
    built = terminal._scrollback_text(row)
    assert built.plain == expected.plain
    assert built.spans == expected.spans
    assert str(row) == row.plain == expected.plain


@pytest.mark.parametrize("data", list(WORKLOADS.values()) + list(TARGETED.values()), ids=list(WORKLOADS) + list(TARGETED))
def test_compact_row_rebuilds_the_exact_text(data: str) -> None:
    terminal = _fed_terminal(data)
    for line in _rows(terminal):
        _assert_same_text(terminal, line)


def test_equal_style_keys_are_shared_between_rows() -> None:
    terminal = _fed_terminal(sgr(10))
    rows = [terminal._compact_row(line, COLS) for line in _rows(terminal)[:10]]
    first_seen: dict[object, object] = {}
    for row in rows:
        for key in row.runs[2::3]:
            assert first_seen.setdefault(key, key) is key


def test_rows_render_equal_across_style_table_reset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_STYLE_TABLE_LIMIT", 2)
    terminal = _fed_terminal(sgr(10))
    lines = _rows(terminal)[:10]
    rows = [terminal._compact_row(line, COLS) for line in lines]
    assert len(terminal._style_keys) <= 2
    # The first row's key was evicted by a reset, so the table no longer holds it.
    assert rows[0].runs[2] not in terminal._style_keys
    for line, row in zip(lines, rows, strict=True):
        expected = terminal._row_to_text(line, COLS)
        built = terminal._scrollback_text(row)
        assert (built.plain, built.spans) == (expected.plain, expected.spans)


def test_compact_row_holds_no_rich_objects() -> None:
    terminal = _fed_terminal(sgr(1))
    row = terminal._compact_row(_rows(terminal)[0], COLS)
    assert isinstance(row, _ScrollbackRow)
    assert all(isinstance(item, int | tuple) for item in row.runs)


def test_scrolled_off_rows_are_stored_compact() -> None:
    terminal = _fed_terminal(sgr(ROWS + 10), scrollback=100)
    assert len(terminal._history) >= 10
    assert all(isinstance(item, _ScrollbackRow) for item in terminal._history)


def test_no_scrollback_stores_nothing() -> None:
    terminal = _fed_terminal(sgr(ROWS + 10))
    assert len(terminal._history) == 0
    assert not terminal._style_keys


def test_ed3_clears_scrollback_and_style_tables() -> None:
    terminal = _fed_terminal(sgr(ROWS + 10), scrollback=100)
    terminal._render_history_row(0, None, None)
    assert terminal._style_keys
    assert terminal._styles
    terminal._feed_stdout(f"{ESC}[3J")
    assert len(terminal._history) == 0
    assert not terminal._style_keys
    assert not terminal._styles


def test_selection_highlights_a_compact_row_without_changing_it() -> None:
    terminal = _fed_terminal(sgr(ROWS + 10), scrollback=100)
    highlight = Style(reverse=True)
    unselected = terminal._render_history_row(0, None, None)
    selected = terminal._render_history_row(0, Selection(Offset(0, 0), Offset(5, 0)), highlight)
    assert selected.plain == unselected.plain
    assert selected.spans[:-1] == unselected.spans
    assert selected.spans[-1].style == highlight
    assert terminal._render_history_row(0, None, None).spans == unselected.spans


def _cells(line: Mapping[int, Char]) -> list[Char]:
    """Return the COLS cells of ``line`` in column order."""
    return [line[x] for x in range(COLS)]


def _padded(cells: list[Char]) -> dict[int, Char]:
    """Return a row mapping of ``cells`` padded with default blanks to COLS."""
    return dict(enumerate(cells + [Char(" ")] * (COLS - len(cells))))


EDGE_ROWS: dict[str, dict[int, Char]] = {
    "control_codes": _padded([Char("a"), Char("\x07"), Char("\x08"), Char("\r"), Char("\x0b"), Char("\x0c"), Char("b", fg="red")]),
    "wide_with_stub": _padded([Char("中", fg="red"), Char("", fg="red"), Char("x")]),
    "wide_in_last_column": dict(enumerate([Char(" ")] * (COLS - 1) + [Char("中", bold=True)])),
    "combining": _padded([Char("é"), Char("x", bold=True)]),
    "stub_and_combining_cancel_out": _padded([Char("中"), Char(""), Char("é")]),
    "reverse_default": _padded([Char(" ", reverse=True)] * 5),
    "null_style": _padded([Char("z", fg="brightred")]),
}


@pytest.mark.parametrize("data", list(WORKLOADS.values()) + list(TARGETED.values()), ids=list(WORKLOADS) + list(TARGETED))
def test_compact_row_fast_path_equals_general_path(data: str) -> None:
    terminal = _fed_terminal(data)
    for line in _rows(terminal):
        assert terminal._compact_row(line, COLS) == terminal._compact_cells(_cells(line), COLS)


@pytest.mark.parametrize("name", list(EDGE_ROWS))
def test_compact_row_paths_agree_on_edge_rows(name: str) -> None:
    terminal = Terminal("/bin/sh")
    line = EDGE_ROWS[name]
    assert terminal._compact_row(line, COLS) == terminal._compact_cells(_cells(line), COLS)
    _assert_same_text(terminal, line)


def test_clean_single_width_rows_take_the_fast_path(monkeypatch: pytest.MonkeyPatch) -> None:
    terminal = _fed_terminal(sgr(20))
    general_calls: list[int] = []
    original = terminal._compact_cells

    def _spy(cells: list[Char], columns: int) -> _ScrollbackRow:
        general_calls.append(columns)
        return original(cells, columns)

    monkeypatch.setattr(terminal, "_compact_cells", _spy)
    for line in _rows(terminal):
        terminal._compact_row(line, COLS)
    assert general_calls == []
