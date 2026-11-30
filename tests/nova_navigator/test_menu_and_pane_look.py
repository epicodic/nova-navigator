"""The restored menu, bar, pane and filter look of the original Nova dark (ACT14 Task 6, Nova dark = 732fa39).

ACT11 changed these: the menu blends, the bold underline on selected rows, the filter bar, the side bar and the sync
focus border. Each assertion names the ``732fa39`` rule it restores. Expected colours come from probe widgets that
resolve the theme variable through the stylesheet, because ``auto`` variables are not plain hex strings.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from textual.app import App, ComposeResult
from textual.color import Color
from textual.pilot import Pilot
from textual.widgets import Static

from nova_navigator.widgets.directory_browser import DirectoryBrowser, FilterWidget
from nova_navigator.widgets.side_bar import SideBar, SideBarButton
from nova_widgets.menu import Menu, MenuBar
from nova_widgets.menu._menu_bar import MenuBarItem
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir, variable_defaults
from nova_widgets.theme.model import ResolvedTheme
from tests._utils.mock_filesystem import MockFilesystem
from tests.widgets._directory_browser_fixtures import make_browser

_NN_TCSS = Path(__file__).parents[2] / "src" / "nova_navigator" / "nn.tcss"
_THEMES = load_themes([shipped_themes_dir()]).themes
_PROBED_COLOUR = ("text", "text-muted", "text-disabled")
_PROBED_FILL = ("panel-lighten-2", "background-lighten-2", "accent", "error-darken-2", "error", "success-lighten-2")


def _probe(variable: str) -> str:
    return f"probe-{variable}"


class _LookApp(App[None]):
    CSS_PATH = str(_NN_TCSS)
    CSS = "\n".join([f"#{_probe(v)} {{ color: ${v}; }}" for v in _PROBED_COLOUR] + [f"#{_probe(v)} {{ background: ${v}; }}" for v in _PROBED_FILL])

    def __init__(self, theme: ResolvedTheme, browser: DirectoryBrowser) -> None:
        super().__init__()
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name
        self.browser = browser
        self.menu = Menu()
        self.menu.add_action("Copy", name="copy")
        self.menu.add_action("Quit", name="quit", shortcut="q")
        self.bar = MenuBar()
        self.bar.add_menu("File")
        self.side_bar = SideBar()
        self.left = _FocusablePane(id="pane-left", classes="-sync-active")
        self.probes = [Static(id=_probe(v)) for v in (*_PROBED_COLOUR, *_PROBED_FILL)]

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        yield self.browser
        yield self.menu
        yield self.bar
        yield self.side_bar
        yield self.left
        yield from self.probes

    def expected(self, variable: str, prop: str) -> tuple[int, int, int]:
        """The rgb a stylesheet gives ``$variable`` used as ``prop``; ``prop`` must match the probe rule."""
        widget = self.query_one(f"#{_probe(variable)}", Static)
        colour = widget.styles.color if prop == "color" else widget.styles.background
        return colour.rgb


class _FocusablePane(Static, can_focus=True):
    """A focusable stand-in for ``#pane-left`` with the sync class (the focus border is the rule under test)."""


@asynccontextmanager
async def _app(name: str = "nova-dark") -> AsyncIterator[tuple[Pilot[None], _LookApp]]:
    browser = make_browser(MockFilesystem({"/home/user/file_a.txt": b"hello"}))
    app = _LookApp(_THEMES[name], browser)
    async with app.run_test() as pilot:
        await pilot.pause()
        yield pilot, app


def _component_rgb(menu: Menu, component: str) -> tuple[int, int, int] | None:
    color = menu.get_component_rich_style(component, partial=True).color
    return None if color is None else color.get_truecolor()[:3]


@pytest.mark.asyncio
async def test_menu_highlight_is_the_accent_fill() -> None:
    async with _app() as (_pilot, app):
        bgcolor = app.menu.get_component_rich_style("highlight", partial=True).bgcolor
        assert bgcolor is not None
        assert bgcolor.get_truecolor()[:3] == app.expected("accent", "background")


@pytest.mark.asyncio
async def test_menu_text_is_the_inherited_foreground_not_the_on_primary_colour() -> None:
    """732fa39: the menu body sets a background only; its text is the foreground (#E0E0E0), not `$on-primary` (#DDEDF9)."""
    async with _app() as (_pilot, app):
        foreground = Color.parse(_THEMES["nova-dark"].ui["foreground"]).rgb
        assert app.menu.rich_style.color is not None
        assert app.menu.rich_style.color.get_truecolor()[:3] == foreground


@pytest.mark.asyncio
async def test_menu_shortcut_and_disabled_use_the_muted_text_colours() -> None:
    async with _app() as (_pilot, app):
        assert _component_rgb(app.menu, "shortcut") == app.expected("text-muted", "color")
        assert _component_rgb(app.menu, "disabled") == app.expected("text-disabled", "color")


@pytest.mark.asyncio
async def test_menu_bar_hover_is_the_panel_lighten_fill_with_the_text_colour() -> None:
    async with _app() as (pilot, app):
        item = app.query_one(MenuBarItem)
        await pilot.hover(item)
        await pilot.pause()
        assert item.styles.background.rgb == app.expected("panel-lighten-2", "background")
        assert item.styles.color.rgb == app.expected("text", "color")


@pytest.mark.asyncio
async def test_side_bar_is_the_background_lighten_fill() -> None:
    async with _app() as (_pilot, app):
        assert app.side_bar.styles.background.rgb == app.expected("background-lighten-2", "background")


@pytest.mark.asyncio
async def test_side_bar_hover_is_the_accent_fill() -> None:
    async with _app() as (pilot, app):
        button = app.query_one(SideBarButton)
        await pilot.hover(button)
        await pilot.pause()
        assert button.styles.background.rgb == app.expected("accent", "background")


@pytest.mark.asyncio
async def test_sync_focus_border_is_the_success_lighten_colour() -> None:
    async with _app() as (pilot, app):
        app.left.focus()
        await pilot.pause()
        assert app.left.styles.border_top[1].rgb == app.expected("success-lighten-2", "background")


@pytest.mark.asyncio
async def test_selected_rows_are_not_bold_or_underlined() -> None:
    async with _app() as (_pilot, app):
        style = app.browser.get_component_rich_style("highlight-selected", partial=True)
        assert not style.bold
        assert not style.underline


@pytest.mark.asyncio
async def test_filter_bar_is_the_error_fill() -> None:
    async with _app() as (pilot, app):
        filter_widget = FilterWidget("Filter", (0, 0), app.browser)
        await app.mount(filter_widget)
        await pilot.pause()
        label = filter_widget.query_one(Static)
        assert label.styles.background.rgb == app.expected("error-darken-2", "background")
        assert filter_widget.input.styles.background.rgb == app.expected("error", "background")
