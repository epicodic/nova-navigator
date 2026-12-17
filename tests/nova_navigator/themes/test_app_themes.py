"""App-level tests: Nova themes only, saved theme active from the first frame, notices, switching."""

from __future__ import annotations

import pytest
from textual.color import Color

from nova_navigator.nova_navigator import NovaNavigator
from tests.nova_navigator.themes.support import INVALID, MY_BLUE, ThemeEnv

SHIPPED = [
    "nova-dark",
    "nova-light",
    "mc-classic",
    "nord",
    "breeze-dark",
    "breeze-classic",
    "oxygen",
    "oxygen-dark",
    "solarized-dark",
    "solarized-light",
]
NORD_BACKGROUND = "#2E3440"


def _notices(app: NovaNavigator) -> list[tuple[str, str, str]]:
    """Notifications currently held by the app as (title, message, severity); test-only private access."""
    return [(n.title, n.message, n.severity) for n in app._notifications]


@pytest.mark.asyncio
async def test_fresh_config_starts_with_nova_dark(theme_env: ThemeEnv) -> None:
    app = theme_env.make_app()
    assert app.theme == "nova-dark"  # set in __init__, before any frame
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.theme == "nova-dark"
        assert _notices(app) == []


@pytest.mark.asyncio
async def test_saved_nord_is_active_from_the_start(theme_env: ThemeEnv) -> None:
    theme_env.write_saved_theme("nord")
    app = theme_env.make_app()
    assert app.theme == "nord"  # before the app runs: no frame was rendered with another theme
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.theme == "nord"
        background = app.current_theme.background
        assert background is not None
        assert Color.parse(background) == Color.parse(NORD_BACKGROUND)


@pytest.mark.asyncio
async def test_deleted_saved_user_theme_falls_back_keeps_value_and_restores(theme_env: ThemeEnv) -> None:
    theme_env.write_user_theme("my-blue.toml", MY_BLUE)
    theme_env.write_saved_theme("my-blue")
    theme_env.delete_user_theme("my-blue.toml")
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await pilot.pause()
        assert app.theme == "nova-dark"
        titles = [title for title, _message, severity in _notices(app) if severity == "warning"]
        assert titles == ["Theme not available"]
    assert 'theme = "my-blue"' in theme_env.settings_file.read_text()

    theme_env.write_user_theme("my-blue.toml", MY_BLUE)
    restored = theme_env.make_app()
    async with restored.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert restored.theme == "my-blue"
        # my-blue is a user theme with low-contrast pairs: exactly the contrast warning, nothing else.
        assert [title for title, _m, _s in _notices(restored)] == ["Theme contrast"]


@pytest.mark.asyncio
async def test_invalid_user_file_is_skipped_with_exactly_one_notice(theme_env: ThemeEnv) -> None:
    theme_env.write_user_theme("bad.toml", INVALID)
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await pilot.pause()
        notices = _notices(app)
        assert [title for title, _m, _s in notices] == ["Theme file skipped"]
        assert "bad.toml" in notices[0][1]
        assert "bad" not in app.available_themes


@pytest.mark.asyncio
async def test_available_themes_are_exactly_the_nova_set(theme_env: ThemeEnv) -> None:
    theme_env.write_user_theme("my-blue.toml", MY_BLUE)
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert set(app.available_themes) == {*SHIPPED, "my-blue"}
        assert not any(name.startswith("textual-") for name in app.available_themes)
        assert "dracula" not in app.available_themes


@pytest.mark.asyncio
async def test_switching_to_every_theme_after_startup_raises_no_error(theme_env: ThemeEnv) -> None:
    theme_env.write_user_theme("my-blue.toml", MY_BLUE)
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        for name in app.theme_service.names:
            app.theme = name
            await pilot.pause()
            assert app.theme == name


@pytest.mark.asyncio
async def test_notices_are_shown_once_per_start(theme_env: ThemeEnv) -> None:
    theme_env.write_user_theme("bad.toml", INVALID)
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await pilot.pause()
        first = len(_notices(app))
        app._show_theme_notices()
        await pilot.pause()
        assert first == 1
        assert len(_notices(app)) == first
