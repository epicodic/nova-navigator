"""Tests for the time-sliced stdout feed in Terminal.recv."""

from __future__ import annotations

import asyncio
import time

import pyte
import pytest

from nova_navigator.terminal import terminal as terminal_module
from nova_navigator.terminal.shell_driver import ZshDriver
from nova_navigator.terminal.terminal import Terminal, TerminalPyteScreen
from tests._utils.terminal_workloads import fullscreen, plain, sgr, unicode
from tests.terminal.test_terminal import FakePtyBackend, TerminalTestApp, _start_recv_only, _stop_recv_only

COLS = 118
ROWS = 40
SLICE = 64
LONG = "".join(f"line {n:02d}\r\n" for n in range(20))  # 180 chars -> 3 slices of 64
LONG_SLICES = -(-len(LONG) // SLICE)

WORKLOADS: dict[str, str] = {
    "plain": plain(200),
    "sgr": sgr(200),
    "unicode": unicode(200),
    "fullscreen": fullscreen(8, ROWS, COLS),
}


def _terminal() -> Terminal:
    """Return an unmounted terminal at COLS x ROWS with scrollback."""
    terminal = Terminal("/bin/sh", scrollback_lines=1000)
    terminal._screen.resize(ROWS, COLS)
    return terminal


def _state(terminal: Terminal) -> tuple[object, ...]:
    """Return screen cells, cursor and history of ``terminal`` as one comparable value."""
    screen = terminal._screen
    cells = [[screen.buffer[y][x] for x in range(screen.columns)] for y in range(screen.lines)]
    return cells, (screen.cursor.x, screen.cursor.y), list(terminal._history)


def _count_feeds(terminal: Terminal, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record every piece passed to the terminal's pyte stream."""
    pieces: list[str] = []
    original = terminal._stream.feed

    def _spy(chars: str) -> None:
        pieces.append(chars)
        original(chars)

    monkeypatch.setattr(terminal._stream, "feed", _spy)
    return pieces


def _cancel_rebuild(terminal: Terminal) -> None:
    if terminal._rebuild_handle is not None:
        terminal._rebuild_handle.cancel()
        terminal._rebuild_handle = None


@pytest.fixture
def tiny_slices(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_FEED_SLICE", SLICE)
    monkeypatch.setattr(terminal_module, "_FEED_BUDGET_S", 0.0)


@pytest.mark.parametrize("name", list(WORKLOADS))
def test_pyte_parses_split_input_identically(name: str) -> None:
    whole, split = _terminal(), _terminal()
    whole._feed_stdout(WORKLOADS[name])
    state = 7
    data, position = WORKLOADS[name], 0
    while position < len(data):
        state = (state * 1103515245 + 12345) % 2**31
        size = 1 + state % 300
        split._feed_stdout(data[position : position + size])
        position += size
    assert _state(split) == _state(whole)


@pytest.mark.asyncio
@pytest.mark.parametrize("name", list(WORKLOADS))
@pytest.mark.usefixtures("tiny_slices")
async def test_sliced_feed_equals_process_stdout(name: str) -> None:
    sliced, direct = _terminal(), _terminal()
    completed, _ = await sliced._feed_stdout_sliced(WORKLOADS[name], time.perf_counter())
    sliced._rebuild_display()
    direct._process_stdout(WORKLOADS[name])
    _cancel_rebuild(sliced)
    assert completed
    assert _state(sliced) == _state(direct)
    assert [(t.plain, t.spans) for t in sliced._display.lines] == [(t.plain, t.spans) for t in direct._display.lines]


@pytest.mark.asyncio
@pytest.mark.usefixtures("tiny_slices")
async def test_large_message_yields_between_slices(monkeypatch: pytest.MonkeyPatch) -> None:
    terminal = _terminal()
    pieces = _count_feeds(terminal, monkeypatch)
    task = asyncio.create_task(terminal._feed_stdout_sliced(LONG, time.perf_counter()))
    await asyncio.sleep(0)
    assert len(pieces) == 1  # this coroutine ran while the message was only partly fed
    await task
    _cancel_rebuild(terminal)
    assert "".join(pieces) == LONG
    assert len(pieces) == LONG_SLICES


@pytest.mark.asyncio
async def test_short_message_is_fed_whole_without_yield(monkeypatch: pytest.MonkeyPatch) -> None:
    terminal = _terminal()
    pieces = _count_feeds(terminal, monkeypatch)
    rebuilds: list[int] = []
    monkeypatch.setattr(terminal, "_schedule_rebuild", lambda: rebuilds.append(1))
    short = "x" * terminal_module._FEED_SLICE
    completed, _ = await terminal._feed_stdout_sliced(short, time.perf_counter() - 1.0)  # budget already spent
    assert completed
    assert pieces == [short]
    assert rebuilds == []  # every yield schedules a rebuild first, so none happened


@pytest.mark.asyncio
@pytest.mark.usefixtures("tiny_slices")
async def test_decset_split_across_slices_still_sets_modes() -> None:
    terminal = _terminal()
    data = "a" * (SLICE - 3) + "\x1b[?1000h\x1b[?2004h" + "b" * SLICE
    await terminal._feed_stdout_sliced(data, time.perf_counter())
    _cancel_rebuild(terminal)
    assert terminal.mouse_tracking is True
    assert terminal.bracketed_paste is True
    assert "[?1000h" not in "".join(terminal._screen.display)


@pytest.mark.asyncio
@pytest.mark.usefixtures("tiny_slices")
async def test_screen_replaced_during_yield_drops_the_rest() -> None:
    terminal = _terminal()
    old_screen = terminal._screen
    task = asyncio.create_task(terminal._feed_stdout_sliced(LONG, time.perf_counter()))
    await asyncio.sleep(0)  # first slice fed, task yielded
    terminal._screen = TerminalPyteScreen(COLS, ROWS)
    terminal._stream = pyte.Stream(terminal._screen)
    completed, _ = await task
    _cancel_rebuild(terminal)
    assert not completed
    assert "line 00" in "".join(old_screen.display)
    assert "line 19" not in "".join(old_screen.display)
    assert "".join(terminal._screen.display).strip() == ""


@pytest.mark.asyncio
@pytest.mark.usefixtures("tiny_slices")
async def test_recv_yields_between_messages_when_budget_spent(monkeypatch: pytest.MonkeyPatch) -> None:
    terminal = Terminal("/bin/sh", backend=FakePtyBackend(), driver=ZshDriver())
    app = TerminalTestApp(terminal)
    async with app.run_test() as pilot:
        await pilot.pause()
        pieces = _count_feeds(terminal, monkeypatch)
        recv_q = await _start_recv_only(terminal)
        try:
            for n in range(5):
                recv_q.put_nowait(["stdout", f"m{n}"])
            await asyncio.sleep(0)
            assert pieces == ["m0"]
            for _ in range(50):
                if len(pieces) == 5:
                    break
                await asyncio.sleep(0)
            assert pieces == ["m0", "m1", "m2", "m3", "m4"]
        finally:
            await _stop_recv_only(terminal)


@pytest.mark.asyncio
@pytest.mark.usefixtures("tiny_slices")
async def test_draining_is_decided_at_message_start() -> None:
    terminal = Terminal("/bin/sh", backend=FakePtyBackend(), driver=ZshDriver())
    app = TerminalTestApp(terminal)
    async with app.run_test() as pilot:
        await pilot.pause()
        terminal._draining = False
        recv_q = await _start_recv_only(terminal)
        try:
            recv_q.put_nowait(["stdout", LONG])
            recv_q.put_nowait(["stdout", "second"])
            await asyncio.sleep(0)  # recv fed the first slice and yielded
            terminal._draining = True
            for _ in range(50):
                if "line 19" in "\n".join(terminal._screen.display):
                    break
                await asyncio.sleep(0)
            for _ in range(5):  # give the queued "second" message every chance to be fed
                await asyncio.sleep(0)
            shown = "\n".join(terminal._screen.display)
            assert "line 19" in shown  # the started message was finished
            assert "second" not in shown  # the next message saw _draining at its start
        finally:
            await _stop_recv_only(terminal)


@pytest.mark.asyncio
@pytest.mark.usefixtures("tiny_slices")
async def test_recv_drops_message_after_respawn_without_prompt_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    terminal = Terminal("/bin/sh", backend=FakePtyBackend(), driver=ZshDriver())
    app = TerminalTestApp(terminal)
    async with app.run_test() as pilot:
        await pilot.pause()
        snapshots: list[int] = []
        monkeypatch.setattr(terminal, "_refresh_prompt_snapshot", lambda: snapshots.append(1))
        old_screen = terminal._screen
        recv_q = await _start_recv_only(terminal)
        try:
            recv_q.put_nowait(["stdout", LONG])
            await asyncio.sleep(0)  # first slice fed, recv yielded
            terminal._screen = TerminalPyteScreen(COLS, ROWS)
            terminal._stream = pyte.Stream(terminal._screen)
            recv_q.put_nowait(["stdout", "after"])
            for _ in range(50):
                if "after" in "\n".join(terminal._screen.display):
                    break
                await asyncio.sleep(0)
            assert "after" in "\n".join(terminal._screen.display)
            assert "line 00" in "\n".join(old_screen.display)
            assert "line 19" not in "\n".join(old_screen.display)
            assert "line" not in "\n".join(terminal._screen.display)  # the rest of the old message was dropped
            assert snapshots == [1]  # only "after" refreshed the snapshot, not the dropped message
        finally:
            await _stop_recv_only(terminal)
            _cancel_rebuild(terminal)


@pytest.mark.asyncio
@pytest.mark.usefixtures("tiny_slices")
async def test_recv_cancelled_during_slice_yield_ends_quietly(monkeypatch: pytest.MonkeyPatch) -> None:
    terminal = Terminal("/bin/sh", backend=FakePtyBackend(), driver=ZshDriver())
    app = TerminalTestApp(terminal)
    async with app.run_test() as pilot:
        await pilot.pause()
        pieces = _count_feeds(terminal, monkeypatch)
        recv_q = await _start_recv_only(terminal)
        task = terminal.recv_task_t
        assert task is not None
        recv_q.put_nowait(["stdout", LONG])
        await asyncio.sleep(0)  # first slice fed, recv suspended at the yield
        assert len(pieces) == 1
        task.cancel()
        await asyncio.wait([task])
        try:
            assert task.done()
            assert not task.cancelled()  # recv swallows the cancellation
            assert task.exception() is None
            assert len(pieces) == 1  # nothing more was fed
            assert terminal._rebuild_handle is not None  # the yield scheduled it; recv does not clear it
        finally:
            _cancel_rebuild(terminal)
