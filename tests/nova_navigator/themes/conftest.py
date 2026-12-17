"""Fixtures for navigator theme tests: isolated config dir, restoring the global settings afterwards."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

import nova_navigator.nova_navigator as app_module
from nova_navigator.config import conf_, loader
from nova_navigator.nova_navigator import NovaNavigator
from tests.nova_navigator.themes.support import ThemeEnv


@pytest.fixture
def theme_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[ThemeEnv]:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", config_dir)
    # Keep the host's leftover local-copy directories out of the notices these tests count.
    monkeypatch.setattr(app_module, "find_orphans", list)
    previous_settings = conf_.settings
    yield ThemeEnv(config_dir=config_dir, make_app=lambda: NovaNavigator(config_dir=config_dir))
    conf_.settings = previous_settings
