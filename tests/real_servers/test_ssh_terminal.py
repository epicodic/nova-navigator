"""The SSH terminal against a real OpenSSH server: hidden writes never reach a program the user started.

A proxy in front of the server delays both directions, as a real network does.  The programs under test
create a file when they start, so a test waits for that and not for a time.  What the terminal writes
into ``cat`` ends up in the file, in front of the end of input the test sends.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import logging
import threading
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import PurePosixPath
from unittest.mock import MagicMock

import paramiko
import pytest
import pytest_asyncio

from nova_navigator.commands import TerminalBusyError
from nova_navigator.terminal.shell_driver import detect_driver
from nova_navigator.terminal.ssh_pty_backend import SshPtyBackend
from nova_navigator.terminal.terminal import Terminal
from nova_navigator.vfs import VPath
from nova_navigator.vfs.filesystems.ssh import SSHFilesystem
from tests.real_servers.ssh import LOOPBACK, SshServer, limited_ssh_server
from tests.terminal.test_terminal_has_input import _add_to_history, _HostApp, _send, _wait_until
from tests.terminal.test_terminal_hidden_writes import _BASH_DUMP, _DUMP, _ZSH_DUMP, _prompt_drawn

pytestmark = [pytest.mark.real_server, pytest.mark.integration, pytest.mark.ssh]

_UP = "\x1b[A"
_CTRL_D = "\x04"
_CTRL_O = "\x0f"
_DELAY = 0.05  # seconds in each direction
# Runs until the test creates "go"; what is sent meanwhile waits on the server for the next command.
_WAIT_FOR_GO = "until test -e go; do sleep 0.05; done\r"


class _DelayProxy:
    """Forwards TCP connections to a local port, holding every chunk back for ``delay`` seconds."""

    def __init__(self, target: int, delay: float) -> None:
        self.delay = delay
        self.port = 0
        self._target = target
        self._loop = asyncio.new_event_loop()
        self._writers: list[asyncio.StreamWriter] = []
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        self._server = asyncio.run_coroutine_threadsafe(self._listen(), self._loop).result(10)

    async def _listen(self) -> asyncio.Server:
        server = await asyncio.start_server(self._serve, LOOPBACK, 0)
        self.port = server.sockets[0].getsockname()[1]
        return server

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        upstream_reader, upstream_writer = await asyncio.open_connection(LOOPBACK, self._target)
        self._writers += [writer, upstream_writer]
        await asyncio.gather(self._pump(reader, upstream_writer), self._pump(upstream_reader, writer))

    async def _pump(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        chunks: asyncio.Queue[tuple[float, bytes]] = asyncio.Queue()

        async def read() -> None:
            data = b"start"
            while data:
                try:
                    data = await reader.read(65536)
                except OSError:
                    data = b""
                chunks.put_nowait((time.monotonic() + self.delay, data))

        async def write() -> None:
            while True:
                due, data = await chunks.get()
                await asyncio.sleep(max(0.0, due - time.monotonic()))
                if not data:
                    writer.close()
                    return
                writer.write(data)

        await asyncio.gather(read(), write())

    def cut(self) -> None:
        """Drop every connection at once, as a lost network link does."""

        def _abort() -> None:
            for writer in self._writers:
                writer.transport.abort()

        self._loop.call_soon_threadsafe(_abort)

    def close(self) -> None:
        async def _close() -> None:
            self._server.close()
            for writer in self._writers:
                writer.close()
            tasks = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

        asyncio.run_coroutine_threadsafe(_close(), self._loop).result(10)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(10)
        self._loop.close()


@dataclass
class _Remote:
    """A terminal on the server, its shell working in ``directory``."""

    server: SshServer
    directory: PurePosixPath
    proxy: _DelayProxy
    client: paramiko.SSHClient
    terminal: Terminal
    filesystem: SSHFilesystem | None = None

    async def run(self, script: str, *args: str, input: bytes | None = None) -> bytes:
        return await asyncio.to_thread(self.server.run, f'cd "{self.directory}" && {{ {script}; }}', *args, input=input)

    async def exists(self, name: str) -> bool:
        return await self.run('if test -e "$1"; then echo yes; fi', name) != b""

    async def wait_for_file(self, name: str) -> None:
        deadline = time.monotonic() + 10
        while not await self.exists(name):
            assert time.monotonic() < deadline, f"timed out waiting for {name}"
            await asyncio.sleep(0.05)

    async def read(self, name: str) -> str:
        return (await self.run('cat "$1"', name)).decode()

    async def follow(self, name: str = "sub", seconds: float = 15.0) -> None:
        target = self.directory / name if name else self.directory
        await asyncio.wait_for(self.terminal.set_terminal_directory(target), timeout=seconds)
        await _wait_until(lambda: self.terminal.cwd == target, "the cd", seconds)

    async def settle(self) -> None:
        """Wait for the answers to what was sent last."""
        await asyncio.sleep(0.3 + 4 * self.proxy.delay)

    async def buffer(self) -> str:
        """The line editor's buffer, written by a key bound in the rc files."""
        await self.run("rm -f buffer")
        await self.terminal.send(_DUMP)
        await self.wait_for_file("buffer")
        return await self.read("buffer")

    async def assert_program_got_nothing(self) -> None:
        """End the input of ``cat > f``; then the panel change requested before must come through."""
        await self.settle()
        await self.terminal.send(_CTRL_D)
        await _wait_until(lambda: self.terminal.cwd == self.directory / "sub", "the cd", 15.0)
        assert await self.read("f") == ""


