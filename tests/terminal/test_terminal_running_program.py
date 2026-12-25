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
from textual import events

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
        # The Enter was held for the restore after "true": it is a newline of the line, not entered.
        assert await _buffer(terminal, home) == "\ntouch EXECUTED"
        assert list(home.rglob("EXECUTED")) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_text_typed_while_a_restore_waits_follows_the_restored_text(home: Path, shell: str) -> None:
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


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_ctrl_c_reaches_a_slow_prompt_while_a_restore_waits(home: Path, shell: str) -> None:
    async with _editing_shell(home, shell, "emacs", _HELD_PROMPT[shell]) as terminal:
        await _send(terminal, "touch ")
        (home / "hold").touch()
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        await asyncio.wait_for(terminal.send("\x03"), timeout=1)
        (home / "hold").unlink()
        # The line stays set aside and comes back at the next prompt.
        await terminal.send("\r")
        await _wait_until(lambda: not terminal._nav_stashed, "the restore")
        assert await _buffer(terminal, home) == "touch "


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
        # A program is seen reading the terminal.
        self.reading = False
        # A program is there that asks without echo.
        self.private = False

    def hidden_write_ready(self, *, line_editor: bool, report_overdue: bool = False) -> bool:
        return self.ready

    def program_reads_input(self) -> bool:
        return self.reading

    def private_input_expected(self) -> bool:
        return self.private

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
    await shell.report("/other")
    assert _PUT_BACK not in shell.backend.writes
    assert _SET_ASIDE in shell.backend.writes
    shell.backend.writes.clear()


@pytest.mark.asyncio
async def test_input_waits_for_the_restore(shell: _Shell) -> None:
    await shell.terminal.send("l")
    await _leave_a_restore_waiting(shell)

    sending = asyncio.ensure_future(shell.terminal.send("s\r"))
    await _retries()
    assert shell.backend.writes == []

    shell.backend.ready = True
    await asyncio.wait_for(sending, timeout=5)
    # The Enter was held, so the terminal does not submit the line.
    assert shell.backend.writes == [_PUT_BACK, b"s"]


@pytest.mark.asyncio
async def test_input_still_waits_while_keys_are_briefly_unread(shell: _Shell) -> None:
    # A line editor that has not yet read the last keys is not ready for a moment.
    await shell.terminal.send("l")
    await _leave_a_restore_waiting(shell)

    # Meanwhile the shell looks like a program that reads, for less than it takes to believe that.
    shell.backend.reading = True
    sending = asyncio.ensure_future(shell.terminal.send("s"))
    await asyncio.sleep(0.02)
    shell.backend.reading = False
    await asyncio.sleep(0.1)
    assert shell.backend.writes == []
    shell.backend.ready = True
    await asyncio.wait_for(sending, timeout=5)

    assert shell.backend.writes == [_PUT_BACK, b"s"]


@pytest.mark.asyncio
async def test_input_for_a_program_that_reads_does_not_wait_for_the_restore(shell: _Shell) -> None:
    await shell.terminal.send("l")
    await _leave_a_restore_waiting(shell)
    shell.backend.reading = True

    await asyncio.wait_for(shell.terminal.send("y\r"), timeout=1)
    shell.backend.ready = True
    await _retries()

    assert shell.backend.writes == [b"y\r"]
    await shell.report("/other")
    await _wait_until(lambda: _PUT_BACK in shell.backend.writes, "the restore at the next prompt")


@pytest.mark.asyncio
async def test_input_for_a_private_question_goes_at_once_and_earlier_input_stays(shell: _Shell) -> None:
    await shell.terminal.send("l")
    await _leave_a_restore_waiting(shell)
    early = asyncio.ensure_future(shell.terminal.send("early\r"))
    await asyncio.sleep(0.02)

    shell.backend.private = True
    await asyncio.wait_for(shell.terminal.send("secret\r"), timeout=1)
    assert shell.backend.writes == [b"secret\r"]

    shell.backend.private = False
    shell.backend.ready = True
    await asyncio.wait_for(early, timeout=5)
    assert shell.backend.writes == [b"secret\r", _PUT_BACK, b"early"]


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
async def test_held_lines_are_put_on_the_command_line_without_being_entered(shell: _Shell) -> None:
    await shell.terminal.send("l")
    await _leave_a_restore_waiting(shell)

    sending = [asyncio.ensure_future(shell.terminal.send(data)) for data in ("rm a\r", "rm b", "\r", "\x0f")]
    await asyncio.sleep(0.02)
    shell.backend.ready = True
    await asyncio.wait_for(asyncio.gather(*sending), timeout=5)

    assert b"".join(shell.backend.writes[1:]) == b"rm a\x1b[200~\n\x1b[201~rm b"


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
        # An Enter held for the restore would not enter the line.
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
# Keys held for a restore
# ---------------------------------------------------------------------------

