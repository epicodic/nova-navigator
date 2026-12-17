import gc
from collections.abc import Iterator

import pytest

from nova_navigator import debug_analytics, gc_tuning
from nova_navigator import main as main_module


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


def test_main_enables_gc_tuning(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[bool] = []

    class _FakeApp:
        def __init__(self, *, tune_gc: bool = False) -> None:
            created.append(tune_gc)

        def run(self) -> None:
            pass

    monkeypatch.delenv("NN_PROFILE", raising=False)
    monkeypatch.setattr(main_module, "NovaNavigator", _FakeApp)
    monkeypatch.setattr(debug_analytics, "cleanup", lambda: None)
    main_module.main([])
    assert created == [True]
