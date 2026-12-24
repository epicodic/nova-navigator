"""Smoke tests for the terminal measurement script."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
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


def test_e2e_mode_reports_throughput_and_lag() -> None:
    out = run("e2e", "--workload", "sgr", "--size", "300", "--cols", "100", "--rows", "30")
    assert out["kind"] == "e2e"
    assert out["seconds"] > 0
    assert out["mchars_per_second"] > 0
    assert out["ticks"] > 0
    assert out["lag_ms_max"] >= out["lag_ms_p95"] >= 0
    assert "profile" not in out


def test_e2e_mode_writes_profile_report(tmp_path: Path) -> None:
    out = run("e2e", "--workload", "plain", "--size", "200", "--profile", str(tmp_path))
    report = Path(out["profile"])
    assert report.parent == tmp_path
    assert report.suffix == ".html"
    assert "_feed_stdout" in report.read_text(encoding="utf-8")
