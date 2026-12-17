"""The optional keys of ACT18 fix R2/R3 (DEC-99): each default reproduces today's value, each theme sets only sourced values.

Keys: ``popup-title``, ``error-box-title``, ``response-frame``, ``dialog-button-default``, ``dialog-button-default-edge``,
``dialog-tab``, ``dialog-tab-inactive``, ``dialog-tab-inactive-alpha``.
"""

from __future__ import annotations

import pytest
from textual.color import Color

from nova_widgets.theme import load_themes, schema, shipped_themes_dir
from nova_widgets.theme.derive import derived_variables
from tests.nova_widgets.theme.key_sets import ACT18_FIX_KEYS as NEW_KEYS

THEMES = load_themes([shipped_themes_dir()]).themes


def test_keys_are_optional_ui_keys_and_the_alpha_is_a_percentage() -> None:
    for key in NEW_KEYS:
        assert key in schema.UI_OPTIONAL_KEYS, key
    assert "dialog-tab-inactive-alpha" in schema.UI_PERCENT_KEYS


@pytest.mark.parametrize("name", ["nova-dark", "nova-light"])
def test_nova_themes_set_none_of_the_keys(name: str) -> None:
    assert not set(NEW_KEYS) & set(THEMES[name].ui)


@pytest.mark.parametrize("name", ["nova-dark", "nova-light"])
def test_defaults_reproduce_todays_values(name: str) -> None:
    ui = THEMES[name].ui
    variables = derived_variables(ui)
    accent = Color.parse(ui["accent"]).lighten(0).hex  # the HLS round trip of Textual's ColorSystem moves a channel by one level; not a no-op
    assert variables["popup-title"] == variables["popup-border"]  # the title was drawn in the border colour
    assert variables["error-box-title"] == variables["on-error-box"]  # MessageBox.-error: border-title-color $on-error-box
    assert variables["response-title"] == variables["on-response-background"]  # ResponseDialog: border-title-color $on-response-background
    assert variables["response-frame"] == accent  # ResponseDialog: border round $accent
    assert variables["dialog-tab"] == variables["on-dialog"]  # `#dialog_box Tab.-active { color: $on-dialog }`
    assert variables["dialog-tab-inactive"] == f"{variables['on-dialog']} 50%"  # `#dialog_box Tab { color: $on-dialog 50% }`
    muted = Color.parse(ui["primary"]).blend(Color.parse(ui["background"]), 0.7).hex
    assert variables["dialog-button-fill-primary"] == muted  # the default (accepting) button is the plain primary button
    assert variables["dialog-button-edge-primary"] == variables["dialog-edge-primary"]


def test_given_keys_win() -> None:
    ui = {
        **THEMES["nova-dark"].ui, "popup-title": "#010203", "error-box-title": "#040506", "response-frame": "#070809",
        "dialog-button-default": "#0A0B0C", "dialog-button-default-edge": "#0D0E0F", "dialog-tab": "#101112",
        "dialog-tab-inactive": "#131415", "dialog-tab-inactive-alpha": "40",
    }  # fmt: skip
    variables = derived_variables(ui)
    assert variables["popup-title"] == "#010203"
    assert variables["error-box-title"] == "#040506"
    assert variables["response-title"] == "#040506"
    assert variables["response-frame"] == "#070809"
    assert variables["dialog-button-fill-primary"] == "#0A0B0C"
    assert variables["dialog-button-edge-primary"] == "#0D0E0F"
    assert variables["dialog-button-fill-error"] != "#0A0B0C"  # only the default (accepting) variant is tinted
    assert variables["dialog-tab"] == "#101112"
    assert variables["dialog-tab-inactive"] == "#131415 40%"


def test_default_edge_follows_the_button_edge_key_when_absent() -> None:
    ui = {**THEMES["nova-dark"].ui, "dialog-button-default": "#0A0B0C", "dialog-button-edge": "#112233"}
    variables = derived_variables(ui)
    assert variables["dialog-button-edge-primary"] == "#112233"


# --- sourced values per theme (DEC-91): (variable, expected, "source file:key") ---

_NORD = "nord-color-theme.json"
_SD = "solarized-dark-color-theme.json"
_SL = "solarized-light-color-theme.json"
_DIALOG_TITLES = {
    "mc-classic": ("#1D99F3", "default.ini [dialog] dtitle"),
    "breeze-dark": ("#3DAEE9", "BreezeDark.colors [Colors:Selection] BackgroundNormal / DecorationFocus (the theme's dialog title, accent)"),
    "breeze-classic": ("#3DAEE9", "BreezeClassic.colors [Colors:Selection] BackgroundNormal / DecorationFocus (the theme's dialog title, accent)"),
    "oxygen": ("#3AA7DD", "Oxygen.colors [Colors:View] DecorationFocus (the theme's dialog title, accent)"),
    "oxygen-dark": ("#F0D5C2", "OxygenDark.colors [Colors:View] DecorationFocus (the theme's dialog title, accent)"),
    "nord": ("#88C0D0", f"{_NORD}:214 panelTitle.activeForeground"),
    "solarized-dark": ("#2AA198", f"{_SD}:335 focusBorder hue"),
    "solarized-light": ("#B58900", f"{_SL}:367 list.highlightForeground"),
}


@pytest.mark.parametrize("name", sorted(_DIALOG_TITLES))
def test_popup_title_is_the_dialog_title_of_the_theme(name: str) -> None:
    expected, source = _DIALOG_TITLES[name]
    variables = derived_variables(THEMES[name].ui)
    assert variables["dialog-title"].upper() == expected, source
    assert variables["popup-title"].upper() == expected, source


