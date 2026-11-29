"""The navigator and nova_edit keep independent themes: each reads only its own config directory (REQ-19, REQ-20).

Both apps run on their real default config directories (`~/.config/nova-navigator`, `~/.config/nova-edit`),
with HOME redirected to a temporary directory. Each test first checks that an app reads its own setting
(positive control), so a pass cannot come from an app that reads nothing.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from nova_editor.app import build_app
from nova_editor.settings import EditSettings
from nova_navigator.config import conf_, loader
from nova_navigator.nova_navigator import NovaNavigator
from tests.nova_navigator.themes.support import MY_BLUE


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Redirect HOME and reload the navigator's config from the default directory under it."""
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    monkeypatch.setenv("HOME", str(home_dir))
    # The navigator computes its config directory at import time; recompute it from the redirected HOME.
    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", home_dir / ".config" / "nova-navigator")
    previous = dict(vars(conf_))
    conf_.load_all_configs()
    yield home_dir
    vars(conf_).clear()
    vars(conf_).update(previous)


def _navigator_dir(home: Path) -> Path:
    return home / ".config" / "nova-navigator"


def _edit_dir(home: Path) -> Path:
    return home / ".config" / "nova-edit"


def test_navigator_setting_does_not_affect_nova_edit(home: Path) -> None:
    _navigator_dir(home).mkdir(parents=True, exist_ok=True)
    (_navigator_dir(home) / "settings.toml").write_text('[general]\ntheme = "nord"\n')
    conf_.load_all_configs()
    assert NovaNavigator().theme == "nord"  # positive control: the navigator reads its own setting
    assert build_app([]).theme == "nova-dark"


def test_nova_edit_setting_does_not_affect_the_navigator(home: Path) -> None:
    EditSettings(_edit_dir(home)).save_theme("nord")
    assert build_app([]).theme == "nord"  # positive control: nova_edit reads its own setting
    assert NovaNavigator().theme == "nova-dark"


def test_navigator_user_themes_are_not_loaded_by_nova_edit(home: Path) -> None:
    user_dir = _navigator_dir(home) / "themes"
    user_dir.mkdir(parents=True)
    (user_dir / "mine.toml").write_text(MY_BLUE)
    assert NovaNavigator().theme_service.is_available("mine")  # positive control: the navigator loads the file
    app = build_app([])
    assert "mine" not in app.theme_names
    assert "mine" not in app.available_themes
