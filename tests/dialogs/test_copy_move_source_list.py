"""The source list of ``CopyMoveFilesDialog`` takes the input colours of the Filename field: fill ``$input``, edge = fill, readable text."""

from __future__ import annotations

from pathlib import Path, PurePath
from typing import ClassVar, cast
from unittest.mock import MagicMock

import pytest
from textual.app import App, ComposeResult
from textual.color import Color
from textual.widgets import Input, Static

import nova_navigator
from nova_navigator.dialogs.files_dialog import CopyMoveFilesDialog
from nova_navigator.vfs.filesystem import VPath
from nova_navigator.widgets import NoSelectListView
from nova_widgets.theme import SHIPPED_ORDER, build_textual_theme, load_themes, shipped_themes_dir, textual_widgets_css, variable_defaults
from nova_widgets.theme.contrast.model import Kind, threshold_for
from nova_widgets.theme.model import ResolvedTheme
from nova_widgets.theme.wcag import contrast_ratio

_THEMES = load_themes([shipped_themes_dir()]).themes


class _App(App[None]):
    CSS_PATH: ClassVar[list[str | PurePath]] = [Path(nova_navigator.__file__).parent / "nn.tcss", textual_widgets_css()]

    def __init__(self, theme: ResolvedTheme) -> None:
        super().__init__()
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        return iter([])

    async def on_mount(self) -> None:
        await self.push_screen(CopyMoveFilesDialog([_path("a.txt")], _path("d"), move=False))


def _path(name: str) -> VPath:
    path = MagicMock(spec=VPath)
    path.name = name
    path.compact_path_str = "/some/path"
    return cast("VPath", path)


@pytest.mark.asyncio
@pytest.mark.parametrize("name", SHIPPED_ORDER)
async def test_source_list_uses_the_filename_input_colours(name: str) -> None:
    app = _App(_THEMES[name])
    async with app.run_test(size=(80, 40)) as pilot:
        await pilot.pause()
        app.screen.set_focus(None)
        await pilot.pause()
        field = app.screen.query_one("#filename_input", Input)
        listing = app.screen.query_one(NoSelectListView)
        fill = listing.styles.background
        assert fill.hex == field.styles.background.hex
        assert listing.styles.border_top[1].hex == fill.hex  # edge = fill
        style = listing.query_one(Static).rich_style  # as drawn: auto colours resolved against the effective fill
        assert style.color is not None
        assert style.bgcolor is not None
        text = Color.from_rich_color(style.color)
        drawn_fill = Color.from_rich_color(style.bgcolor)
        assert drawn_fill.hex == fill.hex
        assert text.hex == field.styles.color.hex  # the field's own text colour
        # The list is never less readable than the field it matches (solarized-light's $on-input is 3.71:1, accepted in contrast_expected.py).
        field_ratio = contrast_ratio(field.styles.color.rgb, field.styles.background.rgb)
        floor = min(threshold_for(Kind.TEXT), field_ratio)
        assert contrast_ratio(text.rgb, drawn_fill.rgb) >= floor, f"{name}: {text.hex} on {drawn_fill.hex}"
