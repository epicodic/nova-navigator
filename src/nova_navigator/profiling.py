"""Opt-in profiling of a whole app session with pyinstrument.

Set ``NN_PROFILE=1`` to record the session; an HTML report is written on exit.
Only the main thread (the Textual event loop) is sampled; worker threads are not.
"""

from __future__ import annotations

import datetime
import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from pyinstrument import Profiler

PROFILE_ENV_VAR = "NN_PROFILE"
DEFAULT_PROFILE_DIR = Path.home() / ".cache" / "nova-navigator" / "profiles"


@dataclass
class ProfileReport:
    """Result of a profiling session; ``path`` is set once the report is written."""

    path: Path | None = None


def profiling_enabled(environ: Mapping[str, str] = os.environ) -> bool:
    """Return True when the ``NN_PROFILE`` environment variable requests profiling."""
    return environ.get(PROFILE_ENV_VAR, "0") not in ("", "0")


@contextmanager
def profile_session(enabled: bool, output_dir: Path = DEFAULT_PROFILE_DIR) -> Iterator[ProfileReport]:
    """Profile the enclosed block and write an HTML report to ``output_dir``.

    The report is also written when the block raises.
    When ``enabled`` is False the block runs unprofiled and no report is written.
    """
    report = ProfileReport()
    if not enabled:
        yield report
        return

    profiler = Profiler()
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
