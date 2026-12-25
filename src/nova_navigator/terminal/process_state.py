"""What Linux tells about a running shell and its programs, read from ``/proc``.

Used by ``LocalPtyBackend`` to decide whether hidden input would reach the shell's line editor.
Every function answers for the moment of the call, and answers None or False for a process that has ended
or that may not be inspected.
"""

from __future__ import annotations

import os
import platform
import stat
from collections.abc import Iterator
from enum import Enum, auto
from typing import NamedTuple


class _Syscalls(NamedTuple):
    read: int
    # Calls that wait for one of several files: poll, select and epoll in their variants.
    polls: frozenset[int]


# Numbers of the system calls, which differ between the architectures.
_SYSCALLS = {
    "x86_64": _Syscalls(0, frozenset({7, 23, 232, 270, 271, 281, 441})),
    "aarch64": _Syscalls(63, frozenset({22, 72, 73, 441})),
}.get(platform.machine())

# The device of /dev/tty, which stands for the controlling terminal of whoever opened it.
_DEV_TTY = os.makedev(5, 0)

# Kernel functions in which a shell waits for a program or a signal, not for its terminal.
_BUSY_WCHANS = ("do_wait", "sigsuspend", "do_sigsuspend")


class Wait(Enum):
    """What a sleeping process waits in."""

    TTY_READ = auto()
    """A read of the terminal."""
    POLL = auto()
    """A wait for one of several files, as a line editor does."""
    OTHER = auto()
    """Anything else: a program, a pipe, a signal."""
    UNKNOWN = auto()
    """The system does not say."""


class ProcessStat(NamedTuple):
    """Terminal related fields of ``/proc/<pid>/stat``."""

    process_group: int
    tty: int
    """Device number of the controlling terminal, 0 without one."""
    foreground_group: int
    """The foreground process group of that terminal."""


def process_stat(pid: int) -> ProcessStat | None:
    """Return the terminal related state of *pid*, or None when it cannot be read."""
    try:
        with open(f"/proc/{pid}/stat", "rb") as stat_file:
            # The command name before the last ")" may hold anything.
            fields = stat_file.read().rpartition(b")")[2].split()
    except OSError:
        return None
    # fields[0] is the state, the third field of the file.
    number = int(fields[4])
    tty = os.makedev((number >> 8) & 0xFFF, (number & 0xFF) | ((number >> 12) & 0xFFF00))
    return ProcessStat(int(fields[2]), tty, int(fields[5]))


def _innermost_pid(pid: int) -> int | None:
    """Return the ID of *pid* in its own PID namespace, which is what ``$$`` names there."""
    try:
        with open(f"/proc/{pid}/status", "rb") as status_file:
            status = status_file.read()
    except OSError:
        return None
    ids = status.partition(b"\nNSpid:")[2].partition(b"\n")[0].split()
    return int(ids[-1]) if ids else pid


def _tasks(pid: int) -> list[str]:
    try:
        return os.listdir(f"/proc/{pid}/task")
    except OSError:
        return []


def processes_below(root: int) -> Iterator[int]:
    """Yield *root* and all its descendants."""
    waiting = [root]
    while waiting:
        pid = waiting.pop()
        yield pid
        for task in _tasks(pid):
            try:
                with open(f"/proc/{pid}/task/{task}/children", "rb") as children:
                    waiting.extend(int(child) for child in children.read().split())
            except OSError:
                continue


def find_process(root: int, reported_pid: int) -> int | None:
    """Return the process at or below *root* that calls itself *reported_pid*.

    None when there is no such process or more than one: a shell in another PID namespace reports a
    number that means something else, or nothing, outside.
    """
    found = [pid for pid in processes_below(root) if _innermost_pid(pid) == reported_pid]
    return found[0] if len(found) == 1 else None


def is_still(pid: int, reported_pid: int) -> bool:
    """True while *pid* is the process that ``find_process`` returned for *reported_pid*."""
    return _innermost_pid(pid) == reported_pid


def _wait_from_wchan(path: str) -> Wait:
    """The coarser answer, for a process whose system call may not be read (Yama ``ptrace_scope`` 2 and 3)."""
    try:
        with open(f"{path}/wchan", "rb") as wchan_file:
            wchan = wchan_file.read().decode("ascii", errors="replace")
    except OSError:
        return Wait.UNKNOWN
    return Wait.OTHER if "pipe" in wchan or wchan.startswith(_BUSY_WCHANS) else Wait.UNKNOWN


def waits_in(path: str, tty: int) -> Wait:
    """Return what the thread at *path* (``/proc/<pid>`` or one of its tasks) waits in.

    Args:
        path: The ``/proc`` directory of the thread.
        tty: Device number of the terminal whose reads count as ``Wait.TTY_READ``.
    """
    if _SYSCALLS is None:
        return _wait_from_wchan(path)
    try:
        with open(f"{path}/syscall", "rb") as syscall_file:
            fields = syscall_file.read().split()
    except PermissionError:
        return _wait_from_wchan(path)
    except OSError:
        return Wait.UNKNOWN
    if not fields or not fields[0].isdigit():
        return Wait.OTHER
    number = int(fields[0])
    if number in _SYSCALLS.polls:
        return Wait.POLL
    if number != _SYSCALLS.read:
        return Wait.OTHER
    try:
        read_from = os.stat(f"{path}/fd/{int(fields[1], 16)}")
    except OSError:
        return Wait.UNKNOWN
    is_tty = stat.S_ISCHR(read_from.st_mode) and read_from.st_rdev in (tty, _DEV_TTY)
    return Wait.TTY_READ if is_tty else Wait.OTHER


def reads_of_terminal(root: int, tty: int, group: int) -> Iterator[int]:
    """Yield the processes at or below *root*, in process group *group*, that read the terminal *tty*."""
    for pid in processes_below(root):
        state = process_stat(pid)
        if state is None or state.tty != tty or state.process_group != group:
            continue
        if any(waits_in(f"/proc/{pid}/task/{task}", tty) is Wait.TTY_READ for task in _tasks(pid)):
            yield pid
