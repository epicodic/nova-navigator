"""Dialog tester — launch and visually test Nova Navigator dialogs in isolation.

CLI usage:
  uv run dialog_tester --list                       # list all available dialogs
  uv run dialog_tester ResponseDialog               # launch dialog interactively
  uv run dialog_tester ResponseDialog --screenshot  # render headlessly, print SVG to stdout
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import tempfile
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from pathlib import Path, PurePath
from typing import Any, ClassVar

import paramiko
from rich.console import Console
from textual import work
from textual.app import App, ComposeResult
from textual.widgets import Static

from nova_navigator.config import conf_
from nova_navigator.dialogs.connect_to_dialog import ConnectToDialog
from nova_navigator.dialogs.credentials_dialog import CredentialsDialog
from nova_navigator.dialogs.edit_bookmarks_dialog import EditBookmarksDialog
from nova_navigator.dialogs.edit_remotes_dialog import EditRemotesDialog
from nova_navigator.dialogs.files_dialog import CopyMoveFilesDialog, DeleteFilesDialog
from nova_navigator.dialogs.icon_picker_dialog import IconPickerDialog
from nova_navigator.dialogs.input_name_dialog import InputNameDialog
from nova_navigator.dialogs.key_help_dialog import KeyHelpDialog
from nova_navigator.dialogs.local_copies_dialog import LocalCopiesDialog
from nova_navigator.dialogs.response_dialog import OverwriteResponseDialog, ResponseDialog
from nova_navigator.dialogs.select_by_pattern_dialog import SelectByPatternDialog
from nova_navigator.dialogs.settings_dialog import SettingsDialog
from nova_navigator.dialogs.user_menu_input_dialog import InputField, UserMenuInputDialog
from nova_navigator.dialogs.write_back_running_dialog import WriteBackRunningDialog
from nova_navigator.key_help import HelpGroup, HelpRow
from nova_navigator.local_copies import CopyEntry, CopyStatus, LocalCopyManager
from nova_navigator.nova_navigator_core import NovaNavigatorCore
from nova_navigator.remotes.ssh import CHANGED_TITLE, REVOKED_TITLE, UNKNOWN_TITLE, changed_host_message, revoked_host_message
from nova_navigator.scheduler import Job
from nova_navigator.scheduler.context import ResponseRequest
from nova_navigator.vfs.change_detector import ChangeDetector
from nova_navigator.vfs.filesystems.local import LocalFilesystem
from nova_navigator.vfs.filesystems.ssh import ChangedHostKeyError, RevokedHostKeyError
from nova_navigator.vfs.local_copy import Baseline, LocalCopy, SourceFingerprint
from nova_navigator.vfs.types import Stat
from nova_navigator.vfs.vpath import VPath
from nova_widgets import (
    Dialog,
    FileDialog,
    FileDialogMode,
    FileTypeFilter,
    KeybindingsConfig,
    KeybindingsDialog,
    KeyCaptureDialog,
    MessageBox,
    Response,
    ThemePicker,
)
from nova_widgets.action import Action as NavAction
from nova_widgets.theme import textual_widgets_css, variable_defaults

_fs = LocalFilesystem.singleton()


def _link_path() -> VPath:
    """Return a path whose stat marks it as a symlink to a directory."""
    vp = VPath("/home/user/Documents/current", _fs)
    vp._stat = Stat(is_symlink=True, is_directory=True)
    return vp


# Absolute path so CSS_PATH resolves regardless of cwd.
_TCSS = str(Path(__file__).parent.parent / "nova_navigator" / "nn.tcss")


async def _noop_start_job(_job: Job) -> None:
    """No-op job starter for the LocalCopiesDialog demo manager below."""


class _DemoLocalCopyManager(LocalCopyManager):
    """Stub manager for the dialog tester: fixed demo entries, actions recorded not executed."""

    def __init__(self, entries: list[CopyEntry]) -> None:
        super().__init__(Path(tempfile.gettempdir()) / "nova-navigator-dialog-tester", _noop_start_job)
        for entry in entries:
            self._entries[entry.key] = entry

    async def sync_now(self, entry: CopyEntry) -> None:
        entry.status = CopyStatus.SYNCED
        entry.error = None

    async def close(self, entry: CopyEntry) -> None:
        entry.detector = None  # matches LocalCopyManager.close(): stops watching, keeps the file

    async def discard(self, entry: CopyEntry) -> None:
        self._entries.pop(entry.key, None)


def _demo_local_copy(name: str, *, read_only: bool = False) -> LocalCopy:
    source = VPath(f"/home/user/{name}", _fs)
    baseline = Baseline(SourceFingerprint(0, 0.0, None), "demo-digest")
    path = Path(tempfile.gettempdir()) / "nova-navigator-dialog-tester" / name
    return LocalCopy(source, path, baseline, read_only=read_only, pass_through=True)


async def _demo_change_callback(_digest: str) -> None:
    """No-op change callback for demo detectors below — never started, so never invoked."""


def _demo_detector(copy: LocalCopy) -> ChangeDetector:
    """An unstarted detector standing in for "this demo copy is still open and watched"."""
    return ChangeDetector(copy.path, _demo_change_callback, baseline_digest="demo-digest")


def _demo_local_copies_manager() -> _DemoLocalCopyManager:
    report = _demo_local_copy("report.docx")
    notes = _demo_local_copy("notes.txt")
    entries = [
        CopyEntry(copy=report, status=CopyStatus.SYNCED, detector=_demo_detector(report)),
        CopyEntry(
            copy=notes,
            status=CopyStatus.CONFLICT,
            error="Source changed on the server; sync manually to overwrite it.",
            detector=_demo_detector(notes),
        ),
        CopyEntry(copy=_demo_local_copy("readonly.pdf", read_only=True), status=CopyStatus.READ_ONLY),
        # No detector: shows the "closed" state (kept for fast reuse, no longer watched).
        CopyEntry(copy=_demo_local_copy("archived.log"), status=CopyStatus.SYNCED),
    ]
    return _DemoLocalCopyManager(entries)


async def _demo_reopen(_entry: CopyEntry) -> None:
    """Reopen stand-in for the dialog tester — there is no real panel to reopen into."""


_LauncherFn = Callable[[], Coroutine[Any, Any, str]]
_DialogFactory = Callable[[], Dialog]
_ResultFn = Callable[[Any, "Response | None"], str]


def _fmt(_dialog: Any, result: Response | None) -> str:
    return f"Result: {result}"


def _copy_move_result(dialog: CopyMoveFilesDialog, result: Response | None) -> str:
    head = f"Result: {result}  filename={dialog.filename!r}  file_filter={dialog.file_filter!r}"
    links = f"follow_links={dialog.follow_links!r}  stable_symlinks={dialog.stable_symlinks!r}"
    return f"{head}  {links}"


def _select_by_pattern_result(dialog: SelectByPatternDialog, result: Response | None) -> str:
    return f"Result: {result}  pattern={dialog.pattern!r}  include_folders={dialog.include_folders!r}"


@dataclass
class DialogEntry:
    name: str
    description: str
    factory: _DialogFactory
    result_fn: _ResultFn = field(default=_fmt)

    @property
    def launcher(self) -> _LauncherFn:
        async def _run() -> str:
            dialog = self.factory()
            result = await dialog.run()
            return self.result_fn(dialog, result)

        return _run


# ── dialog registry ───────────────────────────────────────────────────────────

_ENTRIES: list[DialogEntry] = [
    DialogEntry(
        "WriteBackRunningDialog",
        "Quit key while a quit waits for a write-back.",
        lambda: WriteBackRunningDialog(["report.txt"], Path(tempfile.gettempdir()) / "nova-navigator" / "4211"),
    ),
    DialogEntry(
        "ConnectToDialog",
        "Pick a saved remote connection (uses real config).",
        lambda: ConnectToDialog(conf_.remotes),
    ),
    DialogEntry(
        "SettingsDialog",
        "Edit all application settings (uses real config).",
        lambda: SettingsDialog(conf_.settings),
    ),
    DialogEntry(
        "CredentialsDialog",
        "Username + password prompt for SSH authentication.",
        lambda: CredentialsDialog(hostname="example.com", username="admin"),
        result_fn=lambda d, r: f"Result: {r}  creds={d.credentials if r == Response.OK else None}",
    ),
    DialogEntry(
        "MessageBox (default)",
        "Simple informational message with OK button.",
        lambda: MessageBox("Operation completed successfully.", title="Info"),
    ),
    DialogEntry(
        "MessageBox (success)",
        "Success message with green background.",
        lambda: MessageBox("File copied successfully.", title="Success", variant="success"),
    ),
    DialogEntry(
        "MessageBox (warning)",
        "Warning message with yellow background.",
        lambda: MessageBox("Disk space is running low.", title="Warning", variant="warning"),
    ),
    DialogEntry(
        "MessageBox (error)",
        "Error message with red background.",
        lambda: MessageBox("Operation failed: permission denied.", title="Error", variant="error"),
    ),
    DialogEntry(
        "MessageBox (confirm)",
        "Confirmation message with OK/Cancel — styled like the unknown-host prompt.",
        lambda: MessageBox(
            "The authenticity of host 'example.com' can't be established.\nED25519 key fingerprint is SHA256:abc123xyz\n\nAdd to known hosts?",
            title=UNKNOWN_TITLE,
            buttons=[Response.OK, Response.CANCEL],
        ),
    ),
    DialogEntry(
        "MessageBox (changed host key)",
        "Changed host key warning — OK only, with presented and stored fingerprints.",
        lambda: MessageBox(
            changed_host_message(ChangedHostKeyError("example.com", paramiko.ECDSAKey.generate(), paramiko.ECDSAKey.generate())),
            title=CHANGED_TITLE,
            variant="error",
        ),
    ),
    DialogEntry(
        "MessageBox (revoked host key)",
        "Revoked host key refusal — OK only, no accept option.",
        lambda: MessageBox(
            revoked_host_message(RevokedHostKeyError("example.com", paramiko.ECDSAKey.generate())),
            title=REVOKED_TITLE,
            variant="error",
        ),
    ),
    DialogEntry(
        "ResponseDialog",
        "Simple yes/no response prompt.",
        lambda: ResponseDialog(
            ResponseRequest(
                title="Confirm action",
                expected_responses=[Response.YES, Response.NO],
                message="Do you want to proceed with this action?",
            )
        ),
    ),
    DialogEntry(
        "OverwriteResponseDialog",
        "File overwrite confirmation with source/destination info.",
        lambda: OverwriteResponseDialog(
            ResponseRequest(
                title="File already exists",
                expected_responses=[Response.YES, Response.ALL, Response.NO, Response.NONE],
                message="The destination file already exists.",
                dialog_type="overwrite",
                details={
                    "src_name": "document.pdf",
                    "src_size": 2_048_000,
                    "dst_name": "document.pdf",
                    "dst_size": 1_024_000,
                },
            )
        ),
    ),
    DialogEntry(
        "IconPickerDialog",
        "Grid-based icon selection dialog.",
        lambda: IconPickerDialog(title="Pick an Icon"),
    ),
    DialogEntry(
        "InputNameDialog",
        "Single-line name prompt (used by New Directory / New File).",
        lambda: InputNameDialog("New Directory", "Directory name:"),
        result_fn=lambda d, r: f"Result: {r}  value={repr(d.value) if r is not None else None}",
    ),
    DialogEntry(
        "EditBookmarksDialog",
        "Full-screen bookmark editor (uses real user bookmarks).",
        lambda: EditBookmarksDialog(conf_.bookmarks),
    ),
    DialogEntry(
        "EditRemotesDialog",
        "Remote connection editor with real config.",
        lambda: EditRemotesDialog(conf_.remotes),
    ),
    DialogEntry(
        "LocalCopiesDialog",
        "Manage local copies of non-local files (synced, conflict, and read-only demo rows).",
        lambda: LocalCopiesDialog(_demo_local_copies_manager(), reopen=_demo_reopen),
    ),
    DialogEntry(
        "CopyMoveFilesDialog (copy)",
        "Copy multiple files to a destination.",
        lambda: CopyMoveFilesDialog(
            source_paths=[VPath("/home/user/Documents/report.pdf", _fs), VPath("/home/user/Documents/notes.txt", _fs)],
            destination_path=VPath("/home/user/Downloads", _fs),
            move=False,
            follow_links=True,
        ),
        result_fn=_copy_move_result,
    ),
    DialogEntry(
        "CopyMoveFilesDialog (move)",
        "Move a single file — shows rename input.",
        lambda: CopyMoveFilesDialog(
            source_paths=[VPath("/home/user/Documents/report.pdf", _fs)],
            destination_path=VPath("/home/user/Downloads", _fs),
            move=True,
            stable_symlinks=True,
        ),
        result_fn=_copy_move_result,
    ),
    DialogEntry(
        "DeleteFilesDialog",
        "Delete confirmation for multiple files.",
        lambda: DeleteFilesDialog(
            paths=[
                VPath("/home/user/Documents/old_report.pdf", _fs),
                VPath("/home/user/Downloads/archive.zip", _fs),
                _link_path(),
            ]
        ),
    ),
    DialogEntry(
        "SelectByPatternDialog (select)",
        "Select files by pattern (Include folders off).",
        lambda: SelectByPatternDialog(select=True),
        result_fn=_select_by_pattern_result,
    ),
    DialogEntry(
        "SelectByPatternDialog (unselect)",
        "Unselect files by pattern (Include folders on).",
        lambda: SelectByPatternDialog(select=False, include_folders=True),
        result_fn=_select_by_pattern_result,
    ),
    DialogEntry(
        "KeyCaptureDialog",
        "Capture a key sequence for a single action.",
        lambda: KeyCaptureDialog(
            NavAction(
                "Copy",
                id="browser.copy",
                description="Copy files to the other panel",
                shortcut="f5",
                show=True,
            )
        ),
        result_fn=lambda d, r: f"Result: {r}  value={repr(d.value) if r is not None else None}",
    ),
    DialogEntry(
        "KeybindingsDialog",
        "View and edit key bindings.",
        lambda: KeybindingsDialog(
            actions=[
                NavAction(
                    "Copy",
                    id="browser.copy",
                    action="copy",
                    description="Copy files to the other panel",
                    shortcut="f5",
                    show=True,
                ),
                NavAction(
                    "Move",
                    id="browser.move",
                    action="move",
                    description="Move files to the other panel",
                    shortcut="f6",
                    show=True,
                ),
                NavAction(
                    "Delete",
                    id="browser.delete",
                    action="delete",
                    description="Delete selected files",
                    shortcut="f8",
                    show=True,
                ),
                NavAction(
                    "Settings",
                    id="app.settings",
                    action="settings",
                    description="Open application settings",
                    shortcut="ctrl+f1",
                    show=False,
                ),
            ],
            config=KeybindingsConfig(Path.home() / ".config" / "nova-navigator"),
        ),
    ),
    DialogEntry(
        "FileDialog (open)",
        "File picker in open mode — select an existing file.",
        lambda: FileDialog(mode=FileDialogMode.OPEN, start_path=Path.home(), title="Open File"),
        result_fn=lambda d, r: f"Result: {r}  path={d.selected_path}",
    ),
    DialogEntry(
        "FileDialog (save)",
        "File picker in save mode — with file-type filters.",
        lambda: FileDialog(
            mode=FileDialogMode.SAVE,
            start_path=Path.home(),
            title="Save File As",
            filters=[
                FileTypeFilter("Python files", ["*.py", "*.pyi"]),
                FileTypeFilter("Text files", ["*.txt", "*.md"]),
                FileTypeFilter("All files", ["*"]),
            ],
        ),
        result_fn=lambda d, r: f"Result: {r}  path={d.selected_path}",
    ),
    DialogEntry(
        "FileDialog (dir)",
        "Directory picker mode — select a folder.",
        lambda: FileDialog(mode=FileDialogMode.DIR, start_path=Path.home(), title="Select Directory"),
        result_fn=lambda d, r: f"Result: {r}  path={d.selected_path}",
    ),
    DialogEntry(
        "UserMenuInputDialog",
        "Collects the input fields of a user menu entry before it runs.",
        lambda: UserMenuInputDialog(
            "Compress to archive…",
            [InputField("archive", "Archive name", "project.tar.gz"), InputField("level", "Compression level", "6")],
        ),
        result_fn=lambda d, r: f"Result: {r}  values={d.values if r == Response.OK else None}",
    ),
    DialogEntry(
        "KeyHelpDialog",
        "F1 key help list",
        lambda: KeyHelpDialog([HelpGroup("General", [HelpRow("F1", "Help", "app.help")])]),
    ),
    DialogEntry(
        "ThemePicker",
        "Choose a color theme with live preview callback.",
        lambda: ThemePicker(["nova-dark", "nova-light", "nord"], "nord", lambda _name: None),
        result_fn=lambda d, r: f"Result: {r}  selected={d.selected_name}",
    ),
]

_ENTRY_MAP: dict[str, DialogEntry] = {e.name.lower(): e for e in _ENTRIES}


def _resolve_entry(name: str) -> DialogEntry:
    entry = _ENTRY_MAP.get(name.lower())
    if entry is None:
        names = ", ".join(e.name for e in _ENTRIES)
        print(f"Error: unknown dialog '{name}'.\nAvailable: {names}", file=sys.stderr)
        sys.exit(1)
    return entry


# ── interactive runner ────────────────────────────────────────────────────────


class _RunnerApp(App[str | None]):
    """Minimal app that immediately launches one dialog then exits."""

    def get_theme_variable_defaults(self) -> dict[str, str]:
        """Return the Nova CSS variable defaults so the widgets' CSS parses under any Textual theme."""
        return variable_defaults()

    CSS_PATH: ClassVar[list[str | PurePath]] = [_TCSS, textual_widgets_css()]

    def __init__(self, entry: DialogEntry) -> None:
        super().__init__()
        self._entry = entry

    def compose(self) -> ComposeResult:
        yield Static("")

    @work
    async def _run(self) -> None:
        await asyncio.sleep(0.05)  # let the app settle before pushing a modal
        try:
            result = await self._entry.launcher()
        except Exception as exc:  # noqa: BLE001
            result = f"Error: {exc}"
        self.exit(result)

    def on_mount(self) -> None:
        self._run()


