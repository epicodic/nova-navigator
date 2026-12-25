"""Summaries of NN_PROFILE pyinstrument HTML reports."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from tools.profile_summary import load_session, summarize


def _frame(function: str, file: str, seconds: float, children: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"identifier": f"{function}\x00{file}\x001", "time": seconds, "attributes": {}, "children": children or []}


def _self(seconds: float) -> dict[str, Any]:
    return {"identifier": "[self]", "time": seconds, "attributes": {}, "children": []}


SESSION: dict[str, Any] = {
    "session": {"duration": 10.0, "cpu_time": 4.5},
    "frame_tree": _frame(
        "main",
        "/w/src/app/main.py",
        10.0,
        [
            _frame("select", "/usr/lib/python3.12/selectors.py", 6.0, [_self(6.0)]),
            _frame("work", "/w/src/app/work.py", 4.0, [_self(1.0), _frame("helper", "/w/src/app/helper.py", 3.0, [_self(3.0)])]),
        ],
    ),
}


def _write_report(path: Path) -> Path:
    path.write_text(f"<html><script>const sessionData = {json.dumps(SESSION)};</script></html>", encoding="utf-8")
    return path


def test_load_session_extracts_embedded_json(tmp_path: Path) -> None:
    assert load_session(_write_report(tmp_path / "r.html")) == SESSION


def test_summary_separates_idle_from_busy_time() -> None:
    summary = summarize(SESSION)
    assert summary.wall_seconds == 10.0
    assert summary.cpu_seconds == 4.5
    assert summary.idle_seconds == 6.0
    assert summary.busy_seconds == 4.0


def test_inclusive_ranking_with_filter() -> None:
    summary = summarize(SESSION, name_filter="app/")
    assert summary.top == [(4.0, "main (app/main.py:1)"), (4.0, "work (app/work.py:1)"), (3.0, "helper (app/helper.py:1)")]


def test_self_time_ranking() -> None:
    summary = summarize(SESSION, self_time=True)
    assert summary.top == [(3.0, "helper (app/helper.py:1)"), (1.0, "work (app/work.py:1)")]


def test_top_limits_the_ranking() -> None:
    assert len(summarize(SESSION, top=1).top) == 1


def test_cli_prints_totals_and_ranking(tmp_path: Path) -> None:
    report = _write_report(tmp_path / "r.html")
    result = subprocess.run([sys.executable, "-m", "tools.profile_summary", str(report), "--filter", "helper"], capture_output=True, text=True, check=True, timeout=60)
    assert "idle 6.0 s" in result.stdout
    assert "busy 4.0 s" in result.stdout
    assert "helper (app/helper.py:1)" in result.stdout
    assert "work (" not in result.stdout
