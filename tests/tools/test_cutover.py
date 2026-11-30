"""Tests for the one-shot cutover script (src/tools/cutover.py)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.tools.cutover_fixtures import SCRIPT, Disposable, git, make_disposable, project_dir, run_cutover, snapshot
from tools import cutover

FORBIDDEN_IN_HELP = ("devkit", ".agents", "/home/", "story", "ACT3", "DEC-", "REQ-")
DRY_RUN_ORDER = ("backup", "worktree move", "worktree remove", "core.bare false", "reset", "uv sync")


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


def _failure_lines(result: subprocess.CompletedProcess[str]) -> list[str]:
    output = result.stdout + result.stderr
    return sorted(line for line in output.splitlines() if line.startswith("CHECK FAILED"))


def _write_settings_conflict(d: Disposable) -> None:
    (d.container / ".claude" / "settings.local.json").write_text('{"mode": "plan"}\n', encoding="utf-8")
    (d.container / "main" / ".claude" / "settings.local.json").write_text('{"mode": "edit"}\n', encoding="utf-8")


def _ignore(d: Disposable, pattern: str) -> None:
    exclude = d.container / ".git" / "info" / "exclude"
    exclude.write_text(exclude.read_text(encoding="utf-8") + f"{pattern}\n", encoding="utf-8")


def test_dry_run_lists_all_steps_in_order(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    result = run_cutover(d, "--dry-run")
    assert result.returncode == 0, result.stdout + result.stderr
    lines = [line for line in result.stdout.splitlines() if re.match(r"^\d+\. ", line)]
    numbers = [int(line.split(".", 1)[0]) for line in lines]
    assert numbers == list(range(1, len(lines) + 1))
    position = 0
    for needle in DRY_RUN_ORDER:
        matches = [i for i in range(position, len(lines)) if needle in lines[i]]
        assert matches, f"{needle!r} missing or out of order after line {position}"
        position = matches[0] + 1
    for line in lines:
        assert str(d.root) in line, line


def test_dry_run_leaves_everything_unchanged(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    pycache = SCRIPT.parent / "__pycache__"
    pycache_before = sorted(pycache.glob("*")) if pycache.exists() else []
    before = snapshot(d.container, d.worktrees, d.projects, d.root / "private")
    result = run_cutover(d, "--dry-run")
    assert result.returncode == 0, result.stdout + result.stderr
    assert snapshot(d.container, d.worktrees, d.projects, d.root / "private") == before
    assert not (d.root / "nova-navigator.cutover-backup").exists()
    pycache_after = sorted(pycache.glob("*")) if pycache.exists() else []
    assert pycache_after == pycache_before


def test_dry_run_reports_same_failures_as_real_run(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    (d.container / "main" / "README.md").write_text("changed\n", encoding="utf-8")
    dry = run_cutover(d, "--dry-run")
    real = run_cutover(d, "--yes")
    assert dry.returncode == 2, dry.stdout + dry.stderr
    assert real.returncode == 2, real.stdout + real.stderr
    assert _failure_lines(dry)
    assert _failure_lines(dry) == _failure_lines(real)


def test_aborted_run_writes_no_backup(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    _write_settings_conflict(d)
    result = run_cutover(d, "--yes")
    assert result.returncode == 2, result.stdout + result.stderr
    assert not (d.root / "nova-navigator.cutover-backup").exists()


def test_settings_scalar_conflict_aborts_and_dry_run_names_it(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    _write_settings_conflict(d)
    result = run_cutover(d, "--dry-run")
    assert result.returncode == 2, result.stdout + result.stderr
    lines = [line for line in (result.stdout + result.stderr).splitlines() if "[REQ-5]" in line]
    assert any("/mode" in line for line in lines), lines


@pytest.mark.parametrize(
    ("a", "b", "expected", "pointers"),
    [
        ({"a": 1}, {"b": 2}, {"a": 1, "b": 2}, []),
        ({"allow": ["a", "b"]}, {"allow": ["b", "c"]}, {"allow": ["a", "b", "c"]}, []),
        ({"mode": "x"}, {"mode": "x"}, {"mode": "x"}, []),
        ({"mode": "plan"}, {"mode": "edit"}, {"mode": "plan"}, ["/mode"]),
        ({"env": {"K": "1"}}, {"env": {"K": "2"}}, {"env": {"K": "1"}}, ["/env/K"]),
        ({"mode": "plan"}, {"mode": ["x"]}, {"mode": "plan"}, ["/mode"]),
    ],
)
def test_settings_merge_cases(
    a: dict[str, cutover.JsonValue],
    b: dict[str, cutover.JsonValue],
    expected: dict[str, cutover.JsonValue],
    pointers: list[str],
) -> None:
    merged, conflicts = cutover.merge_settings(a, b)
    assert merged == expected
    assert len(conflicts) == len(pointers)
    for conflict, pointer in zip(conflicts, pointers, strict=True):
        assert conflict.startswith(f"{pointer}: ")


def test_session_clash_aborts_and_dry_run_names_it(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    destination_dir = project_dir(d, d.container)
    (destination_dir / "s1.jsonl").write_text('{"cwd":"x"}\n', encoding="utf-8")
    source = project_dir(d, d.container / "main") / "s1.jsonl"
    result = run_cutover(d, "--dry-run")
    assert result.returncode == 2, result.stdout + result.stderr
    lines = [line for line in (result.stdout + result.stderr).splitlines() if "[REQ-10]" in line]
    assert lines, result.stdout + result.stderr
    assert str(source) in lines[0]
    assert str(destination_dir / "s1.jsonl") in lines[0]


def test_unknown_ignored_item_aborts_unless_discard(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    _ignore(d, ".mystery")
    (d.container / "main" / ".mystery").mkdir()
    (d.container / "main" / ".mystery" / "data.bin").write_text("x\n", encoding="utf-8")
    result = run_cutover(d, "--dry-run")
    assert result.returncode == 2, result.stdout + result.stderr
    lines = [line for line in (result.stdout + result.stderr).splitlines() if "[REQ-11]" in line]
    assert any(".mystery" in line for line in lines), lines
    discarded = run_cutover(d, "--discard-unlisted", "--dry-run")
    assert discarded.returncode == 0, discarded.stdout + discarded.stderr


def test_pycache_and_ruff_cache_droppable(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    _ignore(d, ".ruff_cache")
    (d.container / "main" / ".ruff_cache").mkdir()
    (d.container / "main" / ".ruff_cache" / "x").write_text("x\n", encoding="utf-8")
    (d.container / "main" / "pkg" / "__pycache__").mkdir(parents=True)
    (d.container / "main" / "pkg" / "__pycache__" / "x").write_text("x\n", encoding="utf-8")
    result = run_cutover(d, "--dry-run")
    assert result.returncode == 0, result.stdout + result.stderr