def _connect(server: SshServer, port: int) -> paramiko.SSHClient:
    client = _client_for(server, port)
    client.connect(LOOPBACK, port=port, username="nova", key_filename=str(server.identity), look_for_keys=False, allow_agent=False)
    return client


def _filesystem(server: SshServer, port: int) -> SSHFilesystem:
    """A filesystem on a new connection, as the application has it next to the terminal."""
    return SSHFilesystem(LOOPBACK, port=port, username="nova", key_filename=str(server.identity), ssh_client=_client_for(server, port))


def _client_for(server: SshServer, port: int) -> paramiko.SSHClient:
    """A client that knows the host key of *server* behind *port*, not connected yet."""
    host_key = server.run("cut -d' ' -f1,2 /etc/ssh/ssh_host_ed25519_key.pub").decode().split()
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.RejectPolicy())
    client.get_host_keys().add(f"[{LOOPBACK}]:{port}", host_key[0], paramiko.PKey.from_type_string(host_key[0], base64.b64decode(host_key[1])))
    return client


def _setup_files(server: SshServer, directory: str, shell: str, extra: str) -> None:
    """Make the login shell of the account start *shell* in *directory* with the prompt "pp$ "."""
    server.run('mkdir -p "$1/sub" "$1/zd"', directory)
    if shell == "bash":
        profile = f"cd {directory}\nPS1='pp$ '\n{_BASH_DUMP.replace('$HOME', directory)}\n{extra}\n"
    else:
        profile = f"cd {directory}\nexport ZDOTDIR={directory}/zd\nexec /usr/bin/zsh -i\n"
        rc = f"PS1='pp$ '\nbindkey -e\nHISTSIZE=100\n{_ZSH_DUMP.replace('$HOME', directory)}\n{extra}\n"
        server.run('cat > "$1/zd/.zshrc"', directory, input=rc.encode())
    server.run("cat > ~/.bash_profile", input=profile.encode())


@pytest.fixture
def gnu_server(ssh_pair: dict[str, SshServer]) -> SshServer:
    return ssh_pair["gnu"]


