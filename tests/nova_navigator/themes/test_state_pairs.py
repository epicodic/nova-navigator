"""State pairs: the fills the state pairs model are the fills the widgets draw (the citations name the CSS)."""

from __future__ import annotations

import pytest

from nova_navigator.themes.state_pairs import STATE_PAIRS
from nova_widgets.theme.contrast import Layer


def _pair(pair_id: str) -> tuple[tuple[Layer, ...], tuple[Layer, ...]]:
    pair = next(p for p in STATE_PAIRS if p.id == pair_id)
    return pair.state, pair.base


@pytest.mark.parametrize(
    ("pair_id", "state", "base"),
    [
        # nova_widgets/menu/_menu_bar.py:21-24 draws the hovered item with $panel-lighten-2 on the bar
        ("state.menubar.hover", (Layer("$panel-lighten-2"),), (Layer("$panel"),)),
        # nova_navigator/widgets/side_bar.py:35 draws the bar with $background-lighten-2; the hovered button is $accent
        ("state.sidebar.hover", (Layer("$accent"),), (Layer("$background-lighten-2"),)),
        # Textual draws the header cursor with $accent-darken-1 (_data_table.py:395-398)
        ("state.datatable.header-cursor", (Layer("$accent-darken-1"),), (Layer("$panel"),)),
        # nova_navigator/nn.tcss:23 gives the focused pane a 5 percent foreground tint over the surface
        ("state.pane.cursor-focused", (Layer("$cursor"),), (Layer("$surface"), Layer("$foreground 5%", tint=True))),
    ],
)
def test_state_fills_match_the_drawn_css(pair_id: str, state: tuple[Layer, ...], base: tuple[Layer, ...]) -> None:
    assert _pair(pair_id) == (state, base)
