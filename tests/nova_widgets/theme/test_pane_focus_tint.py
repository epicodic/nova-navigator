"""The optional ``pane-focus-tint`` key (DEC-68.3): the focused pane's tint, 5 % of the foreground when absent."""

from __future__ import annotations

import dataclasses
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest
from textual.color import Color

from nova_navigator.themes.fills import FOCUSED_ROW
from nova_widgets.theme import load_themes, shipped_themes_dir
from nova_widgets.theme.build import theme_variables, variable_defaults
from nova_widgets.theme.contrast.resolve import effective_background, resolve_variables, theme_keys
from nova_widgets.theme.derive import derived_variables
from nova_widgets.theme.schema import UI_OPTIONAL_KEYS

Complete = Callable[..., dict[str, dict[str, str]]]
Render = Callable[..., str]

_SHIPPED = load_themes([shipped_themes_dir()]).themes
_ZERO_THEMES = {
    "mc-classic", "nord", "solarized-dark", "solarized-light", "breeze-dark", "breeze-classic", "oxygen", "oxygen-dark",
}  # fmt: skip
_NOVA_UI = {
    "primary": "#0178D4", "secondary": "#004578", "accent": "#FFA62B", "warning": "#FFA62B", "error": "#BA3C5B",
    "success": "#4EBF71", "foreground": "#E0E0E0", "background": "#121212", "surface": "#1E1E1E",
}  # fmt: skip


def _load(tmp_path: Path, complete: Complete, render: Render, line: str | None) -> tuple[list[str], dict[str, str]]:
    text = render(complete())
    if line is not None:
        text = text.replace("[ui]\n", f"[ui]\n{line}\n", 1)
    (tmp_path / "t.toml").write_text(text, encoding="utf-8")
    result = load_themes([tmp_path])
    ui = result.themes["t"].ui if "t" in result.themes else {}
    return [str(error) for error in result.errors], ui


def test_the_key_is_optional() -> None:
    assert "pane-focus-tint" in UI_OPTIONAL_KEYS


@pytest.mark.parametrize(("line", "stored"), [("pane-focus-tint = 0", "0"), ("pane-focus-tint = 100", "100"), ("pane-focus-tint = 2.5", "2.5"), ("pane-focus-tint = 7.0", "7")])
def test_valid_values_load(tmp_path: Path, complete: Complete, render: Render, line: str, stored: str) -> None:
    errors, ui = _load(tmp_path, complete, render, line)
    assert errors == []
    assert ui["pane-focus-tint"] == stored


_INVALID = [
    "pane-focus-tint = -1", "pane-focus-tint = 100.5", "pane-focus-tint = true", 'pane-focus-tint = "5"', 'pane-focus-tint = "#FFFFFF"',
    "pane-focus-tint = nan", "pane-focus-tint = inf",
]  # fmt: skip


@pytest.mark.parametrize("line", _INVALID)
def test_invalid_values_are_rejected_with_a_clear_error(tmp_path: Path, complete: Complete, render: Render, line: str) -> None:
    errors, _ = _load(tmp_path, complete, render, line)
    assert len(errors) == 1
    assert "pane-focus-tint" in errors[0]
    assert "percentage" in errors[0]


def test_absent_key_derives_the_five_percent_the_stylesheet_drew_before() -> None:
    assert derived_variables(_NOVA_UI)["pane-focus-tint"] == "#E0E0E0 5%"
    assert theme_variables(_SHIPPED["nova-dark"])["pane-focus-tint"] == "#E0E0E0 5%"
    assert variable_defaults()["pane-focus-tint"] == "#E0E0E0 5%"


@pytest.mark.parametrize(("given", "expected"), [("0", "#E0E0E0 0%"), ("2.5", "#E0E0E0 2.5%"), ("100", "#E0E0E0 100%")])
def test_given_key_sets_the_percentage(given: str, expected: str) -> None:
    assert derived_variables({**_NOVA_UI, "pane-focus-tint": given})["pane-focus-tint"] == expected


def test_stylesheet_uses_the_variable() -> None:
    css = (Path(__file__).parents[3] / "src" / "nova_navigator" / "nn.tcss").read_text()
    assert "background-tint: $pane-focus-tint;" in css
    assert "background-tint: $foreground 5%" not in css


def test_zero_draws_no_tint_and_absent_draws_five_percent() -> None:
    nova = _SHIPPED["nova-dark"]
    untinted = dataclasses.replace(nova, ui={**nova.ui, "pane-focus-tint": "0"})
    surface = effective_background(FOCUSED_ROW[:1], resolve_variables(untinted))
    assert effective_background(FOCUSED_ROW, resolve_variables(untinted)).hex == surface.hex
    five = effective_background(FOCUSED_ROW, resolve_variables(nova))
    literal = Color.parse(nova.ui["surface"]).tint(Color.parse(nova.ui["foreground"]).multiply_alpha(0.05))
    assert five.hex == Color(*literal.rgb).hex
    assert five.hex != surface.hex


def test_engine_focused_row_follows_the_theme_key() -> None:
    nova = _SHIPPED["nova-dark"]
    half = dataclasses.replace(nova, ui={**nova.ui, "pane-focus-tint": "50"})
    expected = Color.parse(nova.ui["surface"]).tint(Color.parse(nova.ui["foreground"]).multiply_alpha(0.5))
    assert effective_background(FOCUSED_ROW, resolve_variables(half)).hex == Color(*expected.rgb).hex


def test_provenance_names_the_key_only_when_the_theme_sets_it() -> None:
    nova = _SHIPPED["nova-dark"]
    assert theme_keys("$pane-focus-tint", nova) == ("ui.foreground",)
    zero = dataclasses.replace(nova, ui={**nova.ui, "pane-focus-tint": "0"})
    assert theme_keys("$pane-focus-tint", zero) == ("ui.foreground", "ui.pane-focus-tint")


def test_exactly_the_eight_original_themes_set_zero_and_the_nova_themes_leave_it_absent() -> None:
    directory = Path(__file__).parents[3] / "src" / "nova_widgets" / "theme" / "themes"
    values = {path.stem: tomllib.loads(path.read_text())["ui"].get("pane-focus-tint") for path in directory.glob("*.toml")}
    assert {name for name, value in values.items() if value == 0} == _ZERO_THEMES
    assert values["nova-dark"] is None  # a Nova theme, no external original (DEC-69.4)
    assert values["nova-light"] is None
    assert {name for name, value in values.items() if value is not None} == _ZERO_THEMES
