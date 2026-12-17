from __future__ import annotations

import re
from pathlib import Path, PurePath

import pytest

from nova_navigator.config import loader
from nova_navigator.config.filetypes import FileTypeConfig, Section
from nova_widgets.theme import SHIPPED_ORDER
from nova_widgets.theme.build import filetype_variable
from nova_widgets.theme.loader import load_themes, shipped_themes_dir


def test_filetypes_default_construction_has_default_section(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from nova_navigator.config import loader

    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", tmp_path)

    from nova_navigator.config.filetypes import FileTypeConfig

    cfg = FileTypeConfig.load()
    assert cfg._default_section is not None
    assert cfg._default_section.section_name == "default"


def test_filetypes_get_icon_for_video(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from nova_navigator.config import loader

    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", tmp_path)

    from nova_navigator.config.filetypes import FileTypeConfig

    cfg = FileTypeConfig.load()
    section = cfg._find_section_for_path(PurePath("movie.mp4"))
    assert section.icon == "video"


def test_filetypes_get_open_command_for_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from nova_navigator.config import loader

    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", tmp_path)

    from nova_navigator.config.filetypes import FileTypeConfig

    cfg = FileTypeConfig.load()
    cmd = cfg.get_open_command_for_file_path(PurePath("/home/user/doc.pdf"))
    assert isinstance(cmd, list)
    assert len(cmd) > 0


def test_filetypes_get_open_command_uses_target_for_substitution(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from nova_navigator.config import loader

    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", tmp_path)

    from nova_navigator.config.filetypes import FileTypeConfig

    cfg = FileTypeConfig.load()
    # Section is chosen from "path" (a video, by mimetype) but %f/%d are substituted from "target".
    cmd = cfg.get_open_command_for_file_path(PurePath("/remote/a.mp4"), target=PurePath("/local/copy/a.mp4"))
    assert isinstance(cmd, list)
    assert any("/local/copy/a.mp4" in c for c in cmd)
    assert not any("/remote/a.mp4" in c for c in cmd)


def test_filetypes_get_colors_returns_tuple(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from nova_navigator.config import loader

    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", tmp_path)

    from nova_navigator.config.filetypes import FileTypeConfig

    cfg = FileTypeConfig.load()
    color, bg = cfg.get_colors_for_filename("file.txt")
    assert isinstance(color, str) or color is None
    assert isinstance(bg, str) or bg is None


def test_filetypes_unknown_extension_uses_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from nova_navigator.config import loader

    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", tmp_path)

    from nova_navigator.config.filetypes import FileTypeConfig

    cfg = FileTypeConfig.load()
    section = cfg._find_section_for_path(PurePath("mystery.xyzzy"))
    assert section.section_name == "default"


def test_shipped_defaults_use_theme_names_only() -> None:
    sections = [s for s in FileTypeConfig.default_items() if isinstance(s, Section)]
    assert sections
    for section in sections:
        for spec in (section.color, section.background_color):
            assert spec is None or re.fullmatch(r"\$[a-z][a-z-]*", spec), (section.section_name, spec)
    assert {s.section_name: s.color for s in sections}["archives"] == "$archive"
    assert {s.section_name: s.color for s in sections}["default"] == "$default"


def test_every_default_name_exists_in_every_shipped_theme() -> None:
    sections = [s for s in FileTypeConfig.default_items() if isinstance(s, Section)]
    names = {spec[1:] for s in sections for spec in (s.color, s.background_color) if spec}
    themes = load_themes([shipped_themes_dir()]).themes
    assert len(themes) == 10
    assert set(themes) == set(SHIPPED_ORDER)
    for theme in themes.values():
        defined = {filetype_variable(key) for key in theme.filetype}
        for name in names:
            assert f"ft-{name}" in defined, (theme.name, name)


def test_get_section_for_filename(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", tmp_path)
    cfg = FileTypeConfig.load()
    assert cfg.get_section_for_filename("a.zip").section_name == "archives"
    assert cfg.get_section_for_filename("unknownthing").section_name == "default"


def test_old_user_file_with_hex_colors_loads_as_before(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", tmp_path)
    toml = """\
[default]
open = "xdg-open %f"

[archives]
mimetype = "application/zip"
color = "#FF0000"
background_color = "#000080"
"""
    (tmp_path / "filetypes.toml").write_text(toml)
    cfg = FileTypeConfig.load()
    assert cfg.get_colors_for_filename("a.zip") == ("#FF0000", "#000080")
    resolver = cfg.color_resolver
    for theme in ("nova-dark", "nova-light"):
        assert resolver.resolve("archives", "#FF0000", theme, dict) == "#FF0000"