@contextlib.asynccontextmanager
async def _remote(server: SshServer, shell: str, *, delay: float = _DELAY, extra: str = "", with_filesystem: bool = False) -> AsyncIterator[_Remote]:
    directory = f"{server.home}/term-{time.monotonic_ns()}"
    proxy = None
    client = None
    try:
        if server.flavour == "gnu":
            _setup_files(server, directory, shell, extra)
        else:
            server.run('mkdir -p "$1/sub" && printf "cd %s\\nPS1=\'pp$ \'\\n" "$1" > ~/.profile', directory)
        proxy = _DelayProxy(server.port, delay)
        filesystem = None
        if with_filesystem:
            filesystem = await asyncio.to_thread(_filesystem, server, proxy.port)
            client = filesystem._ssh_client
        else:
            client = await asyncio.to_thread(_connect, server, proxy.port)
        terminal = Terminal("ssh", backend=SshPtyBackend(client), driver=detect_driver(shell), keep_alive=False, scrollback_lines=100)
        async with _HostApp(terminal, 20).run_test(size=(80, 30)):
            try:
                await _wait_until(lambda: terminal._at_prompt, "the first prompt", 15.0)
                await _wait_until(lambda: _prompt_drawn(terminal), "the first prompt on the screen", 15.0)
                yield _Remote(server, PurePosixPath(directory), proxy, client, terminal, filesystem)
            finally:
                terminal.stop()
    finally:
        if client is not None:
            client.close()
        if proxy is not None:
            proxy.close()
        server.run('rm -rf "$1" ~/.bash_profile; if test "$2" = busybox; then rm -f ~/.profile; fi', directory, server.flavour)


@pytest_asyncio.fixture(params=["bash", "zsh"])
async def remote(request: pytest.FixtureRequest, gnu_server: SshServer) -> AsyncIterator[_Remote]:
    async with _remote(gnu_server, request.param) as ready:
        yield ready


async def _type_ahead_cat(remote: _Remote) -> None:
    await remote.terminal.send(_WAIT_FOR_GO)
    await remote.terminal.send("cat > f\r")


@pytest.mark.asyncio
async def test_typed_ahead_program_receives_no_cd(remote: _Remote) -> None:
    await _type_ahead_cat(remote)
    await remote.run("touch go")
    await remote.wait_for_file("f")
    await remote.settle()
    remote.terminal.request_cd(remote.directory / "sub")
    await remote.assert_program_got_nothing()


@pytest.mark.asyncio
async def test_typed_ahead_program_receives_no_cd_requested_while_the_first_command_runs(remote: _Remote) -> None:
    await _type_ahead_cat(remote)
    await remote.settle()
    remote.terminal.request_cd(remote.directory / "sub")
    await remote.run("touch go")
    await remote.wait_for_file("f")
    await remote.assert_program_got_nothing()


@pytest.mark.asyncio
async def test_typed_ahead_program_receives_no_run_command_line(remote: _Remote) -> None:
    await _type_ahead_cat(remote)
    await remote.run("touch go")
    await remote.wait_for_file("f")
    await remote.settle()
    with pytest.raises(TerminalBusyError):
        await asyncio.wait_for(remote.terminal.run_command("echo INJECTED"), timeout=5)
    remote.terminal.request_cd(remote.directory / "sub")
    await remote.assert_program_got_nothing()


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_cd_is_not_written_into_a_program_started_with_ctrl_o(gnu_server: SshServer, shell: str) -> None:
    async with _remote(gnu_server, shell) as remote:
        await _add_to_history(remote.terminal, shell, "cat > f")
        await _send(remote.terminal, _UP)
        await remote.terminal.send(_CTRL_O)
        remote.terminal.request_cd(remote.directory / "sub")
        await remote.wait_for_file("f")
        await remote.assert_program_got_nothing()


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
@pytest.mark.parametrize("what", ["cd", "run_command"])
async def test_enter_before_the_prompt_report_arrived(gnu_server: SshServer, shell: str, what: str) -> None:
    delay = 0.25
    async with _remote(gnu_server, shell, delay=delay) as remote:
        await remote.terminal.send("true\r")
        # The server has run "true" and printed its prompt; the report is still on the way.
        await asyncio.sleep(1.5 * delay)
        await remote.terminal.send("cat > f\r")
        if what == "cd":
            remote.terminal.request_cd(remote.directory / "sub")
        else:
            await asyncio.sleep(0.7 * delay)
            with pytest.raises(TerminalBusyError):
                await asyncio.wait_for(remote.terminal.run_command("echo INJECTED"), timeout=5)
            remote.terminal.request_cd(remote.directory / "sub")
        await remote.wait_for_file("f")
        await remote.assert_program_got_nothing()


