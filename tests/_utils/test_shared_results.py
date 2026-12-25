"""``shared_result`` computes each key once and stores no failure."""

from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from tests._utils.shared_results import run_directory, shared_result


def test_a_value_is_computed_once_per_key(tmp_path: Path) -> None:
    computed: list[str] = []

    def compute(value: str) -> str:
        computed.append(value)
        return value

    assert shared_result(tmp_path, "a", lambda: compute("first")) == "first"
    assert shared_result(tmp_path, "a", lambda: compute("second")) == "first"
    assert shared_result(tmp_path, "b", lambda: compute("third")) == "third"
    assert computed == ["first", "third"]


def test_a_failure_is_not_stored(tmp_path: Path) -> None:
    def fail() -> str:
        raise RuntimeError("broken render")

    with pytest.raises(RuntimeError):
        shared_result(tmp_path, "a", fail)
    assert shared_result(tmp_path, "a", lambda: "fine") == "fine"


@pytest.mark.parametrize("worker", [False, True], ids=["own-run", "xdist-worker"])
def test_only_an_xdist_worker_shares_the_directory_above_its_own(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, worker: bool) -> None:
    """A pytest started from inside a worker inherits the worker's environment but is a run of its own."""
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw0")
    base = tmp_path / "base"
    base.mkdir()
    config = cast("pytest.Config", SimpleNamespace(**({"workerinput": {}} if worker else {})))
    factory = cast("pytest.TempPathFactory", SimpleNamespace(getbasetemp=lambda: base))
    assert run_directory(config, factory, "shared") == (tmp_path if worker else base) / "shared"