# ── screenshot app ────────────────────────────────────────────────────────────


class _ScreenshotApp(App[str]):
    """Headless app that launches one dialog, captures a screenshot, then exits."""

    CSS_PATH: ClassVar[list[str | PurePath]] = [_TCSS, textual_widgets_css()]

    def get_theme_variable_defaults(self) -> dict[str, str]:
        """Return the Nova CSS variable defaults so the widgets' CSS parses under any Textual theme."""
        return variable_defaults()

    def __init__(self, entry: DialogEntry) -> None:
        super().__init__()
        self._entry = entry
        self._svg: str = ""

    def compose(self) -> ComposeResult:
        yield Static(f"Loading {self._entry.name}…")

    @work
    async def _run(self) -> None:
        await asyncio.sleep(0.1)  # let the app settle
        dialog = self._entry.factory()
        self.push_screen(dialog)
        await asyncio.sleep(0.2)  # let the dialog render
        self._svg = self.export_screenshot()
        self.exit(self._svg)

    def on_mount(self) -> None:
        self._run()


# ── commands ──────────────────────────────────────────────────────────────────


def _cmd_list() -> None:
    console = Console()
    for entry in _ENTRIES:
        console.print(entry.name)
        console.print(f"  [grey50]{entry.description}[/grey50]")
        console.print()


