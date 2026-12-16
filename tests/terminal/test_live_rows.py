"""Tests for the live-row conversion and the dirty-row live cache (ACT3 A3/A4)."""

from __future__ import annotations

from collections.abc import Mapping

import pyte
import pytest
from pyte.screens import Char
from rich.style import Style
from rich.text import Span, Text
from textual.geometry import Offset
from textual.selection import Selection
from textual.strip import Strip

from nova_navigator.terminal.terminal import Terminal, TerminalPyteScreen
from tests._utils.terminal_workloads import fullscreen, plain, sgr, unicode
from tests.terminal.test_terminal import TerminalTestApp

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


FILL = "".join(f"row {n:02d} {'abc' * 10}\r\n" for n in range(50))
FILL_SGR = sgr(50)

TARGETED: dict[str, list[str]] = {
    "combining_at_x0": ["x" * COLS + "\r\n", "́"],
    "scroll_region": [FILL, f"{ESC}[5;15r{ESC}[15;1H", "a\r\nb\r\nc\r\n", f"{ESC}[5;1H{ESC}M{ESC}M", f"{ESC}D{ESC}D{ESC}D", f"{ESC}[r"],
    "insert_delete": [FILL, f"{ESC}[10;1H{ESC}[3L", f"{ESC}[2M", f"{ESC}[12;5H{ESC}[4@", f"{ESC}[3P", f"{ESC}[6X"],
    "insert_mode": [FILL, f"{ESC}[4h{ESC}[3;3HINSERTED{ESC}[4l"],
    "erase_display": [FILL, f"{ESC}[20;10H{ESC}[0J", f"{ESC}[10;10H{ESC}[1J", f"{ESC}[2J", FILL, f"{ESC}[3J"],
    "erase_line": [FILL, f"{ESC}[5;5H{ESC}[0K", f"{ESC}[6;5H{ESC}[1K", f"{ESC}[7;5H{ESC}[2K"],
    "screen_reverse": [FILL, f"{ESC}[?5h", "x", f"{ESC}[?5l"],
    "alignment": [FILL, f"{ESC}#8"],
    "reset": [FILL_SGR, f"{ESC}c", "after reset"],
    "partial_sgr": [FILL_SGR, f"{ESC}[3;3H{ESC}[1;31mX{ESC}[0m"],
    "wide_last_column": [f"{ESC}[1;{COLS}H中", "x"],
    "cursor_only": [FILL, f"{ESC}[5;10H", f"{ESC}[6;1H"],
}


def _random_chunks(data: str, seed: int) -> list[str]:
    """Split ``data`` at random points (1..4096 chars) with a fixed seed."""
    state = seed
    chunks: list[str] = []
    position = 0
    while position < len(data):
        state = (state * 1103515245 + 12345) % 2**31
        size = 1 + state % 4096
        chunks.append(data[position : position + size])
        position += size
    return chunks


@pytest.mark.parametrize("scrollback", [1000, 0])
@pytest.mark.parametrize("name", list(WORKLOADS))
def test_dirty_rebuild_equals_full_conversion_on_workloads(name: str, scrollback: int) -> None:
    terminal = _terminal(scrollback=scrollback)
    for chunk in _random_chunks(WORKLOADS[name], seed=3):
        terminal._process_stdout(chunk)
        assert _displayed(terminal) == _reference_live(terminal)


@pytest.mark.parametrize("name", list(TARGETED))
def test_dirty_rebuild_equals_full_conversion_on_targeted_sequences(name: str) -> None:
    terminal = _terminal()
    for chunk in TARGETED[name]:
        terminal._process_stdout(chunk)
        assert _displayed(terminal) == _reference_live(terminal), chunk


@pytest.mark.parametrize(("lines", "columns"), [(ROWS + 5, COLS), (ROWS - 7, COLS), (ROWS, COLS - 20), (ROWS, COLS + 9)])
def test_dirty_rebuild_after_resize(lines: int, columns: int) -> None:
    terminal = _terminal()
    terminal._process_stdout(FILL_SGR)
    terminal._screen.resize(lines, columns)
    terminal._rebuild_display()
    assert _displayed(terminal) == _reference_live(terminal)
    terminal._process_stdout("more\r\n")
    assert _displayed(terminal) == _reference_live(terminal)


