"""Measure the embedded terminal: pyte feed, display rebuild and end-to-end UI lag.

Usage:
    uv run python -m tools.measure_terminal phases --workload NAME [--size N] [--chunk N] [--cols N] [--rows N] [--scrollback N]
    uv run python -m tools.measure_terminal e2e --workload NAME [--size N] [--chunk N] [--cols N] [--rows N] [--scrollback N] [--profile DIR]

Each mode prints exactly one JSON object on stdout.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import statistics
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from textual.app import App, ComposeResult

from nova_navigator.profiling import DEFAULT_PROFILE_DIR, profile_session
from nova_navigator.terminal.terminal import Terminal
from nova_widgets.theme import variable_defaults
from tools._terminal_workloads import WORKLOADS

REBUILD_SAMPLES = 50
DEFAULT_LINES = 20_000
DEFAULT_FRAMES = 500
LAG_TICK_SECONDS = 0.005
SETTLE_POLL_SECONDS = 0.001
SETTLE_TIMEOUT_SECONDS = 120.0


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


class _TerminalApp(App[None]):
    def __init__(self, terminal: Terminal) -> None:
        super().__init__()
        self._terminal = terminal

    def get_theme_variable_defaults(self) -> dict[str, str]:
        """Provide the Nova theme variables (``$term-*``) the Terminal stylesheet refers to."""
        return variable_defaults()

    def compose(self) -> ComposeResult:
        yield self._terminal


async def _probe_lag(stop: asyncio.Event, lags_ms: list[float]) -> None:
    while not stop.is_set():
        started = time.perf_counter()
        await asyncio.sleep(LAG_TICK_SECONDS)
        lags_ms.append(max(0.0, (time.perf_counter() - started - LAG_TICK_SECONDS) * 1000))


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(fraction * len(ordered)))]


def _fit_screen_to_widget(terminal: Terminal) -> None:
    """Size the pyte screen to the mounted widget, as ``Terminal.on_resize`` does once the terminal is started."""
    terminal.ncol = terminal.size.width - terminal.scrollbar_size_vertical
    terminal.nrow = terminal.size.height
    terminal._screen.resize(terminal.nrow, terminal.ncol)


async def _wait_until_settled(terminal: Terminal, queue: asyncio.Queue[list[object]]) -> None:
    """Wait until ``recv()`` has drained *queue* and no display rebuild is pending."""
    deadline = time.perf_counter() + SETTLE_TIMEOUT_SECONDS
    while time.perf_counter() < deadline:
        if queue.empty() and terminal._rebuild_handle is None:
            return
        await asyncio.sleep(SETTLE_POLL_SECONDS)
    msg = f"terminal did not settle within {SETTLE_TIMEOUT_SECONDS} s"
    raise TimeoutError(msg)


async def measure_e2e(text: str, chunk: int, cols: int, rows: int, scrollback: int) -> dict[str, Any]:
    """Feed *text* through ``Terminal.recv()`` in a headless app and record throughput and event-loop lag.

    ``seconds`` runs until the queue is drained, no rebuild is pending and the app is idle once more.
    Textual paints that happen on the event loop meanwhile are included; the final paint is not guaranteed to be.
    """
    terminal = Terminal("/bin/sh", scrollback_lines=scrollback)
    app = _TerminalApp(terminal)
    lags_ms: list[float] = []
    async with app.run_test(size=(cols, rows)) as pilot:
        await pilot.pause()
        _fit_screen_to_widget(terminal)
        queue: asyncio.Queue[list[object]] = asyncio.Queue()
        terminal.recv_queue = queue
        recv_task = asyncio.create_task(terminal.recv())
        stop = asyncio.Event()
        probe = asyncio.create_task(_probe_lag(stop, lags_ms))

        started = time.perf_counter()
        for part in split_chunks(text, chunk):
            await queue.put(["stdout", part])
            await asyncio.sleep(0)
        await _wait_until_settled(terminal, queue)
        await pilot.pause()
        seconds = time.perf_counter() - started

        stop.set()
        await probe
        recv_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await recv_task
        screen_size = (terminal.ncol, terminal.nrow)

    return {
        "kind": "e2e",
        "chars": len(text),
        "seconds": seconds,
        "mchars_per_second": len(text) / seconds / 1e6,
        "ticks": len(lags_ms),
        "lag_ms_p95": _percentile(lags_ms, 0.95),
        "lag_ms_max": max(lags_ms, default=0.0),
        "terminal_cols": screen_size[0],
        "terminal_rows": screen_size[1],
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="measure_terminal", description=__doc__)
    parser.add_argument("mode", choices=("phases", "e2e"))
    parser.add_argument("--workload", choices=sorted(WORKLOADS), required=True)
    parser.add_argument("--size", type=int, default=None, help=f"lines (default {DEFAULT_LINES}), or frames for 'fullscreen' (default {DEFAULT_FRAMES})")
    parser.add_argument("--chunk", type=int, default=4096, help="characters per PTY read")
    parser.add_argument("--cols", type=int, default=120)
    parser.add_argument("--rows", type=int, default=40)
    parser.add_argument("--scrollback", type=int, default=1_000)
    parser.add_argument("--profile", type=Path, default=None, help="e2e only: write a pyinstrument HTML report into this directory")
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    if args.size is None:
        args.size = DEFAULT_FRAMES if args.workload == "fullscreen" else DEFAULT_LINES
    text = WORKLOADS[args.workload](args.size)
    if args.mode == "phases":
        result = measure_phases(text, args.chunk, args.cols, args.rows, args.scrollback)
    else:
        output_dir = args.profile if args.profile is not None else DEFAULT_PROFILE_DIR
        with profile_session(enabled=args.profile is not None, output_dir=output_dir) as report:
            result = asyncio.run(measure_e2e(text, args.chunk, args.cols, args.rows, args.scrollback))
        if report.path is not None:
            result["profile"] = str(report.path)
    result.update(workload=args.workload, size=args.size, chunk=args.chunk, cols=args.cols, rows=args.rows, scrollback=args.scrollback)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