@pytest.mark.asyncio
async def test_shell_follows_again_after_the_typed_ahead_program_ends_and_keeps_typed_text(remote: _Remote) -> None:
    await _type_ahead_cat(remote)
    remote.terminal.request_cd(remote.directory / "sub")
    await remote.run("touch go")
    await remote.wait_for_file("f")
    await remote.settle()
    await remote.terminal.send(_CTRL_D)
    # Typed before the shell is back at its prompt.
    await remote.terminal.send("touch EXECUTED")
    await _wait_until(lambda: remote.terminal.cwd == remote.directory / "sub", "the cd", 15.0)
    await remote.settle()
    assert await remote.buffer() == "touch EXECUTED"
    assert await remote.read("f") == ""
    assert await remote.run("find . -name EXECUTED") == b""


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
@pytest.mark.parametrize("delay", [0.0, 0.1, 0.2], ids=["0ms", "100ms", "200ms"])
async def test_follows_and_runs_commands_with_a_slow_link(gnu_server: SshServer, shell: str, delay: float) -> None:
    async with _remote(gnu_server, shell, delay=delay) as remote:
        await remote.follow("sub")
        await asyncio.wait_for(remote.terminal.run_command("echo one >> log"), timeout=10)
        # Straight after the report of the command before.
        await asyncio.wait_for(remote.terminal.run_command("echo two >> log"), timeout=10)
        await remote.follow("")
        await remote.follow("sub")
        assert await remote.run("cat sub/log") == b"one\ntwo\n"