def test_dirty_rebuild_after_screen_replacement() -> None:
    terminal = _terminal()
    terminal._process_stdout(FILL_SGR)
    # What respawn does to the screen (T:1313-1320), without a backend.
    terminal._screen = TerminalPyteScreen(COLS, ROWS, on_scroll_off=terminal._on_history_line)
    terminal._stream = pyte.Stream(terminal._screen)
    terminal._process_stdout("fresh")
    assert _displayed(terminal) == _reference_live(terminal)


def test_only_dirty_rows_are_converted(monkeypatch: pytest.MonkeyPatch) -> None:
    terminal = _terminal()
    terminal._process_stdout(FILL)
    converted: list[int] = []
    original = terminal._live_row_text

    def _spy(line: Mapping[int, Char], columns: int) -> Text:
        converted.append(columns)
        return original(line, columns)

    monkeypatch.setattr(terminal, "_live_row_text", _spy)
    terminal._process_stdout(f"{ESC}[5;10Hab")
    assert len(converted) == 1
    assert _displayed(terminal) == _reference_live(terminal)


@pytest.mark.asyncio
async def test_rendering_does_not_mutate_cached_rows() -> None:
    terminal = Terminal("/bin/sh", scrollback_lines=1000)
    app = TerminalTestApp(terminal)
    async with app.run_test() as pilot:
        await pilot.pause()
        terminal._process_stdout(sgr(60))
        before = _displayed(terminal)
        for _ in range(2):
            for y in range(terminal.size.height):
                terminal.render_line(y)
        assert _displayed(terminal) == before == _reference_live(terminal)
        terminal._process_stdout("x")
        assert _displayed(terminal) == _reference_live(terminal)


def _segments(strip: Strip) -> list[tuple[str, Style | None, object]]:
    """Return the comparable segments of a strip: text, style and control."""
    return [(segment.text, segment.style, segment.control) for segment in strip]


@pytest.mark.asyncio
@pytest.mark.parametrize("name", list(WORKLOADS))
async def test_direct_live_strips_equal_text_rendering(name: str) -> None:
    terminal = Terminal("/bin/sh", scrollback_lines=1000)
    app = TerminalTestApp(terminal)
    async with app.run_test() as pilot:
        await pilot.pause()
        terminal._process_stdout(WORKLOADS[name])
        history_len = len(terminal._history)
        for live_y in range(len(terminal._display.lines)):
            row = history_len + live_y
            new = terminal._live_row_strip(live_y, row, direct=True)
            old = terminal._live_row_strip(live_y, row, direct=False)
            assert _segments(new) == _segments(old), live_y
            assert new.cell_length == old.cell_length


@pytest.mark.asyncio
async def test_cursor_and_selection_rows_keep_the_text_path(monkeypatch: pytest.MonkeyPatch) -> None:
    terminal = Terminal("/bin/sh", scrollback_lines=1000)
    app = TerminalTestApp(terminal)
    async with app.run_test() as pilot:
        await pilot.pause()
        terminal._process_stdout(sgr(60))
        history_len = len(terminal._history)
        cursor_y = terminal._display.cursor_y
        other_y = (cursor_y + 3) % len(terminal._display.lines)
        expected_cursor = _segments(terminal._live_row_strip(cursor_y, history_len + cursor_y, direct=False))
        terminal.screen.selections[terminal] = Selection(Offset(2, history_len + other_y), Offset(9, history_len + other_y))
        terminal._display.selection = terminal.screen.selections[terminal]
        terminal._display.selection_style = terminal.screen.get_component_rich_style("screen--selection")
        expected_selected = _segments(terminal._live_row_strip(other_y, history_len + other_y, direct=False))

        def _fail(_text: Text) -> Strip:
            raise AssertionError("direct path used")

        monkeypatch.setattr(terminal, "_strip_from_spans", _fail)
        y_cursor = history_len + cursor_y - int(terminal.scroll_offset.y)
        y_selected = history_len + other_y - int(terminal.scroll_offset.y)
        assert _segments(terminal.render_line(y_cursor)) == expected_cursor
        assert _segments(terminal.render_line(y_selected)) == expected_selected
        assert any(style is not None and style.reverse is True for _, style, _ in expected_cursor)
