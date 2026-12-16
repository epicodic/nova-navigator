"""Tests for the character-layer extractor shared by the layout tests and the golden dump (tools._layout_layer)."""

from __future__ import annotations

from tools._layout_layer import Layer, Region, dump, parse_chars, rows_from_svg


def _text(x: float, y: float, text: str) -> str:
    return f'<text class="terminal-1-r1" x="{x}" y="{y}" textLength="10" clip-path="url(#c)">{text}</text>'


def test_parse_chars_reads_each_cell_of_a_run() -> None:
    svg = _text(12.2 * 2, 20.0 + 24.4, "ab&amp;c")
    assert parse_chars(svg) == {(1, 2): "a", (1, 3): "b", (1, 4): "&", (1, 5): "c"}


def test_parse_chars_gives_a_wide_character_two_cells() -> None:
    chars = parse_chars(_text(0.0, 20.0, "中x"))
    assert chars == {(0, 0): "中", (0, 1): "", (0, 2): "x"}


def test_rows_from_svg_fills_gaps_and_drops_trailing_spaces() -> None:
    rows = rows_from_svg(_text(0.0, 20.0, "hi"), height=2, width=5)
    assert rows == ("hi", "")


def test_dump_lists_rows_regions_and_focus() -> None:
    layer = Layer(
        rows=("ok",),
        regions=(Region("Input", "name", "dialog-field", 1, 0, 20, 3),),
        focused=Region("Input", "name", "dialog-field", 1, 0, 20, 3),
    )
    assert dump(layer) == ("# rows\n00|ok\n# regions\nInput id=name classes=dialog-field x=1 y=0 w=20 h=3\n# focused\nInput id=name classes=dialog-field x=1 y=0 w=20 h=3\n")
