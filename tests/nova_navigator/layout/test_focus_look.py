"""A focused Input, Select or Checkbox keeps its place and size and draws no bright frame.

The target is the drawing of commit 732fa39: a focused Input is one field (its frame differs from the interior only
by the focus tint), a focused Checkbox stays one row with box and label drawn, a focused Select keeps its
``tall`` border.
Only colour relations are asserted (contrast ratios against test-local tolerances), never colour values, so the tests
hold for every shipped theme whatever its palette. The tolerances are not theme-check thresholds.
"""

from __future__ import annotations

from collections import Counter

import pytest

from nova_widgets.theme import SHIPPED_ORDER
from nova_widgets.theme.wcag import contrast_ratio
from tests.nova_navigator.layout.layers import LayerStore, Look, sentence
from tests.nova_navigator.themes.svg_cells import Cell
from tools._layout_layer import Region

FIELD_TOLERANCE = 1.15  # test-local: a frame this close to the interior reads as one field (732fa39: about 1.03)
READABLE = 3.0  # test-local: label text against its row fill
# The half blocks of the flat "inner" border; drawn with the frame colour as text colour.
FRAME_GLYPHS = frozenset("▗▖▝▘▄▀▐▌")
TALL_GLYPH = "▊"  # the left edge of the "tall" border
FOCUS_EDGE_REASON = sentence(
    "the focus edge colour of the original theme differs from its fill, and the theme keeps it;",
    "reported, not fixed",
)
# Themes whose original focus edge differs from the fill: the flat-input check is expected to fail for them.
FOCUS_EDGE_XFAIL = frozenset({"breeze-dark", "breeze-classic", "oxygen", "oxygen-dark"})
_XFAIL_EDGE = pytest.mark.xfail(strict=True, reason=FOCUS_EDGE_REASON)


def _input_theme(theme: str) -> object:
    """The parameter of *theme* for the flat-input check, expected to fail for the themes with their own ring."""
    return pytest.param(theme, marks=_XFAIL_EDGE) if theme in FOCUS_EDGE_XFAIL else theme


INPUT_THEMES = [_input_theme(theme) for theme in SHIPPED_ORDER]


def _rgb(colour: str) -> tuple[int, int, int]:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def _contrast(first: str, second: str) -> float:
    return contrast_ratio(_rgb(first), _rgb(second))


def _region_cells(look: Look, region: Region) -> list[tuple[tuple[int, int], Cell]]:
    """The painted cells inside *region*, in reading order; a cell the SVG does not paint is left out."""
    lines = range(region.y, region.y + region.height)
    columns = range(region.x, region.x + region.width)
    positions = [(line, column) for line in lines for column in columns]
    return [(position, look.cells[position]) for position in positions if position in look.cells]


def _focused(look: Look, kind: str) -> Region:
    focused = look.layer.focused
    assert focused is not None, "nothing has the focus"
    assert focused.kind == kind, f"focus is on {focused.line()}, not on a {kind}"
    return focused


def _unfocused(layers: LayerStore, theme: str, region: Region) -> Region:
    reference = layers.look(theme, "copy--none" if region.kind != "Select" else "settings--none").layer
    wanted = (region.kind, region.widget_id, region.classes)
    return next(r for r in reference.regions if (r.kind, r.widget_id, r.classes) == wanted)


def _assert_same_place(region: Region, unfocused: Region) -> None:
    placed = (region.x, region.y, region.width, region.height)
    message = f"focus changes the region: focused {region.line()} / unfocused {unfocused.line()}"
    assert placed == (unfocused.x, unfocused.y, unfocused.width, unfocused.height), message


@pytest.mark.parametrize("theme", INPUT_THEMES)
def test_focused_input_frame_is_one_field_with_interior(layers: LayerStore, theme: str) -> None:
    look = layers.look(theme, "copy--filename-input")
    region = _focused(look, "Input")
    _assert_same_place(region, _unfocused(layers, theme, region))
    cells = [cell for _, cell in _region_cells(look, region)]
    frame = [cell for cell in cells if cell.char in FRAME_GLYPHS]
    interior = Counter(cell.bg for cell in cells if cell.char not in FRAME_GLYPHS).most_common(1)
    assert frame, f"no frame is drawn in {region.line()}"
    assert interior, f"no interior is drawn in {region.line()}"
    interior_bg = interior[0][0]
    ratios = {cell.fg: _contrast(cell.fg, interior_bg) for cell in frame}
    worst = max(ratios.items(), key=lambda item: item[1])
    message = f"input frame {worst[0]} against interior {interior_bg}: contrast {worst[1]:.2f} > {FIELD_TOLERANCE}"
    assert worst[1] <= FIELD_TOLERANCE, message


def _checkbox(layers: LayerStore, theme: str, state_name: str) -> tuple[Look, Region, Region]:
    look = layers.look(theme, state_name)
    region = _focused(look, "Checkbox")
    return look, region, _unfocused(layers, theme, region)


CHECKBOX_STATES = ["copy--follow-links", "copy--stable-symlinks"]


@pytest.mark.parametrize("state_name", CHECKBOX_STATES)
@pytest.mark.parametrize("theme", SHIPPED_ORDER)
def test_focused_checkbox_keeps_its_row_and_stays_readable(layers: LayerStore, theme: str, state_name: str) -> None:
    look, region, unfocused = _checkbox(layers, theme, state_name)
    _assert_same_place(region, unfocused)
    assert region.height == 1, f"focused checkbox is {region.height} rows high: {region.line()}"
    cells = _region_cells(look, region)
    frame = [cell for _, cell in cells if cell.char in FRAME_GLYPHS]
    assert not frame, f"checkbox row holds a frame glyph: {frame[0]}"
    marked = [cell for _, cell in cells if cell.char.strip()]
    assert marked, f"no box or label is drawn in {region.line()}"
    unreadable = [cell for cell in marked if _contrast(cell.fg, cell.bg) < READABLE]
    assert not unreadable, f"{len(unreadable)} of {len(marked)} cells below contrast {READABLE}, e.g. {unreadable[0]}"


@pytest.mark.parametrize("theme", SHIPPED_ORDER)
def test_focused_select_keeps_its_tall_border(layers: LayerStore, theme: str) -> None:
    look = layers.look(theme, "settings--select")
    region = _focused(look, "Select")
    _assert_same_place(region, _unfocused(layers, theme, region))
    cells = _region_cells(look, region)
    frame = [cell for _, cell in cells if cell.char in FRAME_GLYPHS]
    assert not frame, f"select holds an inner-frame glyph: {frame[0]}"
    assert any(cell.char == TALL_GLYPH for _, cell in cells), f"select shows no tall border in {region.line()}"
