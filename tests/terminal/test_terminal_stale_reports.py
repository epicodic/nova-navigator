"""A prompt report the shell emitted before the user's input was sent never overrides that input.

A report can wait behind unfed output.  Each test queues the report, or leaves it unread, and then
sends input before the terminal gets to it; no test depends on how fast anything runs.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import pty
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path, PurePath
from typing import override

import pytest
from textual import events
from textual.message import Message

from nova_navigator.commands.errors import TerminalBusyError
from nova_navigator.terminal import terminal as terminal_module
from nova_navigator.terminal.pty_backend import LocalPtyBackend
from nova_navigator.terminal.shell_driver import RESTORE_SEQUENCE, ZshDriver
from nova_navigator.terminal.terminal import Terminal
from tests.terminal.idle_queue import IdleQueue, wait_idle
from tests.terminal.test_terminal import FakePtyBackend, TerminalTestApp
from tests.terminal.test_terminal_has_input import _real_shell, _wait_until, home

__all__ = ["home"]  # a fixture used by the tests below

_REPORT = "\x1b]7;panel=;file:///w\x07"
_PUT_BACK = ZshDriver().put_back_sequence()


class _CountingTerminal(Terminal):
    """A terminal that counts the path changes it posts, so a test can wait until all of them have arrived."""

    posted_changes = 0

    @override
    def post_message(self, message: Message) -> bool:
        self.posted_changes += isinstance(message, Terminal.PathChanged)
        return super().post_message(message)


class _Shell:
    """A started terminal whose shell output and prompt reports the test supplies."""

    def __init__(self, terminal: _CountingTerminal, backend: FakePtyBackend, app: TerminalTestApp) -> None:
        self.terminal = terminal
        self.backend = backend
        self.app = app
        self.changed: list[tuple[PurePath, object | None]] = []
        self.recv_queue: IdleQueue[list[object]] = IdleQueue()
        self.send_queue: IdleQueue[list[object]] = IdleQueue()

    def start(self) -> None:
        """Start the terminal on queues that tell when it has handled everything in them."""
        self.terminal.start()
        # ``recv`` and the send loop have not run yet, so they take these queues.
        self.terminal.recv_queue = self.recv_queue
        self.terminal.send_queue = self.send_queue

    def queue_report(self, cwd: str = "/w") -> None:
        assert self.terminal.recv_queue is not None
        self.terminal.recv_queue.put_nowait(["pre_cmd", cwd, True])

    def emit(self, text: str) -> None:
        """Output of the shell as the backend's reader delivers it."""
        assert self.terminal.recv_queue is not None
        self.backend._process_chunk(text.encode(), asyncio.get_running_loop(), self.terminal.recv_queue)

    async def type(self, text: str) -> None:
        for char in text:
            key = "enter" if char == "\r" else ("space" if char == " " else char)
            await self.terminal.on_key(events.Key(key, char))

    async def settle(self) -> None:
        """Wait until the queued messages, keys and path changes are handled."""
        await wait_idle(self.recv_queue, self.send_queue)
        await _wait_until(lambda: len(self.changed) == self.terminal.posted_changes, "the path changes")

    async def report(self, cwd: str = "/w") -> None:
        self.queue_report(cwd)
        await self.settle()

    def cds(self) -> list[bytes]:
        return [write for write in self.backend.writes if write.startswith(b" cd ")]


@contextlib.asynccontextmanager
async def _shell() -> AsyncIterator[_Shell]:
    """A shell that has reported its first prompt in ``/w``."""
    backend = FakePtyBackend()
    terminal = _CountingTerminal("/bin/zsh", backend=backend, driver=ZshDriver())
    shell: _Shell

    class _App(TerminalTestApp):
        def on_terminal_path_changed(self, message: Terminal.PathChanged) -> None:
            shell.changed.append((message.cwd, message.owner))

    app = _App(terminal)
    shell = _Shell(terminal, backend, app)
    async with app.run_test() as pilot:
        await pilot.pause()
        shell.start()
        await shell.settle()
        await shell.report()
        backend.writes.clear()
        try:
            yield shell
        finally:
            terminal.stop()


@pytest.mark.asyncio
async def test_no_cd_is_written_into_a_command_entered_after_the_report() -> None:
    async with _shell() as shell:
        await shell.type("seq\r")
        await shell.settle()
        shell.queue_report()
        await shell.type("cat\r")
        await shell.settle()
        shell.backend.writes.clear()

        shell.terminal.request_cd(PurePath("/other"))
        await shell.settle()

        assert shell.backend.writes == []


@pytest.mark.asyncio
async def test_a_pending_target_is_not_written_by_an_older_report() -> None:
    async with _shell() as shell:
        await shell.type("seq\r")
        await shell.settle()
        shell.terminal.request_cd(PurePath("/other"))
        shell.queue_report()
        await shell.type("cat\r")
        await shell.settle()

        assert shell.backend.writes == [b"seq\r"[i : i + 1] for i in range(4)] + [b"cat\r"[i : i + 1] for i in range(4)]

        await shell.report()

        assert shell.cds() == [b" cd $'/other'\n"]


