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


@pytest.mark.parametrize("theme", ["nova-dark", "mc-classic"])
def test_delete_confirm_scene_renders_for_the_theme(tmp_path: Path, theme: str) -> None:
    out = tmp_path / "out"
    assert tg.main(["--out", str(out), "--themes", theme, "--scenes", "13"]) == 0
    svgs = list((out / theme).glob("*.svg"))
    assert [svg.name for svg in svgs] == ["13-delete-confirm.svg"]
    assert svgs[0].stat().st_size > 0


def test_main_writes_one_svg_for_one_scene(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert tg.main(["--out", str(out), "--themes", "nova-dark", "--scenes", "01"]) == 0
    svgs = list((out / "nova-dark").glob("*.svg"))
    assert len(svgs) == 1
    assert svgs[0].name == "01-main-left-active.svg"
    assert svgs[0].stat().st_size > 0
    assert not (out / ".work").exists()


def test_a_user_root_that_the_run_created_is_removed(tmp_path: Path) -> None:
    root = tmp_path / "work"
    assert tg.main(["--out", str(tmp_path / "out"), "--themes", "nova-dark", "--scenes", "01", "--root", str(root)]) == 0
    assert not root.exists()


def test_an_existing_user_root_is_kept_with_its_content_and_loses_the_scene_work(tmp_path: Path) -> None:
    root = tmp_path / "work"
    root.mkdir()
    (root / "keep.txt").write_text("mine", encoding="utf-8")
    assert tg.main(["--out", str(tmp_path / "out"), "--themes", "nova-dark", "--scenes", "01", "--root", str(root)]) == 0
    assert sorted(path.name for path in root.iterdir()) == ["keep.txt"]


def test_a_failing_scene_removes_the_work_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def failing(_app: object, _pilot: object) -> None:
        raise RuntimeError("scene boom")

    monkeypatch.setitem(tg.SCENES, "01-main-left-active", failing)
    out = tmp_path / "out"
    with pytest.raises(RuntimeError, match=r"nova-dark/01-main-left-active.*scene boom"):
        tg.main(["--out", str(out), "--themes", "nova-dark", "--scenes", "01"])
    assert not (out / ".work").exists()


def test_focus_by_names_the_screen_and_the_predicate_when_nothing_matches() -> None:
    from textual.screen import Screen

    with pytest.raises(RuntimeError, match=r"id=nope.*Screen"):
        tg._focus_by(Screen(), lambda _w: False, "id=nope")


def test_run_prints_the_traceback_and_leaves_with_status_1(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    exits: list[int] = []

    def boom(_argv: object = None) -> int:
        raise RuntimeError("driver boom")

    monkeypatch.setattr(tg, "main", boom)
    monkeypatch.setattr(tg.os, "_exit", exits.append)  # the real one never returns, so the stub lets the error pass on
    with pytest.raises(RuntimeError, match="driver boom"):
        tg.run()
    assert exits == [1]
    assert "driver boom" in capsys.readouterr().err


def test_run_keeps_the_exit_status_of_a_usage_error(monkeypatch: pytest.MonkeyPatch) -> None:
    exits: list[int] = []

    def usage(_argv: object = None) -> int:
        raise SystemExit(2)

    monkeypatch.setattr(tg, "main", usage)
    monkeypatch.setattr(tg.os, "_exit", exits.append)
    tg.run()
    assert exits == [2]
