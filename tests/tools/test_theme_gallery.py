"""Tests for the theme gallery driver (tools.theme_gallery)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from nova_navigator.config import conf_
from tools import theme_gallery as tg


@pytest.fixture(autouse=True)
def _restore_global_config() -> Iterator[None]:
    """Renders load configs into the global ``conf_``; restore its state so later tests see none of it."""
    previous = dict(vars(conf_))
    yield
    vars(conf_).clear()
    vars(conf_).update(previous)


def test_gallery_has_26_scenes() -> None:
    assert len(tg.SCENES) == 26
    assert next(iter(tg.SCENES)) == "01-main-left-active"
    assert next(reversed(tg.SCENES)) == "26-jobs"


def test_main_writes_one_svg_for_one_scene(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert tg.main(["--out", str(out), "--themes", "nova-dark", "--scenes", "01"]) == 0
    svgs = list((out / "nova-dark").glob("*.svg"))
    assert len(svgs) == 1
    assert svgs[0].name == "01-main-left-active.svg"
    assert svgs[0].stat().st_size > 0
    assert not (out / ".work").exists()
