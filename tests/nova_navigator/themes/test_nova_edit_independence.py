"""The navigator and nova_edit keep independent theme settings (REQ-19)."""

from __future__ import annotations

from pathlib import Path

from nova_editor.app import NovaEditApp
from nova_editor.settings import EditSettings
from tests.nova_navigator.themes.support import ThemeEnv


def test_navigator_setting_does_not_affect_nova_edit(theme_env: ThemeEnv, tmp_path: Path) -> None:
    theme_env.write_saved_theme("nord")
    assert NovaEditApp(settings=EditSettings(tmp_path / "edit")).theme == "nova-dark"


def test_nova_edit_setting_does_not_affect_the_navigator(theme_env: ThemeEnv, tmp_path: Path) -> None:
    EditSettings(tmp_path / "edit").save_theme("nord")
    assert theme_env.make_app().theme == "nova-dark"
