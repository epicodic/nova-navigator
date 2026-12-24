"""Tests for KeybindingsDialog."""

from __future__ import annotations

import gc
import weakref
from pathlib import Path
from typing import cast

import pytest
from rich.style import Style
from rich.text import Text
from textual.dom import DOMNode
from textual.geometry import Region

from nova_widgets import KeybindingsConfig, KeybindingsDialog
from nova_widgets.action import Action
from nova_widgets.data_table import DataTable
from nova_widgets.keybindings_dialog import KeyCaptureDialog
from nova_widgets.keymap.key_sequence import KeyFormatStyle
from nova_widgets.theme_watch import stop_watching_app_theme


def _make_actions() -> list[Action]:
    return [
        Action(
            "Copy",
            id="browser.copy",
            action="copy_or_move_files(False)",
            description="Copy files to the other panel",
            shortcut="f5",
            show=True,
        ),
        Action(
            "Move",
            id="browser.move",
            action="copy_or_move_files(True)",
            description="Move files to the other panel",
            shortcut="f6",
            show=True,
        ),
        Action(
            "Delete",
            id="browser.delete",
            action="delete_files",
            description="Delete selected files",
            shortcut="f8",
            show=True,
        ),
    ]


@pytest.mark.asyncio
async def test_keybindings_dialog_shows_actions(tmp_path: Path) -> None:
    from textual.app import App, ComposeResult
    from textual.widgets import DataTable

    actions = _make_actions()
    cfg = KeybindingsConfig(tmp_path)
    dialog = KeybindingsDialog(actions=actions, config=cfg)

    class TestApp(App[None]):
        def compose(self) -> ComposeResult:
            return iter([])

        async def on_mount(self) -> None:
            await self.push_screen(dialog)

    app = TestApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        tables = list(app.screen.query(DataTable))
        assert len(tables) == 1
        # The table should have rows for each action
        table = tables[0]
        assert table.row_count == len(actions)


def test_keybindings_dialog_default_key_display_style(tmp_path: Path) -> None:
    actions = _make_actions()
    cfg = KeybindingsConfig(tmp_path)
    dialog = KeybindingsDialog(actions=actions, config=cfg, key_display_style=None)
    assert dialog._key_display_style == KeyFormatStyle.CLASSIC


def test_keybindings_dialog_forwards_key_display_style(tmp_path: Path) -> None:
    actions = _make_actions()
    cfg = KeybindingsConfig(tmp_path)
    dialog = KeybindingsDialog(
        actions=actions,
        config=cfg,
        key_display_style=KeyFormatStyle.EMACS,
    )
    assert dialog._key_display_style == KeyFormatStyle.EMACS


async def _accept_dialog(dialog: KeybindingsDialog) -> None:
    from textual.app import App, ComposeResult

    class HostApp(App[None]):
        def compose(self) -> ComposeResult:
            return iter([])

        async def on_mount(self) -> None:
            await self.push_screen(dialog)

    app = HostApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        assert not isinstance(app.screen, KeybindingsDialog)


@pytest.mark.asyncio
async def test_saving_keeps_an_unmapped_action_unmapped(tmp_path: Path) -> None:
    config = KeybindingsConfig(tmp_path)
    config.save({"browser.copy": None})
    actions = _make_actions()
    await _accept_dialog(KeybindingsDialog(actions=actions, config=config))
    reloaded = KeybindingsConfig(tmp_path).resolve(actions)
    assert "browser.copy" not in reloaded
    assert str(reloaded["browser.move"]) == "f6"


@pytest.mark.asyncio
async def test_saving_writes_nothing_for_an_action_without_default_and_override(
    tmp_path: Path,
) -> None:
    config = KeybindingsConfig(tmp_path)
    actions = [*_make_actions(), Action("Extra", id="browser.extra", action="extra")]
    await _accept_dialog(KeybindingsDialog(actions=actions, config=config))
    assert "browser.extra" not in (tmp_path / "keybindings.toml").read_text()


def test_badges_use_the_given_style() -> None:
    from rich.style import Style
    from rich.text import Text

    from nova_widgets.keybindings_dialog import _format_key_sequence_badges
    from nova_widgets.keymap.key_sequence import KeyFormatStyle, KeySequence

    badge = Style(bold=True, color="red", bgcolor="blue")
    sequence = KeySequence.parse("ctrl+k")
    text = _format_key_sequence_badges(sequence, KeyFormatStyle.CLASSIC, badge)
    assert isinstance(text, Text)
    assert text.spans
    assert all(span.style == badge for span in text.spans)


@pytest.mark.asyncio
async def test_badge_component_style_follows_the_theme(tmp_path: Path) -> None:
    from textual.app import App, ComposeResult

    dialog = KeybindingsDialog(actions=_make_actions(), config=KeybindingsConfig(tmp_path))

    class HostApp(App[None]):
        def compose(self) -> ComposeResult:
            return iter([])

        async def on_mount(self) -> None:
            await self.push_screen(dialog)

    app = HostApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        app.theme = "textual-dark"
        await pilot.pause()
        dark = dialog.get_component_rich_style("keybindings-dialog--key-badge", partial=True)
        app.theme = "textual-light"
        await pilot.pause()
        light = dialog.get_component_rich_style("keybindings-dialog--key-badge", partial=True)
        assert dark.bold
        assert light.bold
        assert dark.bgcolor != light.bgcolor


