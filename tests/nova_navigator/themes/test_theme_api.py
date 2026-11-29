"""Tests for NovaNavigator.apply_theme / save_theme / theme_names / selected_theme_name."""

from __future__ import annotations

from pathlib import Path

import pytest

import nova_navigator as nova_navigator_package
from tests.nova_navigator.themes.support import MY_BLUE, ThemeEnv


@pytest.mark.asyncio
async def test_apply_theme_previews_without_saving(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        app.apply_theme("nord")
        await pilot.pause()
        assert app.theme == "nord"
        assert app.selected_theme_name == "nova-dark"
        assert "nord" not in theme_env.settings_file.read_text()


@pytest.mark.asyncio
async def test_save_theme_applies_and_writes_settings(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        app.save_theme("nord")
        await pilot.pause()
        assert app.theme == "nord"
        assert app.selected_theme_name == "nord"
    assert 'theme = "nord"' in theme_env.settings_file.read_text()


@pytest.mark.asyncio
async def test_apply_unknown_theme_raises_key_error(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        with pytest.raises(KeyError):
            app.apply_theme("textual-dark")
        assert app.theme == "nova-dark"


@pytest.mark.asyncio
async def test_theme_names_and_selected_versus_active_after_fallback(theme_env: ThemeEnv) -> None:
    theme_env.write_user_theme("my-blue.toml", MY_BLUE)
    theme_env.write_saved_theme("gone")
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.theme_names[-1] == "my-blue"
        assert app.theme_names == app.theme_service.names
        assert app.selected_theme_name == "gone"
        assert app.theme == "nova-dark"


def test_no_navigator_code_uses_toggle_dark() -> None:
    """Textual's toggle_dark assigns textual-dark/-light, which are not registered in the navigator."""
    root = Path(nova_navigator_package.__file__).parent
    offenders = [str(path) for path in root.rglob("*.py") if "toggle_dark" in path.read_text()]
    assert offenders == []
