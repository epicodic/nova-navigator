"""State pairs: the fills the state pairs model are the fills the widgets draw (the citations name the CSS)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from nova_navigator.themes.state_pairs import STATE_PAIRS
from nova_widgets.theme import load_themes, shipped_themes_dir
from nova_widgets.theme.contrast import Layer, check_theme
from nova_widgets.theme.model import ResolvedTheme


def _pair(pair_id: str) -> tuple[tuple[Layer, ...], tuple[Layer, ...]]:
    pair = next(p for p in STATE_PAIRS if p.id == pair_id)
    return pair.state, pair.base


@pytest.fixture
def theme_with_equal_primary_and_panel() -> ResolvedTheme:
    base = load_themes([shipped_themes_dir()]).themes["nova-dark"]
    return replace(base, ui={**base.ui, "panel": base.ui["primary"]})


def test_tree_cursor_is_measured_against_the_fill_the_tree_sits_on(theme_with_equal_primary_and_panel: ResolvedTheme) -> None:
    """mc's bars and focus fill are one cyan: the pair must not fire because `primary == panel`."""
    report = check_theme(theme_with_equal_primary_and_panel, [], STATE_PAIRS)
    assert not [f for f in report.state_findings if f.pair_id == "state.tree.cursor"]


@pytest.mark.parametrize(
    ("pair_id", "state", "base"),
    [
        # nova_widgets/menu/_menu_bar.py:21-24 draws the hovered item with $panel-lighten-2 on the bar
        ("state.menubar.hover", (Layer("$panel-lighten-2"),), (Layer("$panel"),)),
        # nova_navigator/widgets/side_bar.py:35 draws the bar with $background-lighten-2; the hovered button is $accent
        ("state.sidebar.hover", (Layer("$accent"),), (Layer("$background-lighten-2"),)),
        # Textual draws the header cursor with $accent-darken-1 (_data_table.py:395-398)
        ("state.datatable.header-cursor", (Layer("$accent-darken-1"),), (Layer("$panel"),)),
        # Textual's Tree is $surface, and the focused tree adds a $foreground 5% tint under the cursor (_tree.py:585-586, 608-609)
        ("state.tree.cursor", (Layer("$block-cursor-background"),), (Layer("$surface"), Layer("$foreground 5%", tint=True))),
        # nova_navigator/nn.tcss:23 gives the focused pane a 5 percent foreground tint over the surface
        ("state.pane.cursor-focused", (Layer("$cursor"),), (Layer("$surface"), Layer("$pane-focus-tint", tint=True))),
    ],
)
def test_state_fills_match_the_drawn_css(pair_id: str, state: tuple[Layer, ...], base: tuple[Layer, ...]) -> None:
    assert _pair(pair_id) == (state, base)


def test_nova_light_has_no_state_findings() -> None:
    theme = load_themes([shipped_themes_dir()]).themes["nova-light"]
    report = check_theme(theme, [], STATE_PAIRS)
    assert report.state_findings == ()
