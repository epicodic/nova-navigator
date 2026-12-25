from __future__ import annotations

import asyncio
import contextlib
import copy
import importlib.metadata
import logging
import os
import shlex
import subprocess
import sys
import tempfile
import termios
import threading
import time
import traceback
from collections.abc import Awaitable, Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum
from functools import partial
from pathlib import Path, PurePath, PurePosixPath
from typing import ClassVar, NamedTuple, cast, override
from weakref import WeakSet

from rich.console import Console
from rich.text import Text
from textual import events, work
from textual.app import App, AutopilotCallbackType, ComposeResult
from textual.containers import Horizontal
from textual.drivers.linux_driver import LinuxDriver
from textual.geometry import Offset
from textual.logging import TextualHandler
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Input
from textual.worker import Worker, WorkerFailed

from nova_editor.screen import EditorScreen
from nova_navigator import debug_analytics
from nova_navigator.archive.terminal import ARCHIVE_PLUGIN
from nova_navigator.clipboard import ClipboardOperation, PathClipboard
from nova_navigator.commands import (
    Command,
    CommandCancelledError,
    CommandError,
    CommandMode,
    CommandResult,
    CommandRunner,
)
from nova_navigator.config import app_config_dir, conf_
from nova_navigator.config.settings import Settings
from nova_navigator.dialogs import (
    BookmarksDialog,
    ConnectToDialog,
    EditBookmarksDialog,
    EditRemotesDialog,
    InputNameDialog,
    JobsDialog,
    LocalCopiesDialog,
    SelectByPatternDialog,
    WriteBackRunningDialog,
)
from nova_navigator.dialogs.constants import DEFAULT_BOOKMARKS_GROUP
from nova_navigator.dialogs.key_help_dialog import KeyHelpDialog
from nova_navigator.dialogs.response_dialog import make_response_dialog
from nova_navigator.dialogs.settings_dialog import SettingsDialog
from nova_navigator.dialogs.user_menu_input_dialog import InputField, UserMenuInputDialog
from nova_navigator.embedded_editor_keys import editor_key_actions
from nova_navigator.filemanager.compare import CompareMode, compare_directories, identical_file_names
from nova_navigator.filemanager.jobs import copy_or_move_files_job, delete_files_job
from nova_navigator.gc_tuning import configure_gc
from nova_navigator.key_help import build_key_help
from nova_navigator.local_copies import CopyEntry
from nova_navigator.local_copies.editor_session import EditorTarget, SessionNotice, finish_editing, open_for_editing
from nova_navigator.local_copies.viewer_session import ViewTarget, finish_viewing, open_for_viewing
from nova_navigator.nova_navigator_core import (
    NovaNavigatorCore,
    PanelRef,
)
from nova_navigator.plugins import PluginRegistry
from nova_navigator.remotes.azure import AZURE_PLUGIN
from nova_navigator.remotes.remote import RemoteConnector, register_remote_scheme
from nova_navigator.remotes.ssh import SSH_PLUGIN
from nova_navigator.runtime_patches import apply_runtime_patches
from nova_navigator.scheduler import Job, ResponseRequest, skipped_summary
from nova_navigator.session_state import PanelState, SessionState, load_session_state, usable_directory
from nova_navigator.session_state import save_session_state as write_session_state_file
from nova_navigator.terminal import Terminal, TerminalPool
from nova_navigator.terminal.local_shell import resolve_local_shell
from nova_navigator.themes import ThemeNotice, ThemeService, install_themes
from nova_navigator.usermenu import (
    USER_MENU_FILENAME,
    MenuEntry,
    MenuView,
    PanelSnapshot,
    PlaceholderError,
    UserMenuStore,
    build_context,
    evaluate_menu,
    expand,
)
from nova_navigator.usermenu.popup import UserMenuPopup
from nova_navigator.vfs import Filesystem, VPath
from nova_navigator.vfs.filesystems import LocalFilesystem
from nova_navigator.vfs.parse_uri import parse_uri
from nova_navigator.vfs.process_root import find_orphans
from nova_navigator.vfs.scheme_registry import SCHEME_REGISTRY, vfspath_from_uri
from nova_navigator.widgets import DirectoryBrowser, JobStatusIcon
from nova_navigator.widgets.directory_browser import GoToPathWidget, SortKey, UpPath
from nova_widgets import ButtonSpec, KeybindingsConfig, KeybindingsDialog, MessageBox, Response, ThemePicker
from nova_widgets.actions_support import ActionsSupport
from nova_widgets.keybindings_dialog import KeyCaptureDialog
from nova_widgets.keymap import HintBar, HintsChanged, KeymapRegistry
from nova_widgets.keymap.key_sequence import KeyChord
from nova_widgets.keymap.key_sequence_state_machine import KeySequenceStateMachine
from nova_widgets.menu import Action, Menu, MenuBar
from nova_widgets.menu import constructor as mc
from nova_widgets.theme import textual_widgets_css, variable_defaults

logging.basicConfig(
    level="INFO",
    handlers=[TextualHandler()],
)

_logger = logging.getLogger("nova_navigator.nova_navigator")


def _store_show_hidden(value: bool) -> None:
    """Save the show_hidden_files setting, reloading settings.toml first so hand edits survive.

    A settings file that cannot be read or written is logged and left as it is; the toggle still applies.
    """
    conf_.settings.general.show_hidden_files = value
    # a damaged or unwritable settings file must not break the toggle
    try:
        stored = Settings.load()
        stored.general.show_hidden_files = value
        stored.save()
    except Exception:
        _logger.exception("Could not save the show_hidden_files setting")


_TERMINAL_PASS_THROUGH = frozenset({"app.help", "browser.view_file"})


class CommandInput(Input):
    pass


@dataclass
class SyncBrowsing:
    """State for synchronized browsing mode."""

    left_base: VPath
    right_base: VPath
    left_prev: VPath = field(init=False)
    right_prev: VPath = field(init=False)

    def __post_init__(self) -> None:
        self.left_prev = self.left_base
        self.right_prev = self.right_base


@dataclass
class _CompareConfig:
    """State for Compare Directories mode."""

    mode: CompareMode | None  # None = name-presence only


def _panel_snapshot(panel: DirectoryBrowser) -> PanelSnapshot:
    """Capture what the user menu needs from *panel* (must run on the UI thread)."""
    try:
        item: VPath | None = panel.path_item_under_cursor
    except IndexError:
        item = None
    selected = set(panel.selected_path_items) if panel.has_selection else set()
    return PanelSnapshot(
        dir=panel.path,
        cursor=None if item is None or isinstance(item, UpPath) else item,
        selection=tuple(p for p in panel.items if p in selected),
        listing=frozenset(p.name for p in panel.items),
    )