# What a user does that keeps the marker from being printed.
_REMOVE_MARKER = {
    "bash": """PROMPT_COMMAND=$PROMPT_COMMAND$'\\n'"PS1='pp$ '"\r""",
    "zsh": "_nn_line_ready() { zle -F $1 }\r",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_without_the_marker_the_shell_follows_after_a_wait(gnu_server: SshServer, shell: str) -> None:
    async with _remote(gnu_server, shell) as remote:
        await remote.terminal.send(_REMOVE_MARKER[shell])
        await remote.settle()
        start = time.monotonic()
        await remote.follow("sub")
        assert 4.0 < time.monotonic() - start < 9.0


@pytest.mark.asyncio
async def test_refused_request_does_not_stop_the_following(remote: _Remote) -> None:
    # The server allows a limited number of sessions per connection; with all of them taken it refuses more.
    transport = remote.client.get_transport()
    assert transport is not None
    taken = []
    with contextlib.suppress(paramiko.SSHException):
        while len(taken) < 100:
            taken.append(await asyncio.to_thread(transport.open_session))
    assert len(taken) < 100
    await remote.follow("sub")
    await asyncio.wait_for(remote.terminal.run_command("echo one >> log"), timeout=10)
    assert await remote.run("cat sub/log") == b"one\n"


@pytest.mark.asyncio
async def test_connection_lost_while_a_write_waits(remote: _Remote) -> None:
    remote.proxy.delay = 0.3
    await remote.terminal.send("true\r")
    await asyncio.sleep(1.5)
    remote.terminal.request_cd(remote.directory / "sub")
    change = asyncio.ensure_future(remote.terminal.set_terminal_directory(remote.directory / "sub"))
    await asyncio.sleep(0.1)
    assert remote.terminal.cwd == remote.directory
    remote.proxy.cut()
    await asyncio.wait_for(change, timeout=10)
    await asyncio.sleep(0.5)
    assert not remote.terminal._at_prompt
    assert remote.terminal._write_retry is None


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_the_marker_is_invisible_and_stays_in_the_shell(gnu_server: SshServer, shell: str) -> None:
    async with _remote(gnu_server, shell) as remote:
        await remote.follow("sub")
        await asyncio.wait_for(remote.terminal.run_command("env > env.txt; sh -c 'echo \"$PS1\"' > nested.txt"), timeout=10)
        environment = await remote.read("sub/env.txt")
        assert "panel=" not in environment
        assert "panel=" not in await remote.read("sub/nested.txt")
        # A line longer than the terminal, edited at its start: a prompt length counted wrong shows here.
        await _send(remote.terminal, "echo " + "x" * 100)
        await _send(remote.terminal, "\x01", "\x1b[C\x1b[C\x1b[C\x1b[C", "Z")
        await remote.settle()
        screen = [remote.terminal._row_text(row).rstrip() for row in range(remote.terminal._screen.lines)]
        line = "pp$ echoZ " + "x" * 100
        width = remote.terminal.ncol
        first = screen.index(line[:width])
        assert screen[first + 1] == line[width:]
        assert not any("panel=" in row or "_nn_" in row for row in screen)


@pytest.mark.asyncio
async def test_the_marker_is_not_shown_as_text_without_promptvars(gnu_server: SshServer) -> None:
    async with _remote(gnu_server, "bash") as remote:
        await remote.terminal.send("shopt -u promptvars\r")
        await remote.settle()
        assert not any("_nn_" in remote.terminal._row_text(row) for row in range(remote.terminal._screen.lines))


# Waits while the file "slow" exists, so that keys can be typed while a hidden cd runs.
_SLOW_CD = {
    "bash": 'cd() { while test -e slow || test -e ../slow; do sleep 0.02; done; builtin cd "$@"; }',
    "zsh": "chpwd() { while test -e slow || test -e ../slow; do sleep 0.02; done }",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["\x1bOD", "\x01", "\x1b[200~\x1b[201~"], ids=["left", "ctrl-a", "paste"])
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_key_that_enters_no_line_does_not_delay_the_restore(gnu_server: SshServer, shell: str, key: str) -> None:
    async with _remote(gnu_server, shell, extra=_SLOW_CD[shell]) as remote:
        await _send(remote.terminal, "echo OLD ")
        await remote.run("touch slow")
        remote.terminal.request_cd(remote.directory / "sub")
        await remote.settle()
        await remote.terminal.send(key)
        await remote.settle()
        await remote.run("rm slow")
        await _wait_until(lambda: remote.terminal.cwd == remote.directory / "sub", "the cd", 15.0)
        for char in "touch RAN":
            await remote.terminal.send(char)
            await asyncio.sleep(0.03)
        await remote.settle()
        assert await remote.buffer() == "echo OLD touch RAN"


@pytest.mark.asyncio
@pytest.mark.parametrize(("shell", "flavour"), [("sh", "busybox")])
async def test_a_plain_shell_follows_as_before(ssh_pair: dict[str, SshServer], shell: str, flavour: str) -> None:
    async with _remote(ssh_pair[flavour], shell) as remote:
        remote.terminal.request_cd(remote.directory / "sub")
        await _wait_until(lambda: remote.terminal.cwd == remote.directory / "sub", "the cd")


@pytest.mark.asyncio
async def test_the_users_zle_line_init_still_runs(gnu_server: SshServer) -> None:
    async with _remote(gnu_server, "zsh", extra="_mine() { : > line-init-ran }; zle -N zle-line-init _mine") as remote:
        await remote.run("rm -f line-init-ran")
        start = time.monotonic()
        await asyncio.wait_for(remote.terminal.run_command("true"), timeout=10)
        await remote.wait_for_file("line-init-ran")
        await remote.follow("sub")
        assert time.monotonic() - start < 4.0


@pytest.mark.asyncio
@pytest.mark.parametrize("option", ["ignore_braces", "ignore_close_braces"])
async def test_the_marker_is_printed_under_the_users_brace_options(gnu_server: SshServer, option: str) -> None:
    async with _remote(gnu_server, "zsh", extra=f"setopt {option}") as remote:
        start = time.monotonic()
        await remote.follow("sub")
        await remote.follow("")
        # Without the marker each of these waits for the time limit of 5 s.
        assert time.monotonic() - start < 4.0
        await remote.settle()
        await remote.terminal.send("echo kept")
        await remote.settle()
        await remote.follow("sub")
        await remote.settle()
        assert await remote.buffer() == "echo kept"


@pytest.mark.asyncio
@pytest.mark.parametrize("max_sessions", [2, 3])
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_the_terminal_takes_no_session_of_the_connection(gnu_server: SshServer, shell: str, max_sessions: int, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch) -> None:
    del gnu_server  # built by the fixture: the limited server uses the same image
    server = limited_ssh_server(max_sessions)
    async with _remote(server, shell, with_filesystem=True) as remote:
        filesystem = remote.filesystem
        assert filesystem is not None
        here = VPath(str(remote.directory), filesystem)
        transport = remote.client.get_transport()
        assert transport is not None
        opened = MagicMock(wraps=transport.open_channel)
        # The terminal's own requests take no session: following the panels alone opens no channel.
        with monkeypatch.context() as patched:
            patched.setattr(transport, "open_channel", opened)
            for name in ("sub", "", "sub", ""):
                await remote.follow(name)
        assert opened.call_count == 0, opened.call_args_list
        # What an open terminal and the SFTP session leave of the sessions.
        lists_by_exec = max_sessions > 2
        with caplog.at_level(logging.ERROR, logger="paramiko"):
            for index in range(10):
                filesystem.refresh()
                name = "" if index % 2 else "sub"
                listing = asyncio.ensure_future(_list_after(filesystem, here / name, 2 * _DELAY * (index % 4) / 4))
                await remote.follow(name)
                await listing
                # The server frees the session of the listing only when its channel is closed on both sides.
                await remote.settle()
            if lists_by_exec:
                # A request may be refused for a moment and is then made again; the listing is never demoted.
                assert not filesystem._listing_via_sftp
                result = await asyncio.to_thread(filesystem.exec_command, "echo from-menu", here)
                assert result.output.strip() == "from-menu"
            await asyncio.wait_for(remote.terminal.run_command("echo one >> log"), timeout=10)
        assert await remote.run("cat sub/log log 2>/dev/null; true") == b"one\n"
        refused = [record.getMessage() for record in caplog.records if "Secsh" in record.getMessage()]
        # With two sessions both are taken: the first listing command is asked for three times and no other one is tried.
        assert lists_by_exec or len(refused) == 3, refused


async def _list_after(filesystem: SSHFilesystem, path: VPath, seconds: float) -> None:
    await asyncio.sleep(seconds)
    await asyncio.to_thread(lambda: asyncio.run(_drain(filesystem.iterdir(path))))


async def _drain(entries: AsyncIterator[VPath]) -> None:
    async for _ in entries:
        pass


@pytest.mark.asyncio
@pytest.mark.parametrize("shell", ["bash", "zsh"])
async def test_a_server_that_never_answers_still_gets_followed(gnu_server: SshServer, shell: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # The replies to the terminal's requests are dropped, as if the server ignored them.
    monkeypatch.setattr(SshPtyBackend, "_note_answer", lambda _self, _requests: None)
    async with _remote(gnu_server, shell) as remote:
        start = time.monotonic()
        await remote.follow("sub")
        assert 4.0 < time.monotonic() - start < 9.0
        await remote.follow("")
        await _type_ahead_cat(remote)
        await remote.run("touch go")
        await remote.wait_for_file("f")
        await remote.settle()
        remote.terminal.request_cd(remote.directory / "sub")
        await asyncio.sleep(6)
        await remote.terminal.send(_CTRL_D)
        await _wait_until(lambda: remote.terminal.cwd == remote.directory / "sub", "the cd", 15.0)
        assert await remote.read("f") == ""


@pytest.mark.asyncio
async def test_the_terminal_stops_while_a_request_is_unanswered(gnu_server: SshServer, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(SshPtyBackend, "_note_answer", lambda _self, _requests: None)
    before = set(threading.enumerate())
    start = 0.0
    async with _remote(gnu_server, "bash") as remote:
        remote.terminal.request_cd(remote.directory / "sub")
        await remote.settle()
        assert remote.terminal.cwd == remote.directory
        start = time.monotonic()
    assert time.monotonic() - start < 3.0
    # Nothing that would hold up the end of the application: the pool of asyncio is left out.
    await _wait_until(lambda: not [t for t in set(threading.enumerate()) - before if not t.daemon and not t.name.startswith("asyncio_")], "the threads")
    await _wait_until(lambda: not [t for t in set(threading.enumerate()) - before if t.name.startswith("ssh-pty")], "the terminal's threads")


# Widgets of the user that fail: a plain zle-line-init, one of several hooks, and a hook added at the first prompt.
_FAILING_WIDGETS = {
    "widget": "_mine() { : > line-init-ran; return 1 }; zle -N zle-line-init _mine",
    "hooks": ("autoload -Uz add-zle-hook-widget; _mine() { : > line-init-ran; return 1 }; _later() { : > later-ran }; add-zle-hook-widget line-init _mine; add-zle-hook-widget line-init _later"),
    "added later": (
        "_mine() { : > line-init-ran; return 1 }; "
        "_add() { precmd_functions=(${precmd_functions:#_add}); autoload -Uz add-zle-hook-widget; add-zle-hook-widget line-init _mine }; "
        "precmd_functions+=(_add)"
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("widgets", _FAILING_WIDGETS)
async def test_a_failing_line_init_widget_does_not_delay_the_marker(gnu_server: SshServer, widgets: str) -> None:
    async with _remote(gnu_server, "zsh", extra=_FAILING_WIDGETS[widgets]) as remote:
        # A second prompt, so that a hook added at the first one is in place.
        await asyncio.wait_for(remote.terminal.run_command("rm -f line-init-ran later-ran"), timeout=10)
        start = time.monotonic()
        for _ in range(2):
            await remote.follow("sub")
            await remote.follow("")
        await asyncio.wait_for(remote.terminal.run_command("true"), timeout=10)
        assert time.monotonic() - start < 4.0
        await remote.wait_for_file("line-init-ran")
        # A failing widget still stops the hooks after it, as without the terminal.
        assert not await remote.exists("later-ran")


@pytest.mark.asyncio
@pytest.mark.parametrize("nested", ["sh", "bash --norc", "bash --posix --norc", "zsh -f"])
async def test_an_exported_ps1_shows_nothing_of_the_marker_in_a_nested_shell(gnu_server: SshServer, nested: str) -> None:
    async with _remote(gnu_server, "bash", extra="export PS1") as remote:
        await remote.follow("sub")
        await remote.terminal.send(f"clear; {nested}\r")
        await remote.settle()
        screen = "\n".join(remote.terminal._row_text(row).rstrip() for row in range(remote.terminal._screen.lines))
        # zsh expands no variables in a prompt it inherits, so the reference itself shows there, see docs/terminal.md.
        assert screen.strip() == ("pp$ ${_nn_mark-}" if nested == "zsh -f" else "pp$")
        await remote.terminal.send("exit\r")
