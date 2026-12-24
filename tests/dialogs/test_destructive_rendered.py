"""The destructive dialogs as drawn in the ten shipped themes (ACT19, DEC-106, DEC-107).

The Delete dialog and a flagged overwrite prompt show the table's fill, frame, title, text and button colours; the unflagged response dialog keeps today's look.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from unittest.mock import patch

import pytest
from textual.color import Color
from textual.screen import Screen

from nova_navigator.dialogs.files_dialog import DeleteFilesDialog
from nova_navigator.dialogs.response_dialog import OverwriteResponseDialog
from nova_navigator.scheduler import ResponseRequest
from nova_widgets import Response
from nova_widgets.theme import SHIPPED_ORDER, load_themes, shipped_themes_dir
from nova_widgets.theme.derive import derived_variables
from nova_widgets.theme.wcag import contrast_ratio
from tests.dialogs.test_destructive_marker import _Host
from tests.nova_widgets.theme.destructive_expected import EXPECTED

THEMES = load_themes([shipped_themes_dir()]).themes


def _hex(color: Color) -> str:
    return color.hex6.upper()


def _overwrite(destructive: bool = True) -> OverwriteResponseDialog:
    request = ResponseRequest(
        "Overwrite",
        [Response.YES, Response.NO],
        "File exists.",
        dialog_type="overwrite",
        details={"src_name": "a", "src_size": 1, "dst_name": "b", "dst_size": 2},
        destructive=destructive,
    )
    return OverwriteResponseDialog(request)


def _delete() -> DeleteFilesDialog:
    return DeleteFilesDialog([])


async def _draw(name: str, make: Callable[[], Screen[Any]]) -> dict[str, str]:
    app = _Host(THEMES[name], make)
    with patch("nova_navigator.dialogs.response_dialog.format_size", side_effect=lambda n: f"{n}B"):
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            box = app.screen.query_one("#dialog_box")
            seen = {
                "fill": _hex(box.styles.background),
                "text": _hex(box.styles.color),
                "frame": _hex(box.styles.border_top[1]),
                "title": _hex(box.styles.border_title_color),
            }
            focused = app.focused
            assert focused is not None
            seen["focus-fill"] = _hex(focused.styles.background)
            seen["focus-label"] = _hex(focused.styles.color)
            others = [button for button in app.screen.query("Button") if button is not focused]
            assert others
            seen["fill-button"] = _hex(others[0].styles.background)
            seen["label-button"] = _hex(others[0].styles.color)
            if app.screen.query("#file_info"):
                seen["info"] = _hex(app.screen.query_one("#file_info").styles.color)
            return seen


def _check(name: str, seen: dict[str, str]) -> None:
    want = EXPECTED[name]
    assert seen["fill"] == want.box
    assert seen["text"] == want.text
    assert seen["title"] == want.title
    if want.frame is not None:
        assert seen["frame"] == want.frame
    assert contrast_ratio(Color.parse(seen["text"]).rgb, Color.parse(seen["fill"]).rgb) >= 3.0
    assert seen["title"] != seen["fill"]
    assert seen["focus-fill"] != seen["fill-button"]
    assert seen["focus-fill"] != seen["fill"]
    if want.button is not None:
        assert (seen["focus-fill"], seen["focus-label"]) == (want.focus, want.on_focus)


@pytest.mark.asyncio
@pytest.mark.parametrize("name", SHIPPED_ORDER)
async def test_delete_box_in_every_theme(name: str) -> None:
    seen = await _draw(name, _delete)
    _check(name, seen)
    want = EXPECTED[name]
    if want.button is not None:
        assert (seen["fill-button"], seen["label-button"]) == (want.button, want.on_button)


@pytest.mark.asyncio
@pytest.mark.parametrize("name", SHIPPED_ORDER)
async def test_flagged_overwrite_box_in_every_theme(name: str) -> None:
    seen = await _draw(name, _overwrite)
    _check(name, seen)
    want = EXPECTED[name]
    assert seen["info"] == want.text  # the file lines are drawn in the box text colour
    if want.button is not None:
        assert (seen["fill-button"], seen["label-button"]) == (want.button, want.on_button)


@pytest.mark.asyncio
@pytest.mark.parametrize("name", SHIPPED_ORDER)
async def test_unflagged_response_keeps_todays_look(name: str) -> None:
    seen = await _draw(name, lambda: _overwrite(False))
    today = derived_variables({key: value for key, value in THEMES[name].ui.items() if "destructive" not in key})
    assert seen["fill"] == today["response-background"].upper()
    assert seen["text"] == today["on-response-background"].upper()
    assert seen["info"] == today["on-response-background"].upper()


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["nova-dark", "nova-light"])
async def test_nova_overwrite_is_todays_look(name: str) -> None:
    flagged = await _draw(name, _overwrite)
    plain = await _draw(name, lambda: _overwrite(False))
    assert flagged == plain
