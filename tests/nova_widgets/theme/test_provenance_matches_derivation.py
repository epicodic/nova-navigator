"""The contrast resolver names the theme keys a variable comes from (``theme_keys``); derive.py/build.py must agree with it.

A variable depends on exactly the keys the resolver lists: changing an unlisted key never moves it (sound), and changing
the listed keys moves it for at least one of them (complete enough to be a provenance). Checked for the ACT18 variables.
"""

from __future__ import annotations

import dataclasses

import pytest

from nova_widgets.theme import ResolvedTheme, load_themes, shipped_themes_dir, theme_variables
from nova_widgets.theme.contrast.resolve import theme_keys
from nova_widgets.theme.schema import UI_PERCENT_KEYS

_THEMES = load_themes([shipped_themes_dir()]).themes
_VARIABLES = (
    "on-collapsible",
    "collapsible",
    "popup",
    "on-popup",
    "popup-border",
    "popup-lighten-1",
    "dialog-button-focus-label",
    "on-dialog",
)
_THEME_NAMES = ("nova-dark", "nova-light", "oxygen")  # Nova dark, Nova light and one ring theme (every key set)
_OWN_KEY = {
    "on-collapsible": "on-collapsible",
    "collapsible": "collapsible",
    "popup": "popup",
    "on-popup": "on-popup",
    "popup-border": "popup-border",
    "popup-lighten-1": "popup",
    "dialog-button-focus-label": "on-dialog-button-ring",
    "on-dialog": "on-dialog",
}
_OTHER = "#7F3FBF"


def _with(theme: ResolvedTheme, key: str, value: str | None) -> ResolvedTheme:
    ui = {name: current for name, current in theme.ui.items() if name != key}
    if value is not None:
        ui[key] = value
    return dataclasses.replace(theme, ui=ui)


def _changed(theme: ResolvedTheme, variable: str, key: str) -> bool:
    new = "37" if key in UI_PERCENT_KEYS else _OTHER
    if theme.ui.get(key) == new:
        new = "#3F7FBF"
    return theme_variables(_with(theme, key, new))[variable] != theme_variables(theme)[variable]


@pytest.mark.parametrize("name", _THEME_NAMES)
@pytest.mark.parametrize("variable", _VARIABLES)
def test_a_variable_depends_on_the_keys_the_resolver_lists(name: str, variable: str) -> None:
    theme = _THEMES[name]
    listed = {key.removeprefix("ui.") for key in theme_keys(variable, theme)}
    unlisted_that_move_it = sorted(key for key in theme.ui if key not in listed and _changed(theme, variable, key))
    assert unlisted_that_move_it == [], f"{name} ${variable} moves with keys theme_keys does not list: {unlisted_that_move_it}"
    assert any(_changed(theme, variable, key) for key in listed), f"{name} ${variable}: none of {sorted(listed)} moves it"


@pytest.mark.parametrize("name", ["oxygen", "nord", "breeze-dark", "solarized-light"])
@pytest.mark.parametrize("variable", _VARIABLES)
def test_the_fallback_without_the_own_key_depends_on_the_keys_the_resolver_lists(name: str, variable: str) -> None:
    """A ring theme without the variable's own key falls back as the resolver says (the key is gone from the list too)."""
    theme = _with(_THEMES[name], _OWN_KEY[variable], None)
    listed = {key.removeprefix("ui.") for key in theme_keys(variable, theme)}
    assert _OWN_KEY[variable] not in listed
    unlisted_that_move_it = sorted(key for key in theme.ui if key not in listed and _changed(theme, variable, key))
    assert unlisted_that_move_it == [], f"{name} ${variable} moves with keys theme_keys does not list: {unlisted_that_move_it}"
    assert any(_changed(theme, variable, key) for key in listed), f"{name} ${variable}: none of {sorted(listed)} moves it"
