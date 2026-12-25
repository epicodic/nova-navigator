"""Integration tests: menu entry opens the theme picker; preview, cancel, confirm."""

from pathlib import Path

import pytest
from textual.pilot import Pilot

from nova_navigator.nova_navigator import MainScreen, NovaNavigator
from nova_widgets.theme_picker import ThemePicker
from tests.nova_navigator.themes.support import MY_BLUE, ThemeEnv


def _snapshot(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


async def _open_picker(app: NovaNavigator, pilot: Pilot[None]) -> ThemePicker:
    await app.run_action("theme_picker", app.screen)
    await pilot.pause()
    assert isinstance(app.screen, ThemePicker)
    return app.screen


def test_theme_picker_action_is_registered() -> None:
    ids = [a.id for a in MainScreen.ACTIONS]
    assert "app.theme_picker" in ids


@pytest.mark.asyncio
async def test_theme_picker_is_in_the_gear_menu(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, MainScreen)
        gear = screen._menu_bar.actions[0]
        assert "app.theme_picker" in [a.id for a in gear.actions]


@pytest.mark.asyncio
async def test_picker_lists_app_theme_names_with_active_highlighted(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        picker = await _open_picker(app, pilot)
        assert picker._names == app.theme_names
        assert picker.selected_name == app.theme


@pytest.mark.asyncio
async def test_cursor_move_applies_theme_immediately(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        picker = await _open_picker(app, pilot)
        await pilot.press("down")
        await pilot.pause()
        assert app.theme == app.theme_names[1]
        assert picker.selected_name == app.theme


@pytest.mark.asyncio
async def test_escape_restores_original_and_leaves_settings_identical(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        original = app.theme
        before = _snapshot(theme_env.settings_file)
        await _open_picker(app, pilot)
        await pilot.press("down", "down", "down")
        await pilot.pause()
        assert app.theme != original
        await pilot.press("escape")
        await pilot.pause()
        assert app.theme == original
        assert not isinstance(app.screen, ThemePicker)
        assert _snapshot(theme_env.settings_file) == before


@pytest.mark.asyncio
async def test_enter_keeps_highlighted_theme_and_saves_by_name(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await _open_picker(app, pilot)
        await pilot.press("down", "down")
        await pilot.pause()
        expected = app.theme_names[2]
        await pilot.press("enter")
        await pilot.pause()
        assert app.theme == expected
        assert app.selected_theme_name == expected
        assert f'theme = "{expected}"' in theme_env.settings_file.read_text()


@pytest.mark.asyncio
async def test_ok_button_saves_and_cancel_button_restores(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        original = app.theme
        await _open_picker(app, pilot)
        await pilot.press("down")
        await pilot.pause()
        await pilot.click("#CANCEL")
        await pilot.pause()
        assert app.theme == original

        await _open_picker(app, pilot)
        await pilot.press("down")
        await pilot.pause()
        expected = app.theme_names[1]
        await pilot.click("#OK")
        await pilot.pause()
        assert app.theme == expected
        assert f'theme = "{expected}"' in theme_env.settings_file.read_text()


@pytest.mark.asyncio
async def test_picker_includes_valid_user_theme(theme_env: ThemeEnv) -> None:
    theme_env.write_user_theme("my-blue.toml", MY_BLUE)
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        picker = await _open_picker(app, pilot)
        assert "my-blue" in picker._names
