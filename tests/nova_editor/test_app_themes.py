"""Themes in the standalone nova_edit (REQ-19, REQ-20).

The navigator's user themes are checked from the navigator side, in
tests/nova_navigator/themes/test_nova_edit_independence.py, because that test needs both
apps and nova_editor tests stay free of nova_navigator imports.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from textual.pilot import Pilot

from nova_editor.app import NovaEditApp, build_app
from nova_editor.screen import EditorScreen
from nova_editor.settings import EditSettings
from nova_widgets.theme import SHIPPED_ORDER
from nova_widgets.theme_picker import ThemePicker
from tests.nova_editor.helpers_view import wait_until
from tests.nova_editor.view_menu import NARROW, choose_view_item


def _app(config_dir: Path) -> NovaEditApp:
    return NovaEditApp(settings=EditSettings(config_dir))


def _notices(app: NovaEditApp) -> list[tuple[str, str, str]]:
    """Notifications currently held by the app as (title, message, severity); test-only private access."""
    return [(n.title, n.message, n.severity) for n in app._notifications]


async def _open_picker(app: NovaEditApp, pilot: Pilot[None]) -> ThemePicker:
    screen = app.screen
    assert isinstance(screen, EditorScreen)
    screen.action_theme_picker()
    await pilot.pause()
    picker = app.screen
    assert isinstance(picker, ThemePicker)
    return picker


@pytest.mark.asyncio
async def test_default_is_nova_dark_with_only_the_shipped_themes(tmp_path: Path) -> None:
    app = _app(tmp_path)
    assert app.theme == "nova-dark"  # set in __init__, before any frame
    assert sorted(app.available_themes) == sorted(SHIPPED_ORDER)
    async with app.run_test() as pilot:
        await pilot.pause()
        picker = await _open_picker(app, pilot)
        assert picker._names == list(SHIPPED_ORDER)


@pytest.mark.asyncio
async def test_view_menu_theme_item_opens_the_picker(tmp_path: Path) -> None:
    app = _app(tmp_path)
    async with app.run_test(size=NARROW) as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, EditorScreen)
        await choose_view_item(pilot, screen, "Theme…")
        await wait_until(pilot, lambda: isinstance(app.screen, ThemePicker))
        picker = app.screen
        assert isinstance(picker, ThemePicker)
        assert picker._names == list(SHIPPED_ORDER)


@pytest.mark.asyncio
async def test_preview_then_escape_restores_and_writes_nothing(tmp_path: Path) -> None:
    app = _app(tmp_path)
    async with app.run_test() as pilot:
        await pilot.pause()
        await _open_picker(app, pilot)
        await pilot.press("down")
        await pilot.pause()
        assert app.theme == "nova-light"
        await pilot.press("escape")
        await pilot.pause()
        assert app.theme == "nova-dark"
    assert not (tmp_path / "settings.toml").exists()


@pytest.mark.asyncio
async def test_enter_confirms_saves_and_persists_across_restarts(tmp_path: Path) -> None:
    app = _app(tmp_path)
    async with app.run_test() as pilot:
        await pilot.pause()
        await _open_picker(app, pilot)
        await pilot.press("down", "enter")
        await pilot.pause()
        assert app.theme == "nova-light"
    assert EditSettings(tmp_path).theme == "nova-light"
    again = _app(tmp_path)
    assert again.theme == "nova-light"  # active before the first frame
    async with again.run_test() as pilot:
        await pilot.pause()
        assert again.theme == "nova-light"


@pytest.mark.asyncio
async def test_save_failure_keeps_the_chosen_theme_and_reports_an_error(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x")  # a file where the config directory should be: every save fails
    app = NovaEditApp(settings=EditSettings(blocker / "sub"))
    async with app.run_test() as pilot:
        await pilot.pause()
        await _open_picker(app, pilot)
        await pilot.press("down", "enter")
        await pilot.pause()
        assert app.theme == "nova-light"  # the choice stays active for this session
        errors = [(title, severity) for title, msg, severity in _notices(app) if "Cannot save the theme" in msg]
        assert ("Settings", "error") in errors
    assert EditSettings(blocker / "sub").theme == ""  # nothing was saved


@pytest.mark.asyncio
async def test_unknown_saved_theme_falls_back_and_keeps_the_file(tmp_path: Path) -> None:
    (tmp_path / "settings.toml").write_text('[general]\ntheme = "gone"\n')
    app = _app(tmp_path)
    assert app.theme == "nova-dark"
    async with app.run_test() as pilot:
        await pilot.pause()
        assert any("gone" in message for _title, message, _severity in _notices(app))
    assert EditSettings(tmp_path).theme == "gone"


def test_build_app_reads_the_saved_theme_from_config_dir(tmp_path: Path) -> None:
    EditSettings(tmp_path).save_theme("nord")
    assert build_app(["--config-dir", str(tmp_path)]).theme == "nord"


@pytest.mark.asyncio
async def test_status_line_text_is_textual_text_over_the_panel(tmp_path: Path) -> None:
    """Nova dark = 732fa39: `$text` (`auto 87%`) over the panel is #E2E3E5, not the plain foreground #E0E0E0."""
    app = _app(tmp_path)
    async with app.run_test() as pilot:
        await pilot.pause()
        status = app.screen.query_one("#status_line")
        assert status.rich_style.color is not None
        assert status.rich_style.color.get_truecolor().hex.upper() == "#E2E3E5"