@pytest.mark.asyncio
async def test_text_typed_after_the_report_counts_as_input() -> None:
    async with _shell() as shell:
        await shell.type("seq\r")
        await shell.settle()
        shell.queue_report()
        await shell.type("touch")
        shell.emit("$ touch")
        await shell.settle()

        assert shell.terminal.has_input()


@pytest.mark.asyncio
async def test_the_report_brings_the_terminal_back_to_the_prompt_for_typed_text() -> None:
    async with _shell() as shell:
        await shell.type("seq\r")
        await shell.settle()
        shell.queue_report()
        await shell.type("touch")
        await shell.settle()
        shell.backend.writes.clear()

        shell.terminal.request_cd(PurePath("/other"))

        assert shell.cds() == [b" cd $'/other'\n"]
        await shell.report("/other")
        assert shell.backend.writes[-1] == _PUT_BACK
        assert shell.terminal.has_input()


@pytest.mark.asyncio
async def test_run_command_is_busy_after_an_older_report() -> None:
    async with _shell() as shell:
        await shell.type("seq\r")
        await shell.settle()
        shell.queue_report()
        await shell.type("cat\r")
        await shell.settle()

        with pytest.raises(TerminalBusyError):
            await asyncio.wait_for(shell.terminal.run_command("make"), timeout=1)


@pytest.mark.asyncio
async def test_an_older_report_is_attributed_to_the_command_it_ends() -> None:
    async with _shell() as shell:
        shell.terminal.owner = "left"
        await shell.type("cd a\r")
        await shell.settle()
        shell.queue_report("/w/a")
        shell.terminal.owner = "right"
        await shell.type("cd b\r")
        await shell.settle()
        await shell.report("/w/a/b")

        assert shell.changed == [(PurePath("/w/a"), "left"), (PurePath("/w/a/b"), "right")]


@pytest.mark.asyncio
async def test_the_next_report_returns_to_an_empty_prompt() -> None:
    async with _shell() as shell:
        await shell.type("seq\r")
        await shell.settle()
        shell.queue_report()
        await shell.type("true\r")
        await shell.settle()
        await shell.report()

        assert not shell.terminal.has_input()
        shell.terminal.request_cd(PurePath("/other"))
        assert shell.cds() == [b" cd $'/other'\n"]


@pytest.mark.asyncio
async def test_a_report_of_an_enter_on_an_empty_line_is_followed_by_the_next() -> None:
    async with _shell() as shell:
        await shell.type("\r")
        await shell.settle()
        shell.queue_report()
        await shell.type("\r")
        await shell.settle()
        await shell.report()

        shell.terminal.request_cd(PurePath("/other"))
        assert shell.cds() == [b" cd $'/other'\n"]


@pytest.mark.asyncio
async def test_run_command_is_not_completed_by_a_report_older_than_its_line(monkeypatch: pytest.MonkeyPatch) -> None:
    async with _shell() as shell:
        # ``recv`` yields after the output in front of the report, and run_command runs at that yield.
        monkeypatch.setattr(terminal_module, "_FEED_BUDGET_S", 0.0)
        shell.emit("output")
        await asyncio.sleep(0)
        shell.queue_report()
        task = asyncio.create_task(shell.terminal.run_command("make"))
        await shell.settle()

        assert not task.done()

        await shell.report()

        await asyncio.wait_for(asyncio.shield(task), timeout=60)


@pytest.mark.asyncio
async def test_run_command_on_an_empty_line_leaves_the_line_counting_as_empty() -> None:
    async with _shell() as shell:
        task = asyncio.create_task(shell.terminal.run_command("make"))
        await shell.settle()
        await shell.report()

        await asyncio.wait_for(asyncio.shield(task), timeout=60)
        assert not shell.terminal.has_input()


@pytest.mark.asyncio
async def test_run_command_ends_without_a_restore_into_the_next_program() -> None:
    async with _shell() as shell:
        task = asyncio.create_task(shell.terminal.run_command("make"))
        await shell.settle()
        shell.queue_report()
        await shell.type("cat\r")
        await shell.settle()

        await asyncio.wait_for(asyncio.shield(task), timeout=60)
        assert _PUT_BACK not in shell.backend.writes

        await shell.report()

        assert shell.backend.writes[-1] == _PUT_BACK


@pytest.mark.asyncio
async def test_a_hidden_cd_ended_by_an_older_report_writes_nothing_into_the_next_program() -> None:
    async with _shell() as shell:
        shell.terminal.request_cd(PurePath("/other"))
        assert shell.terminal._nav_future is not None
        shell.queue_report("/other")
        await shell.type("cat\r")
        await shell.settle()

        assert shell.terminal._nav_future.done()
        assert _PUT_BACK not in shell.backend.writes
        assert RESTORE_SEQUENCE not in shell.backend.writes
        assert len(shell.cds()) == 1
        assert shell.changed == []
        assert shell.terminal._nav_watchdog is None

        await shell.report("/other")

        assert shell.backend.writes[-1] == _PUT_BACK
        assert not shell.terminal._nav_busy


