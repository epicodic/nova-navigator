"""Deterministic terminal output workloads for tools.measure_terminal.

Every workload takes a size (lines or frames) and returns the text a PTY would deliver; line-based workloads end lines with CRLF.
"""

from __future__ import annotations

from collections.abc import Callable

ESC = "\x1b"
SGR_FIELDS_PER_LINE = 6
FULLSCREEN_ROWS = 40
FULLSCREEN_COLS = 120

_WORDS = ("alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet", "kilo", "lima")
_COLORS = (31, 32, 33, 34, 35, 36)
_UNICODE_PARTS = ("äöü ß", "日本語", "漢字テスト", "😀🚀", "e\u0301 cafe\u0301", "→ ✓ ✗")


def plain(lines: int) -> str:
    """Plain ASCII lines, like `cat` of a log file."""
    return "".join(f"{i:07d} " + " ".join(_WORDS[(i + k) % len(_WORDS)] for k in range(10)) + "\r\n" for i in range(lines))


def _sgr_field(line: int, field: int) -> str:
    bold = ";1" if (line + field) % 2 else ""
    color = _COLORS[(line + field) % len(_COLORS)]
    word = _WORDS[(line * SGR_FIELDS_PER_LINE + field) % len(_WORDS)]
    return f"{ESC}[0{bold};{color}m{word:<10}{ESC}[0m"


def sgr(lines: int) -> str:
    """Lines with many colour changes, like `ls --color=always -l`."""
    return "".join(" ".join(_sgr_field(i, k) for k in range(SGR_FIELDS_PER_LINE)) + "\r\n" for i in range(lines))


def _fullscreen_row(frame: int, row: int) -> str:
    width = (row * 7 + frame) % (FULLSCREEN_COLS - 10)
    return f"{ESC}[{row};1H{ESC}[7m{row:3d}{ESC}[0m {ESC}[32m{'|' * width}{ESC}[0m{ESC}[K"


def fullscreen(frames: int) -> str:
    """Full-screen redraws with cursor addressing, like `htop`."""
    return "".join(f"{ESC}[H" + "".join(_fullscreen_row(frame, row) for row in range(1, FULLSCREEN_ROWS + 1)) for frame in range(frames))


def unicode(lines: int) -> str:
    """Lines with wide, emoji and combining characters."""
    return "".join(f"{i:07d} " + " ".join(_UNICODE_PARTS[(i + k) % len(_UNICODE_PARTS)] for k in range(6)) + "\r\n" for i in range(lines))


WORKLOADS: dict[str, Callable[[int], str]] = {
    "fullscreen": fullscreen,
    "plain": plain,
    "sgr": sgr,
    "unicode": unicode,
}
