"""Summarise an NN_PROFILE pyinstrument HTML report on the command line.

Usage:
    uv run python -m tools.profile_summary REPORT.html [--filter TEXT] [--top N] [--self]

Idle time (the event loop waiting in `select`) is reported separately from busy time.
The ranking shows inclusive time per function by default, or self time with `--self`.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SESSION_MARKER = "const sessionData = "
SELF_IDENTIFIER = "[self]"
_PATH_ANCHORS = ("/site-packages/", "/src/")
_STDLIB_ANCHOR = "/python3.12/"


@dataclass(frozen=True)
class Summary:
    wall_seconds: float
    cpu_seconds: float
    idle_seconds: float
    busy_seconds: float
    top: list[tuple[float, str]]


def load_session(path: Path) -> dict[str, Any]:
    """Return the session data embedded in a pyinstrument HTML report."""
    text = path.read_text(encoding="utf-8")
    start = text.index(SESSION_MARKER) + len(SESSION_MARKER)
    data, _ = json.JSONDecoder().raw_decode(text, start)
    return data


def frame_name(identifier: str) -> str:
    """Return ``function (short/path.py:line)`` for a pyinstrument frame identifier."""
    function, file, line = ([*identifier.split("\x00"), "", ""])[:3]
    for anchor in _PATH_ANCHORS:
        if anchor in file:
            file = file.split(anchor, 1)[1]
            break
    else:
        if _STDLIB_ANCHOR in file:
            file = "stdlib/" + file.split(_STDLIB_ANCHOR, 1)[1]
    return f"{function} ({file}:{line})"


def _is_idle(identifier: str) -> bool:
    parts = identifier.split("\x00")
    return parts[0] == "select" and len(parts) > 1 and parts[1].endswith("selectors.py")


class _Walker:
    def __init__(self) -> None:
        self.idle = 0.0
        self.inclusive: Counter[str] = Counter()
        self.exclusive: Counter[str] = Counter()

    def walk(self, node: dict[str, Any], stack: frozenset[str], parent: str | None) -> float:
        identifier = node.get("identifier", "")
        if _is_idle(identifier):
            self.idle += node["time"]
            return 0.0
        name = None if identifier == SELF_IDENTIFIER else frame_name(identifier)
        children = node.get("children", [])
        if children:
            child_stack = stack | {name} if name is not None else stack
            busy = sum(self.walk(child, child_stack, name or parent) for child in children)
        else:
            busy = node["time"]
            owner = name or parent
            if owner is not None:
                self.exclusive[owner] += busy
        if name is not None and name not in stack:
            self.inclusive[name] += busy
        return busy


def summarize(data: dict[str, Any], name_filter: str = "", top: int = 30, self_time: bool = False) -> Summary:
    """Split a session into idle and busy time and rank functions by inclusive or self time."""
    walker = _Walker()
    busy = walker.walk(data["frame_tree"], frozenset(), None)
    ranking = walker.exclusive if self_time else walker.inclusive
    entries = sorted(((seconds, name) for name, seconds in ranking.items() if name_filter in name), key=lambda entry: (-entry[0], entry[1]))
    session = data["session"]
    return Summary(
        wall_seconds=session["duration"],
        cpu_seconds=session["cpu_time"],
        idle_seconds=walker.idle,
        busy_seconds=busy,
        top=entries[:top],
    )


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="profile_summary", description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--filter", default="", help="only rank functions whose name or path contains this text")
    parser.add_argument("--top", type=int, default=30)
    parser.add_argument("--self", dest="self_time", action="store_true", help="rank by self time instead of inclusive time")
    args = parser.parse_args(argv)

    summary = summarize(load_session(args.report), name_filter=args.filter, top=args.top, self_time=args.self_time)
    print(f"wall {summary.wall_seconds:.1f} s  cpu {summary.cpu_seconds:.1f} s  idle {summary.idle_seconds:.1f} s  busy {summary.busy_seconds:.1f} s")
    for seconds, name in summary.top:
        print(f"{seconds:8.2f}  {name}")


if __name__ == "__main__":
    main()
