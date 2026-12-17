"""The destination and filter inputs of ``CopyMoveFilesDialog`` take the dialog field look of ``InputNameDialog`` (the theme's ``ui.input``)."""

from __future__ import annotations

from pathlib import Path, PurePath
from typing import ClassVar, cast
from unittest.mock import MagicMock

import pytest
from textual.app import App, ComposeResult
from textual.widget import Widget
from textual.widgets import Collapsible, Input

import nova_navigator
from nova_navigator.dialogs.files_dialog import CopyMoveFilesDialog
from nova_navigator.dialogs.input_name_dialog import InputNameDialog
from nova_navigator.vfs.filesystem import VPath
from nova_widgets import Dialog
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir, textual_widgets_css, variable_defaults
from nova_widgets.theme.derive import derived_variables
from nova_widgets.theme.model import ResolvedTheme

_THEMES = load_themes([shipped_themes_dir()]).themes


class _App(App[None]):
    CSS_PATH: ClassVar[list[str | PurePath]] = [Path(nova_navigator.__file__).parent / "nn.tcss", textual_widgets_css()]

    def __init__(self, theme: ResolvedTheme, dialog: Dialog) -> None:
        super().__init__()
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name
        self._dialog = dialog

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        return iter([])

    async def on_mount(self) -> None:
        await self.push_screen(self._dialog)


def _path(name: str) -> VPath:
    path = MagicMock(spec=VPath)
    path.name = name
    path.compact_path_str = "/some/path"
    return cast("VPath", path)


def _copy_move() -> CopyMoveFilesDialog:
    return CopyMoveFilesDialog([_path("a"), _path("b")], _path("d"), move=False)


def _look(widget: Widget) -> tuple[str, str, str]:
    """Fill, text and blurred-edge colour of a widget as styled."""
    styles = widget.styles
    return styles.background.hex, styles.color.hex, styles.border_top[1].hex


async def _name_field_look(theme: ResolvedTheme) -> tuple[str, str, str]:
    app = _App(theme, InputNameDialog("T", "Name:", "x"))
    async with app.run_test(size=(80, 40)) as pilot:
        await pilot.pause()
        app.screen.set_focus(None)
        await pilot.pause()
        return _look(app.screen.query_one("#name_input", Input))


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["mc-classic", "solarized-light", "nova-dark"])
async def test_destination_and_filter_look_like_the_name_field(name: str) -> None:
    theme = _THEMES[name]
    expected = await _name_field_look(theme)
    dialog = _copy_move()
    app = _App(theme, dialog)
    async with app.run_test(size=(80, 40)) as pilot:
        await pilot.pause()
        dialog.query_one(Collapsible).collapsed = False
        app.screen.set_focus(None)
        await pilot.pause()
        assert _look(dialog.query_one("#destination")) == expected
        assert _look(dialog.query_one("#filter_pattern")) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["mc-classic", "solarized-light"])
async def test_the_fill_is_the_theme_input(name: str) -> None:
    theme = _THEMES[name]
    variables = derived_variables(theme.ui)
    dialog = _copy_move()
    app = _App(theme, dialog)
    async with app.run_test(size=(80, 40)) as pilot:
        await pilot.pause()
        fill, text, _edge = _look(dialog.query_one("#destination"))
        assert (fill, text) == (variables["input"].upper()[:7], variables["on-input"].upper()[:7])
        assert _look(dialog.query_one("#filter_pattern"))[:2] == (fill, text)