# A hook of the user's that runs after the terminal's own, in a program of its own, while "hold" exists.
_SLOW_HOOK = {
    "bash": """_slow() { sh -c 'while test -e "$HOME/hold"; do sleep 0.02; done'; }; PROMPT_COMMAND+=$'\\n'_slow""",
    "zsh": """_slow() { sh -c 'while test -e "$HOME/hold"; do sleep 0.02; done' }; precmd_functions+=(_slow)""",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_line_typed_during_a_slow_hook_is_not_entered_by_the_terminal(home: Path, shell: str) -> None:
    async with _editing_shell(home, shell, "emacs") as terminal:
        await asyncio.wait_for(terminal.run_command(_SLOW_HOOK[shell]), timeout=5)
        await _send(terminal, "touch ")
        (home / "hold").touch()
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        sending = asyncio.ensure_future(terminal.send("EXECUTED\r"))
        await asyncio.sleep(0.6)
        (home / "hold").unlink()
        await asyncio.wait_for(sending, timeout=10)
        assert await _buffer(terminal, home) == "touch EXECUTED"
        assert list(home.rglob("EXECUTED")) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_hook_that_asks_gets_the_typed_answer(home: Path, shell: str) -> None:
    ask = {
        "bash": """_ask() { test -e ask && sh -c 'rm ask; read x; echo "$x" >answer'; }; PROMPT_COMMAND+=$'\\n'_ask""",
        "zsh": """_ask() { test -e ask && sh -c 'rm ask; read x; echo "$x" >answer' }; precmd_functions+=(_ask)""",
    }
    async with _editing_shell(home, shell, "emacs") as terminal:
        await asyncio.wait_for(terminal.run_command(ask[shell]), timeout=5)
        await _send(terminal, "touch ")
        (home / "sub" / "ask").touch()
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        await asyncio.wait_for(terminal.send("yes\r"), timeout=5)
        await _wait_until((home / "sub" / "answer").exists, "the answer")
        assert (home / "sub" / "answer").read_text() == "yes\n"


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_interrupt_and_resize_pass_a_held_key(home: Path, shell: str, monkeypatch: pytest.MonkeyPatch) -> None:
    async with _editing_shell(home, shell, "emacs", _HELD_PROMPT[shell]) as terminal:
        await _send(terminal, "touch ")
        (home / "hold").touch()
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        writes: list[bytes] = []
        sizes: list[tuple[int, int]] = []
        write, resize = terminal._backend.write, terminal._backend.resize
        monkeypatch.setattr(terminal._backend, "write", lambda data: (writes.append(data), write(data))[1])
        monkeypatch.setattr(terminal._backend, "resize", lambda rows, cols: (sizes.append((rows, cols)), resize(rows, cols))[1])
        await terminal.on_key(events.Key("x", "x"))
        assert terminal.send_queue is not None
        terminal.send_queue.put_nowait(["set_size", 24, 100])
        await terminal.on_key(events.Key("ctrl+c", "\x03"))
        await _wait_until(lambda: b"\x03" in writes and (24, 100) in sizes, "the interrupt and the new size", seconds=1)
        # As the terminal driver does with what was typed before the interrupt, the key is dropped.
        assert b"x" not in writes
        (home / "hold").unlink()
        # The shell may report a new prompt for the interrupt; otherwise Enter brings one.
        await asyncio.sleep(0.5)
        if terminal._nav_stashed:
            await terminal.send("\r")
        await _wait_until(lambda: not terminal._nav_stashed, "the restore")
        assert await _buffer(terminal, home) == "touch "


# ---------------------------------------------------------------------------
# Readers that cannot be seen, in a hook behind the report
# ---------------------------------------------------------------------------

# Waits for input with select, or reads it after making itself unreadable in /proc as sudo and su are.
# It gives up after 2 s: what the terminal holds does not reach it.
_ASKER = """
import ctypes, pathlib, select, sys
if sys.argv[1] == "undumpable":
    ctypes.CDLL(None).prctl(4, 0)  # PR_SET_DUMPABLE
pathlib.Path(sys.argv[2]).touch()
if select.select([0], [], [], 2)[0]:
    sys.stdin.readline()
"""


@pytest.mark.asyncio
@pytest.mark.parametrize("reader", ["select", "undumpable", "builtin"])
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_text_held_from_an_unseen_reader_is_never_entered(home: Path, shell: str, reader: str) -> None:
    (home / "asker.py").write_text(_ASKER)
    if reader == "builtin":
        ask = """: >"$HOME/asking"; read -s -t 2 x"""
    else:
        ask = f"""{shlex.quote(sys.executable)} -I "$HOME/asker.py" {reader} "$HOME/asking" """
    hook = f"""_ask() {{ test -e "$HOME/ask" || return 0; command rm "$HOME/ask"; {ask}; }}"""
    add = {"bash": "PROMPT_COMMAND+=$'\\n'_ask", "zsh": "precmd_functions+=(_ask)"}
    async with _editing_shell(home, shell, "emacs") as terminal:
        await asyncio.wait_for(terminal.run_command(f"{hook}; {add[shell]}"), timeout=5)
        await _send(terminal, "touch ")
        (home / "ask").touch()
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        await _wait_until((home / "asking").exists, "the question")
        await asyncio.wait_for(terminal.send("EXECUTED\r"), timeout=10)
        await _wait_until(lambda: not terminal._held_input, "the held input")
        assert await _buffer(terminal, home) == "touch EXECUTED"
        assert list(home.rglob("EXECUTED")) == []


@pytest.mark.asyncio
@pytest.mark.parametrize(("key", "trap"), [("\x1a", ":"), ("\x03", 'trap "" INT')], ids=["ctrl-z", "ignored-ctrl-c"])
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_the_line_comes_back_after_an_interrupt_that_brings_no_prompt(home: Path, shell: str, key: str, trap: str) -> None:
    program = f"""sh -c '{trap}; : >"$HOME/waiting"; n=0; while test -e "$HOME/hold" && test $n -lt 100; do sleep 0.02; n=$((n+1)); done'"""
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
        await _wait_until(lambda: not terminal._nav_stashed, "the restore")
        assert await _buffer(terminal, home) == "touch "


# ---------------------------------------------------------------------------
# Questions without echo, or key by key, in a hook behind the report
# ---------------------------------------------------------------------------

# Asks as a password prompt does, then reads one answer in the given way.  Nothing typed before the
# question is discarded, so what the terminal writes early would be read.
_PROMPTER = """
import ctypes, os, pathlib, select, sys, termios
how, home = sys.argv[1], pathlib.Path(sys.argv[2])
if how == "undumpable":
    ctypes.CDLL(None).prctl(4, 0)  # PR_SET_DUMPABLE
mode = termios.tcgetattr(0)
asking = termios.tcgetattr(0)
asking[3] &= ~(termios.ICANON if how == "cbreak" else termios.ECHO)
termios.tcsetattr(0, termios.TCSANOW, asking)
(home / "asking").touch()
data = b""
while not data.endswith(b"z" if how == "cbreak" else b"\\n"):
    if how == "poll":
        poller = select.poll()
        poller.register(0, select.POLLIN)
        ready = poller.poll(5000)
    elif how == "read":
        ready = True
    else:
        ready = select.select([0], [], [], 5)[0]
    if not ready:
        break
    data += os.read(0, 100)
termios.tcsetattr(0, termios.TCSANOW, mode)
(home / "answer.part").write_bytes(data)
(home / "answer.part").rename(home / "answer")
"""

# A program that keeps the prompt hook busy while the file "hold" exists.
_WAIT_WHILE_HELD = """sh -c 'while test -e "$HOME/hold"; do sleep 0.02; done'"""


async def _answer_a_question_after_typing_ahead(home: Path, shell: str, ask: str, answer: str) -> str:
    """Type during a slow hook, then answer the question *ask* that follows; return what it read."""
    hook = f"""_ask() {{ test -e "$HOME/ask" || return 0; command rm "$HOME/ask"; {_WAIT_WHILE_HELD}; {ask}; }}"""
    add = {"bash": "PROMPT_COMMAND+=$'\\n'_ask", "zsh": "precmd_functions+=(_ask)"}
    async with _editing_shell(home, shell, "emacs") as terminal:
        await asyncio.wait_for(terminal.run_command(f"{hook}; {add[shell]}"), timeout=5)
        await _send(terminal, "touch ")
        (home / "ask").touch()
        (home / "hold").touch()
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        early = asyncio.ensure_future(terminal.send("EARLY\r"))
        await asyncio.sleep(0.2)
        (home / "hold").unlink()
        await _wait_until((home / "asking").exists, "the question")
        # As a person does who has read the question.
        await asyncio.sleep(0.3)
        await asyncio.wait_for(terminal.send(answer), timeout=1)
        await _wait_until((home / "answer").exists, "the answer")
        await asyncio.wait_for(early, timeout=10)
        await _wait_until(lambda: not terminal._held_input, "the held input")
        assert await _buffer(terminal, home) == "touch EARLY"
        assert list(home.rglob("EARLY")) == []
        # The answer did not enter the shell's line, so the shell follows without another Enter.
        await terminal.send("\x15")
        await asyncio.wait_for(terminal.set_terminal_directory(home), timeout=5)
        assert terminal.cwd == home
        return (home / "answer").read_text()


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["read", "poll", "select", "undumpable", "cbreak"])
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_private_question_gets_only_what_is_typed_for_it(home: Path, shell: str, how: str) -> None:
    (home / "prompter.py").write_text(_PROMPTER)
    ask = f"""{shlex.quote(sys.executable)} -I "$HOME/prompter.py" {how} "$HOME" """
    answer = "xyz" if how == "cbreak" else "secret\r"
    read = await _answer_a_question_after_typing_ahead(home, shell, ask, answer)
    assert read == answer.replace("\r", "\n")


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_builtin_that_asks_without_echo_gets_only_what_is_typed_for_it(home: Path, shell: str) -> None:
    ask = """: >"$HOME/asking"; read -rs x; print -r -- "$x" >"$HOME/answer" """
    if shell == "bash":
        ask = ask.replace("print -r --", "printf '%s\\n'")
    assert await _answer_a_question_after_typing_ahead(home, shell, ask, "secret\r") == "secret\n"
