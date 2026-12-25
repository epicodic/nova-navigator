"""What the terminal writes on its own (``cd``, stash, restore, setup line) against real line editors.

Whatever the editing mode and the typed text, a hidden write runs nothing the user typed and gives the
text back unchanged.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from pathlib import Path, PurePath

import pytest

from nova_navigator.commands import TerminalBusyError
from nova_navigator.terminal import shell_driver
from nova_navigator.terminal import terminal as terminal_module
from nova_navigator.terminal.shell_driver import BashDriver
from nova_navigator.terminal.terminal import Terminal
from tests.terminal.test_terminal import FakePtyBackend, TerminalTestApp, _start_recv_only, _stop_recv_only
from tests.terminal.test_terminal_has_input import _add_to_history, _real_shell, _send, _wait_until, home

__all__ = ["home"]  # a fixture used by the tests below

_UP = "\x1b[A"
_LEFT = "\x1b[D"
_ESC = "\x1b"
_DUMP = "\x18\x10"  # Ctrl+X Ctrl+P, bound by the rc files below to write the line editor's buffer
_CTRL_W = "\x17"
_CTRL_U = "\x15"
_CTRL_Y = "\x19"

_SHELLS = ["bash", "zsh"]
_MODES = ["emacs", "vi-insert", "vi-command"]
_MULTI_LINE = "touch EXECUTED1\ntouch EXECUTED2\ntouch EXECUTED3"

_BASH_DUMP = """for m in emacs vi-insert vi-command; do bind -m $m -x '"\\C-x\\C-p": printf %s "$READLINE_LINE" >"$HOME/buffer.part"; command mv "$HOME/buffer.part" "$HOME/buffer"'; done"""
_ZSH_DUMP = '_dump() { print -rn -- "$BUFFER" >"$HOME/buffer.part"; command mv "$HOME/buffer.part" "$HOME/buffer" }; zle -N _dump; for m in emacs viins vicmd; do bindkey -M $m "^X^P" _dump; done'


def _prompt_drawn(terminal: Terminal) -> bool:
    """True once the cursor waits behind a prompt: every prompt of these tests ends in "$ "."""
    cursor = terminal._screen.cursor
    return terminal._row_text(cursor.y)[: cursor.x].endswith("$ ")


@contextlib.asynccontextmanager
async def _editing_shell(home: Path, shell: str, mode: str, extra: str = "") -> AsyncIterator[Terminal]:
    vi = mode != "emacs"
    prompt = "PS1='pp$ '"
    zsh_keys = "bindkey -v" if vi else "bindkey -e"
    if shell == "bash":
        prompt += f"\nset -o {'vi' if vi else 'emacs'}\n{_BASH_DUMP}\n{extra}"
    else:
        zsh_keys += f"\n{_ZSH_DUMP}\n{extra}"
    async with _real_shell(home, shell, 20, prompt, zsh_keys=zsh_keys, drawn=_prompt_drawn) as (terminal, _pilot):
        yield terminal


async def _enter_mode(terminal: Terminal, mode: str) -> None:
    if mode == "vi-command":
        await _send(terminal, _ESC)


async def _buffer(terminal: Terminal, home: Path) -> str:
    """The line editor's buffer.

    The shell reads its input in order, so when the dump is there, everything written before has been
    handled and every command it ran has finished: a check made after this needs no waiting time.
    """
    dump = home / "buffer"
    dump.unlink(missing_ok=True)
    await terminal.send(_DUMP)
    await _wait_until(dump.exists, "the buffer dump")
    return dump.read_text()


async def _leave_the_dump() -> None:
    """Wait until the dump of ``_buffer`` has returned.

    The file is there before the line editor is back. Keys that follow are queued meanwhile, but a
    signal or a hidden write would meet the dump's ``mv`` and not the line editor.
    """
    await asyncio.sleep(0.3)


async def _change_directory(terminal: Terminal, home: Path) -> None:
    """``cd`` to "sub".

    What was set aside is put back by the time this returns, but the shell may not have handled it yet:
    follow with ``_buffer``, or sleep before a check that something did not happen.
    """
    await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
    # A shell without line editing gets a plain cd that nothing awaits.
    await _wait_until(lambda: terminal.cwd == home / "sub", "the cd")


def _executed(home: Path) -> list[str]:
    return sorted(path.name for path in home.rglob("EXECUTED*"))


async def _assert_line_survives(terminal: Terminal, home: Path, line: str) -> None:
    assert await _buffer(terminal, home) == line
    assert _executed(home) == []
    # The cursor is at the end of the restored line, in a mode that takes typed text.
    await terminal.send("Z")
    assert await _buffer(terminal, home) == line + "Z"


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("shell", _SHELLS)
async def test_cd_keeps_a_typed_line(home: Path, shell: str, mode: str) -> None:
    async with _editing_shell(home, shell, mode) as terminal:
        await _send(terminal, "touch EXECUTED")
        await _enter_mode(terminal, mode)
        await _change_directory(terminal, home)
        await _assert_line_survives(terminal, home, "touch EXECUTED")


@pytest.mark.asyncio
@pytest.mark.parametrize("cursor", [[], [_LEFT] * 100, [_LEFT] * 20], ids=["end", "start", "middle"])
@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("shell", _SHELLS)
async def test_cd_runs_no_line_of_a_recalled_multi_line_command(home: Path, shell: str, mode: str, cursor: list[str]) -> None:
    async with _editing_shell(home, shell, mode) as terminal:
        await _add_to_history(terminal, shell, _MULTI_LINE)
        await _send(terminal, _UP)
        if cursor:
            await _send(terminal, "".join(cursor))
        await _enter_mode(terminal, mode)
        await _change_directory(terminal, home)
        await _assert_line_survives(terminal, home, _MULTI_LINE)


@pytest.mark.asyncio
@pytest.mark.parametrize("line", ["touch EXECUTED\n", "\ntouch EXECUTED", "touch EXECUTED1\n\n\ntouch EXECUTED2"], ids=["trailing", "leading", "blank-lines"])
@pytest.mark.parametrize("shell", _SHELLS)
async def test_cd_keeps_empty_lines_of_a_command(home: Path, shell: str, line: str) -> None:
    async with _editing_shell(home, shell, "emacs") as terminal:
        await _add_to_history(terminal, shell, line)
        await _send(terminal, _UP)
        await _change_directory(terminal, home)
        await _assert_line_survives(terminal, home, line)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("shell", _SHELLS)
async def test_cd_on_an_empty_line(home: Path, shell: str, mode: str) -> None:
    async with _editing_shell(home, shell, mode) as terminal:
        await _enter_mode(terminal, mode)
        assert not terminal.has_input()
        await _change_directory(terminal, home)
        await _assert_line_survives(terminal, home, "")


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", _SHELLS)
async def test_cd_after_a_word_was_killed_restores_only_the_line(home: Path, shell: str) -> None:
    async with _editing_shell(home, shell, "emacs") as terminal:
        await _send(terminal, "echo aaa bbb", _CTRL_W)
        await _change_directory(terminal, home)
        await _assert_line_survives(terminal, home, "echo aaa ")


@pytest.mark.asyncio
async def test_cd_leaves_the_bash_kill_ring_alone(home: Path) -> None:
    async with _editing_shell(home, "bash", "emacs") as terminal:
        await _send(terminal, "KILLED", _CTRL_U, "echo ")
        await _change_directory(terminal, home)
        await _send(terminal, _CTRL_Y)
        assert await _buffer(terminal, home) == "echo KILLED"


@pytest.mark.asyncio
async def test_cd_runs_nothing_typed_after_zsh_has_reset_its_key_bindings(home: Path) -> None:
    async with _editing_shell(home, "zsh", "emacs") as terminal:
        await asyncio.wait_for(terminal.run_command("bindkey -d; bindkey -e"), timeout=5)
        await asyncio.sleep(0.3)
        await _send(terminal, "touch EXECUTED; echo ")
        await _change_directory(terminal, home)
        await asyncio.sleep(0.5)
        assert _executed(home) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("pending", ["\x16", _ESC], ids=["quoted-insert", "meta-prefix"])
@pytest.mark.parametrize("shell", _SHELLS)
async def test_cd_runs_nothing_typed_while_a_key_is_pending(home: Path, shell: str, pending: str) -> None:
    async with _editing_shell(home, shell, "emacs") as terminal:
        # Anything appended to this line would belong to the echo, so the touch would run.
        await _send(terminal, "touch EXECUTED; echo ", pending)
        await _change_directory(terminal, home)
        await asyncio.sleep(0.5)
        assert _executed(home) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("typed", ["", "touch EXECUTED"], ids=["empty", "typed"])
@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("shell", _SHELLS)
async def test_run_command_runs_only_its_own_line(home: Path, shell: str, mode: str, typed: str) -> None:
    async with _editing_shell(home, shell, mode) as terminal:
        if typed:
            await _send(terminal, typed)
        await _enter_mode(terminal, mode)
        await asyncio.wait_for(terminal.run_command("touch RAN"), timeout=5)
        assert (home / "RAN").exists()
        await _assert_line_survives(terminal, home, typed)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("shell", _SHELLS)
async def test_setup_line_sent_again_runs_nothing_typed(home: Path, shell: str, mode: str) -> None:
    async with _editing_shell(home, shell, mode) as terminal:
        await _enter_mode(terminal, mode)
        # As if the cd to "sub" had brought no hook report.
        terminal._nav_target = home / "sub"
        terminal._nav_busy = True
        terminal._at_prompt = False
        terminal._draining = True
        terminal._on_nav_timeout()
        await _wait_until(lambda: not terminal._nav_busy, "the navigation to end")
        assert terminal.cwd == home / "sub"
        await _assert_line_survives(terminal, home, "")


@pytest.mark.asyncio
@pytest.mark.parametrize("start", ["for x in 1\r", "echo 'abc\r"], ids=["for", "quote"])
@pytest.mark.parametrize("shell", _SHELLS)
async def test_cd_waits_while_a_command_continues_on_the_next_line(home: Path, shell: str, start: str) -> None:
    finish = "do touch DONE; done\r" if start.startswith("for") else "' >DONE\r"
    async with _editing_shell(home, shell, "emacs") as terminal:
        await _send(terminal, start)
        terminal.request_cd(home / "sub")
        await asyncio.sleep(0.5)
        await _send(terminal, finish)
        await _wait_until(lambda: terminal.cwd == home / "sub", "the cd after the command")
        assert (home / "DONE").exists()


# A main keymap of the user's own, instead of emacs or viins.  The copy of .safe has none of our keys.
_OWN_ZSH_KEYMAP = "bindkey -N mine .safe; bindkey -A mine main"


@pytest.mark.asyncio
@pytest.mark.parametrize("when", ["rc", "later"])
async def test_cd_runs_nothing_typed_with_an_own_zsh_main_keymap(home: Path, when: str) -> None:
    extra = "bindkey -N mine emacs; bindkey -A mine main" if when == "rc" else ""
    async with _editing_shell(home, "zsh", "emacs", extra) as terminal:
        if when == "later":
            await asyncio.wait_for(terminal.run_command(_OWN_ZSH_KEYMAP), timeout=5)
            await asyncio.sleep(0.3)
        await _send(terminal, "touch EXECUTED; echo ")
        await _change_directory(terminal, home)
        await asyncio.sleep(0.5)
        assert _executed(home) == []
        # The restored line is the typed one: running it now creates exactly that file.
        await _send(terminal, "\r")
        await _wait_until(lambda: _executed(home) == ["EXECUTED"], "the restored line to run")
        assert "4~" not in "".join(terminal._screen.display)


# bash without line editing: the line is edited by the PTY's line discipline alone.
_NO_EDITING = "set +o emacs"


@pytest.mark.asyncio
async def test_cd_on_an_empty_line_works_without_bash_line_editing(home: Path) -> None:
    async with _editing_shell(home, "bash", "emacs", _NO_EDITING) as terminal:
        await _change_directory(terminal, home)
        await asyncio.sleep(0.5)
        await asyncio.wait_for(terminal.set_terminal_directory(home), timeout=10)
        await asyncio.sleep(0.5)
        assert terminal.cwd == home
        # Nothing of the hidden writes was run as a command.
        assert "command not found" not in "".join(terminal._screen.display)


async def _assert_followed_only_after_enter(terminal: Terminal, home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The typed "touch EXECUTED" stays unrun and alone on the line until the user enters it."""
    written: list[bytes] = []
    write = terminal._backend.write

    def record(data: bytes) -> None:
        written.append(data)
        write(data)

    monkeypatch.setattr(terminal._backend, "write", record)
    await _send(terminal, "touch EXECUTED")
    await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
    await asyncio.sleep(0.5)
    assert _executed(home) == []
    assert written == [b"touch EXECUTED"]
    assert terminal.cwd == home
    with pytest.raises(TerminalBusyError):
        await terminal.run_command("touch RAN")
    await _send(terminal, "\r")
    await _wait_until(lambda: terminal.cwd == home / "sub", "the cd after Enter")
    await asyncio.sleep(0.5)
    # Exactly the typed command ran, where it was typed, with nothing appended to it.
    assert _executed(home) == ["EXECUTED"]
    assert (home / "EXECUTED").exists()
    assert sorted(path.name for path in home.glob("*[~[]*")) == []
    screen = "".join(terminal._screen.display)
    assert "~" not in screen
    assert "command not found" not in screen


