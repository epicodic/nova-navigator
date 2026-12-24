"""The cursor-row text colour switch (ACT14 Task 6, DEC-40 (2), DEC-60 R1).

``CURSOR_ROW_KEEPS_ITEM_COLOUR`` is ``False`` until the owner answers: the cursor row then has one text colour.
``True`` restores the pre-ACT11 look, where the file-type colour stays on the cursor row.
"""

from __future__ import annotations

import dataclasses
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from textual.color import Color
from textual.pilot import Pilot

from nova_navigator.vfs.types import Stat
from nova_navigator.vfs.vpath import VPath
from nova_navigator.widgets import directory_browser
from nova_navigator.widgets.directory_browser import DirectoryBrowser
from tests._utils.mock_filesystem import MockFilesystem
from tests.widgets._directory_browser_fixtures import DirectoryBrowserTestApp, make_browser

_NN_TCSS = Path(__file__).parents[2] / "src" / "nova_navigator" / "nn.tcss"
_FIRST_ROW_Y = 1  # the border takes the first screen line


class _StyledApp(DirectoryBrowserTestApp):
    CSS_PATH = str(_NN_TCSS)


class _ExecutableFs(MockFilesystem):
    def stat(self, path: VPath) -> Stat:
        stat = super().stat(path)
        return dataclasses.replace(stat, is_executable=True) if path.name == "runner" else stat


def _fs() -> _ExecutableFs:
    return _ExecutableFs({"/home/user/file_a.txt": b"hello", "/home/user/runner": b"0123456789"})


@asynccontextmanager
async def _run(fs: MockFilesystem) -> AsyncIterator[tuple[Pilot[None], DirectoryBrowser]]:
    browser = make_browser(fs)
    app = _StyledApp(browser)
    async with app.run_test() as pilot:
        await pilot.pause()
        yield pilot, browser


def _row_of(browser: DirectoryBrowser, text: str) -> int:
    for y in range(browser.size.height):
        if any(text in segment.text for segment in browser.render_line(y)):
            return y
    return -1


def _row_color(browser: DirectoryBrowser, text: str) -> str | None:
    for segment in browser.render_line(_row_of(browser, text)):
        if text in segment.text and segment.style is not None and segment.style.color is not None:
            return segment.style.color.get_truecolor().hex.lower()
    return None


async def _put_cursor_on(pilot: Pilot[None], browser: DirectoryBrowser, name: str) -> None:
    for _ in range(8):
        if browser.cursor_row + _FIRST_ROW_Y == _row_of(browser, name):
            return
        await pilot.press("down")
        await pilot.pause()


def test_switch_defaults_to_one_cursor_text_colour() -> None:
    assert directory_browser.CURSOR_ROW_KEEPS_ITEM_COLOUR is False


@pytest.mark.asyncio
async def test_default_cursor_row_uses_the_cursor_text_colour() -> None:
    async with _run(_fs()) as (pilot, browser):
        await _put_cursor_on(pilot, browser, "runner")
        on_cursor = Color.parse(pilot.app.get_css_variables()["on-cursor"]).hex.lower()[:7]
        assert _row_color(browser, "runner") == on_cursor


@pytest.mark.asyncio
async def test_switch_on_keeps_the_file_type_colour_on_the_cursor_row(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(directory_browser, "CURSOR_ROW_KEEPS_ITEM_COLOUR", True)
    async with _run(_fs()) as (pilot, browser):
        await _put_cursor_on(pilot, browser, "runner")
        executable = Color.parse(pilot.app.get_css_variables()["ft-executable"]).hex.lower()[:7]
        assert _row_color(browser, "runner") == executable


@pytest.mark.asyncio
async def test_switch_on_compare_colour_still_wins_on_the_cursor_row(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(directory_browser, "CURSOR_ROW_KEEPS_ITEM_COLOUR", True)
    async with _run(_fs()) as (pilot, browser):
        browser.set_item_colors({"runner": "highlight-left-only"})
        await _put_cursor_on(pilot, browser, "runner")
        compare = browser.get_component_rich_style("highlight-left-only", partial=True).color
        assert compare is not None
        assert _row_color(browser, "runner") == compare.get_truecolor().hex.lower()
