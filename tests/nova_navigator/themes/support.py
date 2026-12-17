"""Shared helpers for navigator theme tests: isolated config directory and user theme files."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from nova_navigator.nova_navigator import NovaNavigator

MY_BLUE = 'base = "nord"\ndark = true\n\n[ui]\nprimary = "#010203"\n'
INVALID = 'dark = true\n\n[ui]\nprimary = "not-a-color"\n'


@dataclass
class ThemeEnv:
    """An isolated config directory plus a factory that builds an app on it."""

    config_dir: Path
    make_app: Callable[[], NovaNavigator]

    @property
    def settings_file(self) -> Path:
        return self.config_dir / "settings.toml"

    def write_user_theme(self, filename: str, text: str) -> None:
        user_dir = self.config_dir / "themes"
        user_dir.mkdir(exist_ok=True)
        (user_dir / filename).write_text(text)

    def delete_user_theme(self, filename: str) -> None:
        (self.config_dir / "themes" / filename).unlink()

    def write_saved_theme(self, name: str) -> None:
        self.settings_file.write_text(f'[general]\ntheme = "{name}"\n')