def _cmd_run(name: str) -> None:
    entry = _resolve_entry(name)
    result = _RunnerApp(entry).run()
    if result is not None:
        print(result)


async def _cmd_screenshot(name: str) -> None:
    entry = _resolve_entry(name)
    app = _ScreenshotApp(entry)
    svg = await app.run_async(headless=True)
    if svg is None:
        svg = app._svg  # fallback if exit value lost
    print(svg)


# ── entry point ───────────────────────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="dialog_tester",
        description="Nova Navigator dialog tester.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=("Examples:\n  uv run dialog_tester --list\n  uv run dialog_tester ResponseDialog\n  uv run dialog_tester ResponseDialog --screenshot\n"),
    )
    parser.add_argument("--list", action="store_true", help="List all available dialogs and exit.")
    parser.add_argument("name", nargs="?", metavar="NAME", help="Dialog name to launch.")
    parser.add_argument("--screenshot", action="store_true", help="Render headlessly and print SVG to stdout.")
    args = parser.parse_args()

    if not args.list and not args.name:
        parser.print_help()
        sys.exit(0)

    NovaNavigatorCore()

    if args.list:
        _cmd_list()
        return

    if args.screenshot:
        asyncio.run(_cmd_screenshot(args.name))
    else:
        _cmd_run(args.name)


if __name__ == "__main__":
    main()
