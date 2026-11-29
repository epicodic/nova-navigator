"""File-type colors given by theme color names in DirectoryBrowser."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest
from rich.style import Style
from textual.theme import Theme

from nova_navigator.config import conf_, loader
from nova_navigator.config.filetypes import FileTypeConfig
from nova_navigator.vfs.vpath import VPath
from nova_navigator.widgets.directory_browser import DirectoryBrowser
from tests._utils.mock_filesystem import MockFilesystem
from tests.widgets._directory_browser_fixtures import run_browser


def _fs() -> MockFilesystem:
    return MockFilesystem({"/home/user/a.zip": b"x", "/home/user/b.txt": b"y"})


def _install_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, toml: str) -> None:
    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", tmp_path)
    (tmp_path / "filetypes.toml").write_text(toml)
    monkeypatch.setattr(conf_, "filetypes", FileTypeConfig.load())


def _themes(browser: DirectoryBrowser) -> None:
    app = browser.app
    app.register_theme(
        Theme(
            name="ft-a",
            primary="#0178D4",
            variables={"ft-archive": "#112233", "ft-default": "#aaaaaa"},
        )
    )
    app.register_theme(
        Theme(
            name="ft-b",
            primary="#0178D4",
            variables={"ft-archive": "#445566", "ft-default": "#bbbbbb"},
        )
    )


def _color(browser: DirectoryBrowser, name: str) -> str | None:
    vp = VPath(PurePosixPath(f"/home/user/{name}"), _fs())
    style = Style.combine(browser._highlight_style(vp))
    return style.color.get_truecolor().hex if style.color is not None else None


def _rendered_color(browser: DirectoryBrowser, text: str) -> str | None:
    for y in range(browser.size.height):
        for segment in browser.render_line(y):
            if text in segment.text and segment.style is not None and segment.style.color is not None:
                return segment.style.color.get_truecolor().hex
    return None


_TOML = '[default]\nopen = "xdg-open %f"\n\n[archives]\nmimetype = "application/zip"\ncolor = "$archive"\n'


@pytest.mark.asyncio
async def test_theme_name_renders_active_theme_color_and_switch_recolors_without_reload(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_config(tmp_path, monkeypatch, _TOML)
    async with run_browser(_fs()) as (pilot, browser, _msgs):
        _themes(browser)
        items_before = browser._shown_items
        pilot.app.theme = "ft-a"
        await pilot.pause()
        assert _color(browser, "a.zip") == "#112233"
        assert _rendered_color(browser, "a.zip") == "#112233"
        pilot.app.theme = "ft-b"
        await pilot.pause()
        assert _color(browser, "a.zip") == "#445566"
        assert _rendered_color(browser, "a.zip") == "#445566"
        assert browser._shown_items is items_before


@pytest.mark.asyncio
async def test_unknown_name_uses_default_color_and_notifies_exactly_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_config(tmp_path, monkeypatch, _TOML.replace("$archive", "$nope"))
    async with run_browser(_fs()) as (pilot, browser, _msgs):
        _themes(browser)
        pilot.app.theme = "ft-a"
        await pilot.pause()
        assert _color(browser, "a.zip") == "#aaaaaa"
        pilot.app.theme = "ft-b"
        await pilot.pause()
        assert _color(browser, "a.zip") == "#bbbbbb"
        browser.refresh()
        await pilot.pause()
        notes = [n for n in pilot.app._notifications if "archives" in n.message]
        assert len(notes) == 1
        assert "$nope" in notes[0].message


@pytest.mark.asyncio
async def test_hex_entry_is_unchanged_in_every_theme(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _install_config(tmp_path, monkeypatch, _TOML.replace("$archive", "#FF0000"))
    async with run_browser(_fs()) as (pilot, browser, _msgs):
        _themes(browser)
        for theme in ("ft-a", "ft-b"):
            pilot.app.theme = theme
            await pilot.pause()
            assert _color(browser, "a.zip") == "#ff0000"
            assert _rendered_color(browser, "a.zip") == "#ff0000"
        assert not pilot.app._notifications