class MainScreen(ActionsSupport, Screen[None]):
    ACTIONS: ClassVar[list[Action]] = [
        Action("Quit", id="app.quit", action="quit", description="Quit Nova Navigator", shortcut="ctrl+q", show=True, bar_priority=90),
        Action("Maximize Terminal", id="app.toggle_maximized_terminal", action="toggle_maximized_terminal", description="Toggle terminal full-screen mode", shortcut="ctrl+o", show=False),
        Action("Enlarge Terminal", id="app.toggle_terminal", action="toggle_terminal", description="Enlarge the terminal panel", shortcut="ctrl+l", show=False),
        Action("Rename", id="browser.rename", action="rename", description="Rename the file or directory under the cursor", shortcut="shift+f6", show=False),
        Action("User Menu", id="app.user_menu", action="user_menu", description="Open the user menu", shortcut="f2", show=True, bar_priority=5),
        Action("Edit User Menu File", id="app.edit_user_menu", action="edit_user_menu", description="Open the user menu file in the editor", show=False),
        Action("View", id="browser.view_file", action="view_file", description="Show the file under the cursor read-only", shortcut="f3", show=True, bar_priority=10),
        Action("Edit", id="browser.open_editor", action="open_editor", description="Open the file under the cursor in an editor", shortcut="f4", show=True, bar_priority=15),
        Action("Copy", id="browser.copy", action="copy_or_move_files(False)", description="Copy selected files to the other panel", shortcut="f5", show=True, bar_priority=20),
        Action("Move", id="browser.move", action="copy_or_move_files(True)", description="Move selected files to the other panel", shortcut="f6", show=True, bar_priority=25),
        Action("Directory", id="browser.new_directory", action="new_directory", description="Create a new directory", shortcut="f7", show=True, bar_priority=30, icon="folder"),
        Action("Delete", id="browser.delete", action="delete_files", description="Delete selected files", shortcut="f8", show=True, bar_priority=35),
        Action("Bookmarks", id="app.show_bookmarks", action="show_bookmarks", description="Open bookmarks dialog", shortcut="ctrl+b", show=True, bar_priority=80),
        Action("Local Copies", id="app.local_copies", action="local_copies", description="Manage local copies of remote files", shortcut="ctrl+e", show=True, bar_priority=85),
        Action("Hidden Files", id="browser.toggle_hidden", action="toggle_hidden", description="Toggle display of hidden files", shortcut="ctrl+h", show=False),
        Action("Go to Path…", id="browser.go_to_path", action="go_to_path", description="Navigate to a typed path", shortcut="ctrl+g", show=False),
        Action("Settings", id="app.settings", action="settings", description="Open application settings", shortcut="ctrl+f1", show=False, icon="gear"),
        Action("Connect to…", id="app.connect_to", action="connect_to", description="Connect to a remote server", shortcut="ctrl+shift+g", show=False),
        Action("Refresh", id="browser.refresh", action="refresh", description="Refresh the file list", shortcut="ctrl+r", show=False),
        Action("Go Back", id="browser.go_back", action="go_back", description="Navigate back in history", shortcut="alt+left", show=False),
        Action("Go Forward", id="browser.go_forward", action="go_forward", description="Navigate forward in history", shortcut="alt+right", show=False),
        Action("Go Up", id="browser.go_up", action="go_up", description="Navigate to the parent directory", shortcut="alt+up", show=False),
        Action("Follow Symlink", id="browser.follow_symlink", action="follow_symlink", description="Follow symlink to destination", shortcut="alt+down", show=False),
        Action("Key Bindings…", id="app.keybindings", action="keybindings", description="Open keybinding editor", show=False, icon="keyboard"),
        Action("Theme…", id="app.theme_picker", action="theme_picker", description="Choose the color theme", show=False),
        Action("Help", id="app.help", action="key_help", shortcut="f1", description="Show the key bindings", show=True, bar_priority=1),
        Action("Invert Selection", id="selection.invert", action="invert_selection", description="Invert the current selection", shortcut="ctrl+s i", show=True),
        Action("Select All", id="selection.select_all", action="select_all", description="Select all items in the current directory", shortcut="ctrl+s a", show=True),
        Action("Select None", id="selection.select_none", action="select_none", description="Deselect all items in the current directory", shortcut="ctrl+s n", show=True),
        Action("Select By Pattern…", id="selection.select_by_pattern", action="select_by_pattern", description="Select files matching a pattern", shortcut="ctrl+s plus", show=True),
        Action("Unselect By Pattern…", id="selection.unselect_by_pattern", action="unselect_by_pattern", description="Deselect files matching a pattern", shortcut="ctrl+s minus", show=True),
        # Sort order (operate on the active panel)
        Action("Sort by Name", id="browser.sort_name", action="sort_by_name", description="Sort entries by name", shortcut="ctrl+t n", show=False),
        Action("Sort by Size", id="browser.sort_size", action="sort_by_size", description="Sort entries by size", shortcut="ctrl+t s", show=False),
        Action("Sort by Time", id="browser.sort_modified", action="sort_by_modified", description="Sort entries by modification time", shortcut="ctrl+t t", show=False),
        Action("Sort by Extension", id="browser.sort_extension", action="sort_by_extension", description="Sort entries by extension", shortcut="ctrl+t e", show=False),
        # View toggles (checkable)
        Action("Show Hidden Files", id="view.show_hidden_files", action="show_hidden_files", description="Toggle display of hidden files", checkable=True, checked=False, show=False),
        Action("Synchronized Browsing", id="view.sync_browsing", action="toggle_sync_browsing", description="Mirror navigation between panels", checkable=True, show=False),
        Action("Enable Compare", id="view.compare_enable", action="toggle_compare_enable", description="Enable directory comparison", checkable=True, show=False),
        Action(
            "Hide Identical Files",
            id="view.compare_hide_identical",
            action="toggle_hide_identical",
            description="Hide files that are equal in both panels while compare is enabled",
            checkable=True,
            show=False,
        ),
        # File operations (clipboard / open — no keyboard shortcut)
        Action("New File", id="file.new_file", action="new_file", description="Create a new file", show=False, icon="text"),
        Action("Open", id="file.open", action="open_path", description="Open the item under the cursor", show=False),
        Action("Open in Other Panel", id="file.open_in_other_panel", action="open_in_other_panel", description="Open item in the other panel", show=False),
        Action("Cut", id="file.cut", action="cut", description="Cut to clipboard", show=False),
        Action("Copy", id="file.copy", action="copy", description="Copy to clipboard", show=False),
        Action("Copy Names", id="file.copy_names", action="copy_names", description="Copy file names to clipboard", show=False),
        Action("Paste", id="file.paste", action="paste", description="Paste from clipboard", show=False),
        Action("Add to Bookmarks", id="bookmarks.add_to_bookmarks", action="add_to_bookmarks", description="Add current item to bookmarks", show=False),
    ]

    class _TerminalMode(Enum):
        MINIMIZED = 0
        ENLARGED = 1
        MAXIMIZED = 2

    _left_panel: DirectoryBrowser
    _right_panel: DirectoryBrowser
    _terminal_pool: TerminalPool
    _terminal_mode: _TerminalMode
    _last_active_panel: DirectoryBrowser

    _bookmark_dialog: BookmarksDialog
    _jobs_dialog: JobsDialog
    _job_status_icon: JobStatusIcon

    _sync_state: SyncBrowsing | None
    _compare_config: _CompareConfig | None
    _compare_mode_actions: dict[CompareMode, Action]

    def __init__(self, config_dir: Path | None = None) -> None:
        super().__init__()
        self._terminal_mode = self._TerminalMode.MINIMIZED
        self._sync_state = None
        self._compare_config = None
        self._menu_focus: Widget | None = None
        self._terminal_pool = TerminalPool()
        self._provisioning: set[int] = set()
        _config_dir = config_dir if config_dir is not None else app_config_dir()
        self._keymap_config = KeybindingsConfig(_config_dir)
        self._keymap_registry: KeymapRegistry | None = None
        self.quit_keys = KeySequenceStateMachine()  # the quit key alone, for the screens without a keymap
        self._hint_bar = HintBar()
        self._user_menu_store = UserMenuStore(_config_dir / USER_MENU_FILENAME)
        self._command_runner: CommandRunner | None = None
        self._session_state = load_session_state()
        self._local_shell = resolve_local_shell(os.environ)

    @property
    def app(self) -> NovaNavigator:  # type: ignore[override]
        return cast("NovaNavigator", super().app)

    def compose(self) -> ComposeResult:
        self._menu_bar = MenuBar()

        self._menu_bar.add_menu(
            "𑁔",
            self._act("app.settings"),
            self._act("app.keybindings"),
            self._act("app.theme_picker"),
            mc.separator(),
            self._act("app.help"),
            mc.action("About", icon="info", action="about"),
            mc.separator(),
            self._act("app.quit"),
        )

        self._menu_bar.add_menu("File", name="file").add(
            mc.menu(
                "New",
                self._act("browser.new_directory"),
                self._act("file.new_file"),
                name="new",
            ),
            mc.separator(),
            self._act("file.open"),
            self._act("file.open_in_other_panel"),
            self._act("browser.follow_symlink"),
            self._act("browser.view_file"),
            self._act("browser.open_editor"),
            mc.separator(),
            self._act("file.copy"),
            self._act("file.cut"),
            self._act("file.copy_names"),
            self._act("file.paste"),
            mc.separator(),
            self._act("browser.delete"),
            self._act("browser.rename"),
            mc.separator(),
            mc.action("Filter", action="filter", name="filter"),
        )

        self._menu_bar.add_menu("Selection", name="selection").add(
            self._act("selection.select_all"),
            self._act("selection.select_none"),
            self._act("selection.invert"),
            mc.separator(),
            mc.action(
                "Toggle Selection",
                name="toggle_selection",
                action="toggle_selection_under_cursor",
            ),
            mc.separator(),
            self._act("selection.select_by_pattern"),
            self._act("selection.unselect_by_pattern"),
        )

        self._menu_bar.add_menu("Go", name="go").add(
            self._act("browser.go_to_path"),
            mc.separator(),
            self._act("browser.go_back"),
            self._act("browser.go_forward"),
            self._act("browser.go_up"),
            mc.separator(),
            self._act("app.connect_to"),
            mc.separator(),
            mc.action("Manage Remotes…", action="manage_remotes", name="manage_remotes"),
        )

        self._menu_bar.add_menu("Command", name="command").add(
            self._act("app.user_menu"),
            self._act("app.edit_user_menu"),
            mc.separator(),
            self._act("app.local_copies"),
        )

        self._menu_bar.add_menu("Bookmarks", name="bookmarks").add(
            self._act("app.show_bookmarks"),
            mc.separator(),
            self._act("bookmarks.add_to_bookmarks"),
            mc.action("Manage Bookmarks", action="edit_bookmarks", name="edit_bookmarks"),
        )
        by_size, by_mtime = mc.group(
            mc.action("By File Size", checkable=True, action="compare_by_size", name="compare_by_size"),
            mc.action(
                "By Modification Time",
                checkable=True,
                action="compare_by_mtime",
                name="compare_by_mtime",
            ),
        )
        self._compare_mode_actions = {CompareMode.BY_SIZE: by_size, CompareMode.BY_MODIFICATION_TIME: by_mtime}
        self._menu_bar.add_menu("View", name="view").add(
            self._act("browser.refresh"),
            mc.separator(),
            self._act("view.show_hidden_files"),
            mc.separator(),
            self._act("view.sync_browsing"),
            mc.menu(
                "Compare Directories",
                self._act("view.compare_enable"),
                mc.separator(),
                by_size,
                by_mtime,
                mc.separator(),
                self._act("view.compare_hide_identical"),
                name="compare_directories",
            ),
        )

        self._job_status_icon = JobStatusIcon(
            registry=self.app.job_registry,
            action="show_processes",
        )
        self._menu_bar.add_right_widget(self._job_status_icon)

        yield self._menu_bar

        self._left_panel = DirectoryBrowser(id="pane-left", path=LocalFilesystem.singleton().cwd())
        self._last_active_panel = self._left_panel

        self._right_panel = DirectoryBrowser(id="pane-right", path=self._restored_right_path())
        yield Horizontal(
            self._left_panel,
            self._right_panel,
        )

        local_terminal = Terminal(
            shlex.quote(self._local_shell.path),
            id="terminal",
            keep_alive=True,
            scrollback_lines=conf_.settings.terminal.scrollback_lines,
        )
        local_terminal.styles.height = 1
        local_terminal.start()
        self._terminal_pool.set_local(local_terminal)

        yield local_terminal
        self._jobs_dialog = JobsDialog(position=(0, 0), registry=self.app.job_registry)
        yield self._jobs_dialog
        yield self._hint_bar

    def active_panel(self) -> DirectoryBrowser:
        return self._last_active_panel

    def other_panel(self) -> DirectoryBrowser:
        if self._last_active_panel == self._left_panel:
            return self._right_panel
        return self._left_panel

    def _resolve_panel(self, panel: PanelRef) -> DirectoryBrowser:
        match panel:
            case PanelRef.LEFT:
                return self._left_panel
            case PanelRef.RIGHT:
                return self._right_panel
            case PanelRef.ACTIVE:
                return self._last_active_panel

    def _restored_right_path(self) -> VPath:
        """The directory the right panel starts in: the stored one when it is still usable, else the cwd."""
        local = LocalFilesystem.singleton()
        stored = usable_directory(self._session_state.right_path)
        return VPath(stored, local) if stored is not None else local.cwd()

    async def on_mount(self) -> None:
        if self._local_shell.rejected is not None:
            self.app.notify(
                f"SHELL={self._local_shell.rejected} cannot be executed; using {self._local_shell.path}",
                severity="warning",
                markup=False,
            )
        self._keymap_registry = KeymapRegistry(self._hint_bar)
        self._reload_keymap()
        panels_state = (
            (self._left_panel, self._session_state.left),
            (self._right_panel, self._session_state.right),
        )
        for panel, state in panels_state:
            if state.sort_column is not None:
                panel.sort_column = SortKey[state.sort_column.upper()]
            if state.sort_ascending is not None:
                panel.sort_ascending = state.sort_ascending
        self._set_show_hidden(conf_.settings.general.show_hidden_files is True)
        self._left_panel.focus()

    def save_session_state(self) -> None:
        """Store the sort orders and the right panel's last local directory."""
        left, right = self._left_panel, self._right_panel
        write_session_state_file(
            SessionState(
                left=PanelState(left.sort_column.name.lower(), left.sort_ascending),
                right=PanelState(right.sort_column.name.lower(), right.sort_ascending),
                right_path=right.last_local_path or self._session_state.right_path,
            )
        )

    @property
    def keymap_config(self) -> KeybindingsConfig:
        """The key overrides of the navigator; the embedded editor reads its `editor.*` keys from the same file."""
        return self._keymap_config

    def reload_panels(self) -> None:
        """Reload the listing of both panels."""
        self._left_panel.reload()
        self._right_panel.reload()

    def _reload_keymap(self) -> None:
        assert self._keymap_registry is not None
        all_actions: list[Action] = list(type(self).ACTIONS)
        if hasattr(DirectoryBrowser, "ACTIONS"):
            all_actions.extend(DirectoryBrowser.ACTIONS)
        bindings = self._keymap_config.resolve(all_actions)
        style = conf_.settings.general.key_display_style
        self._keymap_registry.set_key_display_style(style)
        self._keymap_registry.reload(bindings, all_actions)
        self.quit_keys.build_trie({name: keys for name, keys in bindings.items() if name == "app.quit"})

    def on_focus(self, event: events.Focus) -> None:
        if self._keymap_registry is not None:
            self._keymap_registry.on_focus_changed(self.app.focused)

    def on_hints_changed(self, event: HintsChanged) -> None:
        if self._keymap_registry is not None:
            self._keymap_registry.update_hint_priorities(event.widget, event.priorities)

    def on_resize(self, event: events.Resize) -> None:
        self._resize_terminal()
        if self._jobs_dialog.display:
            self._jobs_dialog._update_position()

    def _action_quit(self) -> None:
        self.app.start_quit()

    async def _on_key(self, event: events.Key) -> None:
        if await self._handle_key(event):
            event.stop()

    async def on_paste(self, event: events.Paste) -> None:
        if self._terminal_mode == self._TerminalMode.MAXIMIZED:
            return  # terminal already has focus and handles Paste itself
        if not self._left_panel.has_focus and not self._right_panel.has_focus:
            return
        await self._terminal_pool.active_terminal.on_paste(event)
        event.stop()

    async def _on_directory_browser_focus(self, event: DirectoryBrowser.Focus) -> None:
        self._last_active_panel = event.browser
        await self._sync_terminal_to_active_panel()

    async def _handle_key(self, event: events.Key) -> bool:
        if self._terminal_mode == self._TerminalMode.MAXIMIZED:
            return False

        if not self._left_panel.has_focus and not self._right_panel.has_focus:
            return False  # special handling only when a pane has focus

        match event.key:
            case "tab":
                await self.action_toggle_panels()
                return True

            case "shift+tab":
                await self._terminal_pool.active_terminal.on_key(events.Key("tab", character="\t"))
                return True

            case "enter":
                if self._terminal_pool.active_terminal.has_input():
                    await self._terminal_pool.active_terminal.on_key(event)
                    return True

            case "ctrl+down":
                path = self.active_panel().path_item_under_cursor
                await self._terminal_pool.active_terminal.send(shlex.quote(path.name))
                return True

            case "ctrl+shift+down":
                path = self.active_panel().path_item_under_cursor
                await self._terminal_pool.active_terminal.send(shlex.quote(str(path)))
                return True

        KEYS_TO_MAP_TO_TERMINAL = {
            "backspace": "backspace",
            "delete": "delete",
            "left": "left",
            "right": "right",
            "shift+up": "up",
            "shift+down": "down",
            "ctrl+right": "ctrl+right",
            "ctrl+left": "ctrl+left",
            "ctrl+c": "ctrl+c",
        }

        if event.key in KEYS_TO_MAP_TO_TERMINAL:
            mapped_key = KEYS_TO_MAP_TO_TERMINAL[event.key]
            mapped_key_event = events.Key(mapped_key, character=event.character)
            await self._terminal_pool.active_terminal.on_key(mapped_key_event)
            return True

        if event.is_printable:
            await self._terminal_pool.active_terminal.on_key(event)
            return True

        return False

    async def action_toggle_panels(self) -> None:
        self.log("Toggling panels")
        if self._last_active_panel == self._left_panel:
            self._right_panel.focus()
            self._last_active_panel = self._right_panel
        else:
            self._left_panel.focus()
            self._last_active_panel = self._left_panel
        await self._sync_terminal_to_active_panel()

    def action_toggle_maximized_terminal(self) -> None:
        if self._terminal_mode == self._TerminalMode.MAXIMIZED:
            self._terminal_mode = self._TerminalMode.MINIMIZED
            self.active_panel().focus()
        else:
            self._terminal_mode = self._TerminalMode.MAXIMIZED
            self._terminal_pool.active_terminal.focus()
        self._resize_terminal()

    def action_toggle_terminal(self) -> None:
        if self._terminal_mode == self._TerminalMode.ENLARGED:
            self._terminal_mode = self._TerminalMode.MINIMIZED
            self.active_panel().focus()
        else:
            self._terminal_mode = self._TerminalMode.ENLARGED
            self.active_panel().focus()
        self._resize_terminal()

    def _resize_terminal(self) -> None:
        t = self._terminal_pool.active_terminal
        t.styles.width = int(self.size.width)
        match self._terminal_mode:
            case self._TerminalMode.MINIMIZED:
                t.styles.height = 1
            case self._TerminalMode.ENLARGED:
                t.styles.height = self.size.height // 2
            case self._TerminalMode.MAXIMIZED:
                t.styles.height = self.size.height - 2

    async def _sync_terminal_to_active_panel(self) -> None:
        """Point the active terminal at the active panel's directory.

        The target is read from the active panel at call time, never passed in,
        so a delayed caller (a ``@work`` task, a late event) can never issue a
        stale target for a panel that is no longer active.
        """
        panel = self.active_panel()
        if not panel.has_committed_path:
            return  # the first listing has not succeeded yet, so there is no directory to point the terminal at
        path = panel.path
        await self._ensure_terminal_for(path)
        self._terminal_pool.switch_to(path.filesystem)
        terminal = self._terminal_pool.active_terminal
        terminal.owner = panel
        terminal.request_cd(path.path)

    async def _on_directory_browser_path_selected(self, event: DirectoryBrowser.PathSelected) -> None:
        vpath = event.path
        if not vpath.stat.is_directory:
            await self._open_path(vpath, event.browser)

    @work
    async def _on_directory_browser_path_changed(self, event: DirectoryBrowser.PathChanged) -> None:
        await self._sync_terminal_to_active_panel()
        if self._sync_state is not None:
            self._mirror_sync(event.browser, event.path)

    async def _ensure_terminal_for(self, path: VPath) -> None:
        """Provision and register a terminal for path.filesystem if not yet registered."""
        fs_key = id(path.filesystem.unwrap())
        if self._terminal_pool.has_terminal(path.filesystem) or fs_key in self._provisioning:
            return
        self._provisioning.add(fs_key)
        try:
            terminal = await self._terminal_pool.create_for(path.filesystem)
            if terminal is None:
                return
            self._terminal_pool.register(path.filesystem, terminal)
            await self.mount(terminal, after=self._terminal_pool.active_terminal)
            terminal.start()
        finally:
            self._provisioning.discard(fs_key)

    def on_directory_browser_load_failed(self, event: DirectoryBrowser.LoadFailed) -> None:
        self.notify(str(event.error), title="Cannot read directory", severity="error")

    def on_directory_browser_load_complete(self, event: DirectoryBrowser.LoadComplete) -> None:
        self._refresh_compare()

    def _refresh_compare(self) -> None:
        if self._compare_config is None:
            return
        if self._left_panel._loading or self._right_panel._loading:
            return
        left_colors, right_colors = compare_directories(
            self._left_panel.items,
            self._right_panel.items,
            self._compare_config.mode,
        )
        self._left_panel.set_item_colors(left_colors)
        self._right_panel.set_item_colors(right_colors)
        hide = self._act("view.compare_hide_identical").checked
        names = identical_file_names(self._left_panel.items, self._right_panel.items, self._compare_config.mode) if hide else frozenset()
        self._left_panel.set_hidden_names(names)
        self._right_panel.set_hidden_names(names)

    def _action_toggle_hide_identical(self) -> None:
        self._refresh_compare()

    def _checked_compare_mode(self) -> CompareMode | None:
        """Return the mode checked in the Compare Directories menu, or None if none is checked."""
        return next((mode for mode, action in self._compare_mode_actions.items() if action.checked), None)

    def _action_toggle_compare_enable(self) -> None:
        a = self._act("view.compare_enable")
        if a.checked:
            self._compare_config = _CompareConfig(mode=self._checked_compare_mode())
            self._refresh_compare()
        else:
            self._compare_config = None
            self._left_panel.set_item_colors(None)
            self._right_panel.set_item_colors(None)
            self._left_panel.set_hidden_names(None)
            self._right_panel.set_hidden_names(None)

    def _action_compare_by_size(self) -> None:
        if self._compare_config is not None:
            self._compare_config.mode = CompareMode.BY_SIZE
            self._refresh_compare()

    def _action_compare_by_mtime(self) -> None:
        if self._compare_config is not None:
            self._compare_config.mode = CompareMode.BY_MODIFICATION_TIME
            self._refresh_compare()

    async def _on_directory_browser_item_changed(self, event: DirectoryBrowser.ItemChanged) -> None:
        self._update_actions(event.path)

    def _on_terminal_path_changed(self, event: Terminal.PathChanged) -> None:
        fs = self._terminal_pool.filesystem_for(event.terminal_widget)
        if fs is None:
            return
        panel = event.owner if isinstance(event.owner, DirectoryBrowser) else self.active_panel()
        panel.set_path(VPath(event.cwd, fs))

    def _action_toggle_sync_browsing(self) -> None:
        a = self._act("view.sync_browsing")
        if a.checked:
            self._sync_state = SyncBrowsing(self._left_panel.path, self._right_panel.path)
            self._left_panel.add_class("-sync-active")
            self._right_panel.add_class("-sync-active")
        else:
            self._sync_state = None
            self._left_panel.remove_class("-sync-active")
            self._right_panel.remove_class("-sync-active")

    def _disable_sync_browsing(self, reason: str) -> None:
        self._sync_state = None
        self._act("view.sync_browsing").set_checked(False)
        self._left_panel.remove_class("-sync-active")
        self._right_panel.remove_class("-sync-active")
        self.notify(reason, title="Synchronized Browsing Disabled", severity="warning")

    def _mirror_sync(self, source: DirectoryBrowser, new_path: VPath) -> None:
        sync = self._sync_state
        assert sync is not None
        if source is self._left_panel:
            src_base, other_base, other = sync.left_base, sync.right_base, self._right_panel
            prev_path = sync.left_prev
        else:
            src_base, other_base, other = sync.right_base, sync.left_base, self._left_panel
            prev_path = sync.right_prev

        if new_path.filesystem is not src_base.filesystem:
            self._disable_sync_browsing("Synchronized browsing was disabled because the active panel switched filesystem.")
            return

        rel = new_path.path.relative_to(src_base.path, walk_up=True)
        target_path = PurePosixPath(os.path.normpath(str(other_base.path / rel)))
        target = VPath(target_path, other_base.filesystem)

        msg = f"Mirror path does not exist: {target_path}"
        try:
            stat = target.stat_or_none
        except OSError as error:  # its parent may not be listed, or the connection is lost
            stat = None
            msg = f"Mirror path cannot be read: {target_path} ({error.strerror or error})"
        if stat is None or not stat.is_directory:
            source.set_path(prev_path, record_history=False)
            self.app.call_after_refresh(self.app.notify, msg, title="Synchronized Browsing", severity="warning")
            return

        other.set_path(target, record_history=False)
        if source is self._left_panel:
            sync.left_prev = new_path
        else:
            sync.right_prev = new_path

    # region user menu

    @property
    def command_runner(self) -> CommandRunner:
        """The command runner, created on first use (it needs the running app)."""
        if self._command_runner is None:
            self._command_runner = CommandRunner(self, self.app.job_registry, self.app.request_callback)
        return self._command_runner

    async def terminal_for(self, fs: Filesystem) -> Terminal | None:
        """Return the terminal for *fs*, provisioning it if needed (``TerminalProvider``)."""
        await self._ensure_terminal_for(fs.root())
        return self._terminal_pool.terminal_for(fs)

    @work
    async def _action_user_menu(self) -> None:
        load = self._user_menu_store.load()
        for message in load.messages:
            self.notify(message, title="User menu", severity="warning")
        active = self.active_panel()
        active_snapshot = _panel_snapshot(active)
        other_snapshot = _panel_snapshot(self.other_panel())
        runner = self.command_runner
        run_dir = active_snapshot.dir

        def _evaluate() -> MenuView:
            names = build_context(active_snapshot, other_snapshot)
            return evaluate_menu(load.menu, names, run_dir.filesystem.scheme, lambda mode: runner.can_run(run_dir, mode))

        view = await asyncio.to_thread(_evaluate)
        if view.is_empty:
            self.notify("No user menu entries apply here", title="User menu")
            return
        region = active.region
        action = await UserMenuPopup(view).exec(Offset(region.x + 2, region.y + 1))
        if action is None or action.id is None:
            return
        await self._run_user_menu_entry(view.entry(action.id), view.names, run_dir)

    async def _run_user_menu_entry(self, entry: MenuEntry, names: Mapping[str, object], cwd: VPath) -> None:
        values = dict(names)
        try:
            if entry.inputs:
                fields = [InputField(i.name, i.prompt, expand(i.default, values, quote=False)) for i in entry.inputs]
                dialog = UserMenuInputDialog(entry.label, fields)
                if await dialog.run() != Response.OK:
                    return
                values.update(dialog.values)
            script = expand(entry.run, values)
        except (PlaceholderError, OSError) as exc:
            await MessageBox(f"User menu entry '{entry.id}': {exc}", title="User menu", variant="error").run()
            return
        command = Command(script=script, cwd=cwd, label=entry.label)
        try:
            result = await self.command_runner.run(command, entry.mode)
        except CommandCancelledError:
            return
        except CommandError as exc:
            await MessageBox(str(exc), title=entry.label, variant="error").run()
            return
        finally:
            self._left_panel.reload()
            self._right_panel.reload()
        if entry.mode is CommandMode.BACKGROUND:
            await self._report_background_result(entry.label, result)

    async def _report_background_result(self, label: str, result: CommandResult) -> None:
        if result.exit_code == 0:
            self.notify(f"{label}: done", title="User menu")
            return
        await MessageBox(f"Exit code {result.exit_code}\n\n{result.output}", title=label, variant="error").run()

    async def _action_edit_user_menu(self) -> None:
        path = self._user_menu_store.ensure_user_file()
        await self.app.open_editor(VPath(path, LocalFilesystem.singleton()))

    # endregion

    # jobs and tasks

    @work
    async def action_copy_or_move_files(self, move: bool) -> None:
        source_paths = list(self.active_panel().selected_path_items)
        destination_path = self.other_panel().path

        job = await copy_or_move_files_job(
            src_paths=source_paths,
            dst_path=destination_path,
            move=move,
        )
        if job is not None:
            await self.app.start_job(job)

    @work
    async def action_select_by_pattern(self) -> None:
        await self._pattern_selection(select=True)

    @work
    async def action_unselect_by_pattern(self) -> None:
        await self._pattern_selection(select=False)

    async def _pattern_selection(self, *, select: bool) -> None:
        """Ask for a pattern and (un)select the matching entries of the active panel.

        The Include folders state is shared by both dialogs and saved when OK is pressed.
        """
        panel = self.active_panel()
        dialog = SelectByPatternDialog(select=select, include_folders=conf_.settings.selection.include_folders)
        if await dialog.run() != Response.OK:
            return
        # Re-read the settings so a replaced settings object (e.g. reloaded while the dialog was open) is not stale.
        conf_.settings.selection.include_folders = dialog.include_folders
        try:
            conf_.settings.save()
        except OSError:
            _logger.warning("Could not save the selection settings", exc_info=True)
        panel.apply_pattern_selection(dialog.file_filter, include_folders=dialog.include_folders, select=select)

    @work
    async def action_delete_files(self) -> None:
        paths = list(self.active_panel().selected_path_items)

        job = await delete_files_job(
            paths=paths,
        )
        if job is not None:
            await self.app.start_job(job)

    @work
    async def on_bookmarks_dialog_bookmark_selected(self, event: BookmarksDialog.BookmarkSelected) -> None:
        try:
            vpath = await vfspath_from_uri(event.bookmark_path)
        except ValueError as exc:
            self.notify(str(exc), title="Cannot open bookmark", severity="error")
            return
        if vpath is None:
            return
        _logger.info("Bookmark selected: %s", vpath)
        self.active_panel().set_path(vpath)

    @work
    async def on_go_to_path_widget_submitted(self, event: GoToPathWidget.Submitted) -> None:
        try:
            submitted = parse_uri(event.path).components[0]
            current = parse_uri(event.browser.path.uri).components[0]
            if submitted.scheme == current.scheme and submitted.netloc == current.netloc:
                # Same scheme + authority — reuse the existing filesystem, no new connection.
                vpath = event.browser.path.filesystem.path(submitted.path or "/")
                event.browser.set_path(vpath)
                return
            vpath = await vfspath_from_uri(event.path)
        except ValueError as exc:
            self.notify(str(exc), title="Cannot navigate", severity="error")
            return
        if vpath is None:
            return
        event.browser.set_path(vpath)

    async def _action_go_to_path(self) -> None:
        await self.active_panel().action_go_to_path()

    def _update_actions(self, path: VPath | None) -> None:
        class AKey(NamedTuple):
            is_empty: bool | None = None
            is_directory: bool | None = None
            is_file: bool | None = None
            is_executable: bool | None = None
            is_path_in_clipboard: bool | None = None
            is_symlink: bool | None = None

            def matches(self, other: AKey) -> bool:
                if self.is_empty == other.is_empty:
                    return True
                if self.is_directory is not None and self.is_directory == other.is_directory:
                    return True
                if self.is_file is not None and self.is_file == other.is_file:
                    return True
                if self.is_executable is not None and self.is_executable == other.is_executable:
                    return True
                if self.is_path_in_clipboard is not None and self.is_path_in_clipboard == other.is_path_in_clipboard:
                    return True
                if self.is_symlink is not None and self.is_symlink == other.is_symlink:
                    return True

                if all(  # noqa: SIM103
                    v is None
                    for v in (
                        self.is_empty,
                        self.is_directory,
                        self.is_file,
                        self.is_executable,
                        self.is_path_in_clipboard,
                        self.is_symlink,
                    )
                ):
                    return True  # matches anything

                return False

        actions: list[tuple[AKey, Action]] = [
            (AKey(is_directory=True, is_file=True), self._act("file.open")),
            (AKey(is_directory=True), self._act("file.open_in_other_panel")),
            (AKey(is_symlink=True), self._act("browser.follow_symlink")),
            (AKey(is_file=True), self._act("browser.view_file")),
            (AKey(is_file=True), self._act("browser.open_editor")),
            (AKey(is_directory=True, is_file=True), self._act("file.cut")),
            (AKey(is_directory=True, is_file=True), self._act("file.copy")),
            (AKey(is_directory=True, is_file=True), self._act("file.copy_names")),
            (AKey(is_path_in_clipboard=True), self._act("file.paste")),
            (AKey(is_directory=True, is_file=True), self._act("browser.delete")),
            (AKey(is_directory=True, is_file=True), self._act("browser.rename")),
            (AKey(is_directory=True, is_file=False, is_empty=True), self._act("bookmarks.add_to_bookmarks")),
        ]

        for key, a in actions:
            a.set_enabled(
                key.matches(
                    AKey(
                        is_empty=path is None,
                        is_directory=path is not None and path.stat.is_directory,
                        is_file=path is not None and not path.stat.is_directory,
                        is_executable=path is not None and path.stat.is_executable and not path.stat.is_directory,
                        is_path_in_clipboard=not self.app._path_clipboard.empty(),
                        is_symlink=path is not None and path.stat.is_symlink,
                    )
                )
            )

    @work
    async def on_directory_browser_context_menu(self, event: DirectoryBrowser.ContextMenu) -> None:
        self._update_actions(event.path)
        items: list[tuple[Action, int]] = [
            (self._act("file.new_file"), 0),
            (self._act("file.open"), 2),
            (self._act("file.open_in_other_panel"), 2),
            (self._act("browser.follow_symlink"), 2),
            (self._act("browser.open_editor"), 2),
            (self._act("file.cut"), 3),
            (self._act("file.copy"), 3),
            (self._act("file.copy_names"), 4),
            (self._act("file.paste"), 4),
            (self._act("browser.delete"), 5),
            (self._act("browser.rename"), 5),
            (self._act("bookmarks.add_to_bookmarks"), 6),
            (self._act("view.show_hidden_files"), 7),
        ]

        menu = Menu()
        last_group = None
        for a, group in items:
            if not a.enabled:
                continue

            if last_group and group != last_group:
                menu.add_separator()
            last_group = group
            menu.add(a)

        res = await menu.exec()
        if res is not None:
            await self._run_action(res)

    # region -------------------- Actions --------------------

    # TODO: this is a current workaround for invoking actions from menus
    #       the menu system should run actions directly instead
    async def _run_action(self, action: Action) -> None:
        if action.action:
            await self.app.run_action(action.action, self)

    async def _on_menu_triggered(self, event: Menu.Triggered) -> None:
        if event.action:
            self._menu_focus = self._menu_bar.focus_before_menu
            try:
                await self._run_action(event.action)
            finally:
                self._menu_focus = None

    def _passes_to_terminal(self, action_id: str) -> bool:
        return action_id in _TERMINAL_PASS_THROUGH and isinstance(self.focused, Terminal)

    def _action_key_help(self) -> None:
        previous = self._menu_focus if self._menu_focus is not None else self.focused
        actions = [*type(self).ACTIONS, *DirectoryBrowser.ACTIONS, *editor_key_actions()]
        groups = build_key_help(actions, self._keymap_config, conf_.settings.general.key_display_style)

        def restore(_result: Response | None) -> None:
            if previous is not None and previous.is_attached:
                previous.focus()

        self.app.push_screen(KeyHelpDialog(groups), restore)

    def _set_show_hidden(self, value: bool) -> None:
        self._act("view.show_hidden_files").set_checked(value)
        self._left_panel.show_hidden_files = value
        self._right_panel.show_hidden_files = value

    def _action_toggle_hidden(self) -> None:
        self._set_show_hidden(not self._left_panel.show_hidden_files)
        _store_show_hidden(self._left_panel.show_hidden_files)

    def _action_show_hidden_files(self) -> None:
        # the menu flips the checked state, but a key bound to this action does not, so toggle from the panels
        self._action_toggle_hidden()

    async def _action_view_file(self) -> None:
        # the key registry ignores `Action.enabled`, so a directory (also `..` and a link to one) is refused here
        path = self.active_panel().path_item_under_cursor
        if isinstance(path, UpPath) or path.stat.is_directory:
            return
        await self.app.open_viewer(path)

    async def _action_open_editor(self) -> None:
        path = self.active_panel().path_item_under_cursor
        await self.app.open_editor(path)

    async def _action_open_path(self) -> None:
        path = self.active_panel().path_item_under_cursor
        await self._open_path(path, self.active_panel())

    async def _action_open_in_other_panel(self) -> None:
        path = self.active_panel().path_item_under_cursor
        self.other_panel().set_path(path)

    def _action_follow_symlink(self) -> None:
        self.active_panel().action_follow_symlink()

    def _action_copy(self) -> None:
        source = self.active_panel().path_item_under_cursor
        if isinstance(source, UpPath):
            return
        self.app._path_clipboard.set((source,), ClipboardOperation.COPY)
        self._update_actions(source)

    def _action_cut(self) -> None:
        source = self.active_panel().path_item_under_cursor
        if isinstance(source, UpPath):
            return
        self.app._path_clipboard.set((source,), ClipboardOperation.CUT)
        self._update_actions(source)

    @work
    async def _action_paste(self) -> None:
        if self.app._path_clipboard.empty():
            return
        paths, operation = self.app._path_clipboard.get()
        dst = self.active_panel().path
        job = await copy_or_move_files_job(
            src_paths=list(paths),
            dst_path=dst,
            move=operation == ClipboardOperation.CUT,
        )
        if job is not None:
            await self.app.start_job(job)
            if operation == ClipboardOperation.CUT:
                self.app._path_clipboard.clear()
                self._update_actions(self.active_panel().path_item_under_cursor)

    def _action_copy_names(self) -> None:
        names = "\n".join(p.name for p in self.active_panel().selected_path_items)
        self.app.copy_to_clipboard(names)

    @work
    async def _action_rename(self) -> None:
        panel = self.active_panel()
        source = panel.path_item_under_cursor
        if isinstance(source, UpPath):
            return
        job = await copy_or_move_files_job(
            src_paths=[source],
            dst_path=panel.path,
            move=True,
        )
        if job is not None:
            await self.app.start_job(job)

    @work
    async def _action_new_directory(self) -> None:
        dialog = InputNameDialog("New Directory", "Directory name:")
        if await dialog.run() != Response.OK:
            return
        name = dialog.value.strip()
        if not name:
            return
        new_path = self.active_panel().path / name
        try:
            new_path.filesystem.mkdir(new_path)
        except FileExistsError:
            self.notify(f"{name!r} already exists.", title="Cannot Create Directory", severity="error")
            return
        except OSError as exc:
            self.notify(str(exc), title="Cannot Create Directory", severity="error")
            return
        self.active_panel().reload()

    @work
    async def _action_new_file(self) -> None:
        dialog = InputNameDialog("New File", "File name:")
        if await dialog.run() != Response.OK:
            return
        name = dialog.value.strip()
        if not name:
            return
        new_path = self.active_panel().path / name
        try:
            try:
                existing = new_path.filesystem.stat_uncached(new_path)
            except FileNotFoundError:
                existing = None
            if existing is not None and not existing.is_broken_symlink:
                self.notify(f"{name!r} already exists.", title="Cannot Create File", severity="error")
                return
            writer = new_path.filesystem.write(new_path)
            writer.close()
        except OSError as exc:
            self.notify(str(exc), title="Cannot Create File", severity="error")
            return
        self.active_panel().reload()

    async def _action_show_bookmarks(self) -> None:
        panel = self.active_panel()
        region = panel.region
        self._bookmark_dialog = BookmarksDialog(position=(region.x + 1, region.y + 1))
        await self.mount(self._bookmark_dialog)
        self._bookmark_dialog.focus()

    @work
    async def _action_local_copies(self) -> None:
        await self.app.action_local_copies()

    def _action_go_back(self) -> None:
        self.active_panel().go_back()

    def _action_go_forward(self) -> None:
        self.active_panel().go_forward()

    async def _action_go_up(self) -> None:
        panel = self.active_panel()
        parent_path = panel.path.parent
        if parent_path is not None:
            await self._open_path(parent_path, panel)

    @work
    async def _action_about(self) -> None:
        version = importlib.metadata.version("nova-navigator")
        await MessageBox(f"Nova Navigator {version}\nhttps://github.com/epicodic/nova-navigator/", title="About").run()

    @work
    async def _action_settings(self) -> None:
        app = self.app
        previous = app.selected_theme_name
        dialog = SettingsDialog(
            copy.deepcopy(conf_.settings),
            choices={"general": {"theme": app.theme_names}},
        )
        if await dialog.run() == Response.OK:
            conf_.settings = dialog.config
            chosen = dialog.config.general.theme.strip()
            if chosen != previous and app.theme_service.is_available(chosen):
                app.apply_theme(chosen)
            self._set_show_hidden(conf_.settings.general.show_hidden_files is True)
            app.save_settings()

    @work
    async def _action_theme_picker(self) -> None:
        app = self.app
        original = app.theme

        def preview(name: str) -> None:
            with contextlib.suppress(KeyError):
                app.apply_theme(name)

        picker = ThemePicker(app.theme_names, original, preview)
        if await picker.run() == Response.OK:
            app.save_theme(picker.selected_name)
        else:
            app.apply_theme(original)

    @work
    async def _action_edit_bookmarks(self) -> None:
        dialog = EditBookmarksDialog(copy.deepcopy(conf_.bookmarks))
        if await dialog.run() == Response.OK:
            conf_.bookmarks = dialog.config
            conf_.bookmarks.save()

    @work
    async def _action_manage_remotes(self) -> None:
        dialog = EditRemotesDialog(copy.deepcopy(conf_.remotes))
        if await dialog.run() == Response.OK:
            conf_.remotes = dialog.config
            conf_.remotes.save()

    @work
    async def _action_connect_to(self) -> None:
        dialog = ConnectToDialog(conf_.remotes)
        result = await dialog.run()
        if result != Response.OK:
            return
        conn = dialog.selected_connection
        if conn is None:
            return
        vpath = await RemoteConnector(conf_.remotes).resolve("/", conn.name)
        if vpath is None:
            return
        start_path = await asyncio.to_thread(vpath.filesystem.cwd)
        self.active_panel().set_path(start_path)

    @work
    async def _action_add_to_bookmarks(self) -> None:
        path = self.active_panel().path_item_under_cursor
        if path is None:
            return
        dialog = EditBookmarksDialog(
            copy.deepcopy(conf_.bookmarks),
            prefill=(DEFAULT_BOOKMARKS_GROUP, path.name, path.uri),
        )
        if await dialog.run() == Response.OK:
            conf_.bookmarks = dialog.config
            conf_.bookmarks.save()

    def _action_refresh(self) -> None:
        self.reload_panels()

    @work
    async def action_keybindings(self) -> None:
        dialog = KeybindingsDialog(
            actions=[*type(self).ACTIONS, *editor_key_actions()],
            config=self._keymap_config,
            key_display_style=conf_.settings.general.key_display_style,
        )
        result = await self.app.push_screen_wait(dialog)
        if result is not None:
            self._reload_keymap()

    async def _action_filter(self) -> None:
        await self.active_panel().action_filter()

    async def _action_toggle_selection_under_cursor(self) -> None:
        self.active_panel().action_toggle_selection_under_cursor()

    async def _action_select_all(self) -> None:
        self.active_panel().action_select_all()

    async def _action_select_none(self) -> None:
        self.active_panel().action_select_none()

    async def _action_invert_selection(self) -> None:
        self.active_panel().action_invert_selection()

    def _action_sort_by_name(self) -> None:
        self.active_panel().action_sort_by_name()

    def _action_sort_by_size(self) -> None:
        self.active_panel().action_sort_by_size()

    def _action_sort_by_modified(self) -> None:
        self.active_panel().action_sort_by_modified()

    def _action_sort_by_extension(self) -> None:
        self.active_panel().action_sort_by_extension()

    def action_show_processes(self) -> None:
        self._jobs_dialog.show()
        self._jobs_dialog.focus()

    # endregion

    # region -------------------- Processing --------------------

    async def _open_path(self, path: VPath, browser: DirectoryBrowser) -> None:
        panel = PanelRef.LEFT if browser is self._left_panel else PanelRef.RIGHT
        await self.app.open_path(path, panel)

    # endregion


