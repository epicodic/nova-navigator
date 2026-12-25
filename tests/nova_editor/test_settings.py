"""Tests for the nova_edit settings file."""

from pathlib import Path

import pytest

from nova_editor.settings import EditSettings


def test_missing_file_has_no_saved_theme(tmp_path: Path) -> None:
    assert EditSettings(tmp_path / "nope").theme == ""


def test_save_then_reload_round_trips(tmp_path: Path) -> None:
    EditSettings(tmp_path / "cfg").save_theme("nord")
    assert (tmp_path / "cfg" / "settings.toml").read_text().count("nord") == 1
    assert EditSettings(tmp_path / "cfg").theme == "nord"


def test_other_keys_are_preserved(tmp_path: Path) -> None:
    (tmp_path / "settings.toml").write_text('[other]\nkeep = 1\n\n[general]\ntheme = "gruvbox"\n')
    settings = EditSettings(tmp_path)
    assert settings.theme == "gruvbox"
    settings.save_theme("nord")
    text = (tmp_path / "settings.toml").read_text()
    assert "keep = 1" in text
    assert EditSettings(tmp_path).theme == "nord"


def test_unparsable_file_reads_as_no_theme(tmp_path: Path) -> None:
    (tmp_path / "settings.toml").write_text("this is [not toml")
    assert EditSettings(tmp_path).theme == ""


def test_non_string_theme_reads_as_no_theme(tmp_path: Path) -> None:
    (tmp_path / "settings.toml").write_text("[general]\ntheme = 5\n")
    assert EditSettings(tmp_path).theme == ""


def test_failed_save_leaves_theme_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "settings.toml").write_text('[general]\ntheme = "gruvbox"\n')
    settings = EditSettings(tmp_path)

    def fail(_self: Path, *_args: object, **_kwargs: object) -> int:
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_text", fail)
    with pytest.raises(OSError, match="disk full"):
        settings.save_theme("nord")
    assert settings.theme == "gruvbox"


def test_save_error_raises_oserror(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(NotADirectoryError):
        EditSettings(blocker / "sub").save_theme("nord")
