"""Write the golden character layers of the layout matrix as text fixtures, for the layout tests.

Usage:
    uv run python -m tools.layout_dump --out DIR [--root DIR]

One fixture ``<state>.txt`` is written per entry of ``tools._layout_matrix.STATES`` that the running tree has, in the
``dump()`` format of ``tools._layout_layer``. A state whose view is missing (its import fails) is not written; it is
listed in ``absent.txt`` with the reason. The script only imports APIs of the commit it runs at, so it runs at the base
commit ``732fa39`` (copy this file and ``_layout_layer.py``/``_layout_matrix.py`` into its ``src/tools``). It imports
neither ``tests`` nor ``tools.theme_screenshots``, because those are absent or different at the base commit.

The sample builder, the terminal payload and the view functions below are copies of the ones in
``tools.theme_screenshots``: the copy is unavoidable, because the base commit has no such module and this file must run
there. Whoever changes the head renderer must change this generator in step; ``tests/tools/test_layout_dump.py``
compares the sample and the payload.

The views and the sample are the ones of ``tools.theme_screenshots`` at the head: the same fixed sample path
(``<tmp>/nn-layout-sample``, with the same fixed names and mtimes), the same isolated config, time zone and working
directory. Test runs share the sample path, so each state is built and rendered under an exclusive ``fcntl`` lock on
the file that the tests lock shared.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import fcntl
import gzip
import importlib
import io
import os
import shutil
import struct
import tarfile
import tempfile
import time
import zlib
from collections.abc import Awaitable, Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext
from pathlib import Path
from typing import Any
from unittest import mock

from textual.pilot import Pilot

import nova_navigator.nova_navigator as app_module
from nova_navigator.config import conf_, loader
from nova_navigator.terminal import terminal as terminal_module
from nova_navigator.terminal.pty_backend import PtyBackend
from nova_navigator.vfs.filesystems import LocalFilesystem
from nova_navigator.widgets.directory_browser import DirectoryBrowser
from tools._layout_layer import dump, make_layer
from tools._layout_matrix import STATES, State

SIZE = (120, 40)  # the size of ``tools.theme_screenshots.SIZE``
FIXED_MTIME = 1767225600  # 2026-01-01T00:00:00Z
SAMPLE_ROOT = Path(tempfile.gettempdir()) / "nn-layout-sample"  # fixed: /tmp unless TMPDIR is set
LOCK_PATH = SAMPLE_ROOT.with_name(SAMPLE_ROOT.name + ".lock")

type _ViewAction = Callable[[app_module.NovaNavigator, Pilot[None]], Awaitable[None]]


def _attrs(module: str, *names: str) -> tuple[Any, ...]:
    """Return the attributes *names* of *module*, imported here, so a view that is absent here raises ImportError.

    Args:
        module: The dotted name of the module.
        *names: The attributes to return, in order.

    Returns:
        The attributes, in the order given.

    Raises:
        ImportError: The module or one of the names does not exist at this commit.
    """
    found = importlib.import_module(module)
    try:
        return tuple(getattr(found, name) for name in names)
    except AttributeError as error:
        raise ImportError(str(error)) from error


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
    """Recreate ``root/sample`` from scratch with the fixed names and mtimes of the tests, and return it.

    Args:
        root: The directory that holds the sample.

    Returns:
        The sample directory, the directory the app starts in.
    """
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
    """Return the known terminal content of the terminal view: the same ANSI colour strips as the tests use."""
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


# Each view imports what it shows first; an ImportError means the view does not exist at this commit.


async def _view_main(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    """The main screen as it starts, with nothing opened on top."""


async def _view_dialog(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    ButtonSpec, MessageBox, Response = _attrs("nova_widgets", "ButtonSpec", "MessageBox", "Response")

    app.push_screen(
        MessageBox(
            "Delete 2 items?",
            title="Confirm",
            buttons=[ButtonSpec(Response.YES), ButtonSpec(Response.NO)],
        )
    )
    await pilot.pause()


async def _view_error(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    (MessageBox,) = _attrs("nova_widgets", "MessageBox")

    app.push_screen(MessageBox("The folder could not be created.", title="Error", variant="error"))
    await pilot.pause()


async def _view_response(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    (ResponseDialog,) = _attrs("nova_navigator.dialogs.response_dialog", "ResponseDialog")
    (ResponseRequest,) = _attrs("nova_navigator.scheduler", "ResponseRequest")
    (Response,) = _attrs("nova_widgets", "Response")

    request = ResponseRequest(
        title="Confirm action",
        expected_responses=[Response.YES, Response.NO],
        message="Do you want to proceed with this action?",
    )
    app.push_screen(ResponseDialog(request))
    await pilot.pause()


async def _view_input_blurred(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    (InputNameDialog,) = _attrs("nova_navigator.dialogs.input_name_dialog", "InputNameDialog")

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
    # The first MenuBarItem is the gear menu.
    await pilot.click(app._main_screen.query("MenuBarItem").first())
    await pilot.pause()


async def _view_menu_input(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    (InputNameDialog,) = _attrs("nova_navigator.dialogs.input_name_dialog", "InputNameDialog")

    # Textual shows only the top screen, so the highlighted menu row cannot be captured with the dialog on top.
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
    (CopyMoveFilesDialog,) = _attrs("nova_navigator.dialogs.files_dialog", "CopyMoveFilesDialog")

    # The Copy dialog with one source file, so the filename input exists and takes the initial focus.
    cwd = LocalFilesystem.singleton().cwd()
    app.push_screen(CopyMoveFilesDialog([cwd / "hello.py"], cwd, move=False))
    await pilot.pause()


async def _view_settings(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    (SettingsDialog,) = _attrs("nova_navigator.dialogs.settings_dialog", "SettingsDialog")

    app.push_screen(SettingsDialog(copy.deepcopy(conf_.settings)))
    await pilot.pause()


async def _view_theme_picker(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    (ThemePicker,) = _attrs("nova_widgets", "ThemePicker")

    app.push_screen(ThemePicker(["nova-dark"], "nova-dark", lambda _name: None))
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
def _locked_sample(root: Path) -> Iterator[Path]:
    """Hold the sample lock, build the sample under *root*, and remove it when the block ends.

    Args:
        root: The sample root; the tests use :data:`SAMPLE_ROOT`, so the fixtures match theirs.

    Yields:
        The sample directory.
    """
    lock_path = root.with_name(root.name + ".lock")
    with lock_path.open("w") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            shutil.rmtree(root, ignore_errors=True)
            yield build_sample(root)
        finally:
            shutil.rmtree(root, ignore_errors=True)


def _isolated_session_state(config_dir: Path) -> AbstractContextManager[object]:
    """Keep the render away from the user's session state file; the base commit has no session state at all."""
    try:
        session_state = importlib.import_module("nova_navigator.session_state")
    except ImportError:
        return nullcontext()
    return mock.patch.object(session_state, "_STATE_FILE", config_dir / "state.toml")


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
            _isolated_session_state(config_dir),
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


