"""Tests for the live-row conversion and the dirty-row live cache (ACT3 A3/A4)."""

from __future__ import annotations

from collections.abc import Mapping

import pytest
from pyte.screens import Char
from rich.text import Span, Text

from nova_navigator.terminal.terminal import Terminal
from tests._utils.terminal_workloads import fullscreen, plain, sgr, unicode

COLS = 118
ROWS = 40
ESC = "\x1b"

WORKLOADS: dict[str, str] = {
    "plain": plain(300),
    "sgr": sgr(300),
    "unicode": unicode(300),
    "fullscreen": fullscreen(10, ROWS, COLS),
}


def _terminal(*, scrollback: int = 1000) -> Terminal:
    """Return an unmounted terminal at COLS x ROWS."""
    terminal = Terminal("/bin/sh", scrollback_lines=scrollback)
    terminal._screen.resize(ROWS, COLS)
    return terminal


def _key(text: Text) -> tuple[str, list[Span]]:
    """Return the comparable value of a row: its text and its spans."""
    return text.plain, list(text.spans)


def _reference_live(terminal: Terminal) -> list[tuple[str, list[Span]]]:
    """Convert every live row with the reference conversion ``_row_to_text``."""
    screen = terminal._screen
    return [_key(terminal._row_to_text(screen.buffer[y], screen.columns)) for y in range(screen.lines)]


def _displayed(terminal: Terminal) -> list[tuple[str, list[Span]]]:
    """Return the rows the display currently holds."""
    return [_key(text) for text in terminal._display.lines]


def _rows(terminal: Terminal) -> list[Mapping[int, Char]]:
    """Return the live pyte rows of ``terminal``."""
    return [terminal._screen.buffer[y] for y in range(terminal._screen.lines)]


@pytest.mark.parametrize("name", list(WORKLOADS))
def test_live_row_text_equals_reference_conversion(name: str) -> None:
    terminal = _terminal()
    terminal._feed_stdout(WORKLOADS[name])
    for line in _rows(terminal):
        assert _key(terminal._live_row_text(line, COLS)) == _key(terminal._row_to_text(line, COLS))


@pytest.mark.parametrize("name", list(WORKLOADS))
def test_rebuild_display_equals_reference_conversion(name: str) -> None:
    terminal = _terminal()
    terminal._process_stdout(WORKLOADS[name])
    assert _displayed(terminal) == _reference_live(terminal)
