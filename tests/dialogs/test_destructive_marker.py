"""The destructive marker (DEC-106, DEC-107): ``Dialog.DESTRUCTIVE``, ``ResponseRequest.destructive`` and the ``-destructive`` class on ``#dialog_box``.

With the destructive keys unset a marked or flagged dialog draws exactly what the unmarked one draws, in all ten themes.
"""

from __future__ import annotations

import ast
import dataclasses
import threading
from collections.abc import Callable, Generator
from pathlib import Path, PurePath
from typing import Any, ClassVar
from unittest.mock import patch

import pytest
from textual.app import App, ComposeResult
from textual.color import Color
from textual.screen import Screen

from nova_navigator.dialogs.files_dialog import DeleteFilesDialog
from nova_navigator.dialogs.response_dialog import OverwriteResponseDialog, ResponseDialog
from nova_navigator.scheduler import ResponseRequest
from nova_navigator.scheduler.context import TaskContext, TaskStatus, _SubtaskTracker
from nova_widgets import Button, Dialog, Response
from nova_widgets.theme import SHIPPED_ORDER, build_textual_theme, load_themes, shipped_themes_dir, textual_widgets_css, variable_defaults
from nova_widgets.theme.model import ResolvedTheme
from tests.nova_widgets.theme.key_sets import DESTRUCTIVE_KEYS

SRC = Path(__file__).resolve().parents[2] / "src"
THEMES = load_themes([shipped_themes_dir()]).themes


def _request(dialog_type: str | None = None, destructive: bool = False) -> ResponseRequest:
    return ResponseRequest("Overwrite", [Response.YES, Response.NO], "File exists.", dialog_type=dialog_type, destructive=destructive)


@pytest.fixture(autouse=True)
def patch_format_size() -> Generator[None, None, None]:
    """Avoid the GlobalConfig dependency inside OverwriteResponseDialog._details_content."""
    with patch("nova_navigator.dialogs.response_dialog.format_size", side_effect=lambda n: f"{n}B"):
        yield


class _Plain(Dialog):
    pass


class _Marked(Dialog):
    DESTRUCTIVE: ClassVar[bool] = True


class _Host(App[None]):
    CSS_PATH: ClassVar[list[str | PurePath]] = [textual_widgets_css()]

    def __init__(self, theme: ResolvedTheme, make: Callable[[], Screen[object]]) -> None:
        super().__init__()
        self._make = make
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        return iter([])

    async def on_mount(self) -> None:
        await self.push_screen(self._make())


def _theme(name: str, **ui: str) -> ResolvedTheme:
    base = THEMES[name]
    kept = {key: value for key, value in base.ui.items() if key not in DESTRUCTIVE_KEYS}
    return dataclasses.replace(base, ui={**kept, **ui})


def _look(app: App[None]) -> dict[str, Any]:
    box = app.screen.query_one("#dialog_box")
    look: dict[str, Any] = {
        "bg": box.styles.background,
        "fg": box.styles.color,
        "border": box.styles.border_top,
        "title": box.styles.border_title_color,
    }
    for button in app.screen.query(Button):
        look[f"button-{button.id}"] = (button.styles.background, button.styles.color, button.styles.border_top)
    return look


async def _render(theme: ResolvedTheme, make: Callable[[], Screen[object]]) -> tuple[dict[str, Any], bool]:
    app = _Host(theme, make)
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        return _look(app), app.screen.query_one("#dialog_box").has_class("-destructive")


# ── marker and flag ──────────────────────────────────────────────────────────


def test_dialog_is_not_destructive_by_default() -> None:
    assert Dialog.DESTRUCTIVE is False


def test_delete_dialog_is_destructive() -> None:
    assert DeleteFilesDialog.DESTRUCTIVE is True


def test_response_request_flag_defaults_to_false() -> None:
    assert _request().destructive is False
    assert _request(destructive=True).destructive is True


@pytest.mark.asyncio
@pytest.mark.parametrize("flag", [False, True])
async def test_request_response_passes_the_flag(flag: bool) -> None:
    seen: list[ResponseRequest] = []

    async def requester(request: ResponseRequest) -> Response:
        seen.append(request)
        return Response.YES

    status = TaskStatus(cancel_event=threading.Event(), progress_callback=lambda _: None)
    ctx = TaskContext(_status=status, _response_requester=requester, _subtask_tracker=_SubtaskTracker())
    await ctx.request_response("t", [Response.YES], "m", destructive=flag)
    assert seen[0].destructive is flag
    await ctx.request_response("t", [Response.YES], "m")
    assert seen[1].destructive is False


