"""Tests for the ThemePicker dialog."""

import pytest
from textual.app import App, ComposeResult
from textual.widgets import ListView

from nova_widgets import Response
from nova_widgets.theme_picker import ThemePicker

NAMES = ["nova-dark", "nova-light", "nord"]


class _PickerApp(App[None]):
    def __init__(self, picker: ThemePicker) -> None:
        super().__init__()
        self._picker = picker
        self.results: list[Response | None] = []

    def compose(self) -> ComposeResult:
        yield from ()

    def on_mount(self) -> None:
        self.push_screen(self._picker, self.results.append)


def _make(current: str = "nova-dark") -> tuple[ThemePicker, list[str]]:
    previews: list[str] = []
    return ThemePicker(NAMES, current, previews.append), previews


@pytest.mark.asyncio
async def test_initial_highlight_is_current_and_not_previewed() -> None:
    picker, previews = _make("nova-light")
    app = _PickerApp(picker)
    async with app.run_test(size=(80, 30)) as pilot:
        await pilot.pause()
        assert picker.query_one(ListView).index == 1
        assert picker.selected_name == "nova-light"
        assert previews == []


@pytest.mark.asyncio
async def test_cursor_moves_preview_in_order_without_duplicates() -> None:
    picker, previews = _make()
    app = _PickerApp(picker)
    async with app.run_test(size=(80, 30)) as pilot:
        await pilot.pause()
        await pilot.press("down")
        await pilot.pause()
        await pilot.press("down")
        await pilot.pause()
        await pilot.press("up")
        await pilot.pause()
        assert previews == ["nova-light", "nord", "nova-light"]
        assert picker.selected_name == "nova-light"


@pytest.mark.asyncio
async def test_enter_returns_ok_with_highlighted_name() -> None:
    picker, _previews = _make()
    app = _PickerApp(picker)
    async with app.run_test(size=(80, 30)) as pilot:
        await pilot.pause()
        await pilot.press("down", "down")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        assert app.results == [Response.OK]
        assert picker.selected_name == "nord"


@pytest.mark.asyncio
async def test_escape_returns_non_ok() -> None:
    picker, _previews = _make()
    app = _PickerApp(picker)
    async with app.run_test(size=(80, 30)) as pilot:
        await pilot.pause()
        await pilot.press("down")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        assert len(app.results) == 1
        assert app.results[0] != Response.OK


@pytest.mark.asyncio
async def test_ok_and_cancel_buttons() -> None:
    picker, _previews = _make()
    app = _PickerApp(picker)
    async with app.run_test(size=(80, 30)) as pilot:
        await pilot.pause()
        await pilot.click("#OK")
        await pilot.pause()
        assert app.results == [Response.OK]

    picker2, _p2 = _make()
    app2 = _PickerApp(picker2)
    async with app2.run_test(size=(80, 30)) as pilot:
        await pilot.pause()
        await pilot.click("#CANCEL")
        await pilot.pause()
        assert len(app2.results) == 1
        assert app2.results[0] != Response.OK


@pytest.mark.asyncio
async def test_unknown_current_falls_back_to_first_name() -> None:
    picker, _previews = _make("gone")
    app = _PickerApp(picker)
    async with app.run_test(size=(80, 30)) as pilot:
        await pilot.pause()
        assert picker.query_one(ListView).index == 0
        assert picker.selected_name == "nova-dark"
