"""Standalone Nova Editor application.

Provides a thin wrapper around EditorScreen for standalone use.
Handles file loading, key forwarding, and app lifecycle.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path, PurePath
from typing import ClassVar

from textual import events
from textual.app import App

from nova_widgets.file_provider import FileProvider
from nova_widgets.keybindings_config import KeybindingsConfig
from nova_widgets.response import Response
from nova_widgets.theme import (
    FALLBACK_THEME,
    install_themes,
    load_themes,
    ordered_theme_names,
    shipped_themes_dir,
    textual_widgets_css,
    variable_defaults,
)
from nova_widgets.theme_picker import ThemePicker

from .document._lazy_config import LazyConfig
from .document_view import not_regular_reason
from .find_popup import FindPopup
from .goto_popup import GotoPopup
from .screen import EditorScreen
from .settings import EditSettings
from .timed_text_area import TimedNovaTextArea
from .widget import HexView, NovaTextArea


class NovaEditApp(App[None]):
    """A thin host app for the Nova Editor using EditorScreen."""

    TITLE: ClassVar[str] = "nova_edit"

    CSS_PATH: ClassVar[list[str | PurePath]] = [textual_widgets_css()]

    POLL_SECONDS: float = 2.0
    """Interval of the check for a change of the file on disk."""

    QUIT_WAIT_SECONDS: ClassVar[float] = 2.0
    """Longest wait for a cancelled save before quitting."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        file_path: Path | None = None,
        keybindings: KeybindingsConfig | None = None,
        file_provider: FileProvider | None = None,
        soft_wrap: bool = False,
        config: LazyConfig | None = None,
        editor_class: type[TimedNovaTextArea] = TimedNovaTextArea,
        start_hex: bool = False,
        settings: EditSettings | None = None,
    ) -> None:
        """Create the app.

        Args:
            path: The file to open, or `None` for an empty buffer.
            file_path: Alias for `path` (for backward compatibility).
            keybindings: User keybinding overrides; `None` for defaults.
            file_provider: FileProvider for the file dialogs; defaults to the local file system provider.
            soft_wrap: Start with soft wrapping.
            config: Thresholds of the lazy document (`None`: the defaults).
            editor_class: The editor widget class; the benchmark harness passes a probe subclass.
            start_hex: Open the file (or the empty document) in the hex view whatever its content.
            settings: The saved settings (theme); `None` keeps the choice for this session only.

        Raises:
            RuntimeError: If the shipped `nova-dark` theme cannot be loaded.
        """
        super().__init__()
        # Support file_path as an alias for path
        self.path = path if path is not None else file_path
        self.keybindings = keybindings
        self.file_provider = file_provider
        self._soft_wrap = soft_wrap
        self._config = config
        self._editor_class = editor_class
        self.start_hex = start_hex
        """Whether the first document opens in the hex view (`--hex`)."""
        self._settings = settings
        # Only the shipped themes: the navigator's user themes are never read here (REQ-20).
        result = load_themes([shipped_themes_dir()])
        if FALLBACK_THEME not in result.themes:
            details = "; ".join(str(error) for error in result.errors)
            msg = f"Shipped theme {FALLBACK_THEME!r} could not be loaded: {details}"
            raise RuntimeError(msg)
        self._themes = result.themes
        saved = settings.theme if settings is not None else ""
        self._unknown_saved_theme = saved if saved and saved not in self._themes else ""
        install_themes(self, self._themes, saved if saved in self._themes else FALLBACK_THEME)

    def get_theme_variable_defaults(self) -> dict[str, str]:
        """Default values for the Nova CSS variables so every theme resolves (avoids UnresolvedVariableError)."""
        return variable_defaults()

    @property
    def theme_names(self) -> list[str]:
        """The selectable theme names in picker order."""
        return ordered_theme_names(self._themes)

    def on_mount(self) -> None:
        """Warn once when the saved theme is not available; the file keeps the name."""
        if self._unknown_saved_theme:
            name = self._unknown_saved_theme
            self.notify(
                f"Theme '{name}' was not found; using {FALLBACK_THEME}. The saved setting is unchanged.",
                title="Theme not available",
                severity="warning",
            )

    async def pick_theme(self) -> None:
        """Run the theme picker: preview while browsing, save on OK, restore the theme otherwise."""
        original = self.theme

        def preview(name: str) -> None:
            if name in self._themes:
                self.theme = name

        picker = ThemePicker(self.theme_names, original, preview)
        if await picker.run() != Response.OK:
            self.theme = original
            return
        selected = picker.selected_name
        self.theme = selected
        if self._settings is not None:
            try:
                self._settings.save_theme(selected)
            except OSError as error:
                self.notify(f"Cannot save the theme: {error}", title="Settings", severity="error")

    def get_default_screen(self) -> EditorScreen:
        """Return the editor screen as the main screen."""
        return EditorScreen(
            theme_picker=self.pick_theme,
            path=self.path,
            keybindings=self.keybindings,
            file_provider=self.file_provider,
            soft_wrap=self._soft_wrap,
            config=self._config,
            editor_class=self._editor_class,
            standalone=True,
            poll_seconds=self.POLL_SECONDS,
            quit_wait_seconds=self.QUIT_WAIT_SECONDS,
            start_hex=self.start_hex,
        )

    def _editor_screen(self) -> EditorScreen:
        """Return the editor screen, also while a dialog is on top of it.

        Raises:
            RuntimeError: If no EditorScreen is on the screen stack.
        """
        for screen in reversed(self.screen_stack):
            if isinstance(screen, EditorScreen):
                return screen
        msg = f"Expected EditorScreen, got {type(self.screen).__name__}"
        raise RuntimeError(msg)

    @property
    def editor(self) -> NovaTextArea:
        """Get the editor widget of the editor screen, also while a dialog is open.

        Returns:
            The NovaTextArea editor widget.

        Raises:
            RuntimeError: If no EditorScreen is on the screen stack.
        """
        return self._editor_screen().document.editor

    @property
    def hex_view(self) -> HexView:
        """Get the hex view of the editor screen (shown in hex mode, hidden otherwise), also while a dialog is open.

        Returns:
            The HexView widget of the current document.

        Raises:
            RuntimeError: If no EditorScreen is on the screen stack.
        """
        return self._editor_screen().document.hex_view

    @property
    def goto_popup(self) -> GotoPopup:
        """Get the Go to popup of the current screen.

        Returns:
            The GotoPopup widget.

        Raises:
            RuntimeError: If no EditorScreen is on the screen stack.
        """
        return self._editor_screen().goto_popup

    @property
    def find_popup(self) -> FindPopup:
        """Get the Find popup of the current screen.

        Returns:
            The FindPopup widget.

        Raises:
            RuntimeError: If no EditorScreen is on the screen stack.
        """
        return self._editor_screen().find_popup

    async def on_event(self, event: events.Event) -> None:
        """Give every raw key press to the screen's keymap first, before Textual's priority bindings."""
        if isinstance(event, events.Key) and not event.is_forwarded:
            screen = self.screen
            if isinstance(screen, EditorScreen) and await screen.press_key(event.key):
                return
        await super().on_event(event)

    def on_app_focus(self, event: events.AppFocus) -> None:
        """The terminal got the focus back: the file may have changed meanwhile."""
        screen = self.screen
        if isinstance(screen, EditorScreen):
            screen.poll()

    def search(self, needle: str, *, backward: bool = False, case_sensitive: bool | None = None) -> None:
        """Search the editor for the given text.

        Args:
            needle: The text to find.
            backward: Search towards the start of the document.
            case_sensitive: Distinguish case; the case option of the Find popup when `None`.
        """
        screen = self.screen
        if isinstance(screen, EditorScreen):
            screen.search(needle, backward=backward, case_sensitive=case_sensitive)

    async def action_quit(self) -> None:
        """Quit: run the quit flow of the editor screen (it asks when edits would be lost), else exit.

        The screen is looked up in the screen stack because a dialog may be on top of it; the screen ignores the request while a flow is open.
        """
        for screen in reversed(self.screen_stack):
            if isinstance(screen, EditorScreen):
                await screen.action_quit_editor()
                return
        self.exit()

    def on_editor_screen_closed(self, message: EditorScreen.Closed) -> None:
        """Exit when the editor screen closes."""
        self.exit()


