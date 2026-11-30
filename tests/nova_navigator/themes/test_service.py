"""Tests for the Textual-free navigator ThemeService."""

from __future__ import annotations

from pathlib import Path

from nova_navigator.themes import ThemeNotice, ThemeService

SHIPPED = [
    "nova-dark",
    "nova-light",
    "mc-classic",
    "nord",
    "breeze-dark",
    "breeze-classic",
    "oxygen",
    "oxygen-dark",
    "solarized-dark",
    "solarized-light",
]

MY_BLUE = 'base = "nord"\ndark = true\n\n[ui]\nprimary = "#010203"\n'
OVERRIDE = 'base = "nova-dark"\ndark = true\n\n[ui]\nprimary = "#0A0B0C"\n'
INVALID = 'dark = true\n\n[ui]\nprimary = "not-a-color"\n'


def _write(user_dir: Path, filename: str, text: str) -> None:
    user_dir.mkdir(parents=True, exist_ok=True)
    (user_dir / filename).write_text(text)


def _titles(notices: list[ThemeNotice]) -> list[str]:
    return [n.title for n in notices]


def test_fresh_config_uses_nova_dark(tmp_path: Path) -> None:
    service = ThemeService(tmp_path / "themes", "nova-dark")
    assert service.initial_name == "nova-dark"
    assert service.notices == []


def test_saved_shipped_theme_is_used(tmp_path: Path) -> None:
    service = ThemeService(tmp_path / "themes", "nord")
    assert service.initial_name == "nord"
    assert service.notices == []


def test_missing_user_dir_is_silent_and_names_are_shipped_set(tmp_path: Path) -> None:
    service = ThemeService(tmp_path / "does-not-exist", "nova-dark")
    assert service.names == SHIPPED
    assert set(service.themes) == set(SHIPPED)
    assert service.notices == []


def test_non_toml_files_are_ignored(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    _write(user_dir, "notes.txt", "hello")
    service = ThemeService(user_dir, "nova-dark")
    assert service.names == SHIPPED
    assert service.notices == []


def test_valid_user_theme_is_listed_after_shipped(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    _write(user_dir, "my-blue.toml", MY_BLUE)
    service = ThemeService(user_dir, "my-blue", pairs=())  # contrast warnings are tested in test_contrast_service
    assert service.names == [*SHIPPED, "my-blue"]
    assert service.initial_name == "my-blue"
    assert service.is_available("my-blue")
    assert not service.is_available("nope")
    assert service.notices == []


def test_invalid_file_is_skipped_with_one_notice(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    _write(user_dir, "bad.toml", INVALID)
    service = ThemeService(user_dir, "nova-dark")
    assert "bad" not in service.themes
    assert len(service.notices) == 1
    notice = service.notices[0]
    assert notice.title == "Theme file skipped"
    assert notice.severity == "warning"
    assert "bad.toml" in notice.message
    assert "primary" in notice.message


def test_two_invalid_files_give_two_notices(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    _write(user_dir, "bad1.toml", INVALID)
    _write(user_dir, "bad2.toml", INVALID)
    service = ThemeService(user_dir, "nova-dark")
    assert _titles(service.notices) == ["Theme file skipped", "Theme file skipped"]
    assert sorted("bad1.toml" in n.message for n in service.notices) == [False, True]


def test_valid_override_of_shipped_name_replaces_it_and_is_listed_once(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    _write(user_dir, "nord.toml", OVERRIDE)
    service = ThemeService(user_dir, "nord", pairs=())
    assert service.themes["nord"].ui["primary"] == "#0A0B0C"
    assert service.names == SHIPPED
    assert service.notices == []


def test_invalid_override_keeps_shipped_and_notifies(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    _write(user_dir, "nord.toml", INVALID)
    service = ThemeService(user_dir, "nord")
    assert service.themes["nord"].ui["background"] == "#2E3440"
    assert service.names == SHIPPED
    assert _titles(service.notices) == ["Theme file skipped"]


def test_deleted_saved_user_theme_falls_back_with_notice_then_restored(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    service = ThemeService(user_dir, "my-blue")
    assert service.initial_name == "nova-dark"
    assert len(service.notices) == 1
    notice = service.notices[0]
    assert notice.title == "Theme not available"
    assert notice.severity == "warning"
    assert notice.message == "Theme 'my-blue' was not found; using nova-dark. The saved setting is unchanged."

    _write(user_dir, "my-blue.toml", MY_BLUE)
    restored = ThemeService(user_dir, "my-blue", pairs=())
    assert restored.initial_name == "my-blue"
    assert restored.notices == []


def test_invalid_saved_user_theme_gives_file_notice_then_fallback_notice(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    _write(user_dir, "my-blue.toml", INVALID)
    service = ThemeService(user_dir, "my-blue")
    assert service.initial_name == "nova-dark"
    assert _titles(service.notices) == ["Theme file skipped", "Theme not available"]


def test_empty_saved_value_means_not_saved(tmp_path: Path) -> None:
    for saved in ("", "   "):
        service = ThemeService(tmp_path / "themes", saved)
        assert service.initial_name == "nova-dark"
        assert service.notices == []


def test_user_dir_that_is_a_file_is_reported_once(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    user_dir.write_text("not a directory")
    service = ThemeService(user_dir, "nova-dark")
    assert len(service.notices) == 1
    assert service.names == SHIPPED