async def _apply_focus(state: State, app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    (Collapsible,) = _attrs("textual.widgets", "Collapsible")

    screen = app.screen
    if state.expand is not None:
        screen.query_one(state.expand, Collapsible).collapsed = False
        await pilot.pause()
    if state.focus is None:
        return
    if state.focus == "":
        screen.set_focus(None)
    else:
        screen.query_one(state.focus).focus()
    await pilot.pause()


async def _render_state(state: State, sample: Path, config_dir: Path) -> str:
    """Render *state* of the running tree and return its dump, or raise ImportError when its view is absent."""
    shutil.rmtree(config_dir, ignore_errors=True)
    config_dir.mkdir(parents=True)
    with _isolated(config_dir, sample):
        app = app_module.NovaNavigator(config_dir=config_dir)
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            await VIEWS[state.view](app, pilot)
            await _apply_focus(state, app, pilot)
            await pilot.pause(0.3)
            return dump(make_layer(app.export_screenshot(), app.screen, SIZE[1], SIZE[0]))


def write_fixtures(out: Path, root: Path) -> tuple[list[str], list[str]]:
    """Write one fixture per matrix state that exists here, and list the states whose view is absent.

    Args:
        out: The directory the fixtures are written to; its old ``*.txt`` files are removed first.
        root: The sample root (see :func:`_locked_sample`).

    Returns:
        ``(written, absent)``: the fixture names written, and the state names whose view is absent, each with its
        reason on the same line.
    """
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob("*.txt"):
        stale.unlink()
    written: list[str] = []
    absent: list[str] = []
    config_dir = Path(tempfile.mkdtemp(prefix="nn-layout-config-"))
    try:
        for state in STATES:
            try:
                with _locked_sample(root) as sample:  # per state, so test runs in parallel never wait for the whole dump
                    text = asyncio.run(_render_state(state, sample, config_dir))
            except ImportError as error:
                absent.append(f"{state.name}\tview {state.view!r} absent: {error}")
                continue
            (out / f"{state.name}.txt").write_text(text, encoding="utf-8")
            written.append(state.name)
    finally:
        shutil.rmtree(config_dir, ignore_errors=True)
    (out / "absent.txt").write_text("".join(f"{line}\n" for line in absent), encoding="utf-8")
    return written, absent


def main(argv: Sequence[str] | None = None) -> int:
    """Write the golden fixtures of the matrix into ``--out`` and print the states that are absent.

    Args:
        argv: The command-line arguments; None reads ``sys.argv``.

    Returns:
        The process exit status.
    """
    parser = argparse.ArgumentParser(prog="layout_dump", description="Write the golden character layers of the matrix.")
    parser.add_argument("--out", type=Path, required=True, help="directory the fixtures are written to")
    parser.add_argument("--root", type=Path, default=SAMPLE_ROOT, help=f"sample root (default: {SAMPLE_ROOT})")
    args = parser.parse_args(argv)
    written, absent = write_fixtures(args.out, args.root)
    print(f"wrote {len(written)} fixtures to {args.out}")
    for line in absent:
        print(f"absent: {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
