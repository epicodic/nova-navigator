"""``tools.layout_dump`` repeats helpers of ``tools.theme_screenshots``; the two must not drift apart.

The golden generator has to run at the base commit, which has no ``theme_screenshots``, so it keeps its own copy of
the sample builder and the terminal payload. These tests compare the copies.
"""

from __future__ import annotations

from pathlib import Path

from tools import layout_dump, theme_screenshots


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
