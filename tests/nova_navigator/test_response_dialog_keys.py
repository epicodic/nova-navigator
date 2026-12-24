"""The confirm (response) dialog and the error box draw their frame and title from the ACT18 fix keys (DEC-99 R3.2, R3.3)."""

from __future__ import annotations

from pathlib import PurePath
from typing import Any, ClassVar

import pytest
from textual.app import App, ComposeResult
from textual.color import Color
from textual.screen import Screen

from nova_navigator.dialogs.response_dialog import ResponseDialog
from nova_navigator.scheduler import ResponseRequest
from nova_widgets import MessageDialog, Response
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir, textual_widgets_css, variable_defaults
from nova_widgets.theme.model import ResolvedTheme

THEMES = load_themes([shipped_themes_dir()]).themes
FRAMES = {
    "mc-classic": "#FFFFFF", "nord": "#BF616A", "solarized-dark": "#A92049", "breeze-dark": "#DA4453", "breeze-classic": "#DA4453",
    "oxygen": "#BF0303", "oxygen-dark": "#BF0303", "solarized-light": "#DC322F",
}  # fmt: skip


class _App(App[None]):
    CSS_PATH: ClassVar[list[str | PurePath]] = [textual_widgets_css()]

    def __init__(self, theme: ResolvedTheme, screen: Screen[Any]) -> None:
        super().__init__()
        self._screen = screen
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        return iter([])

    async def on_mount(self) -> None:
        await self.push_screen(self._screen)


def _response() -> ResponseDialog:
    return ResponseDialog(ResponseRequest(title="Confirm action", expected_responses=[Response.YES, Response.NO], message="Proceed?"))


@pytest.mark.asyncio
@pytest.mark.parametrize("name", sorted(THEMES))
async def test_response_dialog_frame_and_title_follow_the_variables(name: str) -> None:
    app = _App(THEMES[name], _response())
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        box = app.screen.query_one("#dialog_box")
        variables = app.get_css_variables()
        assert box.styles.border_top[1].hex.upper() == Color.parse(variables["response-frame"]).hex.upper()
        assert box.styles.border_title_color.hex.upper() == Color.parse(variables["response-title"]).hex.upper()
        if name in FRAMES:
            assert box.styles.border_top[1].hex.upper() == FRAMES[name]
        else:  # Nova: the frame is `$accent`, the title the text on the response fill (DEC-97)
            assert box.styles.border_top[1].hex.upper() == Color.parse(variables["accent"]).hex.upper()
            assert box.styles.border_title_color.hex.upper() == Color.parse(variables["on-response-background"]).hex.upper()


@pytest.mark.asyncio
@pytest.mark.parametrize(("name", "title"), [("mc-classic", "#FDBC4B"), ("solarized-light", "#586E75")])
async def test_response_dialog_title_is_the_sourced_title(name: str, title: str) -> None:
    app = _App(THEMES[name], _response())
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        assert app.screen.query_one("#dialog_box").styles.border_title_color.hex.upper() == title


@pytest.mark.asyncio
@pytest.mark.parametrize("name", sorted(THEMES))
async def test_error_box_frame_and_title_follow_the_variables(name: str) -> None:
    app = _App(THEMES[name], MessageDialog("Hello", title="T", variant="error"))
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        box = app.screen.query_one("#dialog_box")
        variables = app.get_css_variables()
        assert box.styles.border_top[1].hex.upper() == Color.parse(variables["dialog-error-frame"]).hex.upper()
        assert box.styles.border_title_color.hex.upper() == Color.parse(variables["error-box-title"]).hex.upper()
        if name in FRAMES:
            assert box.styles.border_top[1].hex.upper() == FRAMES[name]
        if name == "mc-classic":
            assert box.styles.border_title_color.hex.upper() == "#FDBC4B"
