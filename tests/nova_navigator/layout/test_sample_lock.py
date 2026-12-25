"""Parallel workers share the fixed sample directory: none waits for another's renders, and the last one removes it."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.nova_navigator.layout import layers


@pytest.fixture(autouse=True)
def _own_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Own paths: the real sample is in use by other tests and workers."""
    monkeypatch.setattr(layers, "SAMPLE_ROOT", tmp_path / "sample-root")
    monkeypatch.setattr(layers, "LOCK_PATH", tmp_path / "sample-root.lock")


@pytest.mark.timeout(10)  # a second user that has to wait for the first one never gets the sample
def test_a_second_user_joins_without_waiting_and_the_last_one_removes_the_sample() -> None:
    with layers.shared_sample() as first:
        with layers.shared_sample() as second:
            assert second == first
        assert (first / "hello.py").exists(), "removed while a user was left"
    assert not layers.SAMPLE_ROOT.exists()


def test_the_first_user_rebuilds_a_leftover_sample() -> None:
    stale = layers.SAMPLE_ROOT / "sample" / "stale.txt"
    stale.parent.mkdir(parents=True)
    stale.write_text("left by a killed run", encoding="utf-8")

    with layers.shared_sample() as sample:
        assert not stale.exists()
        assert (sample / "hello.py").exists()
