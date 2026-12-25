"""The shell protections work together with the sliced feed and the cached live rows."""

from __future__ import annotations

import asyncio
import contextlib

import pytest

from nova_navigator.terminal import terminal as terminal_module
from nova_navigator.terminal.shell_driver import BashDriver
from nova_navigator.terminal.terminal import Terminal
from tests.terminal.idle_queue import IdleQueue, wait_idle
from tests.terminal.test_terminal import FakePtyBackend, TerminalTestApp


async def _receive(terminal: Terminal, *messages: list[object]) -> None:
    """Let ``recv`` process *messages*, then stop it."""
    queue: IdleQueue[list[object]] = IdleQueue()
    for message in messages:
        queue.put_nowait(message)
    terminal.recv_queue = queue
    task = asyncio.create_task(terminal.recv())
    await wait_idle(queue)
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


def _screen_text(terminal: Terminal) -> str:
    return "\n".join(terminal._row_text(row).rstrip() for row in range(terminal._screen.lines))


@pytest.mark.asyncio
async def test_sliced_feed_removes_the_echo_of_private_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_FEED_SLICE", 4)
    monkeypatch.setattr(terminal_module, "_FEED_BUDGET_S", 0.0)  # a yield between all slices
    terminal = Terminal("/bin/bash", backend=FakePtyBackend(), driver=BashDriver())
    terminal._write_keys(BashDriver().put_back_sequence())
    echo = terminal._key_echoes[0]

    await _receive(terminal, ["stdout", f"before {echo}after"])

    assert _screen_text(terminal).strip() == "before after"


@pytest.mark.asyncio
async def test_startup_output_is_held_back_and_not_fed() -> None:
    terminal = Terminal("/bin/bash", backend=FakePtyBackend(), driver=BashDriver())
    terminal._draining = True
    terminal._startup_output = ""

    await _receive(terminal, ["stdout", "one "], ["stdout", "two"])

    assert terminal._startup_output == "one two"
    assert _screen_text(terminal).strip() == ""


@pytest.mark.asyncio
async def test_one_row_view_follows_the_cursor_across_incremental_rebuilds() -> None:
    terminal = Terminal("/bin/bash", backend=FakePtyBackend(), driver=BashDriver(), scrollback_lines=100)
    app = TerminalTestApp(terminal)
    terminal.styles.height = 1
    async with app.run_test(size=(40, 10)) as pilot:
        await pilot.pause()
        terminal._started = True
        terminal.send_queue = asyncio.Queue()
        terminal._resize_screen()
        assert terminal._one_row_view

        terminal._feed_stdout("first")
        terminal._rebuild_display()
        assert [line.plain.rstrip() for line in terminal._display.lines] == ["first"]

        terminal._feed_stdout("\r\nsecond")
        terminal._rebuild_display()
        assert [line.plain.rstrip() for line in terminal._display.lines] == ["first", "second"]
        assert terminal.virtual_size.height == 2


@pytest.mark.asyncio
async def test_no_message_is_lost_when_more_than_one_drain_is_queued() -> None:
    terminal = Terminal("/bin/bash", backend=FakePtyBackend(), driver=BashDriver())
    count = terminal_module._RECV_DRAIN_LIMIT * 2

    messages: list[list[object]] = [["stdout", f"{index};"] for index in range(count)]
    await _receive(terminal, *messages)

    assert "".join(_screen_text(terminal).split()) == "".join(f"{index};" for index in range(count))
