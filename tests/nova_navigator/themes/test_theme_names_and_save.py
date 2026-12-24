"""ACT3 follow-ups: whitespace-stripped theme names and survivable save errors."""

from __future__ import annotations

import pytest

from nova_navigator.config import conf_
from tests.nova_navigator.themes.support import ThemeEnv


@pytest.mark.asyncio
async def test_is_available_ignores_surrounding_whitespace(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.theme_service.is_available(" nord ")
        assert not app.theme_service.is_available("  ")


@pytest.mark.asyncio
async def test_apply_and_save_theme_accept_padded_names_and_store_stripped(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        app.save_theme(" nord ")
        await pilot.pause()
        assert app.theme == "nord"
        assert app.selected_theme_name == "nord"
        assert 'theme = "nord"' in theme_env.settings_file.read_text()
        app.apply_theme(" nova-light\t")
        assert app.theme == "nova-light"


@pytest.mark.asyncio
async def test_selected_theme_name_returns_stripped_saved_value(theme_env: ThemeEnv) -> None:
    theme_env.write_saved_theme(" nord ")
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.selected_theme_name == "nord"
        assert app.theme == "nord"


@pytest.mark.asyncio
async def test_save_theme_unknown_padded_name_still_raises(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        with pytest.raises(KeyError):
            app.save_theme(" no-such-theme ")


@pytest.mark.asyncio
async def test_save_theme_survives_oserror_and_notifies(theme_env: ThemeEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        notices: list[tuple[str, str]] = []

        def fake_notify(message: str, *, severity: str = "information", **_kwargs: object) -> None:
            notices.append((message, severity))

        def failing_save(_self: object) -> None:
            raise OSError("read-only file system")

        monkeypatch.setattr(app, "notify", fake_notify)
        monkeypatch.setattr(type(conf_.settings), "save", failing_save)

        app.save_theme("nord")  # must not raise
        await pilot.pause()

        assert app.theme == "nord"  # stays applied for the session
        assert app.selected_theme_name == "nord"  # in-memory name kept
        assert any("Could not save settings" in m and s == "error" for m, s in notices)
