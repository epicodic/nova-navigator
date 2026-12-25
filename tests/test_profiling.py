"""Opt-in pyinstrument profiling of a whole app session (NN_PROFILE)."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from nova_navigator import main as main_module
from nova_navigator.profiling import ProfileReport, profile_session, profiling_enabled


def _busy_marker_function() -> None:
    deadline = time.perf_counter() + 0.05
    while time.perf_counter() < deadline:
        pass


@pytest.mark.parametrize(
    ("environ", "expected"),
    [
        ({}, False),
        ({"NN_PROFILE": "0"}, False),
        ({"NN_PROFILE": ""}, False),
        ({"NN_PROFILE": "1"}, True),
    ],
)
def test_profiling_enabled_reads_nn_profile(environ: dict[str, str], expected: bool) -> None:
    assert profiling_enabled(environ) is expected


def test_disabled_session_writes_no_report(tmp_path: Path) -> None:
    with profile_session(enabled=False, output_dir=tmp_path) as report:
        _busy_marker_function()

    assert report.path is None
    assert list(tmp_path.iterdir()) == []


def test_enabled_session_writes_html_report_with_profiled_code(tmp_path: Path) -> None:
    with profile_session(enabled=True, output_dir=tmp_path / "profiles") as report:
        _busy_marker_function()

    assert report.path is not None
    assert report.path.parent == tmp_path / "profiles"
    assert report.path.suffix == ".html"
    assert "_busy_marker_function" in report.path.read_text(encoding="utf-8")


def _run_failing_session(output_dir: Path) -> ProfileReport:
    report = ProfileReport()
    try:
        with profile_session(enabled=True, output_dir=output_dir) as report:
            _busy_marker_function()
            raise RuntimeError("boom")
    except RuntimeError:
        return report
    raise AssertionError("session did not propagate the exception")


def test_report_is_written_when_session_raises(tmp_path: Path) -> None:
    report = _run_failing_session(tmp_path)

    assert report.path is not None
    assert report.path.exists()


def test_importing_the_app_does_not_import_pyinstrument() -> None:
    code = "import sys; import nova_navigator.main; print('pyinstrument' in sys.modules)"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, timeout=60)

    assert result.stdout.strip() == "False"


def test_missing_pyinstrument_runs_unprofiled_and_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "pyinstrument", None)  # makes the import raise ImportError
    ran = False

    with profile_session(enabled=True, output_dir=tmp_path) as report:
        ran = True

    assert ran
    assert report.path is None
    assert report.problem is not None
    assert "pyinstrument" in report.problem
    assert "nova-navigator[azure]" in report.problem, "uv tool install drops an extra that is not named again"
    assert "pipx inject nova-navigator pyinstrument" in report.problem
    assert list(tmp_path.iterdir()) == []


def test_nn_prints_the_problem_after_the_app_ended(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setitem(sys.modules, "pyinstrument", None)
    monkeypatch.setenv("NN_PROFILE", "1")
    monkeypatch.setattr(main_module, "NovaNavigator", lambda **_kwargs: SimpleNamespace(run=lambda: None))
    monkeypatch.setattr(main_module, "apply_runtime_patches", lambda: None)
    monkeypatch.setattr(main_module.debug_analytics, "cleanup", lambda: None)

    main_module.main([])

    assert "NN_PROFILE: pyinstrument is not installed" in capsys.readouterr().err
