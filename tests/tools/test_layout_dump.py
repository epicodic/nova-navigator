"""``tools.layout_dump`` repeats helpers of ``tools.theme_screenshots``; the two must not drift apart.

The golden generator has to run at the base commit, which has no ``theme_screenshots``, so it keeps its own copy of
the sample builder and the terminal payload. These tests compare the copies.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from nova_navigator import session_state
from nova_navigator.config import conf_
from tools import layout_dump, theme_screenshots
from tools._layout_matrix import STATE_BY_NAME


@pytest.fixture(autouse=True)
def _restore_global_config() -> Iterator[None]:
    """Renders load configs into the global ``conf_``; restore its state so later tests see none of it."""
    previous = dict(vars(conf_))
    yield
    vars(conf_).clear()
    vars(conf_).update(previous)


def _tree(root: Path) -> dict[str, tuple[bool, bytes, int]]:
    """Return ``{relative path: (is_dir, content, mtime)}`` for everything under *root* (a symlink: its target)."""
    found: dict[str, tuple[bool, bytes, int]] = {}
    for path in sorted(root.rglob("*")):
        key = str(path.relative_to(root))
        if path.is_symlink():
            found[key] = (False, str(path.readlink()).encode(), int(path.lstat().st_mtime))
        elif path.is_dir():
            found[key] = (True, b"", int(path.stat().st_mtime))
        else:
            found[key] = (False, path.read_bytes(), int(path.stat().st_mtime))
    return found


def test_sample_is_the_same_as_the_screenshot_sample(tmp_path: Path) -> None:
    dumped = layout_dump.build_sample(tmp_path / "dump")
    shot = theme_screenshots.build_sample(tmp_path / "shot")
    assert _tree(dumped) == _tree(shot)


def test_terminal_payload_is_the_same_as_the_screenshot_payload() -> None:
    assert layout_dump.terminal_payload() == theme_screenshots.terminal_payload()


def test_sizes_agree() -> None:
    assert layout_dump.SIZE == theme_screenshots.SIZE
    assert layout_dump.FIXED_MTIME == theme_screenshots.FIXED_MTIME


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
async def test_dump_neither_shows_nor_writes_the_users_session_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state_file = _users_session(tmp_path, monkeypatch)
    before = state_file.read_bytes()
    sample = layout_dump.build_sample(tmp_path / "root")

    dumped = await layout_dump._render_state(STATE_BY_NAME["main--default"], sample, tmp_path / "config")

    assert "users-own-file" not in dumped
    assert state_file.read_bytes() == before
