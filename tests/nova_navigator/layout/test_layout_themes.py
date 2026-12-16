"""Every shipped theme draws the same characters at the same cells, and at the same widget regions, as Nova dark."""

from __future__ import annotations

import pytest

from nova_widgets.theme import SHIPPED_ORDER
from tests.nova_navigator.layout.layers import REDUCED_STATE_PREFIXES, REFERENCE_THEME, LayerStore
from tools._layout_layer import describe_difference
from tools._layout_matrix import STATES

OTHER_THEMES = [theme for theme in SHIPPED_ORDER if theme != REFERENCE_THEME]
OTHER_THEME_STATES = [state.name for state in STATES if state.name.startswith(REDUCED_STATE_PREFIXES)]


@pytest.mark.parametrize("state", OTHER_THEME_STATES)
@pytest.mark.parametrize("theme", OTHER_THEMES)
def test_theme_layer_equals_nova_dark(layers: LayerStore, theme: str, state: str) -> None:
    differences = describe_difference(layers.get(REFERENCE_THEME, state), layers.get(theme, state))
    assert not differences, "\n".join(differences)