def _calls(path: str, name: str) -> list[ast.Call]:
    tree = ast.parse((SRC / path).read_text(encoding="utf-8"))
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call) and (getattr(node.func, "attr", None) == name or getattr(node.func, "id", None) == name)]


def _destructive(call: ast.Call) -> bool:
    return any(kw.arg == "destructive" and isinstance(kw.value, ast.Constant) and kw.value.value is True for kw in call.keywords)


@pytest.mark.parametrize(("path", "count"), [("nova_navigator/filemanager/tasks.py", 4), ("nova_navigator/local_copies/tasks.py", 2)])
def test_every_caller_flags_its_prompt(path: str, count: int) -> None:
    calls = _calls(path, "request_response")
    assert len(calls) == count
    assert all(_destructive(call) for call in calls)


def test_the_response_view_is_not_flagged() -> None:
    (call,) = _calls("tools/theme_screenshots.py", "ResponseRequest")
    assert not any(kw.arg == "destructive" for kw in call.keywords)


# ── class on the box ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_box_class_follows_the_marker() -> None:
    assert (await _render(_theme("nova-dark"), lambda: _Plain("T")))[1] is False
    assert (await _render(_theme("nova-dark"), lambda: _Marked("T")))[1] is True


@pytest.mark.asyncio
@pytest.mark.parametrize("flag", [False, True])
@pytest.mark.parametrize("dialog_type", [None, "overwrite"])
async def test_response_box_class_follows_the_request(flag: bool, dialog_type: str | None) -> None:
    request = _request(dialog_type, flag)
    dialog_class = OverwriteResponseDialog if dialog_type else ResponseDialog
    assert (await _render(_theme("nova-dark"), lambda: dialog_class(request)))[1] is flag


# ── keys unset: today's colours in all ten themes ────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("name", SHIPPED_ORDER)
async def test_marked_dialog_equals_unmarked_with_keys_unset(name: str) -> None:
    plain, _ = await _render(_theme(name), lambda: _Plain("T"))
    marked, has_class = await _render(_theme(name), lambda: _Marked("T"))
    assert has_class
    assert marked == plain


@pytest.mark.asyncio
@pytest.mark.parametrize("name", SHIPPED_ORDER)
async def test_flagged_response_equals_unflagged_with_keys_unset(name: str) -> None:
    plain, _ = await _render(_theme(name), lambda: ResponseDialog(_request()))
    flagged, has_class = await _render(_theme(name), lambda: ResponseDialog(_request(destructive=True)))
    assert has_class
    assert flagged == plain


# ── keys set: only the marked / flagged dialog changes ───────────────────────

KEYS = {
    "destructive-box": "#112233", "on-destructive-box": "#FFEEDD", "destructive-frame": "#334455", "destructive-title": "#556677",
    "destructive-button": "#778899", "on-destructive-button": "#EEEEEE", "destructive-button-focus": "#99AABB", "on-destructive-button-focus": "#111111",
}  # fmt: skip


@pytest.mark.asyncio
async def test_keys_restyle_the_marked_dialog_and_its_buttons_only() -> None:
    theme = _theme("nova-dark", **KEYS)
    plain, _ = await _render(theme, lambda: _Plain("T"))
    marked, _ = await _render(theme, lambda: _Marked("T"))
    assert marked["bg"] == Color.parse("#112233")
    assert marked["fg"] == Color.parse("#FFEEDD")
    assert marked["title"] == Color.parse("#556677")
    assert marked["border"] == ("round", Color.parse("#334455"))
    assert plain["bg"] != Color.parse("#112233")
    fills = {Color.parse("#778899"), Color.parse("#99AABB")}  # the OK button is focused: focus fill
    assert {v[0] for k, v in marked.items() if k.startswith("button-")} <= fills
    assert not {v[0] for k, v in plain.items() if k.startswith("button-")} & fills


@pytest.mark.asyncio
async def test_keys_restyle_the_flagged_response_dialog_only() -> None:
    theme = _theme("nova-dark", **KEYS)
    plain, _ = await _render(theme, lambda: ResponseDialog(_request()))
    flagged, _ = await _render(theme, lambda: ResponseDialog(_request(destructive=True)))
    assert flagged["bg"] == Color.parse("#112233")
    assert flagged["fg"] == Color.parse("#FFEEDD")
    assert flagged["title"] == Color.parse("#556677")
    assert flagged["border"] == ("round", Color.parse("#334455"))
    assert plain["bg"] != Color.parse("#112233")


def test_no_new_dialog_class_for_the_dialog_tester() -> None:
    text = (SRC / "tools/dialog_tester.py").read_text(encoding="utf-8")
    assert "_Marked" not in text
    assert "DeleteFilesDialog" in text
