"""Nord, Solarized, MC classic, Breeze Dark and Breeze Classic use only published palette values (ACT11-ACT13, DEC-36)."""

from __future__ import annotations

import pytest

from nova_widgets.theme import load_themes, shipped_themes_dir
from nova_widgets.theme.model import ResolvedTheme

NORD = {
    "#2E3440", "#3B4252", "#434C5E", "#4C566A", "#D8DEE9", "#E5E9F0", "#ECEFF4", "#8FBCBB", "#88C0D0", "#81A1C1",
    "#5E81AC", "#BF616A", "#D08770", "#EBCB8B", "#A3BE8C", "#B48EAD",
    "#616E88",  # nord3 bright, published as the brighter comment colour
}  # fmt: skip
SOLARIZED = {
    "#002B36", "#073642", "#586E75", "#657B83", "#839496", "#93A1A1", "#EEE8D5", "#FDF6E3",
    "#B58900", "#CB4B16", "#DC322F", "#D33682", "#6C71C4", "#268BD2", "#2AA198", "#859900",
}  # fmt: skip
VGA = {
    "#000000", "#0000AA", "#00AA00", "#00AAAA", "#AA0000", "#AA00AA", "#AA5500", "#AAAAAA",
    "#555555", "#5555FF", "#55FF55", "#55FFFF", "#FF5555", "#FF55FF", "#FFFF55", "#FFFFFF",
}  # fmt: skip
BREEZE = {
    "#000000", "#11D116", "#141618", "#16A085", "#176839", "#17A262", "#186C60", "#1ABC9C", "#1B668F", "#1CDC9A",
    "#1D1F22", "#1D99F3", "#1E5774", "#202326", "#202428", "#232627", "#272C31", "#27AE60", "#292C30", "#31363B",
    "#383838", "#3DAEE9", "#614A73", "#63686D", "#706F6E", "#783228", "#7F8C8D", "#8E44AD", "#9B59B6", "#A1A9B1",
    "#B03745", "#B65619", "#C0392B", "#C65C00", "#DA4453", "#ED1515", "#EFF0F1", "#F67400", "#FCFCFC", "#FDBC4B",
    "#FFFFFF",
}  # fmt: skip
BREEZE_CLASSIC = {
    "#000000", "#11D116", "#16A085", "#176839", "#17A262", "#186C60", "#1ABC9C", "#1B668F", "#1CDC9A", "#1D99F3",
    "#1E92FF", "#232627", "#27AE60", "#2980B9", "#2ECC71", "#31363B", "#383838", "#3B4045", "#3DAEE6", "#3DAEE9",
    "#475057", "#4B4743", "#4D4D4D", "#614A73", "#63686D", "#706F6E", "#783228", "#7F8C8D", "#8E44AD", "#93CEE9",
    "#9B59B6", "#AFB0B3", "#B03745", "#B65619", "#BDC3C7", "#C0392B", "#C65C00", "#DA4453", "#E74C3C", "#ED1515",
    "#EFF0F1", "#F67400", "#FCFCFC", "#FDBC4B", "#FFFFFF",
}  # fmt: skip
PALETTES = {
    "nord": NORD,
    "solarized-dark": SOLARIZED,
    "solarized-light": SOLARIZED,
    "mc-classic": VGA,
    "breeze-dark": BREEZE,
    "breeze-classic": BREEZE_CLASSIC,
}


def _theme(name: str) -> ResolvedTheme:
    return load_themes([shipped_themes_dir()]).themes[name]


@pytest.mark.parametrize("name", PALETTES)
def test_every_value_is_a_published_palette_entry(name: str) -> None:
    theme = _theme(name)
    stray = {
        f"{section}.{key}": value
        for section, values in (
            ("ui", theme.ui),
            ("filetype", theme.filetype),
            ("terminal", theme.terminal),
            ("syntax", theme.syntax),
        )
        for key, value in values.items()
        if value.upper() not in PALETTES[name]
    }
    assert stray == {}


def test_nord_surfaces_follow_the_nord_guidance() -> None:
    ui = _theme("nord").ui
    assert (ui["background"], ui["surface"], ui["panel"]) == ("#2E3440", "#2E3440", "#3B4252")


def test_breeze_dark_grounds_are_the_window_and_view_colors() -> None:
    ui = _theme("breeze-dark").ui
    assert (ui["background"], ui["surface"], ui["panel"]) == ("#202326", "#141618", "#292C30")


def test_breeze_dark_terminal_follows_konsole() -> None:
    terminal = _theme("breeze-dark").terminal
    assert (terminal["foreground"], terminal["background"], terminal["red"], terminal["bright-white"]) == (
        "#FCFCFC",
        "#232627",
        "#ED1515",
        "#FFFFFF",
    )


def test_breeze_classic_grounds_are_the_window_view_and_panel_colors() -> None:
    ui = _theme("breeze-classic").ui
    assert (ui["background"], ui["surface"], ui["panel"]) == ("#EFF0F1", "#FCFCFC", "#EFF0F1")


def test_breeze_classic_terminal_follows_konsole_breeze() -> None:
    terminal = _theme("breeze-classic").terminal
    assert (terminal["foreground"], terminal["background"], terminal["red"], terminal["bright-white"]) == (
        "#FCFCFC",
        "#232627",
        "#ED1515",
        "#FFFFFF",
    )


def test_solarized_foreground_is_base1_on_dark_and_base02_on_light() -> None:
    assert _theme("solarized-dark").ui["foreground"] == "#93A1A1"
    assert _theme("solarized-light").ui["foreground"] == "#073642"


def test_solarized_light_uses_the_official_light_terminal_mapping() -> None:
    terminal = _theme("solarized-light").terminal
    assert (terminal["black"], terminal["white"], terminal["bright-black"], terminal["bright-white"]) == (
        "#EEE8D5",
        "#073642",
        "#FDF6E3",
        "#002B36",
    )


def test_mc_classic_dialogs_are_black_on_lightgray_and_menus_black_on_cyan() -> None:
    ui = _theme("mc-classic").ui
    assert (ui["dialog"], ui["on-fill"], ui["primary"]) == ("#AAAAAA", "#000000", "#00AAAA")


def test_solarized_light_text_on_fills_is_base03() -> None:
    assert _theme("solarized-light").ui["on-fill"] == "#002B36"


def test_mc_classic_editor_comments_and_strings_use_syntax_file_colours_that_pass() -> None:
    syntax = _theme("mc-classic").syntax
    assert (syntax["comment"], syntax["string"]) == ("#00AA00", "#55FF55")
