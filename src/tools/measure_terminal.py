"""Measure the embedded terminal: pyte feed, display rebuild and end-to-end UI lag.

Usage:
    uv run python -m tools.measure_terminal phases --workload NAME [--size N] [--chunk N] [--cols N] [--rows N] [--scrollback N]

Each mode prints exactly one JSON object on stdout.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from collections.abc import Sequence
from typing import Any

from nova_navigator.terminal.terminal import Terminal
from tools._terminal_workloads import WORKLOADS

REBUILD_SAMPLES = 50
DEFAULT_LINES = 20_000
DEFAULT_FRAMES = 500


def split_chunks(text: str, size: int) -> list[str]:
    """Split *text* into PTY-sized chunks."""
    return [text[i : i + size] for i in range(0, len(text), size)]


def _make_terminal(cols: int, rows: int, scrollback: int) -> Terminal:
    terminal = Terminal("/bin/sh", scrollback_lines=scrollback)
    terminal.ncol = cols
    terminal.nrow = rows
    terminal._screen.resize(rows, cols)
    return terminal


def measure_phases(text: str, chunk: int, cols: int, rows: int, scrollback: int) -> dict[str, Any]:
    """Time feeding *text* into pyte (including scrollback conversion) and the row conversion of one display rebuild.

    The widget is not mounted, so the rebuild excludes scrolling and Textual's repaint; `e2e` mode covers those.
    """
    terminal = _make_terminal(cols, rows, scrollback)
    started = time.perf_counter()
    for part in split_chunks(text, chunk):
        terminal._feed_stdout(part)
    feed_seconds = time.perf_counter() - started

    samples: list[float] = []
    for _ in range(REBUILD_SAMPLES):
        rebuild_started = time.perf_counter()
        terminal._rebuild_display()
        samples.append((time.perf_counter() - rebuild_started) * 1000)

    return {
        "kind": "phases",
        "chars": len(text),
        "feed_seconds": feed_seconds,
        "feed_mchars_per_second": len(text) / feed_seconds / 1e6,
        "rebuild_ms_median": statistics.median(samples),
        "rebuild_ms_max": max(samples),
        "history_lines": len(terminal._history),
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="measure_terminal", description=__doc__)
    parser.add_argument("mode", choices=("phases",))
    parser.add_argument("--workload", choices=sorted(WORKLOADS), required=True)
    parser.add_argument("--size", type=int, default=None, help=f"lines (default {DEFAULT_LINES}), or frames for 'fullscreen' (default {DEFAULT_FRAMES})")
    parser.add_argument("--chunk", type=int, default=4096, help="characters per PTY read")
    parser.add_argument("--cols", type=int, default=120)
    parser.add_argument("--rows", type=int, default=40)
    parser.add_argument("--scrollback", type=int, default=1_000)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    if args.size is None:
        args.size = DEFAULT_FRAMES if args.workload == "fullscreen" else DEFAULT_LINES
    text = WORKLOADS[args.workload](args.size)
    result = measure_phases(text, args.chunk, args.cols, args.rows, args.scrollback)
    result.update(workload=args.workload, size=args.size, chunk=args.chunk, cols=args.cols, rows=args.rows, scrollback=args.scrollback)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