def _rendered_badge_colors(table: DataTable) -> set[str]:
    """Background colors of the table as it is drawn now, not the style the cells were built with."""
    region = Region(0, 0, table.outer_size.width, table.outer_size.height)
    colors: set[str] = set()
    for strip in table.render_lines(region):
        for segment in strip:
            style = segment.style
            if style is not None and style.bgcolor is not None and style.bgcolor.triplet is not None:
                colors.add(style.bgcolor.triplet.hex.lower())
    return colors


@pytest.mark.asyncio
async def test_rendered_badge_cells_follow_the_theme(tmp_path: Path) -> None:
    from textual.app import App, ComposeResult

    dialog = KeybindingsDialog(actions=_make_actions(), config=KeybindingsConfig(tmp_path))

    class HostApp(App[None]):
        def compose(self) -> ComposeResult:
            return iter([])

        async def on_mount(self) -> None:
            await self.push_screen(dialog)

    app = HostApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        app.theme = "textual-dark"
        await pilot.pause()
        dark = dialog.get_component_rich_style("keybindings-dialog--key-badge", partial=True).bgcolor
        assert dark is not None
        assert dark.triplet is not None
        assert dark.triplet.hex.lower() in _rendered_badge_colors(dialog._table)
        app.theme = "textual-light"
        await pilot.pause()
        light = dialog.get_component_rich_style("keybindings-dialog--key-badge", partial=True).bgcolor
        assert light is not None
        assert light.triplet is not None
        assert light != dark
        rendered = _rendered_badge_colors(dialog._table)
        assert light.triplet.hex.lower() in rendered, "badge cells keep the color of the previous theme"
        assert dark.triplet.hex.lower() not in rendered


@pytest.mark.asyncio
async def test_key_capture_badge_follows_the_theme() -> None:
    from textual.app import App, ComposeResult

    dialog = KeyCaptureDialog(_make_actions()[0])

    class HostApp(App[None]):
        def compose(self) -> ComposeResult:
            return iter([])

        async def on_mount(self) -> None:
            await self.push_screen(dialog)

    app = HostApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await pilot.press("f5")
        await pilot.pause()
        app.theme = "textual-light"
        await pilot.pause()
        badge = dialog.get_component_rich_style("keybindings-dialog--key-badge", partial=True)
        content = dialog._sequence_display.content
        assert isinstance(content, Text)
        assert content.spans
        styles = [span.style for span in content.spans]
        assert all(isinstance(style, Style) for style in styles)
        assert {style.bgcolor for style in styles if isinstance(style, Style)} == {badge.bgcolor}


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["keybindings", "key_capture"])
async def test_closed_dialog_is_released_and_ignores_theme_changes(kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from textual.app import App, ComposeResult

    dialog_cls = KeybindingsDialog if kind == "keybindings" else KeyCaptureDialog
    refreshed: list[KeybindingsDialog | KeyCaptureDialog] = []

    def record_theme_change(self: KeybindingsDialog | KeyCaptureDialog) -> None:
        refreshed.append(self)

    monkeypatch.setattr(dialog_cls, "_on_theme_changed", record_theme_change)
    if kind == "keybindings":
        dialog: KeybindingsDialog | KeyCaptureDialog = KeybindingsDialog(actions=_make_actions(), config=KeybindingsConfig(tmp_path))
    else:
        dialog = KeyCaptureDialog(_make_actions()[0])
    # The host holds the dialog only through this list, so the test can drop its reference after close.
    hosted: list[KeybindingsDialog | KeyCaptureDialog] = [dialog]
    del dialog

    class HostApp(App[None]):
        def compose(self) -> ComposeResult:
            return iter([])

        def on_mount(self) -> None:
            self.push_screen(hosted[0])

    app = HostApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        dialog_ref = weakref.ref(hosted[0])

        app.theme = "textual-light"
        await pilot.pause()
        assert len(refreshed) == 1
        assert isinstance(refreshed[0], dialog_cls)
        refreshed.clear()

        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, dialog_cls)

        hosted.clear()
        gc.collect()
        assert dialog_ref() is None, "closed dialog is still referenced"

        app.theme = "textual-dark"
        await pilot.pause()
        assert refreshed == []


_WATCHERS_ATTR = "__watchers"


class _FakeApp:
    """Stands in for a Textual App whose private watcher registry has the given shape."""

    def __init__(self, watchers: object) -> None:
        setattr(self, _WATCHERS_ATTR, watchers)


class _FakeOwner:
    def __init__(self, app: _FakeApp) -> None:
        self.app = app


_UNEXPECTED_WATCHER_SHAPES: list[object] = [
    None,
    [],
    {},
    {"theme": None},
    {"theme": ("not", "a list")},
]


@pytest.mark.parametrize("watchers", _UNEXPECTED_WATCHER_SHAPES, ids=repr)
def test_stop_watching_app_theme_ignores_unexpected_watcher_shape(watchers: object) -> None:
    owner = _FakeOwner(_FakeApp(watchers))
    stop_watching_app_theme(cast("DOMNode", owner))
    assert getattr(owner.app, _WATCHERS_ATTR) is watchers
