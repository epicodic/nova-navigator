"""Self-tests for the frozen terminal rendering reference and the test workloads."""

from __future__ import annotations

import ast
from pathlib import Path
from types import ModuleType

import pytest
from rich.style import Style
from rich.text import Span

from tests._utils import terminal_rendering_reference as reference_module
from tests._utils import terminal_workloads as workloads_module
from tests._utils.terminal_rendering_reference import ReferenceTerminal
from tests._utils.terminal_workloads import ESC, fullscreen, plain, sgr, unicode


def _spans(terminal: ReferenceTerminal, row: int) -> list[Span]:
    return terminal.document_rows()[row].spans


def test_plain_text_row_has_default_style_span() -> None:
    terminal = ReferenceTerminal(columns=10, lines=3, scrollback=0)
    terminal.feed("abc")
    row = terminal.document_rows()[0]
    assert row.plain == "abc       "
    assert Span(0, 10, Style(color="default", bgcolor="default", bold=False, italic=False, underline=False, strike=False, reverse=False, blink=False)) in row.spans


def test_sgr_attributes_produce_expected_spans() -> None:
    terminal = ReferenceTerminal(columns=6, lines=2, scrollback=0)
    terminal.feed(f"{ESC}[1;3;4;9;7;5;31;42mX{ESC}[0mY")
    spans = _spans(terminal, 0)
    expected = Style(color="#AB4642", bgcolor="#A1B56C", bold=True, italic=True, underline=True, strike=True, reverse=True, blink=True)
    assert spans[0] == Span(0, 1, expected)
    assert spans[1].start == 1


def test_cursor_overlay_applies_reverse_on_cursor_cell() -> None:
    terminal = ReferenceTerminal(columns=5, lines=2, scrollback=0)
    terminal.feed("ab")
    rows = terminal.document_rows()
    assert rows[0].spans[-1] == Span(2, 3, "reverse")
    assert all(span.style != "reverse" for span in rows[1].spans)


def test_bright_color_falls_back_to_plain_style() -> None:
    terminal = ReferenceTerminal(columns=4, lines=2, scrollback=0)
    terminal.feed(f"{ESC}[91mX{ESC}[0m")
    assert terminal._screen.buffer[0][0].fg == "brightred"
    # A plain Style() is dropped by Text.stylize, so the bright cell carries no span of its own.
    assert [span for span in _spans(terminal, 0) if span.start == 0] == []


def test_wide_char_second_cell_is_empty() -> None:
    terminal = ReferenceTerminal(columns=6, lines=2, scrollback=0)
    terminal.feed("日本")
    row = terminal.document_rows()[0]
    assert row.plain == "日本  "
    assert len(row.plain) == terminal.ncol - 2


def test_last_column_is_styled() -> None:
    terminal = ReferenceTerminal(columns=4, lines=2, scrollback=0)
    terminal.feed(f"abc{ESC}[1mD")
    spans = _spans(terminal, 0)
    assert any(span.end == 4 and isinstance(span.style, Style) and span.style.bold for span in spans)


def test_scroll_off_feeds_bounded_history() -> None:
    terminal = ReferenceTerminal(columns=8, lines=3, scrollback=4)
    terminal.feed("".join(f"line{i}\r\n" for i in range(10)))
    assert len(terminal.history) == 4
    rows = terminal.document_rows()
    assert len(rows) == 4 + 3
    assert rows[0].plain.startswith("line4")


def test_no_history_when_scrollback_disabled() -> None:
    terminal = ReferenceTerminal(columns=8, lines=3, scrollback=0)
    terminal.feed("".join(f"line{i}\r\n" for i in range(10)))
    assert len(terminal.history) == 0
    assert len(terminal.document_rows()) == 3


def test_erase_scrollback_clears_history() -> None:
    terminal = ReferenceTerminal(columns=8, lines=3, scrollback=10)
    terminal.feed("".join(f"line{i}\r\n" for i in range(10)))
    assert len(terminal.history) > 0
    terminal.feed(f"{ESC}[3J")
    assert len(terminal.history) == 0


@pytest.mark.parametrize("module", [reference_module, workloads_module])
def test_helper_modules_do_not_import_production_code(module: ModuleType) -> None:
    assert module.__file__ is not None
    source = Path(module.__file__).read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not imported & {"nova_navigator", "tools"}


def test_workloads_are_deterministic() -> None:
    assert plain(5) == plain(5)
    assert sgr(5) == sgr(5)
    assert unicode(5) == unicode(5)
    assert fullscreen(2, 10, 40) == fullscreen(2, 10, 40)


def test_workload_shapes() -> None:
    assert plain(7).count("\r\n") == 7
    assert sgr(7).count("\r\n") == 7
    assert unicode(7).count("\r\n") == 7
    assert "\r\n" not in fullscreen(3, 10, 40)
    assert fullscreen(3, 10, 40).count(f"{ESC}[H") == 3
    assert fullscreen(1, 10, 40).count(f"{ESC}[7m") == 10


def test_workloads_render_through_reference() -> None:
    terminal = ReferenceTerminal(columns=80, lines=10, scrollback=50)
    terminal.feed(sgr(30) + unicode(30))
    rows = terminal.document_rows()
    assert len(rows) == 50 + 10
    assert all(row.cell_len >= 0 for row in rows)
