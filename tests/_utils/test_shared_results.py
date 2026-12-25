"""``shared_result`` computes each key once and stores no failure."""

from pathlib import Path

import pytest

from tests._utils.shared_results import shared_result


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