@dataclass(frozen=True)
class _EditorSession:
    """One open editor or viewer screen with what the host needs to end it."""

    screen: EditorScreen
    previous_sub_title: str
    finish: Callable[[], Awaitable[SessionNotice | None]]
    """Ends the file side of the session after the screen is gone."""
    reload_panels: bool = True
    """False when the session cannot have changed a file."""


def _format_forced_quit_report(root: Path, names: list[str]) -> str:
    """What the terminal says after a forced quit. Only names of files are listed: a copy's path can hold a password."""
    lines = [
        "Nova Navigator quit while a write-back was still running. Check the source: it may not contain your changes.",
        f"Local copies were kept in {root}",
    ]
    if names:
        lines.append(f"Not written back: {', '.join(name if name.isprintable() else repr(name) for name in names)}")
    lines.append(f"{tempfile.gettempdir()} can be emptied at restart; save what you need.")
    return "\n".join(lines)


_SHELL_END_SECONDS = 4.0
"""Part of the backstop's time kept for ending closed shells: a shell is killed 3 s after its terminal closes."""
_LAST_OUTPUT_SECONDS = 1.0
"""How long writing to the terminal may take at the end of a forced quit, beyond its deadline."""
_INPUT_THREAD_SECONDS = 0.5
"""How long to wait for textual's input thread, which looks for its exit event every 0.1 s."""
_MOUSE_REPORTING_OFF = "\x1b[?1000l\x1b[?1003l\x1b[?1015l\x1b[?1006l"