@pytest.mark.asyncio
@pytest.mark.parametrize(("mode", "switch"), [("emacs", "set +o emacs"), ("vi-insert", "set +o vi")])
@pytest.mark.parametrize("when", ["rc", "prompt"])
async def test_cd_runs_nothing_typed_without_bash_line_editing(home: Path, monkeypatch: pytest.MonkeyPatch, when: str, mode: str, switch: str) -> None:
    async with _editing_shell(home, "bash", mode, switch if when == "rc" else "") as terminal:
        if when == "prompt":
            await _send(terminal, f"{switch}\r")
        await _assert_followed_only_after_enter(terminal, home, monkeypatch)


@pytest.mark.asyncio
async def test_cd_runs_nothing_typed_with_a_bash_older_than_the_minimum(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # An old bash cannot be run here: the installed one is told that it is older than the minimum.
    monkeypatch.setattr(shell_driver, "_BASH_MIN_EDITING_VERSION", 99, raising=False)
    async with _editing_shell(home, "bash", "emacs") as terminal:
        await _assert_followed_only_after_enter(terminal, home, monkeypatch)


@pytest.mark.asyncio
@pytest.mark.parametrize("switch", ["rc", "prompt"])
async def test_bash_line_editing_switched_on_again_keeps_the_line(home: Path, switch: str) -> None:
    async with _editing_shell(home, "bash", "emacs", _NO_EDITING if switch == "rc" else "") as terminal:
        if switch == "prompt":
            await _send(terminal, f"{_NO_EDITING}\r")
        await _send(terminal, "set -o emacs\r")
        await _wait_until(lambda: terminal._shell_edits, "line editing to be reported")
        await _send(terminal, "touch EXECUTED")
        await _change_directory(terminal, home)
        await _assert_line_survives(terminal, home, "touch EXECUTED")


@pytest.mark.asyncio
async def test_a_command_that_switches_bash_line_editing_off_gets_no_restore_keys(home: Path) -> None:
    async with _editing_shell(home, "bash", "emacs") as terminal:
        await _send(terminal, "touch EXECUTED")
        await asyncio.wait_for(terminal.run_command(_NO_EDITING), timeout=5)
        await asyncio.sleep(0.5)
        assert _executed(home) == []
        assert "~" not in "".join(terminal._screen.display)
        # The line set aside comes back with the first restore after editing is on again,
        # in front of what was typed meanwhile, and nothing of it is lost.
        await _send(terminal, "set -o emacs\r")
        await _wait_until(lambda: terminal._shell_edits, "line editing to be reported")
        await _send(terminal, "echo ")
        await _change_directory(terminal, home)
        assert await _buffer(terminal, home) == "touch EXECUTEDecho "
        assert _executed(home) == []


# Lines that the shell puts at the prompt by itself, without a key press after that prompt.
# What to type (rc line, history entry, keys), then the line then shown, and the one below it in zsh's buffer stack.
_PUT_BACK = {
    "hist_verify": ("setopt hist_verify", "true; touch EXECUTED", ["!!\r"], "true; touch EXECUTED", ""),
    "push-line": ("", "", ["touch EXECUTED", _ESC + "q", "true\r"], "touch EXECUTED", ""),
    "print-z": ("", "", ["print -z 'touch EXECUTED'\r"], "touch EXECUTED", ""),
    "two-entries": ("", "", ["print -z 'touch EXECUTED1'; print -z 'touch EXECUTED2'\r"], "touch EXECUTED2", "touch EXECUTED1"),
    "entry-and-typed": ("", "", ["touch EXECUTED1", _ESC + "q", "touch EXECUTED2"], "touch EXECUTED2", "touch EXECUTED1"),
    "entry-with-newlines": ("", "", ["print -z $'  touch EXECUTED1\\ntouch EXECUTED2\\n'\r"], "  touch EXECUTED1\ntouch EXECUTED2\n", ""),
}


async def _put_back(terminal: Terminal, case: str) -> None:
    _rc, history, keys, _line, _below = _PUT_BACK[case]
    if history:
        await _add_to_history(terminal, "zsh", history)
    await _send(terminal, *keys)


async def _assert_put_back_lines_survive(terminal: Terminal, home: Path, case: str) -> None:
    _rc, _history, _keys, line, below = _PUT_BACK[case]
    assert await _buffer(terminal, home) == line
    assert _executed(home) == []
    # Discard the line: zsh puts the next entry of its buffer stack at the new prompt.
    await _leave_the_dump()
    await _send(terminal, "\x03")
    assert await _buffer(terminal, home) == below
    assert _executed(home) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("case", _PUT_BACK)
async def test_cd_keeps_a_line_that_zsh_put_back(home: Path, case: str) -> None:
    async with _editing_shell(home, "zsh", "emacs", _PUT_BACK[case][0]) as terminal:
        await _put_back(terminal, case)
        await _change_directory(terminal, home)
        # The next cd meets a line that was just restored, with no key pressed since: a buffer dump
        # here would count as input. Nothing on the screen tells a restored line from the one before
        # the cd, so the shell gets a fixed time.
        await asyncio.sleep(0.5)
        assert terminal.has_input() is (case == "entry-and-typed")
        await asyncio.wait_for(terminal.set_terminal_directory(home), timeout=10)
        await _assert_put_back_lines_survive(terminal, home, case)


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["print-z", "two-entries"])
async def test_run_command_keeps_a_line_that_zsh_put_back(home: Path, case: str) -> None:
    async with _editing_shell(home, "zsh", "emacs", _PUT_BACK[case][0]) as terminal:
        await _put_back(terminal, case)
        await asyncio.wait_for(terminal.run_command("touch RAN"), timeout=5)
        assert (home / "RAN").exists()
        await _assert_put_back_lines_survive(terminal, home, case)


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["print-z", "two-entries"])
async def test_setup_line_sent_again_keeps_the_saved_lines(home: Path, case: str) -> None:
    async with _editing_shell(home, "zsh", "emacs") as terminal:
        await _put_back(terminal, case)
        # As if the cd to "sub" had brought no hook report: the setup line defines everything again.
        terminal._nav_target = home / "sub"
        terminal._nav_busy = True
        terminal._at_prompt = False
        terminal._draining = True
        terminal._on_nav_timeout()
        await _wait_until(lambda: not terminal._nav_busy, "the navigation to end")
        await _assert_put_back_lines_survive(terminal, home, case)


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", _SHELLS)
async def test_setup_line_sent_again_keeps_a_typed_line(home: Path, shell: str) -> None:
    async with _editing_shell(home, shell, "emacs") as terminal:
        await _send(terminal, "touch EXECUTED")
        terminal._nav_target = home / "sub"
        terminal._nav_busy = True
        terminal._at_prompt = False
        terminal._draining = True
        terminal._on_nav_timeout()
        await _wait_until(lambda: not terminal._nav_busy, "the navigation to end")
        assert terminal.cwd == home / "sub"
        await _assert_line_survives(terminal, home, "touch EXECUTED")