@pytest.mark.asyncio
async def test_the_watchdog_writes_nothing_while_the_report_waits_behind_user_input() -> None:
    async with _shell() as shell:
        shell.terminal.request_cd(PurePath("/other"))
        shell.queue_report("/other")
        await shell.type("cat\r")
        shell.backend.writes.clear()

        # The watchdog fires before the terminal has got to the report.
        shell.terminal._on_nav_timeout()

        assert shell.backend.writes == []
        await shell.settle()
        assert not shell.terminal._nav_busy


@pytest.mark.asyncio
async def test_pasted_and_sent_text_count_as_newer_input() -> None:
    async with _shell() as shell:
        await shell.type("seq\r")
        await shell.settle()
        shell.queue_report()
        await shell.terminal._paste_text("cat\r")
        await shell.settle()
        assert not shell.terminal._at_prompt

        await shell.report()
        shell.queue_report()
        await shell.terminal.send("cat\r")
        await shell.settle()
        assert not shell.terminal._at_prompt


@pytest.mark.asyncio
async def test_a_report_split_across_reads_stays_older_than_input_sent_in_between() -> None:
    async with _shell() as shell:
        await shell.type("seq\r")
        await shell.settle()
        shell.emit(_REPORT[:6])
        await shell.type("cat\r")
        await shell.settle()
        shell.emit(_REPORT[6:])
        await shell.settle()

        assert not shell.terminal._at_prompt


@pytest.mark.asyncio
async def test_a_report_still_unread_in_the_pty_stays_older_than_the_input() -> None:
    master, slave = pty.openpty()
    backend = LocalPtyBackend()
    backend._p_out = os.fdopen(master, "w+b", 0)
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[list[object]] = asyncio.Queue()
    try:
        backend.attach_readers(loop, queue)
        os.write(slave, _REPORT.encode())

        backend.post_after_output(loop, queue, ["marker"])
        await _wait_until(lambda: queue.qsize() >= 2, "the report and the marker")

        assert [queue.get_nowait()[0] for _ in range(queue.qsize())] == ["pre_cmd", "marker"]
    finally:
        backend.detach_readers()
        backend._p_out.close()
        os.close(slave)


async def _type_keys(terminal: Terminal, text: str) -> None:
    for char in text:
        key = {"\r": "enter", " ": "space", "\x04": "ctrl+d"}.get(char, char)
        await terminal.on_key(events.Key(key, char))


@contextlib.asynccontextmanager
async def _report_held_back(home: Path, shell: str) -> AsyncIterator[tuple[Terminal, Callable[[], Awaitable[None]]]]:
    """A real shell that has ended a command whose report waits until ``recv`` is resumed."""
    async with _real_shell(home, shell, 20) as (terminal, _pilot):
        assert terminal.recv_task_t is not None
        assert terminal.recv_queue is not None
        terminal.recv_task_t.cancel()
        await terminal.recv_task_t
        queue = terminal.recv_queue
        await _type_keys(terminal, "true\r")
        queued: list[list[object]] = []

        def report_read() -> bool:
            while not queue.empty():
                queued.append(queue.get_nowait())
            return any(message[0] == "pre_cmd" for message in queued)

        await _wait_until(report_read, "the report of the command")
        for message in queued:
            queue.put_nowait(message)

        async def resume() -> None:
            terminal.recv_task_t = asyncio.create_task(terminal.recv())
            await _wait_until(lambda: queue.empty() and not terminal._unreached_input, "the queued output")
            await asyncio.sleep(0.3)

        yield terminal, resume


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_program_started_after_the_report_gets_nothing_from_a_cd(home: Path, shell: str) -> None:
    async with _report_held_back(home, shell) as (terminal, resume):
        await _type_keys(terminal, "cat > capture\r")
        await resume()

        terminal.request_cd(home / "sub")
        await asyncio.sleep(0.3)
        await _type_keys(terminal, "line\r\x04")

        await _wait_until(lambda: terminal.cwd == home / "sub", "the cd after the program ended")
        assert (home / "capture").read_text() == "line\n"


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_line_typed_after_the_report_survives_a_cd(home: Path, shell: str) -> None:
    async with _report_held_back(home, shell) as (terminal, resume):
        await _type_keys(terminal, "touch EXECUTED")
        await resume()

        assert terminal.has_input()
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        await asyncio.sleep(0.3)
        assert list(home.rglob("EXECUTED*")) == []

        await _type_keys(terminal, "\r")
        await _wait_until((home / "sub" / "EXECUTED").exists, "the typed line")


@pytest.mark.asyncio
async def test_a_reader_call_after_the_pending_output_was_read_returns_at_once() -> None:
    master, slave = pty.openpty()
    backend = LocalPtyBackend()
    backend._p_out = os.fdopen(master, "w+b", 0)
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[list[object]] = asyncio.Queue()
    try:
        backend.attach_readers(loop, queue)
        assert backend._on_readable is not None

        # A blocking read of the empty PTY would never return.
        assert not backend._on_readable()
    finally:
        backend.detach_readers()
        backend._p_out.close()
        os.close(slave)
