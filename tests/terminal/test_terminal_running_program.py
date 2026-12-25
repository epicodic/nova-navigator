"""Hidden terminal writes (``cd``, stash, restore, command lines) never reach a program the user started.

The programs under test create a file when they start, so a test waits for that and not for a time.
What the terminal writes into ``cat`` ends up in the file, in front of the end of input the test sends.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path, PurePath

import pytest
import pytest_asyncio

from nova_navigator.terminal.terminal import Terminal
from tests.terminal.test_terminal import FakePtyBackend, TerminalTestApp, _start_recv_only, _stop_recv_only
from tests.terminal.test_terminal_has_input import _add_to_history, _real_shell, _send, _wait_until, home

__all__ = ["home"]  # a fixture used by the tests below

_UP = "\x1b[A"
_CTRL_D = "\x04"
_CTRL_O = "\x0f"
_CTRL_T = "\x14"
_ALT_A = "\x1ba"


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


# ---------------------------------------------------------------------------
# Reports, without a shell
# ---------------------------------------------------------------------------


class _Shell:
    """A started terminal whose shell is at its prompt, fed with reports through the backend."""

    def __init__(self, terminal: Terminal, backend: FakePtyBackend) -> None:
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
    backend = FakePtyBackend()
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
