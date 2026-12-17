"""The menu, menu-bar, pane and focus keys (ACT15): each absent key keeps the colour it drew before, each given key wins."""

from __future__ import annotations

import pytest
from textual.design import ColorSystem

from nova_widgets.theme import load_themes, shipped_themes_dir
from nova_widgets.theme.derive import derived_variables
from nova_widgets.theme.schema import UI_OPTIONAL_KEYS

NOVA_DARK: dict[str, str] = load_themes([shipped_themes_dir()]).themes["nova-dark"].ui
MINIMAL = {
    "primary": "#0178D4", "secondary": "#004578", "accent": "#FFA62B", "warning": "#FFA62B", "error": "#BA3C5B",
    "success": "#4EBF71", "foreground": "#E0E0E0", "background": "#121212", "surface": "#1E1E1E",
}  # fmt: skip
MENU_KEYS = (
    "menu", "on-menu", "menu-frame", "menu-shortcut", "menu-disabled", "menu-highlight", "on-menu-highlight",
    "menu-highlight-frame", "on-menubar", "menubar", "menubar-active", "on-menubar-active", "pane-header", "border-focused",
    "on-selected",
)  # fmt: skip


def test_the_fifteen_keys_are_optional() -> None:
    assert set(MENU_KEYS) <= set(UI_OPTIONAL_KEYS)
    assert len(MENU_KEYS) == 15


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("menu", "#0178D4"),
        ("menu-highlight", "#FEA62B"),
        ("menubar-active", "#0178D4"),
        ("border-focused", "#FEA62B"),
        ("pane-header", "#E0E0E0"),
        ("on-menubar", "#E0E0E0"),
        ("menu-shortcut", "auto 60%"),
        ("menu-disabled", "auto 38%"),
    ],
)
def test_absent_key_keeps_its_drawn_default(key: str, expected: str) -> None:
    assert derived_variables(MINIMAL)[key].lower() == expected.lower()


def test_absent_menu_highlight_keeps_the_accent_fill() -> None:
    variables = derived_variables(MINIMAL)
    assert variables["menu-highlight"] == "#FEA62B"  # Textual's $accent for this theme
    assert variables["on-menu-highlight"] == variables["on-accent"]


def test_absent_menu_frame_follows_the_menu_text() -> None:
    variables = derived_variables(MINIMAL)
    assert variables["menu-frame"] == variables["on-menu"]
    assert variables["menu-highlight-frame"] == variables["menu-frame"]


def test_absent_menubar_is_textuals_generated_panel() -> None:
    """Without a `panel` key Textual generates the panel; a light theme has no dark boost, so the two must agree."""
    light = {**MINIMAL, "background": "#FFFFFF", "surface": "#F5F5F5", "foreground": "#202020"}
    generated = ColorSystem(
        primary=light["primary"], secondary=light["secondary"], warning=light["warning"], error=light["error"],
        success=light["success"], accent=light["accent"], foreground=light["foreground"], background=light["background"],
        surface=light["surface"], dark=False,
    ).generate()  # fmt: skip
    assert derived_variables(light)["menubar"].lower() == generated["panel"].lower()


@pytest.mark.parametrize("key", MENU_KEYS)
def test_given_key_overrides_its_variable(key: str) -> None:
    value = "#123456"
    assert derived_variables({**NOVA_DARK, key: value})[key] == value


def test_on_menu_follows_a_given_menu_fill() -> None:
    assert derived_variables({**MINIMAL, "menu": "#FFFFFF"})["on-menu"] != derived_variables(MINIMAL)["on-menu"]