_SOURCED: tuple[tuple[str, str, str, str], ...] = (
    ("breeze-dark", "dialog-button-fill-primary", "#2D4655", "breezehelper.cpp:700-702 default-button tint: Highlight #3DAEE9 20 % over Button #292C30"),
    ("breeze-dark", "dialog-button-fill-error", "#292C30", "BreezeDark.colors [Colors:Button] BackgroundNormal: Cancel stays plain"),
    ("breeze-dark", "dialog-button-edge-primary", "#2D4655", "edge = fill (design §3.4, B1): the tinted fill"),
    ("breeze-dark", "dialog-button-focus-fill-primary", "#2F5367", "breezehelper.cpp:678-681 Highlight 30 % over Button (focused, already held)"),
    ("breeze-classic", "dialog-button-fill-primary", "#CBE3EF", "breezehelper.cpp:700-702 default-button tint: Highlight #3DAEE9 20 % over Button #EFF0F1"),
    ("breeze-classic", "dialog-button-fill-error", "#EFF0F1", "BreezeClassic.colors [Colors:Button] BackgroundNormal: Cancel stays plain"),
    ("breeze-classic", "dialog-button-edge-primary", "#C6C8C9", "breezehelper.cpp:705-706 outline mix(Button, ButtonText, 0.2), as every button (E1)"),
    ("breeze-classic", "dialog-button-focus-fill-primary", "#BADCEF", "breezehelper.cpp:678-681 Highlight 30 % over Button (focused, already held)"),
    ("mc-classic", "error-box-title", "#FDBC4B", "default.ini [error] errdtitle yellow = Konsole Color3Intense #FDBC4B"),
    ("mc-classic", "response-title", "#FDBC4B", "default.ini [error] errdtitle (the confirm box is mc's [error] box)"),
    ("solarized-light", "response-title", "#586E75", f"{_SL}:345 input.foreground / design §3.10 error row title"),
    ("nord", "dialog-tab-inactive-alpha", "40", f"{_NORD}:267 tab.inactiveForeground #D8DEE966 (0x66 = 40 %)"),
    ("nord", "dialog-tab", "#D8DEE9", f"{_NORD}:262 tab.activeForeground"),
    ("nord", "dialog-tab-inactive", "#D8DEE9 40%", f"{_NORD}:267 tab.inactiveForeground #D8DEE966"),
    ("solarized-dark", "dialog", "#00212B", f"{_SD}:389 editorWidget.background"),
    ("solarized-dark", "dialog-tab", "#D6DBDB", f"{_SD}:461 tab.activeForeground"),
    ("solarized-dark", "dialog-tab-inactive", "#93A1A1 100%", f"{_SD}:463 tab.inactiveForeground"),
    ("solarized-dark", "on-dialog", "#839496", f"{_SD}:6 foreground"),
    ("solarized-light", "dialog", "#EEE8D5", f"{_SL}:376 editorWidget.background"),
    ("solarized-light", "dialog-tab", "#586E75", f"{_SL}:437 tab.activeForeground / design §3.10"),
    ("solarized-light", "dialog-tab-inactive", "#586E75 50%", f"{_SL}:439 tab.inactiveForeground, design §3.10 50 %"),
    ("solarized-light", "on-dialog", "#657B83", f"{_SL}:374 foreground"),
    ("mc-classic", "response-frame", "#FFFFFF", "default.ini [error] _default_ white;red: frame in the box text colour"),
    ("nord", "response-frame", "#BF616A", f"{_NORD}:194 notification.errorBackground (frame = fill, S4)"),
    ("solarized-dark", "response-frame", "#A92049", f"{_SD}:359 inputValidation.errorBorder"),
    ("breeze-dark", "response-frame", "#DA4453", "BreezeDark.colors [Colors:Window] ForegroundNegative"),
    ("breeze-classic", "response-frame", "#DA4453", "BreezeClassic.colors [Colors:Window] ForegroundNegative"),
    ("oxygen", "response-frame", "#BF0303", "Oxygen.colors [Colors:Window] ForegroundNegative"),
    ("oxygen-dark", "response-frame", "#BF0303", "OxygenDark.colors [Colors:Window] ForegroundNegative"),
    ("solarized-light", "response-frame", "#DC322F", f"{_SL}:39 token `invalid`"),
)  # fmt: skip


@pytest.mark.parametrize(("name", "variable", "expected", "source"), _SOURCED, ids=[f"{row[0]}-{row[1]}" for row in _SOURCED])
def test_theme_takes_the_sourced_value(name: str, variable: str, expected: str, source: str) -> None:
    ui = THEMES[name].ui
    value = {**ui, **derived_variables(ui)}[variable]
    assert value.upper() == expected.upper(), f"{name} {variable}: {source}"


# --- icon-hover (M2): the fill of a hovered icon picker cell ---


@pytest.mark.parametrize("name", ["nova-dark", "nova-light"])
def test_icon_hover_default_is_the_accent_at_15_percent(name: str) -> None:
    ui = THEMES[name].ui
    assert derived_variables(ui)["icon-hover"] == f"{Color.parse(ui['accent']).lighten(0).hex} 15%"  # `.icon-cell:hover { background: $accent 15% }`


def test_given_icon_hover_wins() -> None:
    assert derived_variables({**THEMES["nova-dark"].ui, "icon-hover": "#010203"})["icon-hover"] == "#010203"


def test_solarized_light_icon_hover_is_the_ports_list_hover() -> None:
    # solarized-light-color-theme.json:365 list.hoverBackground #DFCA8844 (alpha 0x44) over the sourced dialog fill #EEE8D5 (json:376)
    assert derived_variables(THEMES["solarized-light"].ui)["icon-hover"].upper() == "#EAE0C0"
