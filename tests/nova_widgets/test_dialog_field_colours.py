"""The dialog text field keys ``dialog-field-edge``, ``field-selection`` and ``on-field-selection``; absent keys keep the previous look."""

from __future__ import annotations

import dataclasses
from pathlib import PurePath
from typing import ClassVar

import pytest
from textual.app import App, ComposeResult
from textual.widgets import Input

from nova_widgets import DefaultButton, Dialog
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir, textual_widgets_css, variable_defaults
from nova_widgets.theme.derive import derived_variables
from nova_widgets.theme.model import ResolvedTheme

_THEMES = load_themes([shipped_themes_dir()]).themes


class _FieldDialog(Dialog):
    def __init__(self) -> None:
        super().__init__(title="T", buttons=[DefaultButton.OK])

    def compose_content(self) -> ComposeResult:
        yield Input(value="initial", id="field", classes="dialog-field")

    def on_mount(self) -> None:
        self.query_one("#field", Input).focus()


class _App(App[None]):
    CSS_PATH: ClassVar[list[str | PurePath]] = [textual_widgets_css()]

    def __init__(self, theme: ResolvedTheme) -> None:
        super().__init__()
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        return iter([])

    async def on_mount(self) -> None:
        await self.push_screen(_FieldDialog())


def _theme(name: str = "nova-dark", **ui: str) -> ResolvedTheme:
    base = _THEMES[name]
    return dataclasses.replace(base, name="field-test", ui={**base.ui, **ui})


@pytest.mark.parametrize("name", ["nova-dark", "nova-light"])
def test_absent_keys_keep_the_dialog_edge_and_the_input_selection(name: str) -> None:
    variables = derived_variables(_THEMES[name].ui)
    assert variables["dialog-field-edge"] == variables["dialog-edge"]
    assert variables["field-selection-background"] == variables["input-selection-background"]
    assert variables["field-selection-foreground"] == variables["input-selection-foreground"]


def test_given_keys_win() -> None:
    variables = derived_variables({**_THEMES["nova-dark"].ui, "dialog-field-edge": "#112233", "field-selection": "#445566", "on-field-selection": "#778899"})
    assert variables["dialog-field-edge"] == "#112233"
    assert variables["field-selection-background"] == "#445566"
    assert variables["field-selection-foreground"] == "#778899"
    assert variables["dialog-edge"] != "#112233"  # the edge of other fields is untouched


@pytest.mark.asyncio
async def test_given_keys_are_drawn_by_a_dialog_field() -> None:
    app = _App(_theme(**{"dialog-field-edge": "#112233", "field-selection": "#445566", "on-field-selection": "#778899"}))
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        field = app.screen.query_one("#field", Input)
        selection = field.get_component_styles("input--selection")
        assert selection.background.hex == "#445566"
        assert selection.color.hex == "#778899"
        app.screen.set_focus(None)
        await pilot.pause()
        assert field.styles.border_top[1].hex == "#112233"


@pytest.mark.asyncio
async def test_mc_classic_field_has_no_frame_and_draws_the_initial_text_as_mc_does() -> None:
    app = _App(_THEMES["mc-classic"])
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        field = app.screen.query_one("#field", Input)
        selection = field.get_component_styles("input--selection")
        assert (selection.background.hex, selection.color.hex) == ("#1ABC9C", "#7F8C8D")  # inputunchanged gray;cyan
        app.screen.set_focus(None)
        await pilot.pause()
        assert field.styles.border_top[1].hex == field.styles.background.hex == "#1ABC9C"
