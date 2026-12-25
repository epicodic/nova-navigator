"""The editor screen: menu bar, editor, popups, status line and hint bar with the `editor.*` actions and the flows that ask through dialogs."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable, Callable
from functools import partial
from pathlib import Path, PurePath
from typing import ClassVar, Literal

from rich.cells import cell_len
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.message import Message
from textual.screen import Screen
from textual.widgets import Input, Static

from nova_widgets.action import Action
from nova_widgets.file_dialog import FileDialog, FileDialogMode
from nova_widgets.file_provider import FileProvider, default_file_provider
from nova_widgets.key_types import KeyChord, KeySequence
from nova_widgets.keybindings_config import KeybindingsConfig
from nova_widgets.keybindings_dialog import KeybindingsDialog
from nova_widgets.keymap import HintBar, KeymapRegistry
from nova_widgets.menu import Menu, MenuBar
from nova_widgets.popup_widget import PopupWidget
from nova_widgets.response import Response

from .core.byte_source import ChangeKind
from .core.save import check_path
from .core.search import HexNeedleError, SearchStale, parse_hex_needle
from .decisions import failure_box, file_question, open_question, quit_question, reload_question
from .document._cursor_anchor import CursorState
from .document._lazy_config import LazyConfig
from .document_view import DocumentView
from .editor_actions import build_editor_actions, build_keyboard_shortcuts_action, build_theme_action
from .editor_menus import build_menu_bar
from .find_popup import FindPopup
from .goto_popup import GotoPopup, GotoTarget, hex_goto
from .status_line import HexStatusState, StatusLine, StatusState, byte_percent, format_sizes, row_is_known, save_progress_text
from .timed_text_area import TimedNovaTextArea
from .widget import ExternalCheck, HexView, NovaTextArea

QUIT_POLL_SECONDS = 0.02
NEEDLE_SHOWN = 40
"""Most characters of a needle that the status line shows."""

_EDITING_ACTIONS = (
    "editor.undo",
    "editor.redo",
    "editor.cut",
    "editor.copy",
    "editor.paste",
    "editor.select_all",
)
"""Actions that the editor widget also binds to its own keys; the screen swallows the old key when the action moved."""

_VIEW_ONLY_REMOVED = frozenset({"editor.open", "editor.save", "editor.save_as", "editor.undo", "editor.redo", "editor.cut", "editor.paste"})
"""Actions a view-only screen does not build: they write, edit or put another document into the viewer."""

_VIEW_CLOSE_KEY = "f10"
"""The key that closes a view-only screen; no action of that screen keeps a binding that starts with it."""


def _column_kind(state: CursorState) -> Literal["exact", "provisional", "pending"]:
    if state is CursorState.RESOLVED:
        return "exact"
    if state is CursorState.PROVISIONAL:
        return "provisional"
    return "pending"


_MIN_LABEL_CELLS = 2
"""Fewest cells of path text (an ellipsis and one character) worth showing."""


class EditorScreen(Screen[None]):
    """The editor: a menu bar with File, Edit, Search and View, the editor widget, the Go to and Find popups, the status line and a hint bar.

    The screen holds the actions, the menus, the keymap and the flows (dialogs and popups); everything about the open document lives in its `DocumentView`.
    Wrap mode and line numbers are reactive properties of the widget, not stored here.
    A host must forward `Key` events to `press_key` from `App.on_event`, because the keymap registry has to see a key before Textual's priority bindings do.
    """

    class Closed(Message):
        """Posted when the editor should close (quit or close after the questions); the host decides what follows."""

    DEFAULT_CSS: ClassVar[str] = """
    EditorScreen {
        layout: vertical;
    }

    #path_label {
        width: auto;
        padding: 0 1;
    }

    #editor, #hex_view {
        width: 1fr;
        height: 1fr;
    }

    #status_line {
        width: 100%;
        height: 1;
        background: $panel;
        color: $text;
    }

    """

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "cancel_save", "Cancel save", show=False),
        Binding("escape", "close_embedded", "Close", show=False),
        Binding(_VIEW_CLOSE_KEY, "close_view", "Close", show=False),
    ]

    def __init__(
        self,
        path: Path | None = None,
        *,
        keybindings: KeybindingsConfig | None = None,
        keyboard_shortcuts_item: bool = True,
        file_provider: FileProvider | None = None,
        soft_wrap: bool = False,
        config: LazyConfig | None = None,
        editor_class: type[TimedNovaTextArea] = TimedNovaTextArea,
        standalone: bool = False,
        poll_seconds: float = 2.0,
        quit_wait_seconds: float = 2.0,
        start_hex: bool = False,
        view_only: bool = False,
        theme_picker: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        """Create the editor screen.

        Args:
            path: The file to open, or `None` for an empty buffer.
            keybindings: User keybinding overrides; `None` for defaults.
            keyboard_shortcuts_item: Offer View > Keyboard Shortcuts… when `keybindings` is given; an embedding host that edits the key file itself passes `False`.
            file_provider: FileProvider for the file dialogs; defaults to the local file system provider.
            soft_wrap: Start with soft wrapping enabled.
            config: Thresholds of the lazy document; `None` for defaults.
            editor_class: The editor widget class (allows injection for testing).
            standalone: `True` for standalone app (Quit in the File menu), `False` for embedded (Close).
            poll_seconds: Interval of the check for a change of the file on disk.
            quit_wait_seconds: Longest wait for a cancelled save before the quit question.
            start_hex: Show the first document in the hex view whatever its content; later documents (Open) use the binary detection.
            view_only: Show the document without any way to change or write it; F10 closes the screen.
            theme_picker: Async callable that runs the host's theme picker; View > Theme… is offered only when given.
        """
        super().__init__()
        self._keybindings = keybindings
        self._theme_picker = theme_picker
        self.file_provider = file_provider or default_file_provider()
        self.standalone = standalone
        self.view_only = view_only
        self._poll_seconds = poll_seconds
        self._quit_wait_seconds = quit_wait_seconds

        self._flows = asyncio.Lock()
        self._open_flows = 0

        self.ACTIONS: list[Action] = build_editor_actions()
        """The 19 `editor.*` actions of this screen, plus Keyboard Shortcuts… (with a key config and
        `keyboard_shortcuts_item`) and Theme… (with a `theme_picker`); the menus, the registry and the
        handlers use these very objects.

        A view-only screen leaves out the actions of `_VIEW_ONLY_REMOVED`.
        """
        if view_only:
            self.ACTIONS = [a for a in self.ACTIONS if a.id not in _VIEW_ONLY_REMOVED]
        if keybindings is not None and keyboard_shortcuts_item:
            self.ACTIONS.append(build_keyboard_shortcuts_action())
        if theme_picker is not None:
            self.ACTIONS.append(build_theme_action())
        self._by_id: dict[str, Action] = {a.id: a for a in self.ACTIONS if a.id is not None}
        self._swallowed: set[KeySequence] = set()
        self.hint_bar: HintBar = HintBar()
        self.goto_popup: GotoPopup = GotoPopup()
        self.find_popup: FindPopup = FindPopup()
        self.keymap_registry: KeymapRegistry = KeymapRegistry(self.hint_bar)
        self._apply_keymap()
        self.menu_bar: MenuBar = build_menu_bar(self._by_id, standalone=standalone)
        self._path_label = Static("", id="path_label", markup=False)
        self._full_path_text = ""
        self._path_label_text: str | None = None
        self._path_label_width: int | None = None
        self.menu_bar.add_right_widget(self._path_label)

        self._editor_class = editor_class
        self._config = config
        self.document, self._load_error = self._open_view(path, soft_wrap=soft_wrap, show_line_numbers=True, force_hex=start_hex)

    # Keymap

    def _apply_keymap(self) -> None:
        """Resolve the overrides and load them into the registry, the actions and the hint bar."""
        if self._keybindings is not None:
            bindings = self._keybindings.resolve(self.ACTIONS)
        else:
            bindings = {a.id: a.initial_shortcut for a in self.ACTIONS if a.id is not None and a.initial_shortcut is not None}
        if self.view_only:
            close_chord = KeyChord.parse(_VIEW_CLOSE_KEY)
            bindings = {action_id: keys for action_id, keys in bindings.items() if keys.chords[0] != close_chord}
        self.keymap_registry.reload(bindings, self.ACTIONS)
        for action in self.ACTIONS:
            if action.id not in bindings:
                action.set_shortcut(None)  # `reload` puts the default of an unmapped action back; menu and hint bar must show no key
        self._swallowed = set()
        for action_id in (i for i in _EDITING_ACTIONS if i in self._by_id):
            action = self._by_id[action_id]
            initial = action.initial_shortcut
            if initial is not None and action.shortcut != initial and initial not in bindings.values():
                self._swallowed.add(initial)
        self.keymap_registry.on_focus_changed(self.focused)

    def reload_keymap(self) -> None:
        """Apply the current state of the key configuration (the host calls this after the key file changed)."""
        if self._keybindings is not None:
            self._keybindings.reload()
        self._apply_keymap()
        for menu in self.menu_bar.actions:
            if isinstance(menu, Menu):
                menu.add()  # no items: only measures the item widths again

    async def press_key(self, key: str) -> bool:
        """Run the action bound to `key`.

        Hosts call this for every raw `Key` event from `App.on_event` and stop the event when it returns `True`.
        A focused `Input` keeps its own keys and does not run the editing actions (Undo, Redo, Cut, Copy, Paste, Select All).
        The old default key of an editing action that was moved or unmapped is swallowed, because the widget binds those keys itself.

        Args:
            key: The key string from the Key event (e.g. "ctrl+s").

        Returns:
            True if the key was handled, False otherwise.
        """
        if isinstance(self.focused, Input) and self._input_keeps(key):
            return False
        if await self.keymap_registry.handle_key(key, self.app):
            return True
        if self._swallowed and self.focused is self.document.shown:
            return KeySequence((KeyChord.parse(key),)) in self._swallowed
        return False

    def _input_keeps(self, key: str) -> bool:
        """Whether a focused `Input` handles `key` itself: its own bindings (Ctrl+A is home, Ctrl+W deletes a word) and the editing keys."""
        if any(key in binding.key.split(",") for binding in Input.BINDINGS if isinstance(binding, Binding)):
            return True
        chord = KeySequence((KeyChord.parse(key),))
        return any(action.shortcut == chord for action_id, action in self._by_id.items() if action_id in _EDITING_ACTIONS)

    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        """The hint bar follows the focus; a visible popup closes when the focus lands outside it (the controlled form of `CLOSE_ON_BLUR`)."""
        self.keymap_registry.on_focus_changed(self.focused)
        focused = self.focused
        for popup in self._all_popups():
            if focused is not None and popup.display and popup not in focused.ancestors_with_self:
                popup.hide()

    async def on_menu_triggered(self, event: Menu.Triggered) -> None:
        """A menu item runs the same action as its key: the shown widget (text or hex) first, then the screen."""
        name = event.action.action
        if name is None:
            return
        shown = self.document.shown
        if self.focused is None:
            shown.focus()
        if await self.app.run_action(name, shown):
            return
        await self.app.run_action(name, self)

    # Composition

    def compose(self) -> ComposeResult:
        """Compose the menu bar, the editor, the popups, the status line and the hint bar."""
        yield self.menu_bar
        yield self.document.editor
        yield self.document.hex_view
        yield StatusLine(self._status_state)
        yield self.hint_bar
        yield self.goto_popup
        yield self.find_popup

    def on_mount(self) -> None:
        """Show the path, start the poll for external changes and mirror the widget state in the menu."""
        if self._load_error is not None:
            self.notify(self._load_error, severity="error")
        self._show_path()
        self.set_interval(self._poll_seconds, self.poll)
        self._sync_view_actions()
        self._watch_editor()
        if self.document.hex_mode:
            self.document.focus_shown()

    def on_resize(self, event: events.Resize) -> None:
        """Adjust the path label when the terminal is resized."""
        self._constrain_path_label()
        self._place_popups()

    def _show_path(self) -> None:
        """Show the path of the document in the menu bar and the sub title of the app."""
        file_path = self.document.file_path
        text = "" if file_path is None else str(file_path)
        self._full_path_text = text
        self.app.sub_title = text
        self.call_after_refresh(self._constrain_path_label)

    def _constrain_path_label(self) -> None:
        """Fit the path label into the room right of the last menu entry, keeping the end of the path behind `…`."""
        items = list(self.menu_bar.query("MenuBarItem"))
        bar_width = self.menu_bar.size.width
        if not items or bar_width <= 0:
            return
        padding = self._path_label.styles.padding
        room = bar_width - max(item.region.right for item in items) - padding.left - padding.right
        text = self._full_path_text
        if room < _MIN_LABEL_CELLS:
            text, room = "", 0
        elif cell_len(text) > room:
            text = "…" + _tail_by_cells(text, room - 1)
        width = cell_len(text) + (padding.left + padding.right if text else 0)
        if self._path_label.styles.width is None or self._path_label_width != width:
            self._path_label.styles.width = width
            self._path_label_width = width
        if self._path_label_text != text:
            self._path_label.update(text)
            self._path_label_text = text

    def _on_editor_state(self, _value: object) -> None:
        self._request_status()
        self._sync_view_actions()

    def _request_status(self) -> None:
        for status in self.query(StatusLine):
            status.request()

    def _note(self, text: str | None, *, timed: bool = False) -> None:
        """Show `text` as the note of the status line (`None` clears it); a result is timed, a progress is not."""
        for status in self.query(StatusLine):
            status.set_note(text, timed=timed)

    def _status_state(self) -> StatusState | HexStatusState | None:
        editor = self.document.editor
        if self.document.hex_mode:
            hex_view = self.document.hex_view
            file_path = self.document.file_path
            return HexStatusState(
                file_name=None if file_path is None else file_path.name,
                offset=hex_view.cursor.offset,
                length=editor.document.length,
                byte=hex_view.byte_at_cursor(),
                insert=hex_view.insert_mode,
                modified=editor.modified,
            )
        row, column = editor.cursor_location
        cursor_state, _ = editor.peek_cursor_state()
        snapshot = editor.document.snapshot()
        progress = editor.pending_progress
        byte_offset = editor.cursor_byte_offset
        file_path = self.document.file_path
        return StatusState(
            file_name=None if file_path is None else file_path.name,
            line=row + 1 if row_is_known(row, snapshot.count, snapshot.complete) else None,
            column=column + 1,
            column_kind=_column_kind(cursor_state),
            byte_offset=byte_offset,
            byte_percent=byte_percent(byte_offset, editor.document.length),
            line_count=snapshot.count,
            line_count_exact=snapshot.complete,
            indexing_percent=100 if snapshot.complete else min(99, int(editor.indexing_progress * 100)),
            line_ending=editor.line_ending,
            modified=editor.modified,
            new_file=self.document.load_state == "new",
            wrap=editor.soft_wrap,
            goto_percent=None if progress is None else int(progress * 100),
        )

    # Document management

    def _open_view(self, path: Path | None, *, soft_wrap: bool, show_line_numbers: bool, force_hex: bool = False) -> tuple[DocumentView, str | None]:
        """Open `path` as a document: the one call of `DocumentView.open`, so that `NOVA_EDIT_TIMING_FILE` reaches every widget the screen builds."""
        return DocumentView.open(
            path,
            editor_class=self._editor_class,
            soft_wrap=soft_wrap,
            show_line_numbers=show_line_numbers,
            config=self._config,
            timing_file=os.environ.get("NOVA_EDIT_TIMING_FILE"),
            force_hex=force_hex,
            view_only=self.view_only,
        )

    def _watch_editor(self) -> None:
        """Mirror the state of the current editor in the status line and the menu; a replaced editor takes its watchers with it."""
        editor = self.document.editor
        self.watch(editor, "pending_progress", self._on_editor_state, init=False)
        self.watch(editor, "soft_wrap", self._on_editor_state, init=False)
        self.watch(editor, "show_line_numbers", self._on_editor_state, init=False)

    # View actions: the widget owns the state, the checked items mirror it

    def _sync_view_actions(self) -> None:
        """Mirror the widget in the View items: Line Numbers and Wrap Mode are disabled while the hex view is shown (REQ-20)."""
        editor = self.document.editor
        enabled = not self.document.hex_mode
        self._by_id["editor.wrap_mode"].set_enabled(enabled)
        self._by_id["editor.line_numbers"].set_enabled(enabled)
        for menu in self.query(Menu):
            menu.refresh()
        self._by_id["editor.wrap_mode"].set_checked(editor.soft_wrap)
        self._by_id["editor.line_numbers"].set_checked(editor.show_line_numbers)
        self._by_id["editor.hex_mode"].set_checked(self.document.hex_mode)

    def action_toggle_wrap(self) -> None:
        """Wrap Mode: flip `soft_wrap` of the widget; nothing happens in the hex view."""
        if self.document.hex_mode:
            return
        self.document.editor.toggle_wrap()
        self._sync_view_actions()

    def action_toggle_line_numbers(self) -> None:
        """Line Numbers: flip `show_line_numbers` of the widget; nothing happens in the hex view."""
        if self.document.hex_mode:
            return
        editor = self.document.editor
        editor.show_line_numbers = not editor.show_line_numbers
        self._sync_view_actions()

    def action_hex_mode(self) -> None:
        """Hex Mode: show the document as bytes or as text; the cursor follows by byte offset (REQ-1, REQ-2).

        Ignored while the document closes or is replaced (one of its two widgets is no longer attached); allowed while a save runs, because it only swaps the displays.
        """
        document = self.document
        if not (document.editor.is_attached and document.hex_view.is_attached):
            return
        self.goto_popup.hide()
        self.find_popup.hide()
        document.show_hex(not document.hex_mode)
        self._sync_view_actions()
        self._request_status()

    def on_hex_view_moved(self, message: HexView.Moved) -> None:
        """Refresh the status line."""
        self._request_status()

    def on_hex_view_edited(self, message: HexView.Edited) -> None:
        """Refresh the status line (the length and the modified mark changed)."""
        self._request_status()

    def on_hex_view_mode_changed(self, message: HexView.ModeChanged) -> None:
        """Refresh the status line (the insert mode changed)."""
        self._request_status()

    def action_open_file(self) -> None:
        """Open: pick a file in the file dialog; the document is replaced after the unsaved-changes question."""
        self._start_flow(self._open_flow)

    def action_keyboard_shortcuts(self) -> None:
        """Keyboard Shortcuts…: edit the editor key bindings in the shared dialog; a save applies at once."""
        if "editor.keyboard_shortcuts" in self._by_id:
            self._start_flow(self._keyboard_shortcuts_flow)

    def action_theme_picker(self) -> None:
        """Theme…: run the host's theme picker."""
        if "editor.theme_picker" in self._by_id:
            self._start_flow(self._theme_picker_flow)

    # Status refresh

    def on_nova_text_area_selection_changed(self, message: NovaTextArea.SelectionChanged) -> None:
        """Refresh the status line."""
        self._request_status()

    def on_nova_text_area_changed(self, message: NovaTextArea.Changed) -> None:
        """Refresh the status line."""
        self._request_status()

    def on_nova_text_area_index_progress(self, message: NovaTextArea.IndexProgress) -> None:
        """Refresh the status line."""
        self._request_status()

    def on_nova_text_area_indexing_complete(self, message: NovaTextArea.IndexingComplete) -> None:
        """Refresh the status line."""
        self._request_status()

    def on_nova_text_area_jump_completed(self, message: NovaTextArea.JumpCompleted) -> None:
        """Refresh the status line; a jump that the popup started closes it."""
        self._request_status()
        popup = self.goto_popup
        if popup.display and popup.awaiting:
            popup.awaiting = False
            self._close_popup(popup)

    def on_nova_text_area_jump_rejected(self, message: NovaTextArea.JumpRejected) -> None:
        """Show why a goto was rejected (the cursor did not move): in the popup that asked, else as a toast."""
        popup = self.goto_popup
        if popup.display and popup.awaiting:
            popup.reject(message.reason)
        else:
            self.notify(message.reason, severity="warning")

    # Polling

    def poll(self) -> None:
        """Timer or app focus: start one check of the file on a thread, unless one still runs or a save is under way."""
        document = self.document
        if document.polling:
            return
        check = document.editor.begin_external_check()
        if check is None:
            return
        document.polling = True
        self.run_worker(partial(self._poll_check, check), thread=True, group="poll", exit_on_error=False)

    def _poll_check(self, check: ExternalCheck) -> None:
        """Worker thread: only the `stat` calls of the check (they may block on a network file system); the UI thread applies the result."""
        kind = ChangeKind.UNCHANGED
        try:
            kind = check.run()
        finally:
            try:
                posted = self.post_message(events.Callback(partial(self._poll_done, check, kind)))
            except RuntimeError:  # the app is closing
                posted = False
            if not posted:
                self.document.polling = False

    def _poll_done(self, check: ExternalCheck, kind: ChangeKind) -> None:
        """UI thread: the poll ended; apply its result (the widget ignores one that a save made out of date)."""
        self.document.polling = False
        self.document.editor.apply_external_check(check, kind)

    # Flows: every decision and dialog runs in a worker, one at a time

    def _start_flow(self, flow: Callable[[], Awaitable[None]]) -> None:
        """Run `flow` in a worker, after the flows that were started before it.

        Handlers only start flows and never await them; a flow calls the inner flows it needs directly, so it never waits for the lock it holds.
        `_open_flows` is counted here, before the worker runs, so that a second request in the same instant sees the first one.
        """
        self._open_flows += 1
        self.run_worker(self._run_flow(flow), group="flow", exit_on_error=True)

    async def _run_flow(self, flow: Callable[[], Awaitable[None]]) -> None:
        try:
            async with self._flows:
                await flow()
        finally:
            self._open_flows -= 1

    def _dialog_start(self, path: Path | None) -> PurePath | None:
        """The directory a file dialog starts in: the directory of `path` when the provider has it, else `None` (the home of the provider).

        A `PurePath` is passed on purpose: `FileDialog` validates a `Path` with the local `pathlib` (`file_dialog.py:310-316`), which is wrong for a provider that is not local.
        """
        if path is None:
            return None
        directory = PurePath(str(path.parent))
        return directory if self.file_provider.is_dir(directory) else None

    async def _open_flow(self) -> None:
        """Open: pick a file in the file dialog; the document is replaced after the unsaved-changes question."""
        document = self.document
        editor = document.editor
        if editor.saving:
            self.notify("A save is running", severity="warning")
            return
        current = editor.file_path if editor.file_path is not None else document.file_path
        dialog = FileDialog(FileDialogMode.OPEN, start_path=self._dialog_start(current), title="Open", provider=self.file_provider)
        answer = await dialog.run()
        selected = dialog.selected_path
        if answer is not Response.OK or selected is None or document is not self.document:
            self.document.focus_shown()
            return
        if editor.modified and await open_question(selected.name).run() is not Response.DISCARD:
            self.document.focus_shown()
            return
        if document is not self.document or editor.saving:
            return
        view, error = self._open_view(selected, soft_wrap=editor.soft_wrap, show_line_numbers=editor.show_line_numbers)
        if error is not None:  # unreadable, vanished or not a regular file: nothing was replaced
            await failure_box("Open", error).run()
            self.document.focus_shown()
            return
        await self._swap_document(view)

    async def _swap_document(self, view: DocumentView) -> None:
        """Replace the document by `view`: remove the old widgets, mount the new ones and re-establish everything the screen derived from the old one.

        The hex view is removed first: the text widget closes the document when it is removed. A binary file opened this way starts in the hex view through detection, any other file in the text view.
        """
        editor = self.document.editor
        hex_view = self.document.hex_view
        if editor.searching:
            editor.cancel_search()
        editor.cancel_pending()
        self.goto_popup.hide()
        self.find_popup.hide()
        await hex_view.remove()
        await editor.remove()
        self.document = view
        await self.mount(view.editor, view.hex_view, after=self.menu_bar)
        self._watch_editor()
        self._show_path()
        self._sync_view_actions()
        self._note(None)
        self._request_status()
        view.focus_shown()

    async def _keyboard_shortcuts_flow(self) -> None:
        """Keyboard Shortcuts: open the keyboard shortcuts dialog and apply the saved config."""
        config = self._keybindings
        if config is None:
            return
        editor_actions = [a for a in self.ACTIONS if a.id is not None and a.id.startswith("editor.")]
        await KeybindingsDialog(editor_actions, config).run()
        self.reload_keymap()

    async def _theme_picker_flow(self) -> None:
        """Theme: hand over to the host's theme picker."""
        if self._theme_picker is not None:
            await self._theme_picker()

    async def _save_as_flow(self, current: Path | None) -> None:
        """Save As: pick the target in the file dialog and save to it; Cancel and Escape change nothing."""
        document = self.document
        dialog = FileDialog(
            FileDialogMode.SAVE,
            start_path=self._dialog_start(current),
            title="Save As",
            provider=self.file_provider,
            filename="" if current is None else current.name,
        )
        answer = await dialog.run()
        selected = dialog.selected_path
        if answer is Response.OK and selected is not None and document is self.document:
            self._save_to(selected)
        self.document.focus_shown()

    def _is_current(self, editor: NovaTextArea) -> bool:
        """Whether `editor` is the widget of the current document (a message of a replaced editor must change nothing)."""
        return editor is self.document.editor

    async def _reload_flow(self) -> None:
        document = self.document
        answer = await reload_question().run()
        editor = document.editor
        if answer is Response.DISCARD and document is self.document and not editor.saving:
            editor.reload()
        self.document.focus_shown()

    async def _overwrite_flow(self, document: DocumentView, kind: ChangeKind, path: Path) -> None:
        """Ask before saving onto a file that exists: a save as onto an existing file, or the first save of a path that appeared since the start."""
        question = file_question(kind, path, overwrite=True, save_as=True, reload=False, modified=document.editor.modified)
        await self._carry_out(document, await question.run(), path)

    def _queue_change(self, kind: ChangeKind, path: Path | None = None, *, from_save: bool = False) -> None:
        """Ask about a change of the file, once per document: a second request while one is open or queued returns."""
        document = self.document
        if document.change_question:
            return
        document.change_question = True
        self._start_flow(partial(self._change_flow, document, kind, path, from_save=from_save))

    async def _change_flow(self, document: DocumentView, kind: ChangeKind, path: Path | None, *, from_save: bool) -> None:
        try:
            asked = await self._ask_change(document, kind, path, from_save=from_save)
        finally:
            document.change_question = False
        if asked is not None:
            await self._carry_out(document, *asked)

    async def _ask_change(self, document: DocumentView, kind: ChangeKind, path: Path | None, *, from_save: bool) -> tuple[Response | None, Path | None] | None:
        """Ask what to do about a file that changed on disk, unless the view is not stale any more.

        A `SourceChanged` posted during a save can be handled after the save ended; when the save rebased the document onto its own file the view is no longer stale
        and the check finds nothing, so there is nothing to ask. A request from a save (`from_save`) already knows that the file differs and offers Overwrite.
        """
        editor = document.editor
        if document is not self.document:
            return None
        if not from_save and editor.check_external_change() is ChangeKind.UNCHANGED:  # the stale kind while the view is stale, else a fresh check
            return None
        target = path if from_save else editor.file_path
        question = file_question(
            kind,
            target,
            overwrite=(from_save or editor.modified) and not self.view_only,
            save_as=not self.view_only,
            reload=editor.file_path is not None,
            modified=editor.modified,
        )
        return await question.run(), target

    async def _carry_out(self, document: DocumentView, answer: Response | None, path: Path | None) -> None:
        """Carry out the answer to a question about a file (Overwrite, Save As, Reload); Cancel and Keep do nothing."""
        if document is not self.document:
            return
        editor = document.editor
        document.focus_shown()
        if answer is Response.OVERWRITE and path is not None:
            if editor.file_path is None:
                self._save_to(path, confirmed=True)
            else:
                editor.save(path, overwrite=True)
        elif answer is Response.SAVE:
            await self._save_as_flow(path)
        elif answer is Response.DISCARD and not editor.saving:
            editor.reload()

    # Save, Save As, Reload, Close, Quit

    def action_save(self) -> None:
        """Save the document; without a file the Save As dialog asks for one."""
        editor = self.document.editor
        document = self.document
        if editor.saving:
            return
        if document.load_state == "failed":
            self.notify(
                "Not saved: the file could not be loaded, saving would replace it with an empty document. Use save as.",
                severity="error",
            )
            self._start_flow(partial(self._save_as_flow, document.file_path))
            return
        if editor.file_path is None:
            if document.file_path is None:
                self._start_flow(partial(self._save_as_flow, None))
            else:
                self._save_to(document.file_path)
            return
        if not editor.modified:
            self._note("No changes to save", timed=True)
            return
        editor.save()

    def action_save_as(self) -> None:
        """Save As: pick a new path in the file dialog, prefilled with the current path."""
        editor = self.document.editor
        current = editor.file_path if editor.file_path is not None else self.document.file_path
        self._start_flow(partial(self._save_as_flow, current))

    def action_reload(self) -> None:
        """Reload the file; a modified document asks first."""
        editor = self.document.editor
        if editor.saving:
            self.notify("A save is running", severity="warning")
            return
        if editor.file_path is None:
            self.notify("Nothing to reload", severity="warning")
            return
        if editor.modified:
            self._start_flow(self._reload_flow)
            return
        editor.reload()

    def action_cancel_save(self) -> None:
        """Cancel a running save (Esc)."""
        self.document.editor.cancel_save()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Keep Esc for the widget and the popups unless a save runs; an embedded editor closes with Esc, a view-only one with F10 as well."""
        if action == "cancel_save":
            return self.document.editor.saving
        if action == "close_embedded":
            return not self.standalone
        if action == "close_view":
            return self.view_only
        return super().check_action(action, parameters)

    async def action_close_embedded(self) -> None:
        """Close the embedded editor (Esc); popups, menus, the widget and a running save take Esc first.

        A view-only screen closes a visible popup instead, so that F10 never closes the screen over one.
        """
        if self.view_only and self._dismiss_visible_popup():
            return
        self._request_close()

    async def action_close_view(self) -> None:
        """Close the view-only screen (F10)."""
        await self.action_close_embedded()

    async def action_close_editor(self) -> None:
        """Close: the same flow as Quit."""
        self._request_close()

    async def action_quit_editor(self) -> None:
        """Quit: cancel a search and a save, then ask when edits would be lost or a save still runs.

        The methods stay awaitable (hosts such as `NovaEditApp.action_quit` await them), but they only start the flow and return at once.
        A request that arrives while a question or a dialog is open is ignored: that one is answered first, and Ctrl+Q never discards under an open dialog.
        """
        self._request_close()

    def _request_close(self) -> None:
        if self._open_flows:
            return
        self._start_flow(self._close_flow)

    async def _close_flow(self) -> None:
        editor = self.document.editor
        if editor.searching:
            editor.cancel_search()
        editor.cancel_pending()
        if editor.saving:
            editor.cancel_save()
            for _ in range(round(self._quit_wait_seconds / QUIT_POLL_SECONDS)):
                if not editor.saving:
                    break
                await asyncio.sleep(QUIT_POLL_SECONDS)
            if editor.saving:
                await self._confirm_close(save_running=True)
                return
        if editor.modified:
            await self._confirm_close(save_running=False)
            return
        self.post_message(self.Closed())

    async def _confirm_close(self, *, save_running: bool) -> None:
        answer = await quit_question(save_running=save_running, standalone=self.standalone).run()
        if answer is Response.DISCARD:
            self.post_message(self.Closed())
        else:
            self.document.focus_shown()

    async def _failure_flow(self, document: DocumentView, title: str, text: str, *, committed: bool, recheck: bool) -> None:
        await failure_box(title, text).run()
        if document is not self.document:
            return
        if recheck:
            self._recheck_deferred_change(committed=committed)
        document.focus_shown()

    def _save_to(self, path: Path, *, confirmed: bool = False) -> None:
        """Save to `path` (a save as, or the first save of a new file)."""
        document = self.document
        path = path.expanduser().absolute()
        first_save = document.load_state == "new" and document.file_path is not None and os.path.realpath(path) == os.path.realpath(document.file_path)
        if first_save and not confirmed and check_path(path, None) is ChangeKind.CREATED:
            self._start_flow(partial(self._overwrite_flow, document, ChangeKind.CREATED, path))
            return
        document.editor.save(path, overwrite=confirmed or first_save)

    def on_nova_text_area_save_progress(self, message: NovaTextArea.SaveProgress) -> None:
        """Show the progress of the save in the status line."""
        self._note(save_progress_text(message.phase, message.done, message.total, started=message.started))

    def on_nova_text_area_saved(self, message: NovaTextArea.Saved) -> None:
        """Show the result and follow the file the document is bound to now."""
        if not self._is_current(message.text_area):
            return
        document = self.document
        document.load_state = "loaded"
        document.file_path = message.path
        self._show_path()
        self._request_status()
        self._note(f"Saved  {message.path.name}  {format_sizes(message.length, message.length)}", timed=True)
        document.deferred_change = None

    def on_nova_text_area_save_failed(self, message: NovaTextArea.SaveFailed) -> None:
        """Acknowledge the failure, with its stage, in an error box; a change seen during the save is asked afterwards."""
        if not self._is_current(message.text_area):
            return
        self._note(None)
        reason = message.error.strerror or str(message.error)
        written = " The file was written. Reload to read it again." if message.committed else ""
        if message.partial:
            written = f" {message.path.name} may now be partially patched. Your edits are kept; save again to finish."
        text = f"Save failed ({message.stage}): {reason}{written}"
        self._start_flow(partial(self._failure_flow, self.document, "Save failed", text, committed=message.committed, recheck=True))

    def on_nova_text_area_save_cancelled(self, message: NovaTextArea.SaveCancelled) -> None:
        """Show that the save was cancelled."""
        if not self._is_current(message.text_area):
            return
        self._note("Save cancelled", timed=True)
        self._recheck_deferred_change()

    def on_nova_text_area_save_needs_confirmation(self, message: NovaTextArea.SaveNeedsConfirmation) -> None:
        """Ask before overwriting."""
        if not self._is_current(message.text_area):
            return
        if message.kind in {ChangeKind.EXISTS, ChangeKind.CREATED}:
            self._start_flow(partial(self._overwrite_flow, self.document, message.kind, message.path))
            return
        self._queue_change(message.kind, message.path, from_save=True)  # no second question when `SourceChanged` already asked

    def on_nova_text_area_source_changed(self, message: NovaTextArea.SourceChanged) -> None:
        """Ask what to do about a file that changed on disk."""
        if not self._is_current(message.text_area):
            return
        document = self.document
        if document.editor.saving:  # asking now would compete with the save: remember it, the end of the save decides
            document.deferred_change = message.kind
            return
        self._queue_change(message.kind)

    def _recheck_deferred_change(self, *, committed: bool = False) -> None:
        """After a save: announce the change that was seen while it ran unless the save rebased the document (the file is then our own)."""
        document = self.document
        deferred, document.deferred_change = document.deferred_change, None
        editor = document.editor
        if deferred is None or committed or editor.saving:
            return
        kind = editor.check_external_change()  # still stale, or changed again: either way the current kind
        if kind is not ChangeKind.UNCHANGED:
            self._queue_change(kind)

    def on_nova_text_area_reloaded(self, message: NovaTextArea.Reloaded) -> None:
        """Show that the file was reloaded; the hex view follows the new document at once."""
        if not self._is_current(message.text_area):
            return
        self.document.hex_view.follow_document()
        self._request_status()
        self._note("Reloaded", timed=True)

    def on_nova_text_area_reload_failed(self, message: NovaTextArea.ReloadFailed) -> None:
        """Acknowledge why the file could not be reloaded."""
        if not self._is_current(message.text_area):
            return
        text = f"Reload failed: {message.error.strerror or message.error}"
        self._start_flow(partial(self._failure_flow, self.document, "Reload failed", text, committed=False, recheck=False))

    # Search and Go to

    def search(self, needle: str, *, backward: bool = False, case_sensitive: bool | None = None, hex: bool = False) -> None:
        """Search the editor for `needle` and remember it for Find Next and Find Previous.

        In the hex view the match is placed by the hex view (the bytes are selected and scrolled into view), for a text needle as well.

        Args:
            needle: The text to find (it may hold line breaks, which the popup cannot take), or hex byte pairs with `hex`.
            backward: Search towards the start of the document.
            case_sensitive: Distinguish case; the case option of the Find popup when `None`. No effect on a hex needle.
            hex: Read `needle` as hex byte pairs; a fault is shown as a search text and no search starts.
        """
        if not needle:
            return
        if case_sensitive is None:
            case_sensitive = self.find_popup.case_sensitive
        document = self.document
        target: str | bytes = needle
        if hex:
            try:
                target = parse_hex_needle(needle)
            except HexNeedleError as error:
                self._show_search_text(str(error), final=True)
                return
        document.needle = needle
        document.needle_hex = hex
        document.last_backward = backward
        if document.hex_mode:
            view = document.hex_view
            document.editor.search(
                target,
                backward=backward,
                case_sensitive=case_sensitive,
                origin=view.search_origin(backward),
                place=view.place_match,
            )
        else:
            document.editor.search(target, backward=backward, case_sensitive=case_sensitive)

    def _repeat_search(self, *, backward: bool) -> None:
        needle = self.document.needle
        if needle is None:
            self.action_find()
            return
        self.search(needle, backward=backward, hex=self.document.needle_hex)

    def action_find(self) -> None:
        """Open the Find popup with the last needle selected."""
        self.goto_popup.hide()
        self.find_popup.open(self._popup_offset(FindPopup.WIDTH), self.document.needle, self.document.needle_hex)

    def action_find_next(self) -> None:
        """Repeat the last search forward."""
        self._repeat_search(backward=False)

    def action_find_previous(self) -> None:
        """Repeat the last search backward."""
        self._repeat_search(backward=True)

    def action_goto(self) -> None:
        """Open the Go to popup (for byte offsets in the hex view); with the popup already open it stays open."""
        self.goto_popup.open(self._popup_offset(GotoPopup.WIDTH), hex=self.document.hex_mode)

    def on_goto_popup_requested(self, message: GotoPopup.Requested) -> None:
        """Run the jump; the widget answers with `JumpCompleted` or `JumpRejected`, or keeps the target pending (S0001 REQ-6)."""
        target = message.target
        if self.document.hex_mode:
            self._goto_in_hex_view(target)
            return
        editor = self.document.editor
        if target.kind == "line":
            editor.goto_line(target.value)
        else:  # byte
            editor.goto_byte(target.value)
        if editor.pending_progress is not None:  # the target lies beyond the scan: the status line shows the progress, Escape cancels it
            self._close_popup(self.goto_popup)

    def _goto_in_hex_view(self, target: GotoTarget) -> None:
        """Move the hex cursor to a byte offset (the length is the end position); a refused target stays in the popup as a message."""
        popup = self.goto_popup
        view = self.document.hex_view
        placed = hex_goto(target, view.length)
        if isinstance(placed, str):
            popup.reject(placed)
            return
        view.goto(placed)
        popup.awaiting = False
        self._close_popup(popup)

    def on_goto_popup_dismissed(self, message: GotoPopup.Dismissed) -> None:
        """Escape: close the popup and focus the editor."""
        self._close_popup(self.goto_popup)

    def on_find_popup_requested(self, message: FindPopup.Requested) -> None:
        """Enter, Next or Previous in the popup: search; the popup stays open."""
        self.search(message.needle, backward=message.backward, case_sensitive=message.case_sensitive, hex=message.hex)

    def on_find_popup_dismissed(self, message: FindPopup.Dismissed) -> None:
        """Escape: cancel a running search first, else close the popup and focus the editor."""
        self._dismiss_find_popup()

    def _dismiss_find_popup(self) -> None:
        """Cancel a running search, else close the Find popup."""
        editor = self.document.editor
        if editor.searching:
            editor.cancel_search()
            return
        self._close_popup(self.find_popup)

    def _dismiss_visible_popup(self) -> bool:
        """Dismiss a visible popup the way its `Dismissed` handler does; `False` when no popup is visible."""
        if self.find_popup.display:
            self._dismiss_find_popup()
            return True
        if self.goto_popup.display:
            self._close_popup(self.goto_popup)
            return True
        return False

    def _close_popup(self, popup: PopupWidget) -> None:
        """Hide a popup and give the focus to the shown widget (`PopupWidget.close()` is not used: it would focus whatever had the focus at `show()` time)."""
        popup.hide()
        self.document.focus_shown()

    def _popup_offset(self, width: int) -> tuple[int, int]:
        """The top right of the region of the shown widget: a popup covers its first rows, never the menu bar or the status line."""
        region = self.document.shown.region
        return (max(region.x, region.right - min(width, region.width)), region.y)

    def _all_popups(self) -> tuple[GotoPopup | FindPopup, ...]:
        return (self.goto_popup, self.find_popup)

    def _place_popups(self) -> None:
        for popup in self._all_popups():
            if popup.display:
                popup.offset = self._popup_offset(popup.WIDTH)

    def _show_search_text(self, text: str, *, final: bool) -> None:
        """Show a search text in the Find popup while it is open, else as a note of the status line (a result is timed, a progress is not)."""
        if self.find_popup.display:
            self.find_popup.set_status(text)
        else:
            self._note(text, timed=final)

    def on_nova_text_area_search_progress(self, message: NovaTextArea.SearchProgress) -> None:
        """Show the progress of the search."""
        if not self.document.editor.searching:
            return
        percent = 100 if message.total <= 0 else round(message.done * 100 / message.total)
        sizes = format_sizes(message.done, message.total).replace(" / ", " of ")
        self._show_search_text(f"Searching {percent}% ({sizes}), Esc cancels", final=False)

    def on_nova_text_area_search_found(self, message: NovaTextArea.SearchFound) -> None:
        """Show the result of a search that found a match."""
        if not message.wrapped:
            text = "Found"
        else:
            text = "Wrapped to the bottom" if self.document.last_backward else "Wrapped to the top"
        self._show_search_text(text, final=True)

    def on_nova_text_area_search_not_found(self, message: NovaTextArea.SearchNotFound) -> None:
        """Show that nothing was found."""
        needle = message.needle
        if len(needle) > NEEDLE_SHOWN:
            needle = needle[:NEEDLE_SHOWN] + chr(0x2026)
        self._show_search_text(f"Not found: {needle}", final=True)

    def on_nova_text_area_search_cancelled(self, message: NovaTextArea.SearchCancelled) -> None:
        """Show why a search ended without a result; a replaced one is followed by its successor."""
        if message.reason == "replaced":
            return
        suffix = "" if message.reason == "cancelled" else f": {message.reason}"
        self._show_search_text(f"Search cancelled{suffix}", final=True)

    def on_nova_text_area_search_failed(self, message: NovaTextArea.SearchFailed) -> None:
        """Show why a search failed; a document that changed under the running job (a hex edit does not go through the text widget) reads as a cancel."""
        if isinstance(message.error, SearchStale):
            self._show_search_text("Search cancelled: text changed", final=True)
            return
        self._show_search_text(f"Search failed: {message.error}", final=True)


def _tail_by_cells(text: str, cells: int) -> str:
    """Return the longest end of `text` that is at most `cells` terminal cells wide."""
    start = len(text)
    used = 0
    while start > 0 and used + cell_len(text[start - 1]) <= cells:
        start -= 1
        used += cell_len(text[start])
    return text[start:]
