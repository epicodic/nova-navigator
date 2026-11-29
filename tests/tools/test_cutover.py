"""Tests for the one-shot cutover script (src/tools/cutover.py)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.tools.cutover_fixtures import SCRIPT, Disposable, git, make_disposable, run_cutover, snapshot
from tools import cutover

FORBIDDEN_IN_HELP = ("devkit", ".agents", "/home/", "story", "ACT3", "DEC-", "REQ-")


def _config(d: Disposable, *, skip_venv: bool = True) -> cutover.Config:
    return cutover.Config(
        container=d.container,
        worktrees_dir=d.worktrees,
        claude_projects=d.projects,
        backup_root=d.root / "nova-navigator.cutover-backup",
        uv=str(d.uv_stub),
        skip_venv=skip_venv,
    )


def test_fixture_builds_expected_layout(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    assert git(d.container, "rev-parse", "--is-bare-repository", env=d.env) == "true"
    listing = git(d.container, "worktree", "list", "--porcelain", env=d.env)
    for p in (d.container / "main", d.container / "focus", d.worktrees / "other"):
        assert f"worktree {p}" in listing


def test_no_default_container() -> None:
    result = subprocess.run([sys.executable, "-B", str(SCRIPT)], capture_output=True, text=True, check=False, timeout=60)
    assert result.returncode == 2
    assert "--container" in result.stderr


def test_project_dir_name_mapping() -> None:
    base = Path("/work/example/nova-navigator")
    assert cutover.project_dir_name(base / "main") == "-work-example-nova-navigator-main"
    assert cutover.project_dir_name(base.parent / "nova-navigator.worktrees" / "activity-X-1") == "-work-example-nova-navigator-worktrees-activity-X-1"
    assert cutover.project_dir_name(base) == "-work-example-nova-navigator"


def test_clean_fixture_has_no_problems(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    assert cutover.run_checks(_config(d)) == []


@pytest.mark.parametrize("which", ["main", "focus"])
def test_blocking_process_aborts_unchanged(tmp_path: Path, which: str) -> None:
    d = make_disposable(tmp_path)
    proc = subprocess.Popen(["sleep", "30"], cwd=d.container / which)
    try:
        before = snapshot(d.container, d.worktrees, d.projects)
        result = run_cutover(d, "--yes")
        output = result.stdout + result.stderr
        assert result.returncode == 2, output
        assert "CHECK FAILED [REQ-6]" in output
        assert str(proc.pid) in output
        assert "sleep" in output
        assert snapshot(d.container, d.worktrees, d.projects) == before
        assert not (d.root / "nova-navigator.cutover-backup").exists()
    finally:
        proc.kill()
        proc.wait()


def test_process_in_worktrees_dir_does_not_abort(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    proc = subprocess.Popen(["sleep", "30"], cwd=d.worktrees / "other")
    try:
        result = run_cutover(d, "--dry-run", "--skip-venv")
        assert result.returncode == 0, result.stdout + result.stderr
    finally:
        proc.kill()
        proc.wait()


@pytest.mark.parametrize("which", ["main", "focus"])
@pytest.mark.parametrize("kind", ["modified", "untracked"])
def test_dirty_tree_aborts_unchanged(tmp_path: Path, which: str, kind: str) -> None:
    d = make_disposable(tmp_path)
    if kind == "modified":
        (d.container / which / "README.md").write_text("changed\n", encoding="utf-8")
    else:
        (d.container / which / "new.txt").write_text("new\n", encoding="utf-8")
    before = snapshot(d.container, d.worktrees, d.projects)
    result = run_cutover(d, "--yes")
    output = result.stdout + result.stderr
    assert result.returncode == 2, output
    assert "CHECK FAILED [REQ-6]" in output
    assert snapshot(d.container, d.worktrees, d.projects) == before
    assert not (d.root / "nova-navigator.cutover-backup").exists()


def test_layout_check_unknown_container_entry(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    (d.container / "stray").mkdir()
    result = run_cutover(d, "--dry-run", "--skip-venv")
    output = result.stdout + result.stderr
    assert result.returncode == 2, output
    assert "CHECK FAILED" in output
    assert "stray" in output


def test_overlong_project_dir_name_aborts(tmp_path: Path) -> None:
    container = tmp_path / ("x" * 210) / "nova-navigator"
    cfg = cutover.Config(
        container=container,
        worktrees_dir=tmp_path / "wt",
        claude_projects=tmp_path / "projects",
        backup_root=tmp_path / "backup",
        skip_venv=True,
    )
    problems = cutover.run_checks(cfg)
    assert any(p.req == "REQ-10" and "200" in p.message for p in problems)


def test_help_and_docstring_name_no_private_content() -> None:
    result = subprocess.run([sys.executable, "-B", str(SCRIPT), "--help"], capture_output=True, text=True, check=False, timeout=60)
    assert result.returncode == 0
    assert "--container" in result.stdout
    assert "--dry-run" in result.stdout
    for text in (result.stdout, cutover.__doc__ or ""):
        for word in FORBIDDEN_IN_HELP:
            assert word not in text, word


def test_focus_target_derived_from_branch(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    cfg = _config(d)
    branch = cutover.focus_branch(cfg)
    assert branch == "activity/X-1"
    assert cutover.focus_target_for(cfg, branch) == d.worktrees / "activity-X-1"
    assert cutover.focus_target_for(cfg, "feature/other-2") == d.worktrees / "feature-other-2"
