"""A user theme can no longer build on the removed Gruvbox theme (ACT11, DEC-41 ruling 7)."""

from __future__ import annotations

from pathlib import Path

from nova_widgets.theme import SHIPPED_ORDER, load_themes, shipped_themes_dir


def test_gruvbox_is_not_shipped() -> None:
    assert "gruvbox" not in SHIPPED_ORDER
    assert "gruvbox" not in load_themes([shipped_themes_dir()]).themes


def test_user_theme_with_removed_gruvbox_base_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "mine.toml").write_text('base = "gruvbox"\ndark = true\n\n[ui]\nprimary = "#010203"\n', encoding="utf-8")
    result = load_themes([shipped_themes_dir(), tmp_path])
    assert "mine" not in result.themes
    assert any("unknown base 'gruvbox'" in str(error) for error in result.errors)