def default_config_dir(home: Path | None = None) -> Path:
    """Return the directory of the nova_edit key file: `~/.config/nova-edit` (REQ-5)."""
    return (home if home is not None else Path.home()) / ".config" / "nova-edit"


def build_app(argv: Sequence[str]) -> NovaEditApp:
    """Parse the command line and build the app.

    Args:
        argv: The arguments without the program name.

    Returns:
        The app, with the key file of the config directory loaded (a missing file means the
        defaults).
    """
    parser = argparse.ArgumentParser(
        prog="ned",
        description="Nova Editor - a Textual-based text editor",
    )
    parser.add_argument(
        "file",
        nargs="?",
        help="File to edit (optional)",
    )
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=None,
        help="Directory of keybindings.toml and settings.toml (default: ~/.config/nova-edit)",
    )

    parser.add_argument(
        "--hex",
        action="store_true",
        help="Open the file (or the empty document) in the hex view, whatever its content",
    )

    args = parser.parse_args(list(argv))

    file_path: Path | None = None
    if args.file:
        file_path = Path(args.file)
        reason = not_regular_reason(file_path)
        if reason is not None:
            sys.stderr.write(f"ned: {reason}\n")
            sys.exit(1)

    config_dir = args.config_dir if args.config_dir is not None else default_config_dir()
    return NovaEditApp(
        path=file_path,
        keybindings=KeybindingsConfig(config_dir),
        start_hex=args.hex,
        settings=EditSettings(config_dir),
    )


def main() -> None:
    """Entry point for the ned command."""
    build_app(sys.argv[1:]).run()


if __name__ == "__main__":
    main()