# A cd that takes a while, as on a slow file system or connection.
_SLOW_CD = 'cd() { builtin cd "$@"; sleep 1; }'


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", _SHELLS)
async def test_a_cd_that_times_out_keeps_the_typed_line(home: Path, shell: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_NAV_WATCHDOG_TIMEOUT", 0.3)
    async with _editing_shell(home, shell, "emacs", _SLOW_CD) as terminal:
        await _send(terminal, "touch EXECUTED")
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        assert terminal._nav_busy is False
        # The shell still has the first cd, the setup line and the second cd to get through.
        await _wait_until(lambda: terminal.cwd == home / "sub", "the cd")
        await _assert_line_survives(terminal, home, "touch EXECUTED")


@pytest.mark.asyncio
@pytest.mark.parametrize("typed", ["", "echo "], ids=["empty", "typed"])
@pytest.mark.parametrize("shell", _SHELLS)
async def test_cd_runs_nothing_typed_while_an_earlier_cd_runs(home: Path, shell: str, typed: str) -> None:
    async with _editing_shell(home, shell, "emacs", _SLOW_CD) as terminal:
        if typed:
            await _send(terminal, typed)
        terminal.request_cd(home / "sub")
        await _send(terminal, "touch EXECUTED")
        terminal.request_cd(home)
        terminal.request_cd(home / "sub")
        terminal.request_cd(home)
        await _wait_until(lambda: not terminal._nav_busy, "the navigations to end")
        await asyncio.sleep(0.5)
        assert terminal.cwd == home
        assert terminal.has_input()
        await _assert_line_survives(terminal, home, f"{typed}touch EXECUTED")


@pytest.mark.asyncio
@pytest.mark.parametrize("typed", ["", "touch EXECUTED"], ids=["empty", "typed"])
@pytest.mark.parametrize("shell", _SHELLS)
async def test_a_navigation_leaves_an_empty_line_counting_as_empty(home: Path, shell: str, typed: str) -> None:
    async with _editing_shell(home, shell, "emacs") as terminal:
        if typed:
            await _send(terminal, typed)
        await _change_directory(terminal, home)
        await asyncio.sleep(0.5)
        assert terminal.has_input() is bool(typed)
        await asyncio.wait_for(terminal.run_command("true"), timeout=5)
        await asyncio.sleep(0.5)
        assert terminal.has_input() is bool(typed)


@pytest.mark.asyncio
async def test_cd_runs_nothing_typed_in_a_keymap_selected_with_zle_k(home: Path) -> None:
    extra = "bindkey -N mine emacs; _usemine() { zle -K mine }; zle -N zle-line-init _usemine"
    async with _editing_shell(home, "zsh", "emacs", extra) as terminal:
        await _send(terminal, "touch EXECUTED")
        await _change_directory(terminal, home)
        await _assert_line_survives(terminal, home, "touch EXECUTED")


@pytest.mark.asyncio
@pytest.mark.parametrize("options", ["nounset", "ksh_arrays", "sh_word_split", "err_return", "sh_glob", "warn_create_global"])
async def test_cd_keeps_the_zsh_buffer_stack_with_unusual_options(home: Path, options: str) -> None:
    async with _editing_shell(home, "zsh", "emacs", f"setopt {options}") as terminal:
        await _put_back(terminal, "two-entries")
        await _change_directory(terminal, home)
        await _assert_put_back_lines_survive(terminal, home, "two-entries")


@pytest.mark.asyncio
@pytest.mark.parametrize("override", ["alias read=false print=true", "read() { false }; print() { true }"], ids=["aliases", "functions"])
async def test_cd_keeps_the_zsh_buffer_stack_when_read_and_print_are_overridden(home: Path, override: str) -> None:
    async with _editing_shell(home, "zsh", "emacs", override) as terminal:
        # The buffer dump of the helper uses print too, so it names the builtin from here on.
        await asyncio.wait_for(terminal.run_command('_dump() { builtin print -rn -- "$BUFFER" >"$HOME/buffer.part"; command mv "$HOME/buffer.part" "$HOME/buffer" }'), timeout=5)
        await asyncio.sleep(0.3)
        await _send(terminal, "builtin print -z 'touch EXECUTED1'; builtin print -z 'touch EXECUTED2'\r")
        await _change_directory(terminal, home)
        await _assert_put_back_lines_survive(terminal, home, "two-entries")


@pytest.mark.asyncio
async def test_cd_waits_while_bash_shows_an_expanded_line_for_review(home: Path) -> None:
    async with _editing_shell(home, "bash", "emacs", "shopt -s histverify") as terminal:
        await _add_to_history(terminal, "bash", "touch EXECUTED")
        await _send(terminal, "!!\r")
        terminal.request_cd(home / "sub")
        await asyncio.sleep(0.5)
        assert _executed(home) == []
        assert terminal.cwd == home
        assert await _buffer(terminal, home) == "touch EXECUTED"
        await _leave_the_dump()
        await _send(terminal, "\x03")
        await _wait_until(lambda: terminal.cwd == home / "sub", "the cd after the line was cancelled")
        assert _executed(home) == []


@pytest.mark.asyncio
async def test_a_restarted_shell_gets_no_restore_for_the_old_one() -> None:
    backend = FakePtyBackend()
    terminal = Terminal("/bin/bash", backend=backend, driver=BashDriver())
    async with TerminalTestApp(terminal).run_test() as pilot:
        await pilot.pause()
        recv_q = await _start_recv_only(terminal)
        try:
            terminal._started = True
            terminal._at_prompt = True
            terminal._cwd = PurePath("/a")
            terminal._note_user_input("l")
            terminal.request_cd(PurePath("/b"))
            terminal._reset_shell_state()
            writes = len(backend.writes)
            await recv_q.put(["pre_cmd", "/a", True])
            await pilot.pause(delay=0.1)
            assert backend.writes[writes:] == []
            assert terminal.has_input() is False
        finally:
            terminal._cancel_watchdog()
            await _stop_recv_only(terminal)


# zsh commands that read further keys in a line of their own at the bottom: the editing mode and what opens them.
_ZSH_READERS = {
    "search-forward": ("vi-command", "/"),
    "search-backward": ("vi-command", "?"),
    "named-command-vi": ("vi-command", ":"),
    "named-command-emacs": ("emacs", _ESC + "x"),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("partial", ["", "tou"], ids=["nothing", "partial"])
@pytest.mark.parametrize("reader", _ZSH_READERS)
async def test_cd_cancels_a_pending_zsh_reader_and_keeps_the_line(home: Path, reader: str, partial: str) -> None:
    mode, key = _ZSH_READERS[reader]
    async with _editing_shell(home, "zsh", mode) as terminal:
        await _add_to_history(terminal, "zsh", "touch EXECUTED_OLD")
        await _send(terminal, "touch EXECUTED")
        await _enter_mode(terminal, mode)
        await _send(terminal, key)
        if partial:
            await _send(terminal, partial)
        await _change_directory(terminal, home)
        # No key between the two cds, as in test_cd_keeps_a_line_that_zsh_put_back.
        await asyncio.sleep(0.5)
        assert terminal.has_input()
        await asyncio.wait_for(terminal.set_terminal_directory(home), timeout=10)
        assert terminal.cwd == home
        # The cd arrived on its own, not by way of the watchdog's second try.
        assert not terminal._hook_repaired
        await _assert_line_survives(terminal, home, "touch EXECUTED")


@pytest.mark.asyncio
@pytest.mark.parametrize("reader", _ZSH_READERS)
async def test_run_command_cancels_a_pending_zsh_reader(home: Path, reader: str) -> None:
    mode, key = _ZSH_READERS[reader]
    async with _editing_shell(home, "zsh", mode) as terminal:
        await _send(terminal, "touch EXECUTED")
        await _enter_mode(terminal, mode)
        await _send(terminal, key, "tou")
        await asyncio.wait_for(terminal.run_command("touch RAN"), timeout=5)
        assert (home / "RAN").exists()
        await _assert_line_survives(terminal, home, "touch EXECUTED")


@pytest.mark.asyncio
@pytest.mark.parametrize("rc", ["HISTSIZE=0", "HISTSIZE=1"], ids=["no-history", "one-line-history"])
async def test_cd_on_zsh_with_hardly_any_history_gets_one_prompt_report(home: Path, rc: str) -> None:
    counter = '_count() { print -n . >>"$HOME/prompts" }; precmd_functions+=(_count)'
    async with _editing_shell(home, "zsh", "emacs", counter) as terminal:
        # Set at the prompt: the rc file written by the helper sets HISTSIZE after its extra lines.
        await asyncio.wait_for(terminal.run_command(rc), timeout=5)
        await asyncio.sleep(0.3)
        before = len((home / "prompts").read_text())
        await _send(terminal, "touch EXECUTED")
        await _change_directory(terminal, home)
        await _assert_line_survives(terminal, home, "touch EXECUTED")
        # Counted after the dump: every precmd function of every report has run by then.
        assert len((home / "prompts").read_text()) == before + 1


_NO_EDITING_REPORT = False  # the fourth field of a pre_cmd message


@pytest.mark.asyncio
async def test_a_navigation_requested_before_a_shell_without_editing_reported_does_not_hang() -> None:
    backend = FakePtyBackend()
    terminal = Terminal("/bin/bash", backend=backend, driver=BashDriver())
    async with TerminalTestApp(terminal).run_test() as pilot:
        await pilot.pause()
        recv_q = await _start_recv_only(terminal)
        try:
            terminal._started = True
            navigation = asyncio.ensure_future(terminal.set_terminal_directory(PurePath("/b")))
            await asyncio.sleep(0)
            await recv_q.put(["pre_cmd", "/a", True, _NO_EDITING_REPORT])
            assert await asyncio.wait_for(navigation, timeout=2) == PurePath("/a")
            assert backend.writes == [(" " + BashDriver().cd_command("/b") + "\n").encode()]
        finally:
            await _stop_recv_only(terminal)


@pytest.mark.asyncio
async def test_a_navigation_ends_when_the_shell_stops_editing_during_it() -> None:
    backend = FakePtyBackend()
    terminal = Terminal("/bin/bash", backend=backend, driver=BashDriver())
    async with TerminalTestApp(terminal).run_test() as pilot:
        await pilot.pause()
        recv_q = await _start_recv_only(terminal)
        try:
            terminal._started = True
            terminal._at_prompt = True
            terminal._cwd = PurePath("/a")
            terminal._note_user_input("l")
            navigation = asyncio.ensure_future(terminal.set_terminal_directory(PurePath("/b")))
            await asyncio.sleep(0)
            writes = len(backend.writes)
            await recv_q.put(["pre_cmd", "/elsewhere", True, _NO_EDITING_REPORT])
            assert await asyncio.wait_for(navigation, timeout=2) == PurePath("/elsewhere")
            assert backend.writes[writes:] == []
            assert terminal._nav_busy is False
            assert terminal._draining is False
        finally:
            terminal._cancel_watchdog()
            await _stop_recv_only(terminal)


@pytest.mark.asyncio
async def test_run_command_on_an_empty_line_works_without_bash_line_editing(home: Path) -> None:
    async with _editing_shell(home, "bash", "emacs", _NO_EDITING) as terminal:
        await asyncio.wait_for(terminal.run_command("touch RAN"), timeout=5)
        await asyncio.sleep(0.5)
        assert (home / "RAN").exists()


# Questions of bash that read single keys: a space would answer "yes", and would then be missing as
# the history-hiding space of the cd line, or let the line behind it be typed into the editor.
_LONG_NAME = "x" * 70


def _screen_text(terminal: Terminal) -> str:
    return "\n".join(terminal._screen.display)


async def _wait_for_screen(terminal: Terminal, text: str) -> None:
    await _wait_until(lambda: text in _screen_text(terminal), f"{text!r} on the screen")


def _make_matches(home: Path, count: int, suffix: str = "", first: int = 0) -> None:
    """Create *count* files that share no more than "f" as the start of their names."""
    for number in range(first, first + count):
        (home / f"f{number:03d}{suffix}").touch()


# The mode, an rc line, the keys that make bash ask, and the line the question was asked for.
_BASH_QUESTIONS = {
    "tab-tab": ("emacs", "", ["\t", "\t"]),
    "show-all-if-ambiguous": ("emacs", "bind 'set show-all-if-ambiguous on'", ["\t"]),
    "meta-question-mark": ("emacs", "", [_ESC + "?"]),
    "vi-insert-tab-tab": ("vi-insert", "", ["\t", "\t"]),
    "vi-insert-show-all": ("vi-insert", "bind -m vi-insert 'set show-all-if-ambiguous on'", ["\t"]),
    "vi-command-list": ("vi-command", "", ["="]),
}


async def _ask_bash(terminal: Terminal, case: str) -> None:
    mode, _rc, keys = _BASH_QUESTIONS[case]
    await _send(terminal, "touch EXECUTED f")
    await _enter_mode(terminal, mode)
    await _send(terminal, *keys)
    await _wait_for_screen(terminal, "Display all")


@pytest.mark.asyncio
@pytest.mark.parametrize("case", _BASH_QUESTIONS)
async def test_cd_dismisses_a_bash_completion_question(home: Path, case: str) -> None:
    _make_matches(home, 150)
    async with _editing_shell(home, "bash", _BASH_QUESTIONS[case][0], _BASH_QUESTIONS[case][1]) as terminal:
        await _ask_bash(terminal, case)
        await _change_directory(terminal, home)
        assert not terminal._hook_repaired
        await _assert_line_survives(terminal, home, "touch EXECUTED f")


@pytest.mark.asyncio
@pytest.mark.parametrize("case", _BASH_QUESTIONS)
async def test_run_command_dismisses_a_bash_completion_question(home: Path, case: str) -> None:
    _make_matches(home, 150)
    async with _editing_shell(home, "bash", _BASH_QUESTIONS[case][0], _BASH_QUESTIONS[case][1]) as terminal:
        await _ask_bash(terminal, case)
        await asyncio.wait_for(terminal.run_command("touch RAN"), timeout=5)
        assert (home / "RAN").exists()
        await _assert_line_survives(terminal, home, "touch EXECUTED f")


@pytest.mark.asyncio
async def test_setup_line_sent_again_dismisses_a_bash_completion_question(home: Path) -> None:
    _make_matches(home, 150)
    async with _editing_shell(home, "bash", "emacs") as terminal:
        await _ask_bash(terminal, "tab-tab")
        terminal._nav_target = home / "sub"
        terminal._nav_busy = True
        terminal._at_prompt = False
        terminal._draining = True
        terminal._on_nav_timeout()
        await _wait_until(lambda: not terminal._nav_busy, "the navigation to end")
        assert terminal.cwd == home / "sub"
        await _assert_line_survives(terminal, home, "touch EXECUTED f")


@pytest.mark.asyncio
async def test_restore_dismisses_a_bash_completion_question_typed_during_a_cd(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(terminal_module, "_NAV_WATCHDOG_TIMEOUT", 30)
    _make_matches(home, 150)
    waiting_cd = 'cd() { builtin cd "$@"; until [[ -e "$HOME/go" ]]; do sleep 0.05; done; }'
    async with _editing_shell(home, "bash", "emacs", waiting_cd) as terminal:
        await _send(terminal, "touch EXECUTED")
        terminal.request_cd(home / "sub")
        # Typed while the cd runs: bash asks at the next prompt, before the line is put back.
        await _send(terminal, "echo " + str(home) + "/f", "\t", "\t")
        (home / "go").touch()
        await _wait_until(lambda: not terminal._nav_busy, "the navigation to end")
        await _assert_line_survives(terminal, home, f"echo {home}/ftouch EXECUTED")


# More matches than rows but fewer than the question's limit of 100, so only the pager reads keys.
@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["cd", "run_command"])
@pytest.mark.parametrize("queried", [False, True], ids=["pager", "question-then-pager"])
async def test_hidden_write_leaves_the_bash_completion_pager(home: Path, operation: str, queried: bool) -> None:
    _make_matches(home, 150 if queried else 60, _LONG_NAME, first=0 if queried else 70)
    async with _editing_shell(home, "bash", "emacs") as terminal:
        await _send(terminal, "touch EXECUTED f", "\t", "\t")
        if queried:
            await _wait_for_screen(terminal, "Display all")
            await _send(terminal, "y")
        await _wait_for_screen(terminal, "--More--")
        if operation == "cd":
            await _change_directory(terminal, home)
            assert not terminal._hook_repaired
        else:
            await asyncio.wait_for(terminal.run_command("touch RAN"), timeout=5)
            assert (home / "RAN").exists()
        await _assert_line_survives(terminal, home, "touch EXECUTED f")


# A prompt of two lines that takes a while to be drawn, as one that asks git about a large tree does.
_SLOW_PROMPTS = {
    "bash": """PS1='$(sleep 0.3)TOP\\n$ '""",
    "zsh": """setopt prompt_subst; PS1='$(sleep 0.3)TOP'$'\\n''$ '""",
}


def _assert_no_key_text(terminal: Terminal) -> None:
    screen = _screen_text(terminal)
    assert "^[" not in screen
    assert "^G" not in screen
    assert "~" not in screen.replace(str(Path.home()), "")


@pytest.mark.asyncio
@pytest.mark.parametrize("typed", ["", "touch EXECUTED"], ids=["empty", "typed"])
@pytest.mark.parametrize("shell", _SHELLS)
async def test_cd_with_a_slow_two_line_prompt_leaves_no_key_text(home: Path, shell: str, typed: str) -> None:
    async with _editing_shell(home, shell, "emacs", _SLOW_PROMPTS[shell]) as terminal:
        await _wait_for_screen(terminal, "$ ")
        if typed:
            await _send(terminal, typed)
        for target in (home / "sub", home, home / "sub"):
            await asyncio.wait_for(terminal.set_terminal_directory(target), timeout=10)
            await asyncio.sleep(0.8)
            assert terminal.cwd == target
            _assert_no_key_text(terminal)
        await _assert_line_survives(terminal, home, typed)
        assert "TOP" in _screen_text(terminal)


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", _SHELLS)
async def test_cd_with_a_slow_prompt_leaves_no_key_text_without_echoctl(home: Path, shell: str) -> None:
    async with _editing_shell(home, shell, "emacs", "stty -echoctl\n" + _SLOW_PROMPTS[shell]) as terminal:
        await _wait_for_screen(terminal, "$ ")
        await asyncio.wait_for(terminal.set_terminal_directory(home / "sub"), timeout=10)
        await asyncio.sleep(0.8)
        _assert_no_key_text(terminal)
        assert "[9" not in _screen_text(terminal)


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", _SHELLS)
async def test_run_command_during_a_slow_prompt_shows_no_key_text(home: Path, shell: str) -> None:
    async with _editing_shell(home, shell, "emacs", _SLOW_PROMPTS[shell]) as terminal:
        await _send(terminal, "touch EXECUTED")
        # The second command is written right after the first one's report, while the prompt is still being drawn.
        await asyncio.wait_for(terminal.run_command("true"), timeout=5)
        await asyncio.wait_for(terminal.run_command("touch RAN"), timeout=5)
        await _wait_until((home / "RAN").exists, "the command")
        await asyncio.sleep(0.8)
        _assert_no_key_text(terminal)
        await _assert_line_survives(terminal, home, "touch EXECUTED")


@pytest.mark.asyncio
async def test_a_target_requested_before_bash_stopped_editing_is_followed_after_enter(home: Path) -> None:
    # The first cd switches line editing off, so the report after it says that the line cannot be set aside.
    switching = 'cd() { builtin cd "$@"; sleep 0.5; set +o emacs; }'
    async with _editing_shell(home, "bash", "emacs", switching) as terminal:
        terminal.request_cd(home / "sub")
        terminal.request_cd(home)
        await _wait_until(lambda: not terminal._nav_busy, "the navigation to end")
        assert terminal.cwd == home / "sub"
        await asyncio.sleep(0.5)
        await _send(terminal, "\r")
        await _wait_until(lambda: terminal.cwd == home, "the cd to the newest target")


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", _SHELLS)
async def test_line_counts_as_input_after_keys_were_sent_to_a_command(home: Path, shell: str) -> None:
    # The terminal cannot tell whether the program read the keys or left them for the next prompt,
    # so Enter on a panel goes to the terminal once.
    async with _editing_shell(home, shell, "emacs") as terminal:
        assert not terminal.has_input()
        command = asyncio.ensure_future(terminal.run_command("echo ASK; read answer; echo $answer >ANSWER"))
        await _wait_for_screen(terminal, "\nASK")
        await terminal.send("yes\r")
        await asyncio.wait_for(command, timeout=10)
        assert (home / "ANSWER").read_text() == "yes\n"
        await asyncio.sleep(0.5)
        assert await _buffer(terminal, home) == ""
        assert terminal.has_input()


@pytest.mark.parametrize("echo", ["^[[95~^[[93^G^[[95~^[[94~", "\x1b[95~\x1b[93\x07\x1b[95~\x1b[94~"], ids=["echoctl", "raw"])
def test_echo_of_private_keys_is_removed_also_when_it_is_split(echo: str) -> None:
    terminal = Terminal("/bin/bash", backend=FakePtyBackend(), driver=BashDriver())
    terminal._write_keys(BashDriver().put_back_sequence())
    shown = terminal._strip_key_echo("TOP\r\n" + echo[:7])
    shown += terminal._strip_key_echo(echo[7:] + "$ ")
    assert shown == "TOP\r\n$ "
    # Removed once: the same text in later output is shown.
    assert echo in terminal._strip_key_echo(echo) + terminal._strip_key_echo(echo)


def test_output_that_only_starts_like_a_key_echo_is_shown() -> None:
    terminal = Terminal("/bin/bash", backend=FakePtyBackend(), driver=BashDriver())
    terminal._write_keys(BashDriver().put_back_sequence())
    assert terminal._strip_key_echo("2^") == "2^"
    assert terminal._strip_key_echo("a ^[[") + terminal._strip_key_echo("m done") == "a ^[[m done"
