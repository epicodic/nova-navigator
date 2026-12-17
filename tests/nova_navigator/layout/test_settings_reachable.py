"""The settings dialog keeps every row and the OK/Cancel buttons on the screen at 120x40 (story 008 regression)."""

from __future__ import annotations

import pytest
from textual.app import App, ComposeResult
from textual.widgets import Button, Select
from textual.widgets._select import SelectOverlay

from nova_navigator.config.settings import Settings
from nova_navigator.dialogs.settings_dialog import SettingsDialog
from nova_navigator.widgets.model_editor import ModelEditor

SIZE = (120, 40)


class _App(App[None]):
    def __init__(self, dialog: SettingsDialog) -> None:
        super().__init__()
        self._dialog = dialog

    def compose(self) -> ComposeResult:
        return iter([])

    async def on_mount(self) -> None:
        await self.push_screen(self._dialog)


def _dialog() -> SettingsDialog:
    return SettingsDialog(Settings(), choices={"general": {"theme": ["nova-dark", "nord", "dracula"]}})


@pytest.mark.asyncio
async def test_buttons_are_on_the_screen_and_the_theme_row_is_scrolled_into_view_by_focus() -> None:
    app = _App(_dialog())
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        screen = app.screen.region
        editor = app.screen.query_one("#editor_general", ModelEditor)
        rows = list(editor.query(".me-row"))
        assert len(rows) == 6
        buttons = list(app.screen.query(Button))
        assert len(buttons) == 2
        for button in buttons:
            assert screen.contains_region(button.region), f"button {button.region} outside {screen}"
            assert button.region.bottom <= SIZE[1]
        theme = editor._field_controls["theme"]
        assert theme.region.y >= buttons[0].region.y, "the theme row starts below the pane before it is scrolled to"
        theme.focus()
        await pilot.pause()
        assert editor.region.contains_region(theme.region), f"theme row {theme.region} not inside the pane {editor.region}"
        assert theme.region.bottom <= buttons[0].region.y, "the theme row overlaps the buttons"


@pytest.mark.asyncio
async def test_the_theme_select_overlay_opens_anchored_at_its_row() -> None:
    app = _App(_dialog())
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        select = app.screen.query_one("#editor_general", ModelEditor)._field_controls["theme"]
        assert isinstance(select, Select)
        select.focus()
        await pilot.pause()
        await pilot.click(select)
        await pilot.pause()
        await pilot.pause(0.3)
        assert select.expanded
        overlay = select.query_one(SelectOverlay)
        box = app.screen.query_one("#dialog_box").region
        assert overlay.region.height > 0
        assert overlay.region.x == select.region.x
        assert overlay.region.y >= select.region.y
        assert box.x <= overlay.region.x
        assert overlay.region.right <= box.right
        assert overlay.region.bottom <= app.screen.region.bottom
