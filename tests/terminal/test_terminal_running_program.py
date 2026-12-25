"""Hidden terminal writes (``cd``, stash, restore, command lines) never reach a program the user started.

The programs under test create a file when they start, so a test waits for that and not for a time.
What the terminal writes into ``cat`` ends up in the file, in front of the end of input the test sends.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import shlex
import signal
import sys
from collections.abc import AsyncIterator, Callable
from pathlib import Path, PurePath

import pytest
import pytest_asyncio

from nova_navigator.commands import TerminalBusyError
from nova_navigator.terminal import process_state
from nova_navigator.terminal import terminal as terminal_module
from nova_navigator.terminal.pty_backend import LocalPtyBackend
from nova_navigator.terminal.shell_driver import ZshDriver
from nova_navigator.terminal.terminal import Terminal
from tests.terminal.test_terminal import FakePtyBackend, TerminalTestApp, _start_recv_only, _stop_recv_only
from tests.terminal.test_terminal_has_input import _add_to_history, _real_shell, _send, _wait_until, home
from tests.terminal.test_terminal_hidden_writes import _buffer, _editing_shell

__all__ = ["home"]  # a fixture used by the tests below

_UP = "\x1b[A"
_CTRL_D = "\x04"
_CTRL_O = "\x0f"
_CTRL_T = "\x14"
_CTRL_V = "\x16"
_ALT_A = "\x1ba"
_SET_ASIDE = ZshDriver().set_aside_sequence()
_PUT_BACK = ZshDriver().put_back_sequence()


async def _processed(terminal: Terminal) -> None:
    """Return once the terminal has handled everything the shell has written so far."""
    assert terminal.recv_queue is not None
    loop = asyncio.get_running_loop()
    terminal._backend.post_after_output(loop, terminal.recv_queue, ["handled"])
    await asyncio.sleep(0)
    await _wait_until(terminal.recv_queue.empty, "the output to be handled")


async def _assert_program_got_nothing(terminal: Terminal, home: Path) -> None:
    """End the input of ``cat > f``; then the panel change requested before must come through."""
    await terminal.send(_CTRL_D)
    await _wait_until(lambda: terminal.cwd == home / "sub", "the cd")
    assert (home / "f").read_bytes() == b""


async def _change_directory_while_cat_runs(terminal: Terminal, home: Path) -> None:
    await _wait_until((home / "f").exists, "cat to start")
    await _processed(terminal)
    terminal.request_cd(home / "sub")
    await _assert_program_got_nothing(terminal, home)


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_cd_is_not_written_into_a_program_started_with_ctrl_o(home: Path, shell: str) -> None:
    async with _real_shell(home, shell, 20) as (terminal, _pilot):
        await _add_to_history(terminal, shell, "cat > f")
        await _send(terminal, _UP, _CTRL_O)
        await _change_directory_while_cat_runs(terminal, home)


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_cd_is_not_written_into_a_program_started_with_a_bound_accept_line(home: Path, shell: str) -> None:
    bind = {"bash": """PS1='pp$ '; bind '"\\C-t": accept-line'""", "zsh": "PS1='pp$ '; bindkey -e; bindkey '^T' accept-line"}
    async with _real_shell(home, shell, 20, bind[shell], zsh_keys="") as (terminal, _pilot):
        await _send(terminal, "cat > f", _CTRL_T)
        await _change_directory_while_cat_runs(terminal, home)


@pytest.mark.asyncio
async def test_cd_is_not_written_into_a_program_started_with_accept_and_hold(home: Path) -> None:
    async with _real_shell(home, "zsh", 20) as (terminal, _pilot):
        await _send(terminal, "cat > f", _ALT_A)
        await _change_directory_while_cat_runs(terminal, home)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("shell", "line"),
    [("bash", ': >started; read -n5 x; printf %s "$x" >f'), ("zsh", ': >started; read -k5 x; print -rn -- "$x" >f')],
    ids=["bash", "zsh"],
)
async def test_cd_is_not_written_into_a_raw_mode_builtin(home: Path, shell: str, line: str) -> None:
    async with _real_shell(home, shell, 20) as (terminal, _pilot):
        await _add_to_history(terminal, shell, line)
        await _send(terminal, _UP, _CTRL_O)
        await _wait_until((home / "started").exists, "the builtin to start")
        await _processed(terminal)
        terminal.request_cd(home / "sub")
        await terminal.send("hello")
        await _wait_until(lambda: terminal.cwd == home / "sub", "the cd")
        assert (home / "f").read_text() == "hello"


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_users_ps0_and_preexec_still_run(home: Path, shell: str) -> None:
    hooks = {"bash": "PS1='pp$ '; PS0='$(: >\"$HOME/users-hook\")'", "zsh": "PS1='pp$ '; preexec() { : >\"$HOME/users-hook\" }"}
    async with _real_shell(home, shell, 20, hooks[shell]) as (terminal, _pilot):
        await asyncio.wait_for(terminal.run_command("true"), timeout=5)
        assert (home / "users-hook").exists()


# Runs until the test creates "go"; what is sent meanwhile waits in the terminal for the next command.
_WAIT_FOR_GO = "until test -e go; do sleep 0.05; done\r"


async def _type_ahead_cat(terminal: Terminal) -> None:
    await terminal.send(_WAIT_FOR_GO)
    await terminal.send("cat > f\r")


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh", "sh"])
async def test_typed_ahead_program_receives_no_cd(home: Path, shell: str) -> None:
    async with _real_shell(home, shell, 20) as (terminal, _pilot):
        await _type_ahead_cat(terminal)
        (home / "go").touch()
        await _change_directory_while_cat_runs(terminal, home)


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh", "sh"])
async def test_typed_ahead_program_receives_no_cd_requested_while_the_first_command_runs(home: Path, shell: str) -> None:
    async with _real_shell(home, shell, 20) as (terminal, _pilot):
        await _type_ahead_cat(terminal)
        terminal.request_cd(home / "sub")
        (home / "go").touch()
        await _wait_until((home / "f").exists, "cat to start")
        await _processed(terminal)
        await _assert_program_got_nothing(terminal, home)


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh", "sh"])
async def test_typed_ahead_program_receives_no_run_command_line(home: Path, shell: str) -> None:
    async with _real_shell(home, shell, 20) as (terminal, _pilot):
        await _type_ahead_cat(terminal)
        (home / "go").touch()
        await _wait_until((home / "f").exists, "cat to start")
        await _processed(terminal)
        with pytest.raises(TerminalBusyError):
            await asyncio.wait_for(terminal.run_command("echo INJECTED"), timeout=5)
        terminal.request_cd(home / "sub")
        await _assert_program_got_nothing(terminal, home)


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_shell_follows_again_after_the_typed_ahead_program_ends_and_keeps_typed_text(home: Path, shell: str) -> None:
    async with _editing_shell(home, shell, "emacs") as terminal:
        await _type_ahead_cat(terminal)
        terminal.request_cd(home / "sub")
        (home / "go").touch()
        await _wait_until((home / "f").exists, "cat to start")
        await terminal.send(_CTRL_D)
        # Typed before the shell is back at its prompt.
        await terminal.send("touch EXECUTED")
        await _wait_until(lambda: terminal.cwd == home / "sub", "the cd")
        assert await _buffer(terminal, home) == "touch EXECUTED"
        assert (home / "f").read_bytes() == b""
        assert list(home.rglob("EXECUTED")) == []


@pytest.mark.asyncio
async def test_zsh_without_zle_does_not_hang_navigation(home: Path) -> None:
    async with _real_shell(home, "zsh", 20, "PS1='pp$ '; unsetopt zle", zsh_keys="") as (terminal, _pilot):
        for target in (home / "sub", home, home / "sub"):
            terminal.request_cd(target)
            await _wait_until(lambda target=target: terminal.cwd == target, "the cd")


# The prompt is not drawn, and the line editor does not read, while the file "hold" exists.
_HELD_PROMPT = {
    "bash": """PS1='$(while test -e "$HOME/hold"; do sleep 0.02; done)pp$ '""",
    "zsh": """setopt prompt_subst; PS1='$(while test -e "$HOME/hold"; do sleep 0.02; done)pp$ '""",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_slow_prompt_still_follows(home: Path, shell: str) -> None:
    async with _editing_shell(home, shell, "emacs", _HELD_PROMPT[shell]) as terminal:
        for target in (home / "sub", home, home / "sub"):
            # The prompt of the cd before is drawn, so it is not the one that "hold" holds back.
            assert await _buffer(terminal, home) == ""
            (home / "hold").touch()
            # The report comes before the prompt, so the shell is now drawing it.
            await asyncio.wait_for(terminal.run_command("true"), timeout=5)
            terminal.request_cd(target)
            await asyncio.sleep(0.3)
            assert terminal.cwd != target
            (home / "hold").unlink()
            await _wait_until(lambda target=target: terminal.cwd == target, "the cd")
        assert await _buffer(terminal, home) == ""


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_slow_prompt_follows_after_keys_typed_ahead(home: Path, shell: str) -> None:
    # zsh takes a line that was queued while it drew the prompt without leaving canonical mode, and
    # changes the mode only when nothing is queued any more.
    async with _editing_shell(home, shell, "emacs", _HELD_PROMPT[shell]) as terminal:
        (home / "hold").touch()
        await asyncio.wait_for(terminal.run_command("true"), timeout=5)
        await terminal.send("\r")
        await terminal.send("touch EXECUTED")
        terminal.request_cd(home / "sub")
        await asyncio.sleep(0.3)
        (home / "hold").unlink()
        await _wait_until(lambda: terminal.cwd == home / "sub", "the cd")
        assert await _buffer(terminal, home) == "touch EXECUTED"
        assert list(home.rglob("EXECUTED")) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_text_typed_during_a_slow_prompt_follows_the_restored_text(home: Path, shell: str) -> None:
    async with _editing_shell(home, shell, "emacs", _HELD_PROMPT[shell]) as terminal:
        await _send(terminal, "touch ")
        (home / "hold").touch()
        # The cd is written at the drawn prompt; the prompt after it is held back.
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        sending = asyncio.ensure_future(terminal.send("EXECUTED"))
        await asyncio.sleep(0.3)
        (home / "hold").unlink()
        await asyncio.wait_for(sending, timeout=10)
        assert await _buffer(terminal, home) == "touch EXECUTED"


async def _comes_back_with_the_next_folder_change(terminal: Terminal, home: Path) -> None:
    """The interrupt made the terminal driver discard the restore keys; the shell still has the line."""
    await asyncio.wait_for(terminal.set_terminal_directory(home), timeout=10)
    assert await _buffer(terminal, home) == "touch "


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_ctrl_c_reaches_a_slow_prompt_and_the_line_is_kept(home: Path, shell: str) -> None:
    async with _editing_shell(home, shell, "emacs", _HELD_PROMPT[shell]) as terminal:
        await _send(terminal, "touch ")
        (home / "hold").touch()
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        await asyncio.wait_for(terminal.send("\x03"), timeout=1)
        (home / "hold").unlink()
        await asyncio.sleep(0.5)
        await _comes_back_with_the_next_folder_change(terminal, home)


# ---------------------------------------------------------------------------
# The check of the local PTY
# ---------------------------------------------------------------------------


@contextlib.asynccontextmanager
async def _local_backend() -> AsyncIterator[tuple[LocalPtyBackend, Callable[[], int]]]:
    """A running ``sh`` behind a ``LocalPtyBackend``; also yields a count of the open file descriptors."""
    backend = LocalPtyBackend()
    backend.open("/bin/sh", 24, 80)
    queue: asyncio.Queue[list[object]] = asyncio.Queue()
    backend.attach_readers(asyncio.get_running_loop(), queue)
    pid = backend._pid
    try:
        yield backend, lambda: len(os.listdir("/proc/self/fd"))
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
        backend.teardown()


@pytest.mark.asyncio
async def test_hidden_write_ready_needs_an_empty_input_queue_and_leaks_nothing(home: Path) -> None:
    async with _local_backend() as (backend, open_files):
        await _wait_until(lambda: backend.hidden_write_ready(line_editor=False), "the shell to read")
        before = open_files()
        for _ in range(50):
            assert backend.hidden_write_ready(line_editor=False)
        assert open_files() == before

        # A builtin loop keeps the shell in the foreground; the line after it is not read.
        backend.write(b": >busy; while :; do :; done\n")
        await _wait_until((home / "busy").exists, "the loop")
        assert backend._nothing_unread()
        # What was just written is still on its way to the shell's input; it counts all the same.
        for _ in range(20):
            backend.write(b"unread\n")
            assert not backend._nothing_unread()


@pytest.mark.asyncio
@pytest.mark.parametrize(("mode", "line_editor"), [("icanon", False), ("-icanon", True)], ids=["canonical", "raw"])
async def test_hidden_write_ready_refuses_a_shell_that_still_runs(home: Path, mode: str, line_editor: bool) -> None:
    # As a shell that has taken a line and not yet started what it says: nothing unread, in the foreground,
    # the terminal still as it was and no report.
    async with _local_backend() as (backend, _open_files):
        await _wait_until(lambda: backend.hidden_write_ready(line_editor=False), "the shell to read")
        backend.write(f"stty {mode}; : >busy; while :; do :; done\n".encode())
        await _wait_until((home / "busy").exists, "the loop")
        for _ in range(10):
            assert not backend.hidden_write_ready(line_editor=line_editor)
            await asyncio.sleep(0.01)


@pytest.mark.asyncio
@pytest.mark.usefixtures("home")
async def test_hidden_write_ready_refuses_while_a_program_is_in_the_foreground() -> None:
    async with _local_backend() as (backend, _open_files):
        await _wait_until(lambda: backend.hidden_write_ready(line_editor=False), "the shell to read")
        backend.write(b"sleep 30\n")
        await _wait_until(lambda: not backend.hidden_write_ready(line_editor=False), "sleep to take the terminal")


@pytest.mark.asyncio
@pytest.mark.usefixtures("home")
async def test_hidden_write_ready_is_false_for_an_ended_shell_and_after_teardown() -> None:
    async with _local_backend() as (backend, _open_files):
        await _wait_until(lambda: backend.hidden_write_ready(line_editor=False), "the shell to read")
        os.kill(backend._pid, signal.SIGKILL)
        await _wait_until(lambda: not backend.hidden_write_ready(line_editor=False), "the shell to end")
        backend.teardown()
        assert not backend.hidden_write_ready(line_editor=False)
        assert not backend.hidden_write_ready(line_editor=False, report_overdue=True)


# ---------------------------------------------------------------------------
# Reports and waiting writes, without a shell
# ---------------------------------------------------------------------------


class _SwitchedBackend(FakePtyBackend):
    """A shell whose readiness the test switches."""

    def __init__(self) -> None:
        super().__init__()
        self.ready = True

    def hidden_write_ready(self, *, line_editor: bool, report_overdue: bool = False) -> bool:
        return self.ready

    def cds(self) -> list[bytes]:
        return [write for write in self.writes if write.startswith(b" cd ")]


class _Shell:
    """A started terminal whose shell is at its prompt, fed with reports through the backend."""

    def __init__(self, terminal: Terminal, backend: _SwitchedBackend) -> None:
        self.terminal = terminal
        self.backend = backend

    async def output(self, data: bytes) -> None:
        """Let the shell write *data* and wait until the terminal has handled it."""
        assert self.terminal.recv_queue is not None
        self.backend._process_chunk(data, asyncio.get_running_loop(), self.terminal.recv_queue)
        await self.settle()

    async def report(self, cwd: str = "/start") -> None:
        await self.output(f"\033]7;panel=pid=1;file://{cwd}\007".encode())

    async def settle(self) -> None:
        assert self.terminal.recv_queue is not None
        await asyncio.sleep(0)
        await _wait_until(self.terminal.recv_queue.empty, "the output to be handled")
        await asyncio.sleep(0)


@pytest_asyncio.fixture
async def shell() -> AsyncIterator[_Shell]:
    backend = _SwitchedBackend()
    terminal = Terminal("/usr/bin/zsh", backend=backend)
    async with TerminalTestApp(terminal).run_test() as pilot:
        await pilot.pause()
        terminal._started = True
        await _start_recv_only(terminal)
        fake = _Shell(terminal, backend)
        await fake.report()
        backend.writes.clear()
        try:
            yield fake
        finally:
            terminal._reset_shell_state()
            await _stop_recv_only(terminal)


@pytest.mark.asyncio
async def test_start_report_leaves_the_prompt(shell: _Shell) -> None:
    shell.terminal.owner = "left"

    await shell.output(b"\033]7;panel=busy;\007")
    shell.terminal.request_cd(PurePath("/other"))

    assert shell.backend.writes == []
    assert shell.terminal._command_owner == "left"

    await shell.report()

    assert any(write.startswith(b" cd ") for write in shell.backend.writes)


async def _retries() -> None:
    """Long enough for a waiting write to have been tried again several times."""
    await asyncio.sleep(0.5)


@pytest.mark.asyncio
async def test_a_cd_waits_until_the_shell_is_ready(shell: _Shell) -> None:
    shell.backend.ready = False

    shell.terminal.request_cd(PurePath("/other"))
    await _retries()
    assert shell.backend.writes == []

    shell.backend.ready = True
    await _wait_until(lambda: bool(shell.backend.cds()), "the cd")
    await _retries()
    assert len(shell.backend.cds()) == 1


@pytest.mark.asyncio
async def test_a_waiting_cd_is_not_written_after_a_command_started(shell: _Shell) -> None:
    shell.backend.ready = False
    shell.terminal.request_cd(PurePath("/other"))

    await shell.output(b"\033]7;panel=busy;\007")
    shell.backend.ready = True
    await _retries()
    assert shell.backend.writes == []

    await shell.report()
    await _wait_until(lambda: bool(shell.backend.cds()), "the cd")


@pytest.mark.asyncio
async def test_a_report_while_a_cd_waits_is_a_command_of_the_user(shell: _Shell) -> None:
    shell.backend.ready = False
    shell.terminal.request_cd(PurePath("/other"))

    await shell.report("/typed")
    await _retries()
    shell.backend.ready = True
    await _wait_until(lambda: bool(shell.backend.cds()), "the cd")

    assert shell.terminal.cwd == PurePath("/typed")
    assert len(shell.backend.cds()) == 1


@pytest.mark.asyncio
async def test_run_command_waits_for_the_shell(shell: _Shell) -> None:
    shell.backend.ready = False
    running = asyncio.ensure_future(shell.terminal.run_command("make"))
    await asyncio.sleep(0.1)
    assert shell.backend.writes == []

    shell.backend.ready = True
    await _wait_until(lambda: b"make\n" in shell.backend.writes, "the command line")
    await shell.report()
    await asyncio.wait_for(running, timeout=5)


@pytest.mark.asyncio
async def test_run_command_reports_a_busy_terminal_when_the_shell_stays_unready(shell: _Shell, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_RUN_COMMAND_WAIT", 0.1)
    shell.backend.ready = False

    with pytest.raises(TerminalBusyError, match="the shell is not at its prompt yet"):
        await asyncio.wait_for(shell.terminal.run_command("make"), timeout=5)

    assert shell.backend.writes == []


async def _leave_a_restore_waiting(shell: _Shell) -> None:
    shell.terminal.request_cd(PurePath("/other"))
    shell.backend.ready = False
    # Ctrl+O typed while the cd runs may have entered a line.
    await shell.terminal.send(_CTRL_O)
    await shell.report("/other")
    assert _PUT_BACK not in shell.backend.writes
    assert _SET_ASIDE in shell.backend.writes
    shell.backend.writes.clear()


@pytest.mark.asyncio
async def test_the_restore_is_written_at_the_report_ahead_of_later_input(shell: _Shell) -> None:
    await shell.terminal.send("l")
    shell.terminal.request_cd(PurePath("/other"))
    # A slow prompt or hook: the shell does not read its line yet.
    shell.backend.ready = False
    shell.backend.writes.clear()

    await shell.report("/other")
    await shell.terminal.send("s\r")

    assert shell.backend.writes == [_PUT_BACK, b"s\r"]


@pytest.mark.asyncio
@pytest.mark.parametrize("reason", ["entered", "command-started"])
async def test_a_restore_that_could_reach_a_program_waits_and_input_does_not(shell: _Shell, reason: str) -> None:
    await shell.terminal.send("l")
    shell.terminal.request_cd(PurePath("/other"))
    shell.backend.ready = False
    shell.backend.writes.clear()
    if reason == "entered":
        # Entered while the cd ran; the shell may have taken it without having reported that it starts.
        await shell.terminal.send("cat\r")
        shell.terminal._unreached_input.clear()
        shell.backend.writes.clear()

    if reason == "command-started":
        assert shell.terminal.recv_queue is not None
        report = b"\033]7;panel=pid=1;file:///other\007\033]7;panel=busy;\007"
        shell.backend._process_chunk(report, asyncio.get_running_loop(), shell.terminal.recv_queue)
        await shell.settle()
    else:
        await shell.report("/other")
    await shell.terminal.send("y\r")
    await _retries()
    assert shell.backend.writes == [b"y\r"]

    shell.backend.ready = True
    await shell.report("/other")
    await _wait_until(lambda: _PUT_BACK in shell.backend.writes, "the restore")
    await _retries()
    assert shell.backend.writes.count(_PUT_BACK) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "typed",
    [
        ("\r",),
        ("\n",),
        ("\x0f",),
        ("cat\rmore",),
        ("\x1ba",),
        ("\x1b", "a"),
        ("\x1b", "#"),
        ("\x1b", "k", "v"),
        ("\x1b", "k", "k", "#"),
        ("\x18", "\x05"),
        ("\x1b[200~PP\x1b[201~\r",),
    ],
    ids=["enter", "ctrl-j", "ctrl-o", "unbracketed-paste", "alt-a", "escape-a", "escape-hash", "escape-k-v", "escape-k-k-hash", "ctrl-x-ctrl-e", "paste-then-enter"],
)
async def test_input_that_may_enter_a_line_delays_the_restore(shell: _Shell, typed: tuple[str, ...]) -> None:
    await shell.terminal.send("l")
    shell.terminal.request_cd(PurePath("/other"))
    shell.backend.ready = False
    for data in typed:
        await shell.terminal.send(data)
    shell.terminal._unreached_input.clear()
    shell.backend.writes.clear()

    await shell.report("/other")
    await _retries()

    assert _PUT_BACK not in shell.backend.writes


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "typed",
    [
        ("\x1bOA",),
        ("\x1b[5~",),
        ("\x1b",),
        ("\x1b", "\x1bOD"),
        ("\x18", "\x18"),
        ("\x05",),
        ("a", "\x1b[1;5D"),
        ("\x03",),
        ("\x1b[200~a\rb\x1b[201~",),
        ("v", "#"),
        ("\x1bOA", "v"),
    ],
    ids=["up", "page-up", "escape", "escape-left", "ctrl-x-ctrl-x", "ctrl-e", "ctrl-left", "ctrl-c", "paste-of-lines", "v-hash", "up-v"],
)
async def test_input_that_enters_no_line_does_not_delay_the_restore(shell: _Shell, typed: tuple[str, ...]) -> None:
    await shell.terminal.send("l")
    shell.terminal.request_cd(PurePath("/other"))
    shell.backend.ready = False
    for data in typed:
        await shell.terminal.send(data)
    shell.backend.writes.clear()

    await shell.report("/other")

    assert shell.backend.writes == [_PUT_BACK]


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["\x03", "\x1a", "\x1c"], ids=["ctrl-c", "ctrl-z", "ctrl-backslash"])
async def test_an_interrupt_does_not_wait_and_the_line_still_comes_back(shell: _Shell, key: str) -> None:
    await shell.terminal.send("l")
    await _leave_a_restore_waiting(shell)

    await asyncio.wait_for(shell.terminal.send(key), timeout=1)
    assert shell.backend.writes == [key.encode()]

    # No new prompt need follow an interrupt.
    shell.backend.ready = True
    await _wait_until(lambda: _PUT_BACK in shell.backend.writes, "the restore")
    assert shell.backend.writes == [key.encode(), _PUT_BACK]


@pytest.mark.asyncio
async def test_enter_ends_the_wait_for_a_cd_that_brings_no_report(shell: _Shell, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_NAV_WATCHDOG_TIMEOUT", 0.05)
    changing = asyncio.ensure_future(shell.terminal.set_terminal_directory(PurePath("/other")))
    await _wait_until(lambda: bool(shell.backend.cds()), "the cd")
    shell.backend.ready = False
    await _retries()
    shell.backend.writes.clear()

    await asyncio.wait_for(shell.terminal.send("\r"), timeout=2)

    assert await asyncio.wait_for(changing, timeout=1) == PurePath("/start")
    assert shell.backend.writes == [b"\r"]


@pytest.mark.asyncio
async def test_the_watchdog_writes_nothing_while_the_shell_is_not_ready(shell: _Shell, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_NAV_WATCHDOG_TIMEOUT", 0.05)
    shell.terminal.request_cd(PurePath("/other"))
    shell.backend.writes.clear()
    shell.backend.ready = False

    await _retries()
    assert shell.backend.writes == []

    shell.backend.ready = True
    await _wait_until(lambda: not shell.terminal._nav_busy, "the watchdog to give up")


@pytest.mark.asyncio
async def test_nothing_is_written_after_the_shell_state_was_reset(shell: _Shell) -> None:
    shell.backend.ready = False
    shell.terminal.request_cd(PurePath("/other"))

    shell.terminal._reset_shell_state()
    shell.backend.ready = True
    await _retries()

    assert shell.backend.writes == []


# ---------------------------------------------------------------------------
# A shell that is not the process on the terminal's PTY
# ---------------------------------------------------------------------------

# The rc file hands the terminal to ``script``, which runs a second shell on a PTY of its own.
_THROUGH_SCRIPT = """if [ -z "$NN_INNER" ]; then export NN_INNER=1 SHELL=/bin/sh; exec script -qfc {shell} /dev/null; fi
PS1='pp$ '"""


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_shell_behind_another_pty_follows_and_protects_its_programs(home: Path, shell: str) -> None:
    async with _real_shell(home, shell, 20, _THROUGH_SCRIPT.format(shell=shell)) as (terminal, _pilot):
        for target in (home / "sub", home):
            terminal.request_cd(target)
            await _wait_until(lambda target=target: terminal.cwd == target, "the cd")
        await asyncio.wait_for(terminal.run_command("true"), timeout=5)
        await _wait_until(lambda: not terminal._restore_due, "the restore")
        await _type_ahead_cat(terminal)
        (home / "go").touch()
        await _wait_until((home / "f").exists, "cat to start")
        await _processed(terminal)
        with pytest.raises(TerminalBusyError):
            await asyncio.wait_for(terminal.run_command("echo INJECTED"), timeout=5)
        terminal.request_cd(home / "sub")
        await _assert_program_got_nothing(terminal, home)


@pytest.mark.asyncio
@pytest.mark.usefixtures("home")
async def test_a_reported_pid_of_another_process_does_not_decide() -> None:
    # A shell in a container reports a process ID of its own namespace, which may name any process here.
    async with _local_backend() as (backend, _open_files):
        await _wait_until(lambda: backend.hidden_write_ready(line_editor=False), "the shell to read")
        queue: asyncio.Queue[list[object]] = asyncio.Queue()
        for pid in (os.getpid(), 1, 2**30):
            backend._process_chunk(f"\033]7;panel=pid={pid};file:///\007".encode(), asyncio.get_running_loop(), queue)
            assert backend.hidden_write_ready(line_editor=False), pid
            backend._process_chunk(b"\033]7;panel=busy;\007", asyncio.get_running_loop(), queue)
            assert not backend.hidden_write_ready(line_editor=False), pid


# ---------------------------------------------------------------------------
# Programs that a line editor widget starts
# ---------------------------------------------------------------------------

# A widget on Ctrl+T that captures the output of a program reading the terminal, as fzf's widgets do.
# The line editor's terminal mode stays, so the program takes one key, without Enter.
_PICKER = """sh -c ': >started; exec head -c1 </dev/tty >f'"""
_WIDGETS = {
    "bash": f"""PS1='pp$ '; _w() {{ local x; x=$({_PICKER}); }}; bind -x '"\\C-t": _w'""",
    "zsh": f"""PS1='pp$ '; bindkey -e; _w() {{ local x; x=$({_PICKER}); }}; zle -N _w; bindkey '^T' _w""",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_widget_program_with_captured_output_receives_nothing(home: Path, shell: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_NAV_WATCHDOG_TIMEOUT", 0.2)
    async with _real_shell(home, shell, 20, _WIDGETS[shell], zsh_keys="") as (terminal, _pilot):
        await _send(terminal, "touch ", _CTRL_T)
        await _wait_until((home / "started").exists, "the program to start")
        await _processed(terminal)
        with pytest.raises(TerminalBusyError):
            await asyncio.wait_for(terminal.run_command("echo INJECTED"), timeout=5)
        terminal.request_cd(home / "sub")
        await asyncio.sleep(1)
        await terminal.send("q")
        await _wait_until(lambda: terminal.cwd == home / "sub", "the cd")
        assert (home / "f").read_bytes() == b"q"


# Helpers that stay around, as prompt frameworks and completion plugins start them.
_HELPERS = {
    "bash": "coproc cat; sleep 100 & exec {fd}< <(sleep 100)",
    "zsh": "coproc cat; sleep 100 & exec {fd}< <(sleep 100); _h() { :; }; exec {zfd}< <(sleep 100); zle -N _h; zle -F $zfd _h; TMOUT=1; TRAPALRM() { : }",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_long_lived_helpers_do_not_stop_the_following(home: Path, shell: str) -> None:
    async with _editing_shell(home, shell, "emacs", _HELPERS[shell]) as terminal:
        for target in (home / "sub", home, home / "sub"):
            terminal.request_cd(target)
            await _wait_until(lambda target=target: terminal.cwd == target, "the cd")
        await asyncio.wait_for(terminal.run_command("true"), timeout=5)


# ---------------------------------------------------------------------------
# The watchdog and builtins that read
# ---------------------------------------------------------------------------

# The directory change itself asks for 20 keys, with a builtin of the shell.
_READING_CD = {
    "bash": """PS1='pp$ '; cd() { builtin cd "$@" && { : >"$HOME/started"; read -n20 x; printf %s "$x" >>"$HOME/f"; }; }""",
    "zsh": """PS1='pp$ '; chpwd() { : >"$HOME/started"; read -k20 x; print -rn -- "$x" >>"$HOME/f" }""",
    "zsh-question": """PS1='pp$ '; chpwd() { : >"$HOME/started"; if read -q 'x?sure '; then :; fi; print -rn -- "$x" >>"$HOME/f" }""",
    # With a time limit and no echo these wait in a poll, with the terminal nearly as a line editor has it.
    "bash-limited": """PS1='pp$ '; cd() { builtin cd "$@" && { : >"$HOME/started"; read -s -t 20 -n20 x; printf %s "$x" >>"$HOME/f"; }; }""",
    "zsh-limited": """PS1='pp$ '; chpwd() { : >"$HOME/started"; read -s -t 20 -k20 x; print -rn -- "$x" >>"$HOME/f" }""",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(_READING_CD))
async def test_the_watchdog_writes_nothing_into_a_reading_builtin(home: Path, case: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_NAV_WATCHDOG_TIMEOUT", 0.1)
    async with _real_shell(home, case.partition("-")[0], 20, _READING_CD[case]) as (terminal, _pilot):
        terminal.request_cd(home / "sub")
        await _wait_until((home / "started").exists, "the builtin to start")
        await asyncio.sleep(1)
        answer = "n" if case == "zsh-question" else "abcdefghijklmnopqrst"
        await terminal.send(answer)
        await _wait_until(lambda: terminal.cwd == home / "sub", "the cd")
        assert (home / "f").read_text() == answer


# The directory change removes the report of the prompt, and leaves the report that a command starts.
_HOOK_LOSING_CD = {
    "bash": """PS1='pp$ '; cd() { builtin cd "$@" && PROMPT_COMMAND=; }""",
    "zsh": """PS1='pp$ '; chpwd() { precmd_functions=(); chpwd() { : } }""",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
@pytest.mark.parametrize("syscalls", [True, False], ids=["syscalls", "no-syscalls"])
async def test_the_watchdog_still_repairs_a_lost_hook(home: Path, shell: str, syscalls: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_NAV_WATCHDOG_TIMEOUT", 0.3)
    if not syscalls:
        # As where /proc/<pid>/syscall may not be read.
        monkeypatch.setattr(process_state, "_SYSCALLS", None)
    async with _real_shell(home, shell, 20, _HOOK_LOSING_CD[shell]) as (terminal, _pilot):
        terminal.request_cd(home / "sub")
        await _wait_until(lambda: terminal.cwd == home / "sub", "the repaired cd")
        assert terminal._hook_repaired


# ---------------------------------------------------------------------------
# Input typed after the prompt report, while the shell does not read yet
# ---------------------------------------------------------------------------

# A hook of the user's that runs after the terminal's own, in a program of its own, while "hold" exists.
_SLOW_HOOK = {
    "bash": """_slow() { sh -c 'while test -e "$HOME/hold"; do sleep 0.02; done'; }; PROMPT_COMMAND+=$'\\n'_slow""",
    "zsh": """_slow() { sh -c 'while test -e "$HOME/hold"; do sleep 0.02; done' }; precmd_functions+=(_slow)""",
}


@contextlib.asynccontextmanager
async def _slow_shell(home: Path, shell: str, slow: str) -> AsyncIterator[Terminal]:
    """A shell that is held back after its report while "hold" exists, by its prompt or by a hook."""
    async with _editing_shell(home, shell, "emacs", _HELD_PROMPT[shell] if slow == "prompt" else "") as terminal:
        if slow == "hook":
            await asyncio.wait_for(terminal.run_command(_SLOW_HOOK[shell]), timeout=5)
        yield terminal


@pytest.mark.asyncio
@pytest.mark.parametrize("slow", ["prompt", "hook"])
@pytest.mark.parametrize(("aside", "typed"), [("touch ", "EXECUTED"), ("", "touch EXECUTED")], ids=["text", "empty"])
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_line_entered_after_the_report_runs_as_typed(home: Path, shell: str, aside: str, typed: str, slow: str) -> None:
    async with _slow_shell(home, shell, slow) as terminal:
        if aside:
            await _send(terminal, aside)
        # The prompt and the hook of the command before are through.
        await asyncio.sleep(0.3)
        (home / "hold").touch()
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        await asyncio.wait_for(terminal.send(typed), timeout=1)
        await asyncio.wait_for(terminal.send("\r"), timeout=1)
        await asyncio.sleep(0.6)
        (home / "hold").unlink()
        assert await _buffer(terminal, home) == ""
        assert [path.name for path in home.rglob("*EXECUTED*")] == ["EXECUTED"]


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_quoted_enter_typed_after_a_folder_change_runs_nothing(home: Path, shell: str) -> None:
    async with _editing_shell(home, shell, "emacs") as terminal:
        await _send(terminal, "touch EXECUTED")
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        # The prompt is drawn: before that the terminal driver, not the line editor, takes Ctrl+V.
        await asyncio.sleep(0.3)
        await _send(terminal, _CTRL_V, "\r", "z")
        assert await _buffer(terminal, home) == "touch EXECUTED\nz"
        assert list(home.rglob("*EXECUTED*")) == []


# ---------------------------------------------------------------------------
# Lines typed ahead while the hidden cd runs
# ---------------------------------------------------------------------------

_WAIT_WHILE_HELD = """sh -c ': >"$HOME/waiting"; while test -e "$HOME/hold"; do sleep 0.02; done'"""
# The directory change itself lasts while the file "hold" exists.
_SLOW_CD = {
    "bash": f"""cd() {{ builtin cd "$@" && {{ test ! -e "$HOME/hold" || {_WAIT_WHILE_HELD}; }}; }}""",
    "zsh": f"""chpwd() {{ test ! -e "$HOME/hold" || {_WAIT_WHILE_HELD} }}""",
}
_ACCEPT_LINE = {"bash": """bind '"\\C-t": accept-line'""", "zsh": "bindkey '^T' accept-line"}


async def _type_ahead_during_a_slow_cd(terminal: Terminal, home: Path, *typed: str) -> None:
    """Set "touch " aside for a ``cd`` to "sub" and type *typed* while that ``cd`` runs."""
    await _send(terminal, "touch ")
    (home / "hold").touch()
    terminal.request_cd(home / "sub")
    await _wait_until((home / "waiting").exists, "the cd to run")
    for data in typed:
        await asyncio.wait_for(terminal.send(data), timeout=1)
    await asyncio.sleep(0.2)
    (home / "hold").unlink()


@pytest.mark.asyncio
@pytest.mark.parametrize("prompt", ["quick", "slow"])
@pytest.mark.parametrize("enter", ["\r", _CTRL_O], ids=["enter", "ctrl-o"])
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_restore_is_not_written_into_a_program_typed_ahead(home: Path, shell: str, enter: str, prompt: str) -> None:
    # With a slow prompt the terminal is still in canonical mode at the report, where a line that
    # only a bound key enters does not count as unread.
    extra = f"{_SLOW_CD[shell]}\n{_ACCEPT_LINE[shell]}"
    if prompt == "slow":
        extra += "\n" + _HELD_PROMPT[shell].replace("/hold", "/hold-prompt")
    async with _editing_shell(home, shell, "emacs", extra) as terminal:
        if prompt == "slow":
            # The prompt on the screen is through.
            await asyncio.sleep(0.3)
            (home / "hold-prompt").touch()
        await _type_ahead_during_a_slow_cd(terminal, home, "cat > ../f", enter)
        await _wait_until(lambda: terminal.cwd == home / "sub", "the cd")
        await asyncio.sleep(0.3)
        (home / "hold-prompt").unlink(missing_ok=True)
        await _wait_until((home / "f").exists, "cat to start")
        await asyncio.sleep(0.5)
        await terminal.send(_CTRL_D)
        await _wait_until(lambda: not terminal._nav_stashed, "the restore")
        assert await _buffer(terminal, home) == "touch "
        assert (home / "f").read_bytes() == b""


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_users_accept_key_that_enters_no_line_by_default_loses_nothing(home: Path, shell: str) -> None:
    # A known gap: Ctrl+T is bound to accept-line here, so the program may read the keys of the
    # restore.  It never reads a cd, and the line is back after the next folder change.
    async with _editing_shell(home, shell, "emacs", f"{_SLOW_CD[shell]}\n{_ACCEPT_LINE[shell]}") as terminal:
        await _type_ahead_during_a_slow_cd(terminal, home, "cat > ../f", _CTRL_T)
        await _wait_until((home / "f").exists, "cat to start")
        await asyncio.sleep(0.5)
        # What cat may have read of the restore keys ends no line, so Ctrl+D alone would not end it.
        await terminal.send("\r")
        await terminal.send(_CTRL_D)
        await asyncio.wait_for(terminal.set_terminal_directory(home), timeout=10)
        assert await _buffer(terminal, home) == "touch "
        assert b"cd " not in (home / "f").read_bytes()


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["\x03", "\x1c"], ids=["ctrl-c", "ctrl-backslash"])
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_an_interrupted_program_typed_ahead_leaves_the_line(home: Path, shell: str, key: str) -> None:
    async with _editing_shell(home, shell, "emacs", _SLOW_CD[shell]) as terminal:
        await _type_ahead_during_a_slow_cd(terminal, home, "sh -c ': >../started; exec sleep 30'", "\r")
        await _wait_until((home / "started").exists, "the program to start")
        await asyncio.wait_for(terminal.send(key), timeout=1)
        await _wait_until(lambda: not terminal._nav_stashed, "the restore")
        assert await _buffer(terminal, home) == "touch "


# ---------------------------------------------------------------------------
# Keys that enter no line
# ---------------------------------------------------------------------------

# Keys that only move, edit or search by default, and what stands in front of the restored text then.
_NO_LINE_ENTERED = {
    "left": ("\x1bOD", ""),
    "home": ("\x1bOH", ""),
    "delete": ("\x1b[3~", ""),
    "ctrl-a": ("\x01", ""),
    "ctrl-l": ("\x0c", ""),
    "ctrl-u": ("\x15", ""),
    "ctrl-r": ("\x12", ""),
    "paste": ("\x1b[200~PP\x1b[201~", "PP"),
    "paste-of-lines": ("\x1b[200~PP\nQQ\x1b[201~", "PP\nQQ"),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("prompt", ["quick", "slow"])
@pytest.mark.parametrize("key", _NO_LINE_ENTERED)
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_key_that_enters_no_line_does_not_delay_the_restore(home: Path, shell: str, key: str, prompt: str) -> None:
    sent, in_front = _NO_LINE_ENTERED[key]
    extra = _SLOW_CD[shell]
    if prompt == "slow":
        extra += "\n" + _HELD_PROMPT[shell].replace("/hold", "/hold-prompt")
    async with _editing_shell(home, shell, "emacs", extra) as terminal:
        if prompt == "slow":
            # The prompt on the screen is through.
            await asyncio.sleep(0.3)
            (home / "hold-prompt").touch()
        await _type_ahead_during_a_slow_cd(terminal, home, sent)
        await _wait_until(lambda: terminal.cwd == home / "sub", "the cd")
        # Typed the moment the report is handled: it has to follow the text that was set aside.
        for char in "touch RAN":
            await terminal.send(char)
            await asyncio.sleep(0.03)
        (home / "hold-prompt").unlink(missing_ok=True)
        assert await _buffer(terminal, home) == f"{in_front}touch touch RAN"


# Records what a program finds on the terminal in its first second.
_RECORDING_EDITOR = """#!/bin/sh
: > "$HOME/editing"
stty raw -echo min 0 time 10
cat > "$HOME/got"
stty sane
: > "$HOME/edited"
"""


@pytest.mark.asyncio
async def test_no_restore_reaches_an_editor_opened_after_moving_in_bash_vi_command_mode(home: Path) -> None:
    editor = home / "editor"
    editor.write_text(_RECORDING_EDITOR)
    editor.chmod(0o700)
    extra = f'{_SLOW_CD["bash"]}\nexport VISUAL="$HOME/editor"'
    async with _editing_shell(home, "bash", "vi-insert", extra) as terminal:
        await _add_to_history(terminal, "bash", "true")
        # Escape, up to the line before, and "v": that opens the editor, without Escape in front of it.
        await _type_ahead_during_a_slow_cd(terminal, home, "\x1b", "k", "v")
        await _wait_until((home / "edited").exists, "the editor to end")
        assert (home / "got").read_bytes() == b""


# ---------------------------------------------------------------------------
# Password prompts
# ---------------------------------------------------------------------------

# Asks as a password prompt does, then reads one answer in the given way.  Nothing typed before the
# question is discarded, so what the terminal wrote early would be read.
_PROMPTER = """
import ctypes, os, pathlib, select, sys, termios
how, home = sys.argv[1], pathlib.Path(sys.argv[2])
if how == "undumpable":
    ctypes.CDLL(None).prctl(4, 0)  # PR_SET_DUMPABLE
