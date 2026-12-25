"""The QA runner: its passes, and how CI splits them between two jobs without losing or repeating a test."""

import itertools
import os
import re
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

from tools import qa

_REPOSITORY = Path(__file__).parent.parent.parent
_REAL_SERVER_LABEL = "Real-server tests (serial)"


def _steps(monkeypatch: pytest.MonkeyPatch, *options: str) -> dict[str, list[str]]:
    """The commands that ``qa`` runs with *options*, by label."""
    steps: dict[str, list[str]] = {}

    def _record(label: str, _style: str, cmd: list[str], _ok_codes: tuple[int, ...] = (0,)) -> bool:
        steps[label] = cmd
        return True

    monkeypatch.setattr(qa, "run_step", _record)
    monkeypatch.setattr(sys, "argv", ["qa", *options])
    qa.main()
    return steps


def test_real_server_pass_reports_skip_reasons(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "-rs" in _steps(monkeypatch)[_REAL_SERVER_LABEL]


def test_without_options_every_check_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    assert list(_steps(monkeypatch)) == ["Ruff Lint", "Ruff Format", "Type Check", "Tests", "Wall-clock tests (serial)", _REAL_SERVER_LABEL]


def test_the_two_real_server_options_complement_each_other(monkeypatch: pytest.MonkeyPatch) -> None:
    everything = _steps(monkeypatch)
    without = _steps(monkeypatch, "--no-real-server-tests")
    only = _steps(monkeypatch, "--only-real-server-tests")
    assert list(only) == [_REAL_SERVER_LABEL]
    assert list(without) == [label for label in everything if label != _REAL_SERVER_LABEL]
    assert {**without, **only} == everything


@pytest.mark.parametrize(
    "options",
    [
        ["--only-real-server-tests", "--no-real-server-tests"],
        ["--only-real-server-tests", "--no-tests"],
        ["--only-real-server-tests", "--no-integration-tests"],
    ],
)
def test_options_that_would_run_nothing_are_refused(monkeypatch: pytest.MonkeyPatch, options: list[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        _steps(monkeypatch, *options)
    assert exit_info.value.code == 2


def _ci_qa_options() -> list[list[str]]:
    """The options of every ``uv run qa`` that the CI workflow runs."""
    workflow = yaml.safe_load((_REPOSITORY / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    commands = [shlex.split(step["run"]) for job in workflow["jobs"].values() for step in job["steps"] if "run" in step]
    return [command[3:] for command in commands if command[:3] == ["uv", "run", "qa"]]


def _marker_expression(command: list[str]) -> str:
    """The ``-m`` expression of a test pass, after checking that nothing else in the command selects tests."""
    assert command[:4] == ["uv", "run", "pytest", "-m"], command
    assert command[5:] in ([], ["-n", "0"], ["-n", "0", "-rs"]), command
    return command[4]


def test_the_ci_passes_cover_every_test_exactly_once(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Passes select by markers only, so one test per combination of the markers stands for every collected test."""
    commands = [command for options in _ci_qa_options() for command in _steps(monkeypatch, *options).values()]
    expressions = [_marker_expression(command) for command in commands if command[2] == "pytest"]
    markers = sorted({word for expression in expressions for word in re.findall(r"\w+", expression)} - {"and", "or", "not"})
    combinations = [chosen for size in range(len(markers) + 1) for chosen in itertools.combinations(markers, size)]
    lines = ["import pytest"]
    for number, chosen in enumerate(combinations):
        lines.extend(f"@pytest.mark.{marker}" for marker in chosen)
        lines.append(f"def test_{number}() -> None: pass")
    (tmp_path / "test_sample.py").write_text("\n".join(lines) + "\n")
    (tmp_path / "pytest.ini").write_text("[pytest]\nmarkers =\n" + "".join(f"    {marker}: sample\n" for marker in markers))
    environment = {name: value for name, value in os.environ.items() if name != "PYTEST_ADDOPTS"}

    selected: list[str] = []
    for expression in expressions:
        command = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "-m", expression]
        result = subprocess.run(command, cwd=tmp_path, env=environment, capture_output=True, text=True, check=True)
        selected.extend(line for line in result.stdout.splitlines() if "::" in line)

    assert sorted(selected) == sorted(f"test_sample.py::test_{number}" for number in range(len(combinations)))


def _added_pytest_options(workflow: dict[str, Any]) -> list[str]:
    """Every ``PYTEST_ADDOPTS`` of *workflow*, set for the whole workflow, a job or a step."""
    jobs = workflow["jobs"].values()
    scopes = [workflow, *jobs, *(step for job in jobs for step in job["steps"])]
    return [scope["env"]["PYTEST_ADDOPTS"] for scope in scopes if "PYTEST_ADDOPTS" in scope.get("env", {})]


def test_pytest_options_are_found_at_every_level_of_a_workflow() -> None:
    workflow = yaml.safe_load("""
        env: {PYTEST_ADDOPTS: -k workflow}
        jobs:
          job:
            env: {PYTEST_ADDOPTS: -m job}
            steps:
              - env: {PYTEST_ADDOPTS: --deselect step}
              - env: {OTHER: value}
              - run: command
    """)
    assert _added_pytest_options(workflow) == ["-k workflow", "-m job", "--deselect step"]


def test_the_configured_pytest_options_select_no_tests() -> None:
    """``addopts`` and the CI's ``PYTEST_ADDOPTS`` apply to every pass, so a selection there would lose tests."""
    project = tomllib.loads((_REPOSITORY / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["tool"]["pytest"]["ini_options"]["addopts"] == "--import-mode=importlib"
    workflow = yaml.safe_load((_REPOSITORY / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    assert _added_pytest_options(workflow) == ["-n 4 --dist worksteal -v"]
