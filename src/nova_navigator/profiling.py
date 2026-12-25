"""Opt-in profiling of a whole app session with pyinstrument.

Set ``NN_PROFILE=1`` to record the session; an HTML report is written on exit.
pyinstrument is not a runtime dependency: it is imported only when profiling is requested, and without it the
session runs unprofiled.
Only the main thread (the Textual event loop) is sampled; worker threads are not.
"""

from __future__ import annotations

import datetime
import importlib
import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

PROFILE_ENV_VAR = "NN_PROFILE"
MISSING_PYINSTRUMENT_MESSAGE = (
    "NN_PROFILE: pyinstrument is not installed, so this session was not profiled. "
    "Install it next to nova-navigator: uv tool install --with pyinstrument nova-navigator "
    "(if you installed the azure extra, write 'nova-navigator[azure]', or it is removed), "
    "or: pipx inject nova-navigator pyinstrument"
)
DEFAULT_PROFILE_DIR = Path.home() / ".cache" / "nova-navigator" / "profiles"


@dataclass
class ProfileReport:
    """Result of a profiling session; ``path`` is set once the report is written, ``problem`` when there can be none."""

    path: Path | None = None
    problem: str | None = None


def profiling_enabled(environ: Mapping[str, str] = os.environ) -> bool:
    """Return True when the ``NN_PROFILE`` environment variable requests profiling."""
    return environ.get(PROFILE_ENV_VAR, "0") not in ("", "0")


@contextmanager
def profile_session(enabled: bool, output_dir: Path = DEFAULT_PROFILE_DIR) -> Iterator[ProfileReport]:
    """Profile the enclosed block and write an HTML report to ``output_dir``.

    The report is also written when the block raises.
    When ``enabled`` is False the block runs unprofiled and no report is written.
    Without pyinstrument the block runs unprofiled and ``problem`` says why.
    """
    report = ProfileReport()
    if not enabled:
        yield report
        return

    try:
        profiler = importlib.import_module("pyinstrument").Profiler()
    except ImportError:
        report.problem = MISSING_PYINSTRUMENT_MESSAGE
        yield report
        return
    profiler.start()
    try:
        yield report
    finally:
        profiler.stop()
        output_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        path = output_dir / f"nn-{timestamp}-{os.getpid()}.html"
        path.write_text(profiler.output_html(), encoding="utf-8")
        report.path = path
