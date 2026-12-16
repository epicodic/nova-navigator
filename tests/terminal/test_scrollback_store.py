"""Tests for the compact scrollback store: style cache, compact rows and on-demand Text."""

from __future__ import annotations

from collections.abc import Mapping

import pytest
from pyte.screens import Char
from rich.style import Style

from nova_navigator.terminal import terminal as terminal_module
from nova_navigator.terminal.terminal import Terminal

COLS = 118
ROWS = 40
ESC = "\x1b"


def _fed_terminal(data: str, *, scrollback: int = 0) -> Terminal:
    """Return an unmounted terminal at COLS x ROWS that has parsed ``data``."""
    terminal = Terminal("/bin/sh", scrollback_lines=scrollback)
    terminal._screen.resize(ROWS, COLS)
    terminal._feed_stdout(data)
    return terminal


def _rows(terminal: Terminal) -> list[Mapping[int, Char]]:
    """Return the live pyte rows of ``terminal``."""
    return [terminal._screen.buffer[y] for y in range(terminal._screen.lines)]


@pytest.mark.parametrize(
    "char",
    [
        Char("a"),
        Char(
            "b",
            fg="red",
            bg="blue",
            bold=True,
            italics=True,
            underscore=True,
            strikethrough=True,
            reverse=True,
            blink=True,
        ),
    ],
)
def test_style_key_getter_matches_char_style_key(char: Char) -> None:
    assert terminal_module._STYLE_KEY_OF(char) == Terminal("/bin/sh")._char_style_key(char)


def test_style_for_key_is_cached_per_key() -> None:
    terminal = Terminal("/bin/sh")
    key = terminal._char_style_key(Char("a", fg="red", bold=True))
    assert terminal._style_for_key(key) is terminal._style_for_key(key)
    assert terminal.char_rich_style(Char("z", fg="red", bold=True)) is terminal._style_for_key(key)


def test_unparseable_colour_falls_back_to_null_style() -> None:
    terminal = _fed_terminal(f"{ESC}[91mX")
    key = terminal._char_style_key(_rows(terminal)[0][0])
    assert terminal._style_for_key(key) == Style()


def test_style_tables_reset_when_limit_reached(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_STYLE_TABLE_LIMIT", 2)
    terminal = Terminal("/bin/sh")
    keys = [
        ("default", "default", False, False, False, False, False, False),
        ("default", "default", True, False, False, False, False, False),
        ("default", "default", False, True, False, False, False, False),
    ]
    for key in keys:
        terminal._style_for_key(key)
    assert len(terminal._styles) <= 2
    assert keys[2] in terminal._styles
