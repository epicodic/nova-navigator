"""A focused control keeps its region, and nothing outside it changes, compared with the same view unfocused."""

from __future__ import annotations

from typing import Any

import pytest

from nova_widgets.theme import SHIPPED_ORDER
from tests.nova_navigator.layout.layers import LayerStore
from tools._layout_layer import Layer, Region

BUG = pytest.mark.xfail(strict=True, reason="ACT17 bug 1/2")  # removed by the fix commit

# (focused state, unfocused reference state): the focused widget is the one the focused state has focus on.
FOCUS_PAIRS: tuple[Any, ...] = (
    ("copy--filename-input", "copy--none"),
    pytest.param("copy--follow-links", "copy--none", marks=BUG),
    pytest.param("copy--stable-symlinks", "copy--none", marks=BUG),
    ("copy--filter-title", "copy--none"),
    ("copy--ok", "copy--none"),
    ("copy--cancel", "copy--none"),
    ("create-dir--focused", "create-dir--none"),
    ("message--yes", "message--none"),
    ("message--no", "message--none"),
    ("settings--checkbox", "settings--none"),
    ("settings--select", "settings--none"),
)


FOOTER_KINDS = frozenset({"Footer", "FooterKey"})  # the key hints follow the focused widget's bindings by design


def _key(region: Region) -> tuple[str, str]:
    """Identity of a widget across two renders: kind and id. Classes are left out: an Input gains ``-valid``."""
    return (region.kind, region.widget_id)


def _shown(layer: Layer) -> list[Region]:
    """The regions with an area; hidden widgets (for example the tabs of a settings dialog) have none."""
    return [region for region in layer.regions if region.width and region.height]


def _counterpart(focused: Layer, reference: Layer) -> Region:
    """Return the region in *reference* of the focused widget of *focused*.

    Widgets that share a kind, id and classes (the same Input in two settings tabs) are matched by their order.
    """
    control = focused.focused
    assert control is not None
    same_before = [region for region in _shown(focused) if _key(region) == _key(control)]
    ordinal = next(index for index, region in enumerate(same_before) if region == control)
    same_in_reference = [region for region in _shown(reference) if _key(region) == _key(control)]
    assert ordinal < len(same_in_reference), f"no unfocused counterpart of {control.line()}"
    return same_in_reference[ordinal]


def _rows_outside(layer: Layer, regions: list[Region]) -> list[str]:
    """The rows of *layer* with the cells of *regions* blanked, so only what the focus must not change is compared."""
    rows: list[str] = []
    for line, row in enumerate(layer.rows):
        cells = list(row.ljust(max(len(row), 1)))
        for region in regions:
            if region.y <= line < region.y + region.height:
                cells[region.x : region.x + region.width] = " " * len(cells[region.x : region.x + region.width])
        rows.append("".join(cells).rstrip())
    return rows


@pytest.mark.parametrize(("focused_state", "reference_state"), FOCUS_PAIRS)
@pytest.mark.parametrize("theme", SHIPPED_ORDER)
def test_focus_keeps_region_and_surroundings(layers: LayerStore, theme: str, focused_state: str, reference_state: str) -> None:
    focused = layers.get(theme, focused_state)
    reference = layers.get(theme, reference_state)
    assert focused.focused is not None, f"nothing has the focus in {focused_state}"
    control = focused.focused
    assert control is not None
    unfocused = _counterpart(focused, reference)
    assert (control.x, control.y, control.width, control.height) == (
        unfocused.x,
        unfocused.y,
        unfocused.width,
        unfocused.height,
    ), f"focus changes the region: focused {control.line()} / unfocused {unfocused.line()}"
    footer = [region for region in focused.regions if region.kind in FOOTER_KINDS]
    assert _rows_outside(focused, [control, *footer]) == _rows_outside(reference, [unfocused, *footer])
