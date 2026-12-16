"""A focused Input, Select or Checkbox is one flat colour field, and a focused Checkbox stays readable.

Only colour relations are asserted (equal, different, contrast against a weak local threshold), never colour values,
so the tests hold for every shipped theme whatever its palette.
"""

from __future__ import annotations

from collections import Counter

import pytest

from nova_widgets.theme import SHIPPED_ORDER
from tests.nova_navigator.layout.layers import LayerStore, Look
from tests.nova_navigator.themes.svg_cells import Cell
from tools._layout_layer import Region

WEAK_CONTRAST = 1.5  # local to these tests: far below any theme check threshold, only separates text from field
FRAME_GLYPHS = frozenset("▗▖▝▘▄▀▐▌")  # the half blocks of the flat "inner" border; drawn with the frame colour as text colour
SOLID_BAR_GLYPHS = frozenset("█▉▊▋▍▎▏")  # a glyph that paints a bar instead of text

BUG = pytest.mark.xfail(strict=True, reason="ACT17 bug 1/2")  # removed by the fix commit


def _luminance(colour: str) -> float:
    def channel(value: int) -> float:
        unit = value / 255
        return unit / 12.92 if unit <= 0.04045 else ((unit + 0.055) / 1.055) ** 2.4

    red, green, blue = (int(colour[index : index + 2], 16) for index in (1, 3, 5))
    return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue)


def _contrast(first: str, second: str) -> float:
    bright, dark = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (bright + 0.05) / (dark + 0.05)


def _region_cells(look: Look, region: Region) -> list[tuple[tuple[int, int], Cell]]:
    """The painted cells inside *region*, in reading order; a cell the SVG does not paint is left out."""
    positions = [(line, column) for line in range(region.y, region.y + region.height) for column in range(region.x, region.x + region.width)]
    return [(position, look.cells[position]) for position in positions if position in look.cells]


def _focused(look: Look, kind: str) -> Region:
    focused = look.layer.focused
    assert focused is not None, "nothing has the focus"
    assert focused.kind == kind, f"focus is on {focused.line()}, not on a {kind}"
    return focused


def _painted_colour(cell: Cell) -> str:
    """The colour the eye sees in *cell*: a frame glyph (half block) is drawn with its text colour, others by fill."""
    return cell.fg if cell.char in FRAME_GLYPHS else cell.bg


def _field_colours(look: Look, region: Region) -> dict[str, list[tuple[int, int]]]:
    """The painted colours of the cells of *region*, with where they occur; the text cursor cell is left out.

    The cursor is the one cell drawn with the text colour as its fill.
    """
    cells = _region_cells(look, region)
    text_colours = Counter(cell.fg for _, cell in cells if cell.char.strip() and cell.char not in FRAME_GLYPHS)
    text_colour = text_colours.most_common(1)[0][0] if text_colours else None
    found: dict[str, list[tuple[int, int]]] = {}
    for position, cell in cells:
        if cell.char not in FRAME_GLYPHS and cell.bg == text_colour:
            continue
        found.setdefault(_painted_colour(cell), []).append(position)
    return found


def _assert_one_field(look: Look, region: Region) -> None:
    fields = _field_colours(look, region)
    summary = sorted((colour, len(cells), cells[0]) for colour, cells in fields.items())
    assert len(fields) == 1, f"{region.line()} is not one flat field; (colour, cells, first cell): {summary}"


@BUG
@pytest.mark.parametrize("theme", SHIPPED_ORDER)
def test_focused_input_is_one_flat_field(layers: LayerStore, theme: str) -> None:
    look = layers.look(theme, "copy--filename-input")
    region = _focused(look, "Input")
    _assert_one_field(look, region)
    text = [cell for _, cell in _region_cells(look, region) if cell.char.strip()]
    assert text, "the input shows no text"
    assert all(cell.fg != cell.bg for cell in text), "input text has the colour of its field"


@BUG
@pytest.mark.parametrize("theme", SHIPPED_ORDER)
def test_focused_select_is_one_flat_field(layers: LayerStore, theme: str) -> None:
    look = layers.look(theme, "settings--select")
    region = _focused(look, "Select")
    _assert_one_field(look, region)


def _checkbox(layers: LayerStore, theme: str, state_name: str) -> tuple[Look, Region, Region]:
    look = layers.look(theme, state_name)
    region = _focused(look, "Checkbox")
    reference = layers.look(theme, "copy--none").layer
    unfocused = next(r for r in reference.regions if (r.kind, r.widget_id) == (region.kind, region.widget_id))
    return look, region, unfocused


CHECKBOX_STATES = ["copy--follow-links", "copy--stable-symlinks"]


@pytest.mark.parametrize("state_name", CHECKBOX_STATES)
@BUG
@pytest.mark.parametrize("theme", SHIPPED_ORDER)
def test_focused_checkbox_keeps_one_row(layers: LayerStore, theme: str, state_name: str) -> None:
    _, region, unfocused = _checkbox(layers, theme, state_name)
    assert region.height == 1, f"focused checkbox is {region.height} rows high: {region.line()}"
    assert region.y == unfocused.y, f"focus moves the checkbox from y={unfocused.y} to y={region.y}"


@pytest.mark.parametrize("state_name", CHECKBOX_STATES)
@BUG
@pytest.mark.parametrize("theme", SHIPPED_ORDER)
def test_focused_checkbox_is_readable(layers: LayerStore, theme: str, state_name: str) -> None:
    look, region, _ = _checkbox(layers, theme, state_name)
    marked = [cell for _, cell in _region_cells(look, region) if cell.char.strip() and cell.char not in FRAME_GLYPHS]
    assert marked, f"no box or label is drawn in {region.line()}"
    unreadable = [cell for cell in marked if cell.fg == cell.bg or _contrast(cell.fg, cell.bg) <= WEAK_CONTRAST]
    assert not unreadable, f"{len(unreadable)} of {len(marked)} cells unreadable, e.g. {unreadable[0]}"


@pytest.mark.parametrize("state_name", CHECKBOX_STATES)
@BUG
@pytest.mark.parametrize("theme", SHIPPED_ORDER)
def test_focused_checkbox_has_no_solid_bar(layers: LayerStore, theme: str, state_name: str) -> None:
    look, region, _ = _checkbox(layers, theme, state_name)
    cells = _region_cells(look, region)
    frame = [cell for _, cell in cells if cell.char in FRAME_GLYPHS]
    bars = [cell for _, cell in cells if cell.char in SOLID_BAR_GLYPHS]
    assert not frame, f"checkbox row holds a frame glyph: {frame[0]}"
    assert not bars, f"checkbox row holds a solid-bar glyph: {bars[0]}"
