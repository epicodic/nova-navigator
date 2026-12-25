"""Compute an expensive, deterministic value once per test run and share it between the xdist workers."""

from __future__ import annotations

import fcntl
import pickle
from collections.abc import Callable
from pathlib import Path

import pytest


def run_directory(config: pytest.Config, tmp_path_factory: pytest.TempPathFactory, name: str) -> Path:
    """A directory *name* that all workers of this test run share, and no other run does."""
    base = tmp_path_factory.getbasetemp()
    if hasattr(config, "workerinput"):  # set by xdist on the config of its workers, not inherited by processes
        base = base.parent  # each worker's base lies below the one of its run
    directory = base / name
    directory.mkdir(exist_ok=True)
    return directory


def shared_result[T](directory: Path, key: str, compute: Callable[[], T]) -> T:
    """The value of *compute* for *key*: the first process computes and stores it, the others load it.

    A process that asks while another computes the same key waits for it.
    A *compute* that raises stores nothing, so the next caller computes again and sees the failure itself.
    """
    path = directory / f"{key}.pickle"
    with (directory / f"{key}.lock").open("w") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        if path.exists():
            return pickle.loads(path.read_bytes())
        value = compute()
        part = path.with_suffix(".part")
        part.write_bytes(pickle.dumps(value))
        part.replace(path)  # a killed writer leaves no half-written value behind
        return value