mode = termios.tcgetattr(0)
asking = termios.tcgetattr(0)
asking[3] &= ~termios.ECHO
termios.tcsetattr(0, termios.TCSANOW, asking)
(home / "asking").touch()
data = b""
while not data.endswith(b"\\n"):
    poller = select.poll()
    poller.register(0, select.POLLIN)
    if not poller.poll(5000):
        break
    data += os.read(0, 100)
termios.tcsetattr(0, termios.TCSANOW, mode)
(home / "answer.part").write_bytes(data)
(home / "answer.part").rename(home / "answer")
"""


def _password_question(home: Path, shell: str, how: str) -> str:
    """Shell code that asks for a password and writes what it read to "answer"."""
    if how != "builtin":
        (home / "prompter.py").write_text(_PROMPTER)
        return f'''{shlex.quote(sys.executable)} -I "$HOME/prompter.py" {how} "$HOME"'''
    write = {"bash": "printf '%s\\n'", "zsh": "print -r --"}[shell]
    return f''': >"$HOME/asking"; read -rs -t 20 x; {write} "$x" >"$HOME/answer"'''


async def _type_the_password(terminal: Terminal, home: Path) -> str:
    """Answer the question as a person does who has read it; return what was read."""
    await _wait_until((home / "asking").exists, "the question")
    await asyncio.sleep(0.3)
    await asyncio.wait_for(terminal.send("secret\r"), timeout=1)
    await _wait_until((home / "answer").exists, "the answer")
    return (home / "answer").read_text()


def _screen(terminal: Terminal) -> str:
    return "\n".join(terminal._screen.display)


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["poll", "undumpable", "builtin"])
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_password_prompt_typed_ahead_gets_exactly_the_password(home: Path, shell: str, how: str) -> None:
    (home / "ask.sh").write_text(_password_question(home, shell, how) + "\n")
    async with _editing_shell(home, shell, "emacs", _SLOW_CD[shell]) as terminal:
        await _type_ahead_during_a_slow_cd(terminal, home, ". ../ask.sh", "\r")
        assert await _type_the_password(terminal, home) == "secret\n"
        await _wait_until(lambda: not terminal._nav_stashed, "the restore")
        assert await _buffer(terminal, home) == "touch "
        assert "secret" not in _screen(terminal)


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["poll", "undumpable", "builtin"])
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_password_prompt_in_a_hook_gets_the_password(home: Path, shell: str, how: str) -> None:
    ask = _password_question(home, shell, how)
    hook = f"""_ask() {{ test -e "$HOME/ask" || return 0; command rm "$HOME/ask"; {_WAIT_WHILE_HELD}; {ask}; }}"""
    add = {"bash": "PROMPT_COMMAND+=$'\\n'_ask", "zsh": "precmd_functions+=(_ask)"}
    async with _editing_shell(home, shell, "emacs") as terminal:
        await asyncio.wait_for(terminal.run_command(f"{hook}; {add[shell]}"), timeout=5)
        await _send(terminal, "touch ")
        (home / "ask").touch()
        (home / "hold").touch()
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        await _wait_until((home / "waiting").exists, "the hook")
        (home / "hold").unlink()
        # A known issue: the program behind the report may read the restore keys in front of the answer.
        assert (await _type_the_password(terminal, home)).endswith("secret\n")
        assert "secret" not in await _buffer(terminal, home)
        assert "secret" not in _screen(terminal)


@pytest.mark.asyncio
@pytest.mark.parametrize(("key", "trap"), [("\x1a", ":"), ("\x03", 'trap "" INT')], ids=["ctrl-z", "ignored-ctrl-c"])
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_the_line_is_kept_after_an_interrupt_that_brings_no_prompt(home: Path, shell: str, key: str, trap: str) -> None:
    # The program starts no process while it waits: Ctrl+Z can stop a child before its exec, and then
    # the shell that waits for it hangs.
    os.mkfifo(home / "never")
    wait = 'while test -e "$HOME/hold" && test $SECONDS -lt 3; do read -t 0.02 -u 3; done'
    program = f"""bash -c '{trap}; exec 3<>"$HOME/never"; : >"$HOME/waiting"; {wait}'"""
    add = {"bash": "PROMPT_COMMAND+=$'\\n'_slow", "zsh": "precmd_functions+=(_slow)"}
    async with _editing_shell(home, shell, "emacs") as terminal:
        await asyncio.wait_for(terminal.run_command(f"_slow() {{ {program}; }}; {add[shell]}"), timeout=5)
        await _send(terminal, "touch ")
        (home / "hold").touch()
        (home / "waiting").unlink(missing_ok=True)
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        await _wait_until((home / "waiting").exists, "the hook")
        await asyncio.wait_for(terminal.send(key), timeout=1)
        (home / "hold").unlink()
        await asyncio.sleep(0.5)
        await _comes_back_with_the_next_folder_change(terminal, home)
