from pathlib import Path

import pytest

from nova_navigator import nova_navigator as nn_module
from nova_navigator.config import loader
from nova_navigator.nova_navigator import NovaNavigator


async def _start(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, tune_gc: bool | None) -> list[tuple[bool, bool]]:
    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", config)
    app = NovaNavigator(config_dir=config) if tune_gc is None else NovaNavigator(config_dir=config, tune_gc=tune_gc)
    seen: list[tuple[bool, bool]] = []
    monkeypatch.setattr(
        nn_module,
        "configure_gc",
        lambda: seen.append((app.screen is app._main_screen, app._main_screen.is_mounted)),
    )
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
    return seen


@pytest.mark.asyncio
async def test_tune_gc_configures_once_after_main_screen_mounted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert await _start(tmp_path, monkeypatch, tune_gc=True) == [(True, True)]


@pytest.mark.asyncio
async def test_default_app_leaves_gc_untouched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert await _start(tmp_path, monkeypatch, tune_gc=None) == []
