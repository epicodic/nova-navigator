"""Render SVG screenshots of the shipped themes: main screen, dialog, gear menu, editor and terminal.

Usage:
    uv run theme_screenshots --out DIR [--root DIR] [--themes a,b] [--views a,b] [--today]

``--today`` renders only ``main-today.svg`` without applying a theme. It is meant to run by path against a
tree at an older commit: ``uv run --project <old-tree> python src/tools/theme_screenshots.py --today --out DIR``.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import gzip
import io
import os
import shutil
import struct
import tarfile
import tempfile
import time
import zlib
from collections.abc import Awaitable, Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from textual.pilot import Pilot

import nova_navigator.nova_navigator as app_module
from nova_navigator import session_state
from nova_navigator.config import conf_, loader
from nova_navigator.dialogs.files_dialog import CopyMoveFilesDialog
from nova_navigator.dialogs.input_name_dialog import InputNameDialog
from nova_navigator.dialogs.response_dialog import ResponseDialog
from nova_navigator.dialogs.settings_dialog import SettingsDialog
from nova_navigator.scheduler import ResponseRequest
from nova_navigator.terminal import terminal as terminal_module
from nova_navigator.terminal.pty_backend import PtyBackend
from nova_navigator.vfs.filesystems import LocalFilesystem
from nova_navigator.widgets.directory_browser import DirectoryBrowser
from nova_widgets import ButtonSpec, MessageBox, Response, ThemePicker

SIZE = (120, 40)
FIXED_MTIME = 1767225600  # 2026-01-01T00:00:00Z
DEFAULT_ROOT = Path(tempfile.gettempdir()) / "nova-theme-shots"  # fixed per host: pane headers print the sample path
THEMES = (
    "breeze-classic",
    "breeze-dark",
    "mc-classic",
    "nord",
    "nova-dark",
    "nova-light",
    "oxygen",
    "oxygen-dark",
    "solarized-dark",
    "solarized-light",
)
TODAY_VIEW = "main"

type _ViewAction = Callable[[app_module.NovaNavigator, Pilot[None]], Awaitable[None]]


class FakePtyBackend(PtyBackend):
    """Test double without a process: the shell never writes, so only the fed bytes reach the screen."""

    def open(self, command: str, rows: int, cols: int) -> int | None:
        return None

    def write(self, data: bytes) -> None:
        return None

    def resize(self, rows: int, cols: int) -> None:
        return None

    def resume(self) -> None:
        return None

    def attach_readers(self, loop: asyncio.AbstractEventLoop, recv_queue: asyncio.Queue[list[object]]) -> None:
        return None

    def detach_readers(self) -> None:
        return None

    def teardown(self) -> None:
        return None


def _png_1x1() -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\xff\x00\x00")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def build_sample(root: Path) -> Path:
    """Recreate ``root/sample`` from scratch with fixed names and fixed mtimes, and return it."""
    sample = root / "sample"
    shutil.rmtree(sample, ignore_errors=True)
    sample.mkdir(parents=True)
    hello = 'def greet(name):\n    return f"hello {name}"\n\nprint(greet("nova"))\n'
    (sample / "hello.py").write_text(hello, encoding="utf-8")
    (sample / "notes.txt").write_text("plain text file\nsecond line\n", encoding="utf-8")
    script = sample / "run.sh"
    script.write_text("#!/bin/sh\necho run\n", encoding="utf-8")
    script.chmod(0o755)
    os.symlink("hello.py", sample / "link_to_hello")
    os.symlink("missing.txt", sample / "broken_link")
    (sample / "pixel.png").write_bytes(_png_1x1())
    (sample / "subdir").mkdir()
    # Gzip header mtime and tar member mtime are fixed, so the archive bytes are stable too.
    payload = b"inside the archive\n"
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        info = tarfile.TarInfo("inside.txt")
        info.size = len(payload)
        info.mtime = FIXED_MTIME
        tar.addfile(info, io.BytesIO(payload))
    with gzip.GzipFile(sample / "archive.tar.gz", "wb", mtime=0) as gz:
        gz.write(buffer.getvalue())
    for entry in sample.iterdir():
        os.utime(entry, (FIXED_MTIME, FIXED_MTIME), follow_symlinks=False)
    os.utime(sample, (FIXED_MTIME, FIXED_MTIME))
    return sample


def _sgr_fg(code: int) -> str:
    return f"\x1b[{code}m████"


def _sgr_bg(code: int) -> str:
    return f"\x1b[{code}m    "


def terminal_payload() -> str:
    """Known terminal content: ANSI fg and bg colors, default colors, 256-color and truecolor strips (CRLF ends)."""
    lines = [
        "$ theme-screenshot",
        "fg30-37 " + "".join(_sgr_fg(code) for code in range(30, 38)) + "\x1b[0m",
        "fg90-97 " + "".join(_sgr_fg(code) for code in range(90, 98)) + "\x1b[0m",
        "bg40-47 " + "".join(_sgr_bg(code) for code in range(40, 48)) + "\x1b[0m",
        "bg100-107 " + "".join(_sgr_bg(code) for code in range(100, 108)) + "\x1b[0m",
        "\x1b[39;49mdefault fg/bg line\x1b[0m",
        "256 fg " + "".join(f"\x1b[38;5;{n}m██" for n in range(16, 256, 5)) + "\x1b[0m",
        "256 bg " + "".join(f"\x1b[48;5;{n}m  " for n in range(16, 256, 5)) + "\x1b[0m",
        "truecolor fg " + "".join(f"\x1b[38;2;{i};{255 - i};128m█" for i in range(0, 256, 4)) + "\x1b[0m",
        "truecolor bg " + "".join(f"\x1b[48;2;{i};128;{255 - i}m  " for i in range(0, 256, 4)) + "\x1b[0m",
        "end",
    ]
    return "\r\n".join(lines) + "\r\n"


async def _view_main(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    """The main screen as it starts, with nothing opened on top."""


async def _view_dialog(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    app.push_screen(
        MessageBox(
            "Delete 2 items?",
            title="Confirm",
            buttons=[ButtonSpec(Response.YES), ButtonSpec(Response.NO)],
        )
    )
    await pilot.pause()


async def _view_error(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    app.push_screen(MessageBox("The folder could not be created.", title="Error", variant="error"))
    await pilot.pause()


async def _view_response(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    request = ResponseRequest(
        title="Confirm action",
        expected_responses=[Response.YES, Response.NO],
        message="Do you want to proceed with this action?",
    )
    app.push_screen(ResponseDialog(request))
    await pilot.pause()


async def _view_input_blurred(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    # The dialog of ``menu-input`` with nothing focused, so the text field is drawn unfocused.
    app.push_screen(InputNameDialog("Create directory", "Name of the new directory:", "new-folder"))
    await pilot.pause()
    app.screen.set_focus(None)
    await pilot.pause()


async def _view_marked(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    # hello.py (the fifth row below the cursor) is marked, so a marked row is drawn next to the cursor row.
    app._main_screen.query(DirectoryBrowser).first().focus()
    await pilot.press("down", "down", "down", "down", "insert")
    await pilot.pause()


async def _view_menu(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    # The first MenuBarItem is the gear menu: settings, key bindings, theme, about, quit.
    await pilot.click(app._main_screen.query("MenuBarItem").first())
    await pilot.pause()


async def _view_menu_input(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    # Textual shows only the top screen, so the highlighted menu row cannot be captured with the dialog on top.
    # The view opens the gear menu, highlights its second row, and then shows a dialog with a focused input.
    await pilot.click(app._main_screen.query("MenuBarItem").first())
    await pilot.pause()
    await pilot.press("down")
    await pilot.pause()
    app.push_screen(InputNameDialog("Create directory", "Name of the new directory:", "new-folder"))
    await pilot.pause()


async def _view_menu_highlight(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    # An open menu-bar menu with its title active and the third row highlighted (nothing on top of it).
    await pilot.click(app._main_screen.query("MenuBarItem").first())
    await pilot.pause()
    await pilot.press("down", "down", "down")
    await pilot.pause()


async def _view_editor(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await app.open_editor(LocalFilesystem.singleton().cwd() / "hello.py")
    await pilot.pause(0.3)


async def _view_copy(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    # The Copy dialog with one source file, so the filename input exists and takes the initial focus.
    cwd = LocalFilesystem.singleton().cwd()
    app.push_screen(CopyMoveFilesDialog([cwd / "hello.py"], cwd, move=False))
    await pilot.pause()


async def _view_settings(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    app.push_screen(SettingsDialog(copy.deepcopy(conf_.settings), choices={"general": {"theme": app.theme_names}}))
    await pilot.pause()


async def _view_theme_picker(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    # The first row is highlighted whatever the applied theme is, so the picker looks the same in every theme.
    app.push_screen(ThemePicker(app.theme_names, app.theme_names[0], lambda _name: None))
    await pilot.pause()


async def _view_terminal(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    main = app._main_screen
    main.action_toggle_maximized_terminal()
    await pilot.pause()
    main._terminal_pool.active_terminal._process_stdout(terminal_payload())
    await pilot.pause()


VIEWS: dict[str, _ViewAction] = {
    "main": _view_main,
    "dialog": _view_dialog,
    "menu": _view_menu,
    "menu-input": _view_menu_input,
    "input-blurred": _view_input_blurred,
    "marked": _view_marked,
    "response": _view_response,
    "error": _view_error,
    "menu-highlight": _view_menu_highlight,
    "editor": _view_editor,
    "terminal": _view_terminal,
    "copy": _view_copy,
    "settings": _view_settings,
    "theme-picker": _view_theme_picker,
}


@contextmanager
def _isolated(config_dir: Path, sample: Path) -> Iterator[None]:
    """Pin what would make a render depend on the host or change it: config, session state, cwd, time zone, PTY, orphans."""
    previous_cwd = Path.cwd()
    previous_tz = os.environ.get("TZ")
    os.environ["TZ"] = "UTC"  # listing times are formatted in local time
    time.tzset()
    os.chdir(sample)  # both panes start in the process cwd
    try:
        with (
            mock.patch.object(loader, "_APP_CONFIG_DIR", config_dir),
            # The app restores the last folder of the right panel from this file, and writes it back when it ends.
            mock.patch.object(session_state, "_STATE_FILE", config_dir / "state.toml"),
            mock.patch.object(app_module, "find_orphans", list),
            mock.patch.object(terminal_module, "LocalPtyBackend", FakePtyBackend),
        ):
            yield
    finally:
        os.chdir(previous_cwd)
        if previous_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = previous_tz
        time.tzset()


async def render_session[T](
    theme: str | None,
    view: str,
    sample: Path,
    config_dir: Path,
    inspect: Callable[[app_module.NovaNavigator, str], T],
    after_view: _ViewAction | None = None,
) -> T:
    """Render *view* with *theme*, then return ``inspect(app, svg)`` while the app is still running.

    *after_view* runs once the view is open (for example to move the focus) before the screen is exported, so
    *inspect* can read the live widgets next to the SVG of the same moment.
    """
    shutil.rmtree(config_dir, ignore_errors=True)
    config_dir.mkdir(parents=True)
    with _isolated(config_dir, sample):
        app = app_module.NovaNavigator(config_dir=config_dir)
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            if theme is not None:
                app.apply_theme(theme)
                await pilot.pause()
            await VIEWS[view](app, pilot)
            if after_view is not None:
                await after_view(app, pilot)
            await pilot.pause(0.3)
            return inspect(app, app.export_screenshot())


async def _render(theme: str | None, view: str, sample: Path, config_dir: Path) -> str:
    return await render_session(theme, view, sample, config_dir, lambda _app, svg: svg)


async def render_view(theme: str, view: str, sample: Path, config_dir: Path) -> str:
    """Return the SVG of *view* with *theme* applied. *sample* must come from :func:`build_sample`."""
    return await _render(theme, view, sample, config_dir)


async def render_today(sample: Path, config_dir: Path) -> str:
    """Return the SVG of the main screen with no theme applied, for comparison with older builds."""
    return await _render(None, TODAY_VIEW, sample, config_dir)


def _names(value: str, allowed: Sequence[str], label: str, parser: argparse.ArgumentParser) -> list[str]:
    names = [part.strip() for part in value.split(",") if part.strip()]
    unknown = [name for name in names if name not in allowed]
    if unknown:
        parser.error(f"unknown {label}(s): {', '.join(unknown)}")
    return names


async def _write_all(jobs: list[tuple[str, str | None, str]], root: Path, out: Path) -> None:
    config_dir = root / "config"
    for name, theme, view in jobs:
        sample = build_sample(root)
        svg = await _render(theme, view, sample, config_dir)
        path = out / f"{name}.svg"
        path.write_text(svg, encoding="utf-8")
        print(f"wrote {path}")


def main(argv: Sequence[str] | None = None) -> int:
    """Write one SVG per (view, theme) pair, or only the un-themed main screen with ``--today``."""
    parser = argparse.ArgumentParser(prog="theme_screenshots", description="Render SVG screenshots of the Nova themes.")
    parser.add_argument("--out", type=Path, required=True, help="directory the SVG files are written to")
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help=f"sample and config root (default: {DEFAULT_ROOT})",
    )
    parser.add_argument("--themes", default=",".join(THEMES), help="comma-separated theme names (default: all shipped)")
    parser.add_argument("--views", default=",".join(VIEWS), help="comma-separated view names (default: all)")
    parser.add_argument(
        "--today",
        action="store_true",
        help=f"render only {TODAY_VIEW}-today.svg with no theme applied",
    )
    args = parser.parse_args(argv)

    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    jobs: list[tuple[str, str | None, str]]
    if args.today:
        jobs = [("main-today", None, TODAY_VIEW)]
    else:
        themes = _names(args.themes, THEMES, "theme", parser)
        views = _names(args.views, tuple(VIEWS), "view", parser)
        jobs = [(f"{view}-{theme}", theme, view) for theme in themes for view in views]
    asyncio.run(_write_all(jobs, args.root, out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
