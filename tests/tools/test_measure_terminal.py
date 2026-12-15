"""Smoke tests for the terminal measurement script."""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any


def run(*args: str) -> dict[str, Any]:
    result = subprocess.run([sys.executable, "-m", "tools.measure_terminal", *args], capture_output=True, text=True, check=True, timeout=120)
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_phases_mode_reports_feed_and_rebuild_cost() -> None:
    out = run("phases", "--workload", "plain", "--size", "300", "--cols", "100", "--rows", "30", "--scrollback", "1000")
    assert out["kind"] == "phases"
    assert out["workload"] == "plain"
    assert out["chars"] > 0
    assert out["feed_seconds"] > 0
    assert out["rebuild_ms_median"] > 0
    assert out["rebuild_ms_max"] >= out["rebuild_ms_median"]
    assert out["history_lines"] == 300 - 30 + 1
