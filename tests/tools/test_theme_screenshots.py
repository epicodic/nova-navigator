"""Tests for the theme screenshot generator (tools.theme_screenshots)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from nova_navigator import session_state
from nova_navigator.config import conf_
from nova_widgets.theme.install import SHIPPED_ORDER
from tools import theme_screenshots as ts


@pytest.fixture(autouse=True)
def _restore_global_config() -> Iterator[None]:
    """Renders load configs into the global ``conf_``; restore its state so later tests see none of it."""
    previous = dict(vars(conf_))
    yield
    vars(conf_).clear()
    vars(conf_).update(previous)


def test_screenshot_themes_are_the_shipped_themes() -> None:
    assert set(ts.THEMES) == set(SHIPPED_ORDER)


def test_menu_highlight_view_is_registered() -> None:
    assert "menu-highlight" in ts.VIEWS


def test_build_sample_has_every_kind(tmp_path: Path) -> None:
    sample = ts.build_sample(tmp_path)
    assert sample == tmp_path / "sample"
    assert (sample / "hello.py").is_file()
    assert os.access(sample / "run.sh", os.X_OK)
    assert (sample / "link_to_hello").is_symlink()
    assert (sample / "link_to_hello").exists()
    assert (sample / "broken_link").is_symlink()
    assert not (sample / "broken_link").exists()
    assert (sample / "archive.tar.gz").is_file()
    assert (sample / "pixel.png").read_bytes().startswith(b"\x89PNG")
    assert (sample / "subdir").is_dir()
    assert int((sample / "hello.py").stat().st_mtime) == ts.FIXED_MTIME


def test_build_sample_is_repeatable(tmp_path: Path) -> None:
    data = (ts.build_sample(tmp_path) / "archive.tar.gz").read_bytes()
    assert (ts.build_sample(tmp_path) / "archive.tar.gz").read_bytes() == data


def test_terminal_payload_covers_all_color_modes() -> None:
    payload = ts.terminal_payload()
    for code in (*range(30, 38), *range(90, 98), *range(40, 48), *range(100, 108)):
        assert f"\x1b[{code}m" in payload
    assert "\x1b[39;49m" in payload
    assert "\x1b[38;5;" in payload
    assert "\x1b[48;5;" in payload
    assert "\x1b[38;2;" in payload
    assert "\x1b[48;2;" in payload


@pytest.mark.asyncio
@pytest.mark.parametrize("view", list(ts.VIEWS))
async def test_every_view_renders(tmp_path: Path, view: str) -> None:
    sample = ts.build_sample(tmp_path / "root")
    svg = await ts.render_view("nova-dark", view, sample, tmp_path / "config")
    assert svg.lstrip().startswith("<svg")


@pytest.mark.asyncio
async def test_render_is_deterministic(tmp_path: Path) -> None:
    sample = ts.build_sample(tmp_path / "root")
    first = await ts.render_view("nova-dark", "main", sample, tmp_path / "config")
    second = await ts.render_view("nova-dark", "main", sample, tmp_path / "config")
    assert first == second


@pytest.mark.asyncio
async def test_terminal_view_dark_palette(tmp_path: Path) -> None:
    sample = ts.build_sample(tmp_path / "root")
    dark = (await ts.render_view("nova-dark", "terminal", sample, tmp_path / "config")).lower()
    assert "#ab4642" in dark  # nova-dark ANSI red
    assert "#00ff80" in dark  # first truecolor foreground step, theme independent


@pytest.mark.asyncio
async def test_terminal_view_light_palette(tmp_path: Path) -> None:
    sample = ts.build_sample(tmp_path / "root")
    light = (await ts.render_view("nova-light", "terminal", sample, tmp_path / "config")).lower()
    assert "#b0203f" in light  # tuned nova-light ANSI red
    assert "#ab4642" not in light  # the nova-dark red is gone


def test_main_writes_selected_files(tmp_path: Path) -> None:
    out = tmp_path / "out"
    argv = ["--out", str(out), "--root", str(tmp_path / "root"), "--themes", "nova-dark", "--views", "main,terminal"]
    assert ts.main(argv) == 0
    assert sorted(p.name for p in out.iterdir()) == ["main-nova-dark.svg", "terminal-nova-dark.svg"]


def test_views_include_the_menu_input_view() -> None:
    assert "menu-input" in ts.VIEWS


@pytest.mark.asyncio
async def test_menu_input_view_differs_from_menu(tmp_path: Path) -> None:
    sample = ts.build_sample(tmp_path / "root")
    menu = await ts.render_view("nova-dark", "menu", sample, tmp_path / "config")
    menu_input = await ts.render_view("nova-dark", "menu-input", sample, tmp_path / "config")
    assert menu_input.lstrip().startswith("<svg")
    assert menu_input != menu


def _users_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A session state file of a user, whose right panel was last in a folder with ``users-own-file``."""
    folder = tmp_path / "users-folder"
    folder.mkdir()
    (folder / "users-own-file").touch()
    state_file = tmp_path / "state.toml"
    state_file.write_text(f'[right]\npath = "{folder}"\n', encoding="utf-8")
    monkeypatch.setattr(session_state, "_STATE_FILE", state_file)
    return state_file


@pytest.mark.asyncio
async def test_render_neither_shows_nor_writes_the_users_session_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state_file = _users_session(tmp_path, monkeypatch)
    before = state_file.read_bytes()
    sample = ts.build_sample(tmp_path / "root")

    svg = await ts.render_view("nova-dark", "main", sample, tmp_path / "config")

    assert "users-own-file" not in svg
    assert state_file.read_bytes() == before
