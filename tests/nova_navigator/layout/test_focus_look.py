"""A focused Input, Select or Checkbox keeps its place and size and draws no bright frame (DEC-87).

The target is the drawing of commit 732fa39: a focused Input is one field (its frame differs from the interior only
by the focus tint), a focused Checkbox stays one row with box and label drawn, a focused Select keeps its ``tall`` border.
Only colour relations are asserted (contrast ratios against test-local tolerances), never colour values, so the tests
hold for every shipped theme whatever its palette. The tolerances are not theme-check thresholds.
"""

from __future__ import annotations

from collections import Counter

import pytest

from nova_widgets.theme import SHIPPED_ORDER
from tests.nova_navigator.layout.layers import LayerStore, Look
from tests.nova_navigator.themes.svg_cells import Cell
from tools._layout_layer import Region

FIELD_TOLERANCE = 1.15  # test-local: a frame this close to the interior reads as one field (732fa39: about 1.03)
READABLE = 3.0  # test-local: label text against its row fill
FRAME_GLYPHS = frozenset("▗▖▝▘▄▀▐▌")  # the half blocks of the flat "inner" border; drawn with the frame colour as text colour
TALL_GLYPH = "▊"  # the left edge of the "tall" border
FOCUS_EDGE_REASON = "original focus-edge colour of this theme differs from its fill (DEC-87 item 4); reported, not fixed"
# themes whose original focus edge differs from the fill: the flat-input check is expected to fail for them
FOCUS_EDGE_XFAIL: dict[str, str] = {
    "breeze-dark": FOCUS_EDGE_REASON,
    "breeze-classic": FOCUS_EDGE_REASON,
    "oxygen": FOCUS_EDGE_REASON,
    "oxygen-dark": FOCUS_EDGE_REASON,
}
INPUT_THEMES = [pytest.param(theme, marks=pytest.mark.xfail(strict=True, reason=FOCUS_EDGE_XFAIL[theme])) if theme in FOCUS_EDGE_XFAIL else theme for theme in SHIPPED_ORDER]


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


def _unfocused(layers: LayerStore, theme: str, region: Region) -> Region:
    reference = layers.look(theme, "copy--none" if region.kind != "Select" else "settings--none").layer
    return next(r for r in reference.regions if (r.kind, r.widget_id, r.classes) == (region.kind, region.widget_id, region.classes))


def _assert_same_place(region: Region, unfocused: Region) -> None:
    assert (region.x, region.y, region.width, region.height) == (unfocused.x, unfocused.y, unfocused.width, unfocused.height), (
        f"focus changes the region: focused {region.line()} / unfocused {unfocused.line()}"
    )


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
    assert worst[1] <= FIELD_TOLERANCE, f"input frame {worst[0]} against interior {interior_bg}: contrast {worst[1]:.2f} > {FIELD_TOLERANCE}"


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
