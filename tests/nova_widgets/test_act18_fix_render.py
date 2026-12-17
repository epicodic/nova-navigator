"""What the ACT18 fix keys draw (DEC-99 R2/R3): popup titles, default button tint, tab labels; defaults keep Nova's look."""

from __future__ import annotations

import dataclasses
from pathlib import PurePath
from typing import ClassVar

import pytest
from textual.app import App, ComposeResult
from textual.color import Color
from textual.widgets import Tab, Tabs

from nova_widgets import Button, MessageDialog
from nova_widgets.dialog import ButtonSpec, DefaultButton, Dialog
from nova_widgets.popup_widget import PopupWidget
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir, textual_widgets_css, variable_defaults
from nova_widgets.theme.model import ResolvedTheme

THEMES = load_themes([shipped_themes_dir()]).themes


class _TabsDialog(Dialog):
    def compose_content(self) -> ComposeResult:
        yield Tabs(Tab("One", id="one"), Tab("Two", id="two"), active="one")


class _App(App[None]):
    CSS_PATH: ClassVar[list[str | PurePath]] = [textual_widgets_css()]

    def __init__(self, theme: ResolvedTheme, what: str) -> None:
        super().__init__()
        self._what = what
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        if self._what == "popup":
            yield PopupWidget("Jobs", (2, 2))
        return

    async def on_mount(self) -> None:
        if self._what == "tabs":
            await self.push_screen(_TabsDialog("Tabs"))
        elif self._what == "buttons":
            await self.push_screen(MessageDialog("Hi", title="T", buttons=[ButtonSpec(DefaultButton.OK), ButtonSpec(DefaultButton.CANCEL)]))


def _title_foreground(popup: PopupWidget) -> Color:
    segments = list(popup.render_border_top_left())
    assert segments
    style = segments[0].style
    assert style is not None
    assert style.color is not None
    return Color.from_rich_color(style.color)


@pytest.mark.asyncio
@pytest.mark.parametrize("name", sorted(THEMES))
async def test_popup_title_is_drawn_in_the_popup_title_colour(name: str) -> None:
    app = _App(THEMES[name], "popup")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        popup = app.query_one(PopupWidget)
        expected = Color.parse(app.get_css_variables()["popup-title"])
        assert _title_foreground(popup).rgb == expected.rgb, name
        if name.startswith("nova-"):  # the default: the title colour was the border colour
            assert expected == Color.parse(app.get_css_variables()["popup-border"])


@pytest.mark.asyncio
@pytest.mark.parametrize(("name", "primary", "error"), [("breeze-dark", "#2D4655", "#292C30"), ("breeze-classic", "#CBE3EF", "#EFF0F1")])
async def test_breeze_tints_only_the_default_button(name: str, primary: str, error: str) -> None:
    app = _App(THEMES[name], "buttons")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        app.screen.set_focus(None)
        await pilot.pause()
        ok = app.screen.query_one("#OK", Button)
        cancel = app.screen.query_one("#CANCEL", Button)
        assert ok.styles.background.hex.upper() == primary
        assert ok.styles.border_top[1].hex.upper() == (primary if name == "breeze-dark" else "#C6C8C9")
        assert cancel.styles.background.hex.upper() == error


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["nova-dark", "nova-light"])
async def test_nova_default_button_is_the_plain_primary_button(name: str) -> None:
    app = _App(THEMES[name], "buttons")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        app.screen.set_focus(None)
        await pilot.pause()
        ok = app.screen.query_one("#OK", Button)
        variables = app.get_css_variables()
        assert ok.styles.background == Color.parse(variables["primary-muted"])


@pytest.mark.asyncio
@pytest.mark.parametrize("name", sorted(THEMES))
async def test_dialog_tabs_draw_the_tab_variables(name: str) -> None:
    app = _App(THEMES[name], "tabs")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        variables = app.get_css_variables()
        active = app.screen.query_one("#one", Tab)
        idle = app.screen.query_one("#two", Tab)
        assert active.styles.color.hex.upper() == Color.parse(variables["dialog-tab"]).hex.upper()
        color, alpha = variables["dialog-tab-inactive"].rsplit(" ", 1)
        expected = Color.parse(color).with_alpha(float(alpha.rstrip("%")) / 100)
        assert idle.styles.color.rgb == expected.rgb
        assert abs(idle.styles.color.a - expected.a) < 0.01


@pytest.mark.asyncio
async def test_nord_inactive_tabs_are_40_percent() -> None:
    app = _App(THEMES["nord"], "tabs")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        assert abs(app.screen.query_one("#two", Tab).styles.color.a - 0.4) < 0.01


@pytest.mark.asyncio
async def test_nova_dark_inactive_tabs_stay_50_percent() -> None:
    theme = dataclasses.replace(THEMES["nova-dark"], name="nd")
    app = _App(theme, "tabs")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        assert abs(app.screen.query_one("#two", Tab).styles.color.a - 0.5) < 0.01
