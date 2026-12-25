"""Settings > General theme field: choices equal the picker list, OK applies and saves, Cancel changes nothing."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from textual.pilot import Pilot
from textual.widgets import Select

from nova_navigator.dialogs.settings_dialog import SettingsDialog
from nova_navigator.nova_navigator import NovaNavigator
from nova_navigator.widgets.model_editor import ModelEditor
from nova_widgets.theme_picker import ThemePicker
from tests.nova_navigator.themes.support import MY_BLUE, ThemeEnv


def _snapshot(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


async def _open_settings(app: NovaNavigator, pilot: Pilot[None]) -> SettingsDialog:
    """Open the settings dialog and return it once all its widgets have mounted.

    A single pause can return while a ``Select`` is not mounted yet; its value is ``Select.NULL`` until then.
    """
    await app.run_action("settings", app.screen)
    for _ in range(200):
        await pilot.pause(0.05)
        if isinstance(app.screen, SettingsDialog) and app.screen.is_mounted:
            return app.screen
    pytest.fail("the settings dialog did not mount within 10 seconds")


def _theme_select(dialog: SettingsDialog) -> Select[Any]:
    control = dialog.query_one("#editor_general", ModelEditor)._field_controls["theme"]
    assert isinstance(control, Select)
    return control


@pytest.mark.asyncio
async def test_theme_select_offers_exactly_the_picker_names(theme_env: ThemeEnv) -> None:
    theme_env.write_user_theme("my-blue.toml", MY_BLUE)
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        dialog = await _open_settings(app, pilot)
        select = _theme_select(dialog)
        assert select.value == app.theme
        for name in app.theme_names:  # assigning an unlisted value to a Select raises
            select.value = name
            assert select.value == name
        await pilot.press("escape")
        await pilot.pause()
        await app.run_action("theme_picker", app.screen)
        await pilot.pause()
        assert isinstance(app.screen, ThemePicker)
        assert app.screen._names == app.theme_names


@pytest.mark.asyncio
async def test_ok_with_changed_theme_applies_and_saves(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        dialog = await _open_settings(app, pilot)
        target = "nord"
        _theme_select(dialog).value = target
        await pilot.pause()
        await pilot.click("#OK")
        await pilot.pause()
        assert app.theme == target
        assert app.selected_theme_name == target
        assert f'theme = "{target}"' in theme_env.settings_file.read_text()


@pytest.mark.asyncio
async def test_cancel_leaves_theme_and_file_unchanged(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        original = app.theme
        before = _snapshot(theme_env.settings_file)
        dialog = await _open_settings(app, pilot)
        _theme_select(dialog).value = "nord"
        await pilot.pause()
        await pilot.click("#CANCEL")
        await pilot.pause()
        assert app.theme == original
        assert _snapshot(theme_env.settings_file) == before


@pytest.mark.asyncio
async def test_missing_saved_theme_survives_ok(theme_env: ThemeEnv) -> None:
    theme_env.write_saved_theme("gone")
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.theme == "nova-dark"  # fallback active, saved value is "gone"
        dialog = await _open_settings(app, pilot)
        assert _theme_select(dialog).value == "gone"
        await pilot.click("#OK")
        await pilot.pause()
        assert app.theme == "nova-dark"
        assert 'theme = "gone"' in theme_env.settings_file.read_text()


@pytest.mark.asyncio
async def test_open_settings_waits_until_a_slow_theme_select_is_ready(theme_env: ThemeEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    compose = Select._compose

    async def compose_late(select: Select[Any]) -> None:
        await asyncio.sleep(0.5)  # longer than the app takes to look idle
        await compose(select)

    theme_env.write_saved_theme("gone")
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        monkeypatch.setattr(Select, "_compose", compose_late)
        dialog = await _open_settings(app, pilot)
        assert _theme_select(dialog).value == "gone"
