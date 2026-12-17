"""The dialog box follows the optional ``dialog`` key; without it the box stays transparent (ACT11, DEC-41 ruling 4)."""

from __future__ import annotations

import dataclasses

import pytest
from textual.app import App, ComposeResult
from textual.color import Color

from nova_widgets import MessageDialog
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir, variable_defaults
from nova_widgets.theme.model import ResolvedTheme


class _App(App[None]):
    def __init__(self, theme: ResolvedTheme) -> None:
        super().__init__()
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        return iter([])

    async def on_mount(self) -> None:
        await self.push_screen(MessageDialog("Hello", title="T"))


def _theme(**ui: str) -> ResolvedTheme:
    base = load_themes([shipped_themes_dir()]).themes["nova-dark"]
    return dataclasses.replace(base, name="dialog-fill", ui={**base.ui, **ui})


@pytest.mark.asyncio
async def test_dialog_key_fills_the_box_and_sets_the_text_colour() -> None:
    app = _App(_theme(**{"dialog": "#AAAAAA", "on-fill": "#000000"}))
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        box = app.screen.query_one("#dialog_box")
        assert box.styles.background == Color.parse("#AAAAAA")
        assert box.styles.color == Color.parse("#000000")


@pytest.mark.asyncio
async def test_without_the_dialog_key_the_box_is_transparent() -> None:
    app = _App(_theme())
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        assert app.screen.query_one("#dialog_box").styles.background.a == 0
