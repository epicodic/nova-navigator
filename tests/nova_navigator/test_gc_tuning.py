import gc
from collections.abc import Iterator

import pytest

from nova_navigator import gc_tuning


class _RecordingGc:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def collect(self) -> int:
        self.calls.append("collect")
        return 0

    def freeze(self) -> None:
        self.calls.append("freeze")


def test_configure_gc_collects_then_freezes(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _RecordingGc()
    monkeypatch.setattr(gc_tuning, "gc", fake)
    gc_tuning.configure_gc()
    assert fake.calls == ["collect", "freeze"]


@pytest.fixture
def _unfreeze() -> Iterator[None]:
    yield
    gc.unfreeze()


@pytest.mark.usefixtures("_unfreeze")
def test_configure_gc_moves_objects_to_permanent_generation() -> None:
    before = gc.get_freeze_count()
    gc_tuning.configure_gc()
    assert gc.get_freeze_count() > before
