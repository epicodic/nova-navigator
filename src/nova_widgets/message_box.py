"""MessageBox — reusable plain-text message/error dialog."""

from __future__ import annotations

from typing import Literal

from textual.app import ComposeResult
from textual.widgets import Label

from .dialog import ButtonSpec, DefaultButton, Dialog

MessageBoxVariant = Literal["default", "success", "warning", "error"]


class MessageBox(Dialog):
    """Modal dialog that displays a plain text message with an OK button.

    Pass width (for example "90%") for a row of more buttons than the default 50 % box holds.
    """

    DEFAULT_CSS = """
    MessageBox {
        #dialog_box.-success {
            background: $success-darken-3;
            border: round $dialog-frame-success;
            border-title-color: $dialog-frame-success;
        }

        #dialog_box.-warning {
            background: $warning-darken-3;
            border: round $dialog-frame-warning;
            border-title-color: $dialog-frame-warning;
        }

        #dialog_box.-error {
            background: $error-box;
            color: $on-error-box;
            border: round $dialog-error-frame;
            border-title-color: $dialog-error-frame;
        }
    }
    """

    _message: str
    _variant: MessageBoxVariant
    _width: str | None

    def __init__(
        self,
        message: str,
        title: str = "Error",
        buttons: list[ButtonSpec | DefaultButton] | None = None,
        variant: MessageBoxVariant = "default",
        *,
        width: str | None = None,
    ) -> None:
        super().__init__(title=title, buttons=buttons if buttons is not None else [DefaultButton.OK])
        self._message = message
        self._variant = variant
        self._width = width

    def on_mount(self) -> None:
        if self._dialog_box is None:
            return
        if self._variant != "default":
            self._dialog_box.add_class(f"-{self._variant}")
        if self._width is not None:
            self._dialog_box.styles.width = self._width

    def compose_content(self) -> ComposeResult:
        yield Label(self._message)


# Backward-compatible alias.
MessageDialog = MessageBox