def _restore_terminal_input(driver: LinuxDriver) -> None:
    """Give the line settings of the terminal back and stop textual from reading what is typed.

    Neither writes to the terminal, so both work when the terminal takes no output.
    """
    if driver.attrs_before is not None:
        with contextlib.suppress(termios.error):
            termios.tcsetattr(driver.fileno, termios.TCSANOW, driver.attrs_before)
    driver.exit_event.set()  # textual's own disable_input() does nothing once this is set
    reader = driver._key_thread
    if reader is not None and reader is not threading.current_thread():
        reader.join(_INPUT_THREAD_SECONDS)


class NovaNavigator(NovaNavigatorCore, App[None]):
    """Nova Navigator App."""

    CSS_PATH: ClassVar[list[str | PurePath]] = ["nn.tcss", textual_widgets_css()]
    ENABLE_COMMAND_PALETTE = False
    _main_screen: MainScreen
    BACKSTOP_SECONDS: ClassVar[float] = 10.0
    """How long a forced quit may take before the process is ended regardless."""

    def __init__(self, config_dir: Path | None = None, *, tune_gc: bool = False) -> None:
        apply_runtime_patches()
        super().__init__()
        self._config_dir = config_dir
        self._tune_gc = tune_gc
        self._path_clipboard = PathClipboard(self)
        self._showing_exception_dialog = False
        self._editor_busy = False
        self._editor_session: _EditorSession | None = None
        self._quit_awaits_write_back = False
        self._quit_has_more_to_sync = False  # "Sync and quit" has not yet started on every copy
        self._write_back_dialog: WriteBackRunningDialog | None = None
        self._forced_quit_report: str | None = None
        self._forced_quit_deadline: float | None = None
        self._end_lock = threading.Lock()  # held by the one thread that ends the process
        self._owns_process = False  # True inside run_async(), never under run_test()
        self._teardown_started = False
        self._quit_chord_screens: WeakSet[Screen[object]] = WeakSet()  # watched for the end of a half-typed quit chord
        register_remote_scheme(conf_.remotes)
        self.theme_service = ThemeService(app_config_dir() / "themes", conf_.settings.general.theme)
        self._pending_theme_notices: list[ThemeNotice] = self.theme_service.notices
        install_themes(self, self.theme_service)

    def get_theme_variable_defaults(self) -> dict[str, str]:
        """Default values for the Nova CSS variables so every theme resolves (avoids UnresolvedVariableError)."""
        return variable_defaults()

    @property
    def theme_names(self) -> list[str]:
        """Selectable theme names in picker order."""
        return self.theme_service.names

    @property
    def selected_theme_name(self) -> str:
        """The theme saved in settings, whitespace-stripped (may differ from the active ``self.theme``)."""
        return conf_.settings.general.theme.strip()

    def apply_theme(self, name: str) -> None:
        """Activate a theme without saving it (live preview). Surrounding whitespace is ignored.

        Raises:
            KeyError: ``name`` is not a selectable theme.
        """
        name = name.strip()
        if not self.theme_service.is_available(name):
            raise KeyError(name)
        self.theme = name

    def save_settings(self) -> bool:
        """Write ``settings.toml``; on ``OSError`` show an error notification instead of raising.

        Returns:
            ``True`` when the file was written.
        """
        try:
            conf_.settings.save()
        except OSError as error:
            self.notify(f"Could not save settings: {error}", severity="error")
            return False
        return True

    def save_theme(self, name: str) -> None:
        """Activate a theme and save it as the selected theme in ``settings.toml``.

        The theme stays active for the session even if saving fails (an error notification is shown).

        Raises:
            KeyError: ``name`` is not a selectable theme.
        """
        name = name.strip()
        self.apply_theme(name)
        conf_.settings.general.theme = name
        self.save_settings()

    def action_help_quit(self) -> None:
        pass

    async def on_event(self, event: events.Event) -> None:
        if isinstance(event, events.Key):
            # Recover Ctrl+H (the "real" backspace sends character \x08)
            if event.key == "backspace" and event.character == "\x08":
                event.key = "ctrl+h"
            screen = self.screen
            if not event.is_forwarded and isinstance(screen, MainScreen | EditorScreen | KeyCaptureDialog):
                self._end_quit_chord()  # these screens get the key without feeding it to the quit chord
            if isinstance(screen, MainScreen) and screen._keymap_registry is not None and await screen._keymap_registry.handle_key(event.key, self, pass_through=screen._passes_to_terminal):
                return
            if isinstance(screen, EditorScreen):
                if not event.is_forwarded and await screen.press_key(event.key):
                    return
            elif not isinstance(screen, MainScreen | KeyCaptureDialog) and not event.is_forwarded and await self._press_quit_key(event):
                return
        await super().on_event(event)

    async def _press_quit_key(self, event: events.Key) -> bool:
        """Handle the configured quit key over a dialog, where no keymap is consulted. True if the key was taken.

        A key that the focused control or the dialog uses itself is left to it.
        """
        main = getattr(self, "_main_screen", None)
        if main is None:
            return False
        screen = self.screen
        if self._is_used_by_focus(screen, event):
            self._end_quit_chord()
            return False
        result = main.quit_keys.feed(KeyChord.parse(event.key))
        if main.quit_keys.is_pending:
            self._end_quit_chord_on_change(screen)
        if result.action_name is not None:
            await self.run_action("quit")
        return result.consumed

    def _is_used_by_focus(self, screen: Screen[object], event: events.Key) -> bool:
        """Whether the focused widget or *screen* does something with the key of *event*.

        Either it binds the key, or it declares through ``check_consume_key`` that it takes it in its key handler,
        as a text field does with a printable character.
        """
        focused = screen.focused
        nodes = focused.ancestors_with_self if focused is not None else [screen]
        if any(node.check_consume_key(event.key, event.character) for node in nodes):
            return True
        active = screen.active_bindings.get(event.key)
        if active is None or active.node is self:
            return False
        # Every screen binds Ctrl+C to copy selected text; without a selection it does nothing.
        return active.binding.action != "screen.copy_text" or bool(screen.get_selected_text())

    def _end_quit_chord(self, _changed: object = None) -> None:
        main = getattr(self, "_main_screen", None)
        if main is not None:
            main.quit_keys.reset()

    def _end_quit_chord_on_change(self, screen: Screen[object]) -> None:
        """End a half-typed quit chord when another screen becomes active or the focus on *screen* moves."""
        if screen in self._quit_chord_screens:
            return
        self._quit_chord_screens.add(screen)
        self.screen_change_signal.subscribe(screen, self._end_quit_chord, immediate=True)
        self.watch(screen, "focused", self._end_quit_chord, init=False)

    def on_app_focus(self, event: events.AppFocus) -> None:
        """The terminal got the focus back: the edited file may have changed meanwhile."""
        screen = self.screen
        if isinstance(screen, EditorScreen):
            screen.poll()

    async def action_quit(self) -> None:
        """Quit: with an editor screen open the editor asks about unsaved text, else ask about unsynced local copies."""
        for screen in reversed(self.screen_stack):
            if isinstance(screen, EditorScreen):
                await screen.action_quit_editor()
                return
        self.start_quit()

    def start_quit(self) -> None:
        """Run :meth:`request_quit` in a worker, unless a quit request is already under way.

        While the request under way waits for a write-back, ask whether to stop waiting instead.
        """
        if any(worker.group == "quit" and not worker.is_finished for worker in self.workers):
            self._offer_forced_quit()
            return
        self.run_worker(self.request_quit(), group="quit")

    def _offer_forced_quit(self) -> None:
        """Open the write-back dialog, if a quit waits for a write-back and the dialog is not open yet."""
        if not self._quit_awaits_write_back or self._write_back_dialog is not None:
            return
        writing = self.local_copies.writing()
        if not writing:
            return  # the quit is not held up by a write-back
        dialog = WriteBackRunningDialog([entry.copy.source.name for entry in writing], self.local_copies.root)
        self._write_back_dialog = dialog
        self.run_worker(self._ask_forced_quit(dialog), group="forced_quit")

    async def _ask_forced_quit(self, dialog: WriteBackRunningDialog) -> None:
        try:
            answer = await dialog.run()
        finally:
            self._forget_write_back_dialog(dialog)
        # With every write over meanwhile, the quit goes on as chosen before. Between two writes of "Sync and quit"
        # nothing is being written for a moment, but the choice still counts.
        if answer == Response.IGNORE and self._quit_awaits_write_back and (self._quit_has_more_to_sync or self.local_copies.writing()):
            self._force_quit()

    def _force_quit(self) -> None:
        """Exit without waiting for the running write-backs, keeping every local copy.

        Inside :meth:`run_async` the process is then ended without joining the threads stuck in a write,
        at the latest after ``BACKSTOP_SECONDS``.
        """
        self.local_copies.abandon()  # first: from here on nothing removes a local copy
        entries = self.local_copies.writing()
        archives = self.local_copies.writing_archives()
        self._report_forced_quit(entries, archives)
        # The backstop is armed before anything that reads files, so that a hang there is covered too.
        if self._owns_process:
            self._forced_quit_deadline = time.monotonic() + self.BACKSTOP_SECONDS
            delay = max(self.BACKSTOP_SECONDS - _SHELL_END_SECONDS, self.BACKSTOP_SECONDS / 2)
            backstop = threading.Timer(delay, self._end_process)
            backstop.daemon = True
            backstop.start()
        with contextlib.suppress(OSError):  # a copy that cannot be read must not stop the quit
            self._report_forced_quit(entries + [entry for entry in self.local_copies.unsynced() if entry not in entries], archives)
        self._main_screen.save_session_state()
        self.exit()

    def _report_forced_quit(self, entries: list[CopyEntry], archives: list[str]) -> None:
        names = [entry.copy.source.name for entry in entries] + archives
        self._forced_quit_report = _format_forced_quit_report(self.local_copies.root, names)

    @override
    async def run_async(
        self,
        *,
        headless: bool = False,
        inline: bool = False,
        inline_no_clear: bool = False,
        mouse: bool = True,
        size: tuple[int, int] | None = None,
        auto_pilot: AutopilotCallbackType | None = None,
    ) -> None:
        """Run the app; after a forced quit, end the process here.

        Returning would not end it: asyncio and the interpreter wait for the thread stuck in the write.
        """
        self._owns_process = True
        error: BaseException | None = None
        try:
            await super().run_async(headless=headless, inline=inline, inline_no_clear=inline_no_clear, mouse=mouse, size=size, auto_pilot=auto_pilot)
        except BaseException as raised:
            error = raised
            raise
        finally:
            self._owns_process = False
            if self._forced_quit_report is not None:
                self._end_process(error)  # does not return, so it prints the error itself

    @override
    async def _shutdown(self) -> None:
        self._teardown_started = True  # textual has given the terminal back before it calls this
        await super()._shutdown()

    def _end_process(self, error: BaseException | None = None) -> None:
        """Give the terminal back, report the kept copies, let closed shells end and leave the process at once.

        Run after the app has ended, or on the backstop's timer thread when the quit or the teardown hangs, for
        example closing a stalled SSH terminal. Only the first caller does it; a later one waits for the process to end.
        """
        self._end_lock.acquire()  # never released
        code = self.return_code or 0
        if error is not None:
            code = code or 1
        try:
            deadline = self._forced_quit_deadline
            if deadline is None:
                deadline = time.monotonic() + self.BACKSTOP_SECONDS
            # Output that nobody reads must not keep the process.
            last_resort = threading.Timer(max(deadline - time.monotonic(), 0.0) + _LAST_OUTPUT_SECONDS, os._exit, [code])
            last_resort.daemon = True
            last_resort.start()
            self._release_terminal()
            console = Console(file=sys.__stderr__, markup=False, highlight=False)
            console.print(Text(self._forced_quit_report or ""), soft_wrap=True)
            if error is not None:
                traceback.print_exception(error, file=sys.__stderr__)
            for thread in threading.enumerate():
                if thread.name.startswith("end-shell-"):  # kills a shell that ignored the hangup
                    thread.join(max(0.0, deadline - time.monotonic()))
            debug_analytics.cleanup()
            for stream in (sys.__stdout__, sys.__stderr__):
                if stream is not None:
                    stream.flush()
        finally:
            os._exit(code)

    def _release_terminal(self) -> None:
        """Leave application mode if textual did not get there, and wait until the driver has written everything."""
        driver = self._driver
        if driver is None:
            return
        restore = not self._teardown_started
        if restore and isinstance(driver, LinuxDriver):
            _restore_terminal_input(driver)  # before any write, which blocks for ever when textual's output queue is full
        with contextlib.suppress(Exception):
            if restore:
                # Off the main thread, textual's stop_application_mode() fails inside before it turns mouse reporting
                # off and drops pending input, and says nothing.
                driver.write(_MOUSE_REPORTING_OFF)
                driver.stop_application_mode()
            driver.close()  # the driver writes from a thread of its own, which textual may not have stopped yet
            if restore and sys.__stdin__ is not None:
                time.sleep(0.1)  # mouse reports sent before the terminal read the sequences above
                termios.tcflush(sys.__stdin__.fileno(), termios.TCIFLUSH)

    @contextmanager
    def _awaiting_write_back(self) -> Iterator[None]:
        """Mark the part of a quit during which the quit key offers to stop waiting."""
        self._quit_awaits_write_back = True
        try:
            yield
        finally:
            self._quit_awaits_write_back = False
            self._quit_has_more_to_sync = False

    def _handle_exception(self, error: Exception) -> None:
        sys.settrace(debug_analytics.trace_handler)
        debug_analytics.write_crash(error)
        super()._handle_exception(error)

    async def _handle_exception_recoverable(self, error: Exception) -> bool:
        """Show an error dialog for an unhandled exception.

        Returns False — the error dialog is shown asynchronously via a worker so
        that the App's message loop is not blocked.  If the user chooses Abort,
        the exception is passed to ``_handle_exception`` which terminates the app
        with full crash reporting.
        """
        sys.settrace(debug_analytics.trace_handler)
        debug_analytics.write_crash(error)
        if self._showing_exception_dialog:
            # Avoid recursive error dialogs — fall back to termination.
            return True
        self._showing_exception_dialog = True

        async def _show_dialog() -> None:
            result = await MessageBox(
                str(error),
                title=type(error).__name__,
                buttons=[
                    ButtonSpec(response=Response.OK, label="Continue"),
                    ButtonSpec(response=Response.DISCARD, label="Abort", variant="error"),
                ],
                variant="error",
            ).run()
            self._showing_exception_dialog = False
            if result == Response.DISCARD:
                raise error

        self.run_worker(_show_dialog)
        return False

    async def on_mount(self) -> None:
        debug_analytics.install()
        self.log("Starting Nova Navigator...")
        self._main_screen = MainScreen(config_dir=self._config_dir)
        self.install_screen(self._main_screen, "main_screen")
        plugin_registry = PluginRegistry(SCHEME_REGISTRY, self._main_screen._terminal_pool)
        plugin_registry.register(SSH_PLUGIN)
        plugin_registry.register(AZURE_PLUGIN)
        plugin_registry.register(ARCHIVE_PLUGIN)
        self.push_screen("main_screen")
        self._show_theme_notices()
        self.run_worker(self._notify_orphans())

    def _show_theme_notices(self) -> None:
        """Show the theme load/fallback notices once; later calls do nothing."""
        notices, self._pending_theme_notices = self._pending_theme_notices, []
        for notice in notices:
            self.call_after_refresh(self.notify, notice.message, title=notice.title, severity=notice.severity, timeout=15)

    def on_ready(self) -> None:
        """Configure the cyclic GC once the main screen is mounted (only when started by `nn`)."""
        if self._tune_gc:
            configure_gc()

    async def _notify_orphans(self) -> None:
        """Report local-copy directories left behind by processes that no longer run.

        Runs as a background worker rather than being awaited from ``on_mount`` so a slow or
        failing scan (e.g. a permission error walking the shared temp root) never delays
        startup. Errors are logged, not raised.
        """
        try:
            orphans = await asyncio.to_thread(find_orphans)
        except OSError:
            _logger.exception("Failed to scan for orphaned local-copy directories")
            return
        if orphans:
            self.notify(
                "Unsaved local copies from an earlier session:\n" + "\n".join(str(p) for p in orphans),
                title="Local copies",
                severity="warning",
                timeout=15,
            )

    async def request_quit(self) -> None:
        """Quit, prompting first when a local copy has changes not yet safely on its source.

        No unsynced copies: shut down and exit right away (this still runs the manager's own
        cleanup so ``on_unmount``'s later call is a no-op, see ``LocalCopyManager.shutdown``).
        Otherwise ask **Sync and quit**, **Quit and keep files**, or **Cancel**. A failed or
        still-conflicting sync after "Sync and quit" is reported and the app stays open.

        While this waits for a write-back, the quit key offers to quit and keep the local copies
        (see :meth:`start_quit`). Once the user chose that, nothing more is done here.
        """
        pending = self.local_copies.unsynced()
        if not pending:
            await self._finish_quit(remove_files=True)
            return

        dialog = MessageBox(
            f"{len(pending)} local cop{'y has' if len(pending) == 1 else 'ies have'} unsynced changes.",
            title="Quit",
            buttons=[
                ButtonSpec(Response.SAVE, label="Sync and quit", variant="primary"),
                ButtonSpec(Response.IGNORE, label="Quit and keep files"),
                ButtonSpec(Response.CANCEL, label="Cancel"),
            ],
        )
        answer = await dialog.run()
        if answer == Response.SAVE:
            with self._awaiting_write_back():
                for number, entry in enumerate(pending, start=1):
                    self._quit_has_more_to_sync = number < len(pending)
                    await self.local_copies.sync_now(entry)
            if self._forced_quit_report is not None:
                return
            if self.local_copies.unsynced():
                if self._write_back_dialog is not None:
                    self._write_back_dialog.withdraw()
                self.notify("Some local copies could not be synced; Nova Navigator stays open.", title="Quit", severity="error")
                return
        elif answer != Response.IGNORE:
            return
        await self._finish_quit(remove_files=answer != Response.IGNORE)

    async def _finish_quit(self, *, remove_files: bool) -> None:
        """The last step of a quit: wait for the write-backs, ask about a running archive write, then shut down and exit.

        A forced quit that happened meanwhile has ended the application already, so nothing more is done then.
        """
        with self._awaiting_write_back():
            await self.local_copies.wait_for_writes()
        if self._forced_quit_report is not None:
            return
        if not await self._archive_writes_finished():
            return
        with self._awaiting_write_back():
            await self.local_copies.shutdown(remove_files=remove_files)
        if self._forced_quit_report is None:
            self.exit()

    async def _archive_writes_finished(self) -> bool:
        """Ask while a member is written into a non-local archive: keep waiting, or quit and keep the local files.

        Returns True when no archive is being written. "Keep waiting" returns False and leaves the application open;
        the next quit key starts the quit again. Nothing quits by itself when the write ends, since the count is briefly
        zero between two files of one job.
        """
        archives = self.local_copies.writing_archives()
        if not archives:
            return True
        if self._write_back_dialog is not None:
            self._write_back_dialog.withdraw()  # one dialog at a time: the open one is answered "Keep waiting"
        dialog = WriteBackRunningDialog(archives, self.local_copies.root)
        self._write_back_dialog = dialog
        try:
            answer = await dialog.run()
        finally:
            self._forget_write_back_dialog(dialog)
        if answer == Response.IGNORE:
            self._force_quit()
        return False

    def _forget_write_back_dialog(self, dialog: WriteBackRunningDialog) -> None:
        """Drop the reference to *dialog* once it closes, unless a newer dialog has replaced it."""
        if self._write_back_dialog is dialog:
            self._write_back_dialog = None

    async def on_unmount(self) -> None:
        """Stop local-copy detectors/syncs and remove this process's local-copy directory on exit.

        Prompting about unsynced copies before quitting is a separate concern (not handled
        here); this only ensures a clean, non-leaking shutdown on a normal exit. Bounded by a
        timeout so a stuck sync (e.g. an unreachable remote) can never hang app shutdown.
        The session state is saved first, and only when the main screen has built its panels.
        """
        main = getattr(self, "_main_screen", None)
        if main is not None and hasattr(main, "_right_panel"):
            main.save_session_state()
        try:
            await asyncio.wait_for(self.local_copies.shutdown(), timeout=5)
        except TimeoutError:
            _logger.warning("Timed out shutting down local copies; continuing exit")

    async def open_editor(self, path: VPath) -> None:
        """Open *path* in the built-in editor screen: a local file directly, any other file through its local copy.

        Pushes the screen and returns; `on_editor_screen_closed` ends the session.
        A second request while a session is opening, open or ending is ignored.
        """
        if self._editor_busy:
            return
        self._editor_busy = True
        pushed = False
        target: EditorTarget | None = None
        try:
            # A worker, because the watcher of a local copy starts its sync jobs from the context of this call, and a job can only show its
            # Overwrite/Skip question (push_screen_wait) from a context that belongs to a worker.
            worker = self.run_worker(
                open_for_editing(self.local_copies, path),
                group="editor_open",
                exit_on_error=False,
            )
            try:
                target = await worker.wait()
            except WorkerFailed as failed:
                raise failed.error from None
            if target is None:
                return
            try:
                screen = EditorScreen(path=target.path, keybindings=self._main_screen.keymap_config, keyboard_shortcuts_item=False)
                screen.keymap_registry.set_key_display_style(conf_.settings.general.key_display_style)
                if target.read_only:
                    screen.document.editor.read_only = True
                self._editor_session = _EditorSession(screen, self.sub_title, partial(finish_editing, self.local_copies, target))
                self.push_screen(screen)
                pushed = True
            except Exception:
                # If an exception occurs after target was obtained but before the screen was pushed,
                # release the copy that the manager opened.
                self._editor_session = None
                notice = await finish_editing(self.local_copies, target)
                if notice is not None:
                    self.notify(notice.message, title="Local copy", severity=notice.severity, timeout=15)
                raise
        finally:
            if not pushed:
                self._editor_busy = False
        if target.read_only:
            self.notify(
                f"{path.name} is read-only: it is never written back. Save As writes a local file.",
                title="Local copy",
                severity="warning",
            )
        elif target.entry is not None:
            self.notify(
                f"Local copy of {target.entry.key}. Saves are written back to the source.",
                title="Local copy",
            )

    async def open_viewer(self, path: VPath) -> None:
        """Show *path* read-only in the editor screen: a local file in place, any other file through a private copy.

        The source is never written. Pushes the screen and returns; `on_editor_screen_closed` ends the session.
        A request while an editor or viewer session is opening, open or ending is ignored.
        """
        if self._editor_busy:
            return
        self._editor_busy = True
        pushed = False
        worker: Worker[ViewTarget | None] | None = None
        try:
            # A worker for the same reason as in `open_editor`: the download job may have to ask a question.
            worker = self.run_worker(
                open_for_viewing(self.local_copies, path),
                group="editor_open",
                exit_on_error=False,
            )
            try:
                target = await worker.wait()
            except WorkerFailed as failed:
                raise failed.error from None
            if target is None:
                return
            try:
                screen = EditorScreen(path=target.path, view_only=True, keybindings=self._main_screen.keymap_config, keyboard_shortcuts_item=False)
                screen.keymap_registry.set_key_display_style(conf_.settings.general.key_display_style)
                self._editor_session = _EditorSession(screen, self.sub_title, partial(self._finish_viewer, target), reload_panels=False)
                self.push_screen(screen)
                pushed = True
            except Exception:
                self._editor_session = None
                raise
        finally:
            if not pushed:
                self._editor_busy = False
                # The worker keeps its result when a cancellation makes `wait` drop it, so a private copy is removed also then.
                if worker is not None and worker.result is not None:
                    finish_viewing(self.local_copies, worker.result)
        if target.directory is not None:
            # markup=False: a file name may contain brackets
            self.notify(f"{target.key} is shown read-only.", title="Viewer", markup=False)

    async def _finish_viewer(self, target: ViewTarget) -> SessionNotice | None:
        """End a viewer session; there is nothing to tell the user."""
        finish_viewing(self.local_copies, target)
        return None

    def on_editor_screen_closed(self, message: EditorScreen.Closed) -> None:
        """The editor asked to close: end the session in a worker."""
        session = self._editor_session
        if session is None:
            return
        self._editor_session = None
        self.run_worker(
            self._end_editor_session_with_error_handling(session),
            group="editor_session",
            exit_on_error=True,
        )

    async def _end_editor_session_with_error_handling(self, session: _EditorSession) -> None:
        """End the editor session, routing cleanup errors through the recoverable dialog.

        Routes exceptions from pop_screen(), reload_panels(), and other cleanup
        operations to the recoverable error dialog. The copy is released in the inner
        finally block of _end_editor_session regardless of exceptions.
        """
        try:
            await self._end_editor_session(session)
        except Exception as error:
            should_terminate = await self._handle_exception_recoverable(error)
            if should_terminate:
                raise

    async def _end_editor_session(self, session: _EditorSession) -> None:
        try:
            try:
                await self._wait_until_on_top(session.screen)
                if session.screen in self.screen_stack:
                    self.sub_title = session.previous_sub_title
                    await self.pop_screen()
                    if session.reload_panels:
                        self._main_screen.reload_panels()
            finally:
                # Always finish the session (final sync and release, or removal of the view copy) even when pop/reload fails.
                notice = await session.finish()
                if notice is not None:
                    self.notify(notice.message, title="Local copy", severity=notice.severity, timeout=15)
        finally:
            self._editor_busy = False

    async def _wait_until_on_top(self, screen: Screen[None]) -> None:
        """Wait until *screen* is the active screen again, or has left the stack.

        A question of a running sync can be on top of the editor when it closes; `pop_screen` would pop that question instead of the editor.
        """
        changed = asyncio.Event()
        self.screen_change_signal.subscribe(self, lambda _screen: changed.set(), immediate=True)
        try:
            while self.screen is not screen and screen in self.screen_stack:
                changed.clear()
                await changed.wait()
        finally:
            self.screen_change_signal.unsubscribe(self)

    async def action_local_copies(self) -> None:
        dialog = LocalCopiesDialog(self.local_copies, reopen=lambda entry: self.open_path(entry.copy.source))
        await dialog.run()

    async def start_job(self, job: Job) -> None:
        self.job_registry.add_job(job)
        try:
            await job.start(self.request_callback)
        finally:
            self._notify_skipped(job)

    def _notify_skipped(self, job: Job) -> None:
        """Show one warning toast listing what *job* skipped, if anything."""
        text = skipped_summary(job.skipped)
        if text is not None:
            self.notify(text, title=job.title, severity="warning", timeout=10)

    async def execute_command(self, args: list[str], cwd: PurePath) -> None:
        with self.suspend():
            process = subprocess.Popen(args=args, cwd=cwd)  # noqa: ASYNC220
            process.wait()

    async def set_panel_directory(self, path: VPath, panel: PanelRef) -> None:
        self._main_screen._resolve_panel(panel).set_path(path)

    async def request_callback(
        self,
        request: ResponseRequest,
        future: asyncio.Future[Response],
    ) -> None:
        _logger.warning(request.expected_responses)
        dialog = make_response_dialog(request)
        result = await dialog.run()
        future.set_result(result)
