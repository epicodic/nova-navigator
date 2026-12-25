"""What Linux tells about a running shell and its programs, read from ``/proc``.

Used by ``LocalPtyBackend`` to decide whether hidden input would reach the shell's line editor.
Every function answers for the moment of the call, and answers None or False for a process that has ended
or that may not be inspected.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import NamedTuple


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
