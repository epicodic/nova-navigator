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
import functools
import logging
import threading
import time
import weakref
from collections.abc import Callable
from typing import Any, cast

import paramiko
from paramiko.common import MSG_CHANNEL_FAILURE, MSG_CHANNEL_SUCCESS, cMSG_CHANNEL_REQUEST

from nova_navigator.terminal.pty_backend import BRACKETED_PASTE, PtyBackend

_logger = logging.getLogger(__name__)

__all__ = ["SshPtyBackend"]

# Seconds the server's shell gets to report the start of a line it has received.
_START_GRACE = 0.1
# Seconds after which a prompt counts as drawn although its marker did not come.
_MARKER_TIMEOUT = 5.0
# Seconds after which a request counts as answered by a server that has never answered one.
_ANSWER_TIMEOUT = 5.0
# A request on the shell's channel that does nothing.  The name is the one OpenSSH uses to ask a client
# for a sign of life, so servers and gateways know it; a server answers it with "failure" (RFC 4254, 5.4).
_REQUEST_TYPE = "keepalive@openssh.com"

# Who takes the replies to the channel requests of a shell's channel.
_reply_receivers: weakref.WeakKeyDictionary[paramiko.Channel, Callable[[], None]] = weakref.WeakKeyDictionary()


def _receive_replies(channel: paramiko.Channel, receiver: Callable[[], None]) -> None:
    """Call *receiver* in the transport's thread for every reply to a request on *channel*.

    paramiko closes a channel when a request on it fails, so the replies of this channel must not
    reach its own handlers.  Only this transport is changed, and other channels are handled as before.
    """
    transport = cast("Any", channel.get_transport())
    _reply_receivers[channel] = receiver
    table = dict(transport._channel_handler_table)
    for message_type in (MSG_CHANNEL_SUCCESS, MSG_CHANNEL_FAILURE):
        original = table[message_type]
        if not getattr(original, "routes_replies", False):
            table[message_type] = _reply_handler(original)
    transport._channel_handler_table = table


def _reply_handler(original: Callable[[paramiko.Channel, paramiko.Message], None]) -> Callable[[paramiko.Channel, paramiko.Message], None]:
    def handle(channel: paramiko.Channel, message: paramiko.Message) -> None:
        receiver = _reply_receivers.get(channel)
        if receiver is None:
            original(channel, message)
        else:
            receiver()

    cast("Any", handle).routes_replies = True
    return handle


class _Requests:
    """The requests made on one shell channel; its replies come in the order of the requests."""

    def __init__(self) -> None:
        self.sent = 0
        self.answered = 0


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
        # The state of hidden_write_ready, shared by the event loop, the reader and the transport.
        self._ready_lock = threading.Lock()
        # Counts what may have changed the shell's state; an answer counts for the state its request was made in.
        self._generation = 0
        self._requests = _Requests()
        self._reset_ready_state()

    def _reset_ready_state(self) -> None:
        # The shell's reports say that it prints a marker with its prompt.
        self._marks = False
        self._prompt_drawn = False
        self._marker_deadline = 0.0
        self._generation += 1
        # The latest request: the state it was made in, its number and when it was made.
        self._asked: tuple[int, int, float] = (-1, 0, 0.0)
        # The state whose request has been answered, and when the grace after that ends.
        self._passed: tuple[int, float] = (-1, 0.0)

    def _restart_check(self, *, new_prompt: bool) -> None:
        """Forget the answer received; with *new_prompt* also wait for the marker of another prompt."""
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

        The request is one on the shell's own channel: it takes no session and the server handles it
        behind the input.  A server that has never answered a request is given ``_ANSWER_TIMEOUT``
        instead; one that has answered before is waited for.

        Never blocks: the answer arrives in the transport's thread, and a later call sees it.  Other
        shells are only checked for a start report.
        """
        if not super().hidden_write_ready(line_editor=line_editor):
            return False
        transport = self._ssh_client.get_transport()
        channel = self._channel
        with self._ready_lock:
            if not self._marks:
                return True
            now = time.monotonic()
            if not self._prompt_drawn and now < self._marker_deadline:
                return False
            if transport is None or not transport.is_active() or channel is None or channel.closed:
                return False
            generation, grace_end = self._passed
            if generation == self._generation:
                return now >= grace_end
            generation, _, asked_at = self._asked
            if generation == self._generation:
                return not self._requests.answered and now >= asked_at + _ANSWER_TIMEOUT
        self._ask(channel)
        return False

    def _ask(self, channel: paramiko.Channel) -> None:
        """Send a request for the present state.

        Not under ``_ready_lock``: the transport's thread takes it for a reply, and sending may wait
        for that thread.
        """
        transport = cast("Any", channel.get_transport())
        # During a key exchange sending blocks; a later call asks.
        if not transport.clear_to_send.is_set():
            return
        message = paramiko.Message()
        message.add_byte(cMSG_CHANNEL_REQUEST)
        message.add_int(cast("Any", channel).remote_chanid)
        message.add_string(_REQUEST_TYPE)
        message.add_boolean(True)
        with self._ready_lock:
            requests, before = self._requests, self._asked
            requests.sent += 1
            self._asked = asked = (self._generation, requests.sent, time.monotonic())
        try:
            transport._send_user_message(message)
        except (OSError, EOFError, paramiko.SSHException) as error:
            _logger.debug("the request was not sent: %s", error)
            with self._ready_lock:
                if self._asked == asked:
                    requests.sent -= 1
                    self._asked = before

    def _note_answer(self, requests: _Requests) -> None:
        """Count a reply to a request; called in the transport's thread."""
        with self._ready_lock:
            requests.answered += 1
            generation, number, _ = self._asked
            if requests is self._requests and generation == self._generation and requests.answered == number:
                self._passed = (generation, time.monotonic() + _START_GRACE)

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
        requests = _Requests()
        _receive_replies(self._channel, functools.partial(self._note_answer, requests))
        with self._ready_lock:
            self._requests = requests
            self._reset_ready_state()
        # Shows early whether the server answers at all; the answer counts for no state.
        self._ask(self._channel)
        with self._ready_lock:
            self._asked = (-1, 0, 0.0)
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
