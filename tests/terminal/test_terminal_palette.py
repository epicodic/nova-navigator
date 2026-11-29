"""Tests for the terminal palette lookup and its use by the Terminal widget."""

import pytest
from pyte.screens import Char
from rich.style import Style

from nova_navigator.terminal.palette import PYTE_COLOR_KEYS, TerminalPalette
from nova_navigator.terminal.terminal import Terminal
from nova_widgets.theme import load_themes, shipped_themes_dir, theme_variables, variable_defaults
from tests.terminal.test_terminal import FakePtyBackend

THEME_NAMES = ("nova-dark", "nova-light")


def _variables(name: str) -> dict[str, str]:
    theme = load_themes([shipped_themes_dir()]).themes[name]
    return theme_variables(theme)


def test_themes_differ_in_green() -> None:
    assert _variables("nova-dark")["term-green"] != _variables("nova-light")["term-green"]


@pytest.mark.parametrize("theme_name", THEME_NAMES)
@pytest.mark.parametrize("pyte_name", sorted(PYTE_COLOR_KEYS))
def test_named_colors_resolve_to_theme_variables(theme_name: str, pyte_name: str) -> None:
    variables = _variables(theme_name)
    palette = TerminalPalette.from_variables(variables)
    expected = variables[f"term-{PYTE_COLOR_KEYS[pyte_name]}"]
    assert palette.resolve(pyte_name, background=False) == expected
    assert palette.resolve(pyte_name, background=True) == expected


def test_pyte_names_cover_normal_bright_and_typo() -> None:
    assert PYTE_COLOR_KEYS["brown"] == "yellow"
    assert PYTE_COLOR_KEYS["brightbrown"] == "bright-yellow"
    assert PYTE_COLOR_KEYS["brightred"] == "bright-red"
    assert PYTE_COLOR_KEYS["bfightmagenta"] == "bright-magenta"
    assert len(set(PYTE_COLOR_KEYS.values())) == 16


@pytest.mark.parametrize("theme_name", THEME_NAMES)
def test_default_uses_terminal_foreground_and_background(theme_name: str) -> None:
    variables = _variables(theme_name)
    palette = TerminalPalette.from_variables(variables)
    assert palette.resolve("default", background=False) == variables["term-foreground"]
    assert palette.resolve("default", background=True) == variables["term-background"]


@pytest.mark.parametrize("theme_name", THEME_NAMES)
def test_hex_colors_pass_through_unchanged(theme_name: str) -> None:
    palette = TerminalPalette.from_variables(_variables(theme_name))
    assert palette.resolve("ff0000", background=False) == "#ff0000"
    assert palette.resolve("FF0000", background=True) == "#FF0000"


def test_unknown_name_passes_through() -> None:
    palette = TerminalPalette.from_variables({})
    assert palette.resolve("not-a-color", background=False) == "not-a-color"


def test_missing_variables_fall_back_to_nova_dark() -> None:
    defaults = variable_defaults()
    palette = TerminalPalette.from_variables({})
    assert palette.resolve("red", background=False) == defaults["term-red"]
    assert palette.resolve("default", background=True) == defaults["term-background"]


def _hex(style: Style) -> str:
    assert style.color is not None
    return style.color.get_truecolor().hex.lower()


def _terminal_with_palette(theme_name: str) -> Terminal:
    terminal = Terminal("/bin/sh", backend=FakePtyBackend())
    terminal._palette = TerminalPalette.from_variables(_variables(theme_name))
    return terminal


@pytest.mark.parametrize("theme_name", THEME_NAMES)
def test_char_rich_style_uses_theme_for_ansi_and_bright(theme_name: str) -> None:
    variables = _variables(theme_name)
    terminal = _terminal_with_palette(theme_name)
    red = terminal.char_rich_style(Char("X", fg="red"))
    bright = terminal.char_rich_style(Char("X", fg="brightred", bold=True))
    assert _hex(red) == variables["term-red"].lower()
    assert _hex(bright) == variables["term-bright-red"].lower()
    assert bright.bold is True  # a bright name must no longer drop attributes


@pytest.mark.parametrize("theme_name", THEME_NAMES)
def test_char_rich_style_default_and_explicit_colors(theme_name: str) -> None:
    variables = _variables(theme_name)
    terminal = _terminal_with_palette(theme_name)
    default = terminal.char_rich_style(Char("X"))
    assert _hex(default) == variables["term-foreground"].lower()
    assert default.bgcolor is not None
    assert default.bgcolor.get_truecolor().hex.lower() == variables["term-background"].lower()
    assert _hex(terminal.char_rich_style(Char("X", fg="ff0000"))) == "#ff0000"
