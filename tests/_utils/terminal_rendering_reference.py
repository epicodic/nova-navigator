"""Frozen reference for terminal row rendering.

FROZEN at commit ``53a89fa``: the functions below are verbatim copies of the row conversion in
``nova_navigator/terminal/terminal.py`` at that commit (only ``self.x`` calls renamed to ``ref_x`` and the
``log.warning`` dropped).  Do NOT edit this module to follow production changes; it is the yardstick that
later optimisations are compared against.  It deliberately does not import ``nova_navigator``.
"""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Callable, Mapping
from typing import Any

import pyte
from pyte.screens import Char, Margins
from rich.color import ColorParseError
from rich.style import Style
from rich.text import Text

_ED_ERASE_SCROLLBACK = 3  # ED (erase in display) parameter for "erase saved lines"

REF_TERMINAL_COLORS: dict[str, str] = {
    "black": "#000000",
    "red": "#AB4642",
    "green": "#A1B56C",
    "yellow": "#FEA62B",
    "blue": "#2871C5",
    "magenta": "#BA8BAF",
    "cyan": "#86C1B9",
    "brown": "#FEA62B",
    "white": "#FFFFFF",
    "brightblack": "#444444",
    "default": "default",
}


def ref_translate_color(color: str) -> str:
    """Map a pyte color name or 6-digit hex string to a Rich-compatible color string."""
    if re.fullmatch("[0-9a-f]{6}", color, re.IGNORECASE):
        return f"#{color}"
    if color in REF_TERMINAL_COLORS:
        return REF_TERMINAL_COLORS[color]
    return color


def ref_char_style(char: Char) -> Style:
    """Return a Rich Style built from the visual attributes of a pyte Char."""
    fg = ref_translate_color(char.fg)
    bg = ref_translate_color(char.bg)
    try:
        return Style(
            color=fg,
            bgcolor=bg,
            bold=char.bold,
            italic=char.italics,
            underline=char.underscore,
            strike=char.strikethrough,
            reverse=char.reverse,
            blink=char.blink,
        )
    except ColorParseError:
        return Style()


def ref_char_style_key(char: Char) -> tuple[str, str, bool, bool, bool, bool, bool, bool]:
    """Return a tuple of visual style attributes for a pyte Char."""
    return (
        char.fg,
        char.bg,
        char.bold,
        char.italics,
        char.underscore,
        char.strikethrough,
        char.reverse,
        char.blink,
    )


def ref_char_style_cmp(given: Char, other: Char) -> bool:
    """Return True if two pyte Chars have identical visual style."""
    return ref_char_style_key(given) == ref_char_style_key(other)


def ref_row_to_text(line: Mapping[int, Char], columns: int) -> Text:
    """Convert one pyte screen row into a styled ``Text``, run-length-encoding style spans."""
    line_text = Text()
    style_change_pos = 0
    for x in range(columns):
        char: Char = line[x]
        line_text.append(char.data)

        is_last_col = x == columns - 1

        if x > 0:
            last_char: Char = line[x - 1]
            if not ref_char_style_cmp(char, last_char):
                last_style = ref_char_style(last_char)
                line_text.stylize(last_style, style_change_pos, x)
                style_change_pos = x
        if is_last_col:
            cur_style = ref_char_style(char)
            line_text.stylize(cur_style, style_change_pos, x + 1)

    return line_text


class ReferenceScreen(pyte.Screen):
    """pyte screen that reports rows scrolled off the top and scrollback clears (frozen copy of the hooks)."""

    def __init__(
        self,
        columns: int,
        lines: int,
        on_scroll_off: Callable[[Mapping[int, Char]], None] | None = None,
        on_clear_scrollback: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(columns, lines)
        self._on_scroll_off = on_scroll_off
        self._on_clear_scrollback = on_clear_scrollback

    def index(self) -> None:
        """Report the row about to scroll off the top of the full screen, then scroll as normal."""
        top, bottom = self.margins or Margins(0, self.lines - 1)
        if self._on_scroll_off is not None and self.cursor.y == bottom and top == 0:
            self._on_scroll_off(self.buffer[top])
        super().index()

    def erase_in_display(self, how: int = 0, *args: Any, **kwargs: Any) -> None:
        """Erase as pyte does, then report ``ED 3`` as a scrollback clear."""
        super().erase_in_display(how, *args, **kwargs)
        if how == _ED_ERASE_SCROLLBACK and self._on_clear_scrollback is not None:
            self._on_clear_scrollback()


class ReferenceTerminal:
    """Test-owned terminal model producing the reference document rows (scrollback then live screen)."""

    def __init__(self, columns: int, lines: int, scrollback: int) -> None:
        self.history: deque[Text] = deque(maxlen=max(0, scrollback))
        self._screen = ReferenceScreen(
            columns,
            lines,
            on_scroll_off=self._on_history_line if scrollback > 0 else None,
            on_clear_scrollback=self.history.clear,
        )
        self._stream = pyte.Stream(self._screen)

    @property
    def ncol(self) -> int:
        """Number of screen columns."""
        return self._screen.columns

    @property
    def nrow(self) -> int:
        """Number of live screen rows."""
        return self._screen.lines

    def _on_history_line(self, row: Mapping[int, Char]) -> None:
        self.history.append(ref_row_to_text(row, self._screen.columns))

    def feed(self, chars: str) -> None:
        """Feed terminal output to the pyte stream."""
        self._stream.feed(chars)

    def document_rows(self) -> list[Text]:
        """Return scrollback rows followed by live rows, with the cursor overlay applied to the cursor row."""
        live = [ref_row_to_text(self._screen.buffer[y], self._screen.columns) for y in range(self._screen.lines)]
        cursor = self._screen.cursor
        rendered = live[cursor.y].copy()
        rendered.stylize("reverse", cursor.x, cursor.x + 1)
        live[cursor.y] = rendered
        return [*self.history, *live]
