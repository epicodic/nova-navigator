"""The cursor row is drawn in one text colour, except a compare colour (ACT11, DEC-41 ruling 3)."""

from __future__ import annotations

import dataclasses
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from textual.color import Color
from textual.message import Message
from textual.pilot import Pilot

from nova_navigator.vfs.types import Stat
from nova_navigator.vfs.vpath import VPath
from nova_navigator.widgets.directory_browser import DirectoryBrowser
from tests._utils.mock_filesystem import MockFilesystem
from tests.widgets._directory_browser_fixtures import DirectoryBrowserTestApp, make_browser

_NN_TCSS = Path(__file__).parents[2] / "src" / "nova_navigator" / "nn.tcss"


class _StyledApp(DirectoryBrowserTestApp):
    """The browser test app with the navigator stylesheet, which styles the row highlight classes."""

    CSS_PATH = str(_NN_TCSS)


@asynccontextmanager
async def run_browser(fs: MockFilesystem) -> AsyncIterator[tuple[Pilot[None], DirectoryBrowser, list[Message]]]:
    browser = make_browser(fs)
    app = _StyledApp(browser)
    async with app.run_test() as pilot:
        await pilot.pause()
        yield pilot, browser, app.messages


class _ExecutableFs(MockFilesystem):
    """A mock whose ``runner`` (no known file type) is executable, so its row has its own highlight colour (``$ft-executable``)."""

    def stat(self, path: VPath) -> Stat:
        stat = super().stat(path)
        return dataclasses.replace(stat, is_executable=True) if path.name == "runner" else stat


def _fs() -> _ExecutableFs:
    return _ExecutableFs({"/home/user/file_a.txt": b"hello", "/home/user/runner": b"0123456789"})


_FIRST_ROW_Y = 1  # screen row of list row 0 (the border takes the first line)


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


@pytest.mark.asyncio
async def test_cursor_row_uses_the_cursor_text_colour_not_the_file_type_colour() -> None:
    async with run_browser(_fs()) as (pilot, browser, _msgs):
        await _put_cursor_on(pilot, browser, "runner")
        assert browser.cursor_row + _FIRST_ROW_Y == _row_of(browser, "runner")
        on_cursor = Color.parse(pilot.app.get_css_variables()["on-cursor"]).hex.lower()[:7]
        assert _row_color(browser, "runner") == on_cursor


@pytest.mark.asyncio
async def test_other_rows_keep_their_file_type_colour() -> None:
    async with run_browser(_fs()) as (pilot, browser, _msgs):
        await _put_cursor_on(pilot, browser, "file_a.txt")
        executable = Color.parse(pilot.app.get_css_variables()["ft-executable"]).hex.lower()[:7]
        assert _row_color(browser, "runner") == executable


@pytest.mark.asyncio
async def test_compare_colour_still_shows_on_the_cursor_row() -> None:
    async with run_browser(_fs()) as (pilot, browser, _msgs):
        browser.set_item_colors({"runner": "highlight-left-only"})
        await _put_cursor_on(pilot, browser, "runner")
        compare = browser.get_component_rich_style("highlight-left-only", partial=True).color
        assert compare is not None
        assert _row_color(browser, "runner") == compare.get_truecolor().hex.lower()
