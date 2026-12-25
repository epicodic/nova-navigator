"""SSH PTY backend for the Terminal widget.

Implements ``PtyBackend`` using a paramiko SSH channel with PTY allocation.
The caller provides an authenticated ``paramiko.SSHClient``; this backend
does not manage the SSH connection lifecycle.

Threading model:
A single daemon thread reads from the blocking ``channel.recv()`` and
forwards data into the asyncio ``recv_queue`` via ``call_soon_threadsafe``.
``add_reader`` cannot be used because paramiko channels are not OS fds.

CWD tracking is implemented via in-band OSC 7 escape sequences.
The inherited ``PtyBackend._process_chunk`` scans stdout, strips OSC 7
payloads, and posts ``["pre_cmd", path]`` messages alongside the clean
``["stdout", ...]`` messages.

The process on the server cannot be inspected, so ``hidden_write_ready`` decides from what
the shell prints and from the order of the connection, see the method.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import threading
import time

import paramiko

from nova_navigator.terminal.pty_backend import BRACKETED_PASTE, PtyBackend

_logger = logging.getLogger(__name__)

__all__ = ["SshPtyBackend"]

# Seconds the server's shell gets to report the start of a line it has received.
_START_GRACE = 0.1
# Seconds after which a prompt counts as drawn although its marker did not come.
_MARKER_TIMEOUT = 5.0
# Round trips that may be on the way at once; a later one is not held up by one that became useless.
_MAX_ROUND_TRIPS = 2


class SshPtyBackend(PtyBackend):
    """PTY backend that runs a shell over an SSH channel.

    Args:
        ssh_client: An authenticated, connected :class:`paramiko.SSHClient`.
            Ownership stays with the caller; ``teardown()`` does not close it.
    """

    needs_prompt_marker = True
    write_retry_max = 0.02

    def __init__(self, ssh_client: paramiko.SSHClient) -> None:
        super().__init__()
        self._ssh_client = ssh_client
        self._channel: paramiko.Channel | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._recv_queue: asyncio.Queue[list[object]] | None = None
        self._stop_event: threading.Event = threading.Event()
        self._reader_thread: threading.Thread | None = None
        # The state of hidden_write_ready, shared by the event loop, the reader and the round trips.
        self._ready_lock = threading.Lock()
        # Counts what may have changed the shell's state; a round trip counts for the state it started in.
        # Neither number is ever reset: a round trip of a previous shell may still be on the way.
        self._generation = 0
        self._round_trips = 0
        self._reset_ready_state()

    def _reset_ready_state(self) -> None:
        # The shell's reports say that it prints a marker with its prompt.
        self._marks = False
        self._prompt_drawn = False
        self._marker_deadline = 0.0
        self._generation += 1
        self._round_trip_generation = -1
        # The state for which a round trip has been made, and when the grace after it ends.
        self._passed: tuple[int, float] = (-1, 0.0)

    def _restart_check(self, *, new_prompt: bool) -> None:
        """Forget the round trip made; with *new_prompt* also wait for the marker of another prompt."""
        with self._ready_lock:
            self._generation += 1
            if new_prompt:
                self._prompt_drawn = False
                self._marker_deadline = time.monotonic() + _MARKER_TIMEOUT

    def _note_command_start(self) -> None:
        super()._note_command_start()
        self._restart_check(new_prompt=True)

    def _note_prompt_report(self, flags: list[str]) -> None:
        super()._note_prompt_report(flags)
        self._marks = "mark" in flags
        self._restart_check(new_prompt=True)

    def hidden_write_ready(self, *, line_editor: bool, report_overdue: bool = False) -> bool:
        """True when the prompt is on the server's screen and no input on the way there started a command.

        For bash and zsh, whose reports say so, three things must hold after the last prompt report:
        no start of a command was reported; the marker printed with the prompt has arrived, or
        ``_MARKER_TIMEOUT`` has passed; and the server has answered a request made after everything
        written so far, followed by ``_START_GRACE`` for the start report of a line the shell had
        waiting.  Writing, a report and a start report begin this anew.

        Never blocks: the request is made by a thread, and a later call sees its result.  Other shells
        are only checked for a start report.
        """
        if not super().hidden_write_ready(line_editor=line_editor):
            return False
        transport = self._ssh_client.get_transport()
        with self._ready_lock:
            if not self._marks:
                return True
            if not self._prompt_drawn and time.monotonic() < self._marker_deadline:
                return False
            if transport is None or not transport.is_active():
                return False
            generation, grace_end = self._passed
            if generation == self._generation:
                return time.monotonic() >= grace_end
            if self._round_trip_generation == self._generation or self._round_trips >= _MAX_ROUND_TRIPS:
                return False
            generation = self._round_trip_generation = self._generation
            self._round_trips += 1
        threading.Thread(target=self._round_trip, args=(transport, generation), daemon=True, name="ssh-pty-round-trip").start()
        return False

    def _round_trip(self, transport: paramiko.Transport, generation: int) -> None:
        """Wait until the server has handled everything written to it before this call.

        A session channel is opened and closed again.  The server answers in the order it receives, a
        refusal (``MaxSessions``) is an answer too, and every request waits on an event of its own, so
        other users of the connection cannot answer it.  (paramiko's global requests share one event,
        which a key exchange sets as well.)
        """
        answered = False
        try:
            transport.open_session().close()
            answered = True
        except paramiko.ChannelException:
            answered = True
        except (OSError, EOFError, paramiko.SSHException) as error:
            _logger.debug("no answer from the server: %s", error)
        finally:
            with self._ready_lock:
                self._round_trips -= 1
                if generation == self._generation:
                    if answered:
                        self._passed = (generation, time.monotonic() + _START_GRACE)
                    else:
                        self._round_trip_generation = -1

    def open(self, command: str, rows: int, cols: int) -> int | None:
        """Open a PTY session channel and start the shell.

        Args:
            command: Shell command to run (e.g. ``"/bin/sh"`` or ``"/usr/bin/zsh"``).
            rows: Initial terminal height.
            cols: Initial terminal width.

        Returns:
            Always ``None`` — no out-of-band precmd pipe for SSH.
        """
        transport = self._ssh_client.get_transport()
        assert transport is not None, "SSH transport is not available"
        self._channel = transport.open_session()
        self._channel.get_pty(term="xterm-256color", width=cols, height=rows)
        self._channel.invoke_shell()
        self._reset_shell_report()
        with self._ready_lock:
            self._reset_ready_state()
        self._stop_event.clear()
        return None

    def write(self, data: bytes) -> None:
        """Write raw bytes to the remote shell's stdin."""
        assert self._channel is not None
        # A line that is entered makes the shell draw another prompt, or start a command.
        keys = BRACKETED_PASTE.sub("", data.decode("utf-8", errors="replace"))
        self._restart_check(new_prompt="\r" in keys or "\n" in keys)
        self._channel.send(data)

    def resize(self, rows: int, cols: int) -> None:
        """Resize the remote PTY."""
        if self._channel is not None:
            with contextlib.suppress(OSError, paramiko.SSHException):
                self._channel.resize_pty(width=cols, height=rows)

    def resume(self) -> None:
        """No-op — no SIGSTOP synchronisation over SSH."""

    def attach_readers(
        self,
        loop: asyncio.AbstractEventLoop,
        recv_queue: asyncio.Queue[list[object]],
    ) -> None:
        """Start the reader thread that forwards channel output to *recv_queue*."""
        self._loop = loop
        self._recv_queue = recv_queue
        channel = self._channel
        assert channel is not None
        stop_event = self._stop_event

        def _read_loop() -> None:
            while not stop_event.is_set():
                try:
                    data = channel.recv(65536)
                except (OSError, paramiko.SSHException):
                    if not stop_event.is_set():
                        loop.call_soon_threadsafe(recv_queue.put_nowait, ["disconnect", 1])
                    return
                if not data:
                    if not stop_event.is_set():
                        loop.call_soon_threadsafe(recv_queue.put_nowait, ["disconnect", 1])
                    return
                self._process_chunk(data, loop, recv_queue)

        self._reader_thread = threading.Thread(
            target=_read_loop,
            daemon=True,
            name="ssh-pty-reader",
        )
        self._reader_thread.start()

    def detach_readers(self) -> None:
        """Signal the reader thread to stop without generating a disconnect message."""
        self._stop_event.set()
        if self._channel is not None:
            with contextlib.suppress(OSError, paramiko.SSHException):
                self._channel.close()

    def teardown(self) -> None:
        """Close the SSH channel. Does not close the underlying SSHClient."""
        if self._channel is not None:
            with contextlib.suppress(OSError, paramiko.SSHException):
                self._channel.close()
            self._channel = None
