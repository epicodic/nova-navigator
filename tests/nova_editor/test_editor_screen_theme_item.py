"""The editor screen offers a Theme item only when the host passes a theme picker."""

import pytest
from textual.app import App, ComposeResult

from nova_editor.screen import EditorScreen


class _Host(App[None]):
    def __init__(self, calls: list[str], offer: bool) -> None:
        super().__init__()
        self._calls = calls
        self._offer = offer

    async def _pick(self) -> None:
        self._calls.append("picked")

    def compose(self) -> ComposeResult:
        return iter(())

    def on_mount(self) -> None:
        self.push_screen(EditorScreen(theme_picker=self._pick if self._offer else None))


@pytest.mark.asyncio
async def test_action_runs_the_host_callable() -> None:
    calls: list[str] = []
    app = _Host(calls, offer=True)
    async with app.run_test() as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, EditorScreen)
        screen.action_theme_picker()
        await pilot.pause()
        assert calls == ["picked"]


@pytest.mark.asyncio
async def test_without_a_callable_there_is_no_item_and_the_action_is_a_no_op() -> None:
    calls: list[str] = []
    app = _Host(calls, offer=False)
    async with app.run_test() as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, EditorScreen)
        assert all(a.id != "editor.theme_picker" for a in screen.ACTIONS)
        screen.action_theme_picker()
        await pilot.pause()
        assert calls == []
