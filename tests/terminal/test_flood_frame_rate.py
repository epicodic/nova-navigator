"""Tests for the adaptive frame rate: repaints are coalesced while a feed backlog is pending."""

from __future__ import annotations

import asyncio
import time

import pytest

from nova_navigator.terminal import terminal as terminal_module
from nova_navigator.terminal.terminal import Terminal, _flood_delay
from tests.terminal.test_terminal import _start_recv_only, _stop_recv_only

FRAME = 1.0 / terminal_module._DISPLAY_FPS
FLOOD_PERIOD = 1.0 / terminal_module._FLOOD_FPS
NEVER = float("-inf")
MESSAGE = "".join(f"line {n:03d}\r\n" for n in range(30))  # several 64-char slices


def _terminal() -> Terminal:
    """Return an unmounted terminal."""
    terminal = Terminal("/bin/sh", scrollback_lines=1000)
    terminal._screen.resize(24, 80)
    return terminal


def _count_rebuilds(terminal: Terminal, monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record the time of every ``_rebuild_display`` call."""
    times: list[float] = []
    original = terminal._rebuild_display

    def _spy(*, follow_output: bool = True) -> None:
        times.append(time.perf_counter())
        original(follow_output=follow_output)

    monkeypatch.setattr(terminal, "_rebuild_display", _spy)
    return times


def test_flood_delay_never_flooded_rebuilds_now() -> None:
    assert _flood_delay(100.0, NEVER, NEVER) is None
    assert _flood_delay(100.0, 99.0, NEVER) is None


def test_flood_delay_flood_ended_a_frame_ago_rebuilds_now() -> None:
    assert _flood_delay(100.0, 99.99, 100.0 - FRAME - 0.001) is None


def test_flood_delay_flooding_with_old_rebuild_rebuilds_now() -> None:
    assert _flood_delay(100.0, 99.0, 99.999) is None


def test_flood_delay_flooding_with_recent_rebuild_waits_at_most_a_frame() -> None:
    delay = _flood_delay(100.0, 99.99, 99.999)
    assert delay == pytest.approx(FRAME)  # remaining 40 ms is capped to one frame


def test_flood_delay_returns_remaining_when_shorter_than_a_frame() -> None:
    now = 100.0
    delay = _flood_delay(now, now - FLOOD_PERIOD + 0.005, now - 0.001)
    assert delay == pytest.approx(0.005)


@pytest.mark.wall_clock
@pytest.mark.asyncio
async def test_small_message_is_rebuilt_once_within_two_frames(monkeypatch: pytest.MonkeyPatch) -> None:
    terminal = _terminal()
    rebuilds = _count_rebuilds(terminal, monkeypatch)
    recv_q = await _start_recv_only(terminal)
    try:
        recv_q.put_nowait(["stdout", "hello"])
        await asyncio.sleep(2 * FRAME + 0.05)
        assert len(rebuilds) == 1
        assert terminal._rebuild_handle is None
    finally:
        await _stop_recv_only(terminal)


@pytest.mark.wall_clock
@pytest.mark.asyncio
async def test_flood_is_coalesced_and_last_frame_follows_quickly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_FEED_SLICE", 64)
    monkeypatch.setattr(terminal_module, "_FEED_BUDGET_S", 0.0)
    terminal = _terminal()
    rebuilds = _count_rebuilds(terminal, monkeypatch)
    recv_q = await _start_recv_only(terminal)
    try:
        flood_s = 0.3
        started = time.perf_counter()
        while time.perf_counter() - started < flood_s:
            recv_q.put_nowait(["stdout", MESSAGE])
            await asyncio.sleep(0)
        recv_q.put_nowait(["stdout", "final line"])
        fed_at = time.perf_counter()
        for _ in range(5000):
            if recv_q.empty() and terminal._rebuild_handle is None:
                break
            await asyncio.sleep(0.001)
        settled_at = time.perf_counter()
        during_flood = [t for t in rebuilds if t < fed_at]
        flood_window = fed_at - started  # the real duration, which a loaded machine stretches past flood_s
        assert len(during_flood) <= flood_window * terminal_module._FLOOD_FPS + 2
        assert rebuilds, "the flood was never painted"
        assert "final line" in "".join(terminal._screen.display)
        count = len(rebuilds)
        await asyncio.sleep(3 * FRAME)
        assert len(rebuilds) == count, "the final frame was not painted when the flood ended"
        assert settled_at - rebuilds[-1] < 3 * FRAME + 0.25  # generous: only the final frame must not lag far behind
        assert rebuilds[-1] >= fed_at - FLOOD_PERIOD, "the final frame was painted before the flood ended"
        assert any("final line" in line.plain for line in terminal._display.lines)
    finally:
        await _stop_recv_only(terminal)
