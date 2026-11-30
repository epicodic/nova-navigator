"""Tests for the one-shot cutover script (src/tools/cutover.py)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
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


@pytest.fixture
def main_settings() -> str | None:
    """Settings variant of the fixture: None, "only-main" or "both". Tests override it with parametrize."""
    return None


@dataclass(frozen=True)
class Before:
    """Facts recorded from the sandbox before the cutover runs."""

    main_head: str
    focus_head: str
    other_head: str
    other_status: str
    refs: str
    tags: str
    stash: str
    remote: str
    worktree_list: str
    other_snapshot: dict[str, tuple[object, ...]]
    git_ino: int
    other_git_file: str
    devkit_real: str
    focus_devkit_real: str
    serena: str
    container_config: bytes
    container_settings: bytes | None
    main_settings_bytes: bytes | None


@dataclass(frozen=True)
class Converted:
    """A sandbox after one successful real run, with the facts recorded before it."""

    d: Disposable
    before: Before


def _capture(d: Disposable) -> Before:
    env = d.env
    main = d.container / "main"
    focus = d.container / "focus"
    other = d.worktrees / "other"
    settings = d.container / ".claude" / "settings.local.json"
    main_settings_file = main / ".claude" / "settings.local.json"
    return Before(
        main_head=git(main, "rev-parse", "HEAD", env=env),
        focus_head=git(focus, "rev-parse", "HEAD", env=env),
        other_head=git(other, "rev-parse", "HEAD", env=env),
        other_status=git(other, "status", "--porcelain", env=env),
        refs=git(d.container, "for-each-ref", env=env),
        tags=git(d.container, "tag", "-l", env=env),
        stash=git(other, "stash", "list", env=env),
        remote=git(d.container, "config", "--get-regexp", r"^remote\.", env=env),
        worktree_list=git(d.container, "worktree", "list", "--porcelain", env=env),
        other_snapshot=snapshot(other),
        git_ino=os.stat(d.container / ".git").st_ino,
        other_git_file=(other / ".git").read_text(encoding="utf-8"),
        devkit_real=os.path.realpath(main / ".devkit"),
        focus_devkit_real=os.path.realpath(focus / ".devkit"),
        serena=(main / ".serena" / "memories" / "m.md").read_text(encoding="utf-8"),
        container_config=(d.container / ".git" / "config").read_bytes(),
        container_settings=settings.read_bytes() if settings.is_file() else None,
        main_settings_bytes=main_settings_file.read_bytes() if main_settings_file.is_file() else None,
    )


@pytest.fixture
def converted(tmp_path: Path, main_settings: str | None) -> Converted:
    d = make_disposable(tmp_path, main_settings=main_settings)
    before = _capture(d)
    result = run_cutover(d, "--yes", "--skip-venv")
    assert result.returncode == 0, result.stdout + result.stderr
    return Converted(d, before)


def test_convert_makes_container_nonbare_main(converted: Converted) -> None:
    c = converted.d.container
    env = converted.d.env
    assert git(c, "rev-parse", "--is-bare-repository", env=env) == "false"
    assert git(c, "branch", "--show-current", env=env) == "main"
    assert git(c, "rev-parse", "HEAD", env=env) == converted.before.main_head
    assert git(c, "status", "--porcelain", env=env) == ""


def test_refs_tags_stash_unchanged(converted: Converted) -> None:
    d = converted.d
    assert git(d.container, "for-each-ref", env=d.env) == converted.before.refs
    assert git(d.container, "tag", "-l", env=d.env) == converted.before.tags
    assert git(d.worktrees / "other", "stash", "list", env=d.env) == converted.before.stash
    assert git(d.container, "config", "--get-regexp", r"^remote\.", env=d.env) == converted.before.remote


def test_old_main_and_focus_paths_gone_and_prune_clean(converted: Converted) -> None:
    d = converted.d
    assert not (d.container / "focus").exists()
    assert not (d.container / "main").exists()
    listing = git(d.container, "worktree", "list", "--porcelain", env=d.env)
    assert f"worktree {d.container / 'main'}" not in listing
    assert f"worktree {d.container / 'focus'}" not in listing
    assert git(d.container, "worktree", "prune", "--dry-run", env=d.env) == ""


def test_focus_moved_with_same_branch_head_clean(converted: Converted) -> None:
    d = converted.d
    target = d.worktrees / "activity-X-1"
    assert git(target, "branch", "--show-current", env=d.env) == "activity/X-1"
    assert git(target, "rev-parse", "HEAD", env=d.env) == converted.before.focus_head
    assert git(target, "status", "--porcelain", env=d.env) == ""


def test_other_worktree_unchanged_after_run(converted: Converted) -> None:
    d = converted.d
    other = d.worktrees / "other"
    listing = git(d.container, "worktree", "list", "--porcelain", env=d.env)
    assert f"worktree {other}" in listing
    assert git(other, "branch", "--show-current", env=d.env) == "other"
    assert git(other, "rev-parse", "HEAD", env=d.env) == converted.before.other_head
    assert git(other, "status", "--porcelain", env=d.env) == converted.before.other_status
    assert snapshot(other) == converted.before.other_snapshot


def test_container_git_dir_not_moved(converted: Converted) -> None:
    d = converted.d
    assert os.stat(d.container / ".git").st_ino == converted.before.git_ino
    assert (d.worktrees / "other" / ".git").read_text(encoding="utf-8") == converted.before.other_git_file


def test_agents_devkit_targets_resolve_in_container_and_focus(converted: Converted) -> None:
    d = converted.d
    target = d.worktrees / "activity-X-1"
    assert os.path.realpath(d.container / ".devkit") == converted.before.devkit_real
    assert os.path.realpath(target / ".devkit") == converted.before.focus_devkit_real
    assert os.path.realpath(d.container / ".agents") == str(d.container / ".agents")
    assert os.path.realpath(target / ".agents") == str(target / ".agents")
    skills_link = d.container / ".claude" / "skills"
    assert skills_link.is_symlink()
    assert os.readlink(skills_link) == "../.agents/skills"
    assert os.path.realpath(skills_link) == str(d.container / ".agents" / "skills")


def test_serena_carried(converted: Converted) -> None:
    assert (converted.d.container / ".serena" / "memories" / "m.md").read_text(encoding="utf-8") == converted.before.serena


@pytest.mark.parametrize("main_settings", [None, "only-main", "both"])
def test_settings_carry_by_main_variant(converted: Converted) -> None:
    settings = converted.d.container / ".claude" / "settings.local.json"
    variant = converted.before
    if variant.main_settings_bytes is None:
        assert settings.read_bytes() == variant.container_settings
    elif variant.container_settings is None:
        assert settings.read_bytes() == variant.main_settings_bytes
    else:
        merged = json.loads(settings.read_text(encoding="utf-8"))
        assert merged == {"permissions": {"allow": ["Bash(ls)", "Bash(git)"]}}
        assert settings.read_text(encoding="utf-8") == json.dumps(merged, indent=2, ensure_ascii=False) + "\n"


def test_backup_contains_config_and_worktree_list(converted: Converted) -> None:
    backup_root = converted.d.root / "nova-navigator.cutover-backup"
    dirs = list(backup_root.iterdir())
    assert len(dirs) == 1
    backup = dirs[0]
    assert backup.is_dir()
    assert (backup / "git-config").read_bytes() == converted.before.container_config
    assert (backup / "worktrees.porcelain").read_text(encoding="utf-8").strip() == converted.before.worktree_list.strip()
    assert (backup / "RECOVER.txt").is_file()
    journal = (backup / "journal.txt").read_text(encoding="utf-8").splitlines()
    assert journal[-1] == "DONE 17"


def test_backup_is_sibling_dir(converted: Converted) -> None:
    d = converted.d
    backup = next((d.root / "nova-navigator.cutover-backup").iterdir())
    assert backup.parent == d.root / "nova-navigator.cutover-backup"
    assert d.container not in backup.parents
    assert d.worktrees not in backup.parents
    assert backup != d.container


def test_listed_caches_removed_in_both_checkouts(converted: Converted) -> None:
    d = converted.d
    for checkout in (d.container, d.worktrees / "activity-X-1"):
        for name in (".cache", ".hypothesis", ".pytest_cache", ".venv"):
            assert not (checkout / name).exists()
            assert not (checkout / name).is_symlink()


def test_other_worktree_caches_untouched(converted: Converted) -> None:
    assert (converted.d.worktrees / "other" / ".cache" / "keep").read_text(encoding="utf-8") == "keep\n"


def test_declined_prompt_changes_nothing(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    before = snapshot(d.container, d.worktrees, d.projects)
    result = run_cutover(d, input_text="no\n")
    assert result.returncode == 1, result.stdout + result.stderr
    assert snapshot(d.container, d.worktrees, d.projects) == before
    assert not (d.root / "nova-navigator.cutover-backup").exists()


def test_fail_after_stops_at_step_and_journals(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    result = run_cutover(d, "--yes", "--skip-venv", "--fail-after", "3")
    output = result.stdout + result.stderr
    assert result.returncode == 3, output
    assert "step 3" in output
    backup = next((d.root / "nova-navigator.cutover-backup").iterdir())
    assert str(backup / "journal.txt") in output
    assert (backup / "journal.txt").read_text(encoding="utf-8").splitlines() == ["DONE 1", "DONE 2", "DONE 3"]


def _backup_dir(d: Disposable) -> Path:
    return next((d.root / "nova-navigator.cutover-backup").iterdir())


def _target(d: Disposable) -> Path:
    return d.worktrees / "activity-X-1"


def _recover_blocks(text: str) -> dict[int, list[str]]:
    """Return the ``$ `` commands of each ``== step <n> ==`` block of RECOVER.txt, without the ``$ `` prefix."""
    blocks: dict[int, list[str]] = {}
    current: list[str] | None = None
    for line in text.splitlines():
        header = re.fullmatch(r"== step (\d+) ==", line)
        if header is not None:
            current = blocks.setdefault(int(header.group(1)), [])
        elif line == "":
            current = None
        elif current is not None and line.startswith("$ "):
            current.append(line[2:])
    return blocks


def _recover_block_lines(text: str, number: int) -> list[str]:
    """Return every line of the ``== step <n> ==`` block, the header line excluded, up to the blank line that ends it."""
    lines = text.splitlines()
    start = lines.index(f"== step {number} ==") + 1
    end = start
    while end < len(lines) and lines[end] != "":
        end += 1
    return lines[start:end]


def _first_failing_command(d: Disposable, commands: list[str]) -> str | None:
    """Run recovery commands in order with ``sh -c`` and return the first one that exits non-zero, or None."""
    for command in commands:
        result = subprocess.run(["sh", "-c", command], cwd=d.root, env=d.env, capture_output=True, text=True, check=False, timeout=60)
        if result.returncode != 0:
            return command
    return None


def _run_recovery(d: Disposable, commands: list[str]) -> None:
    """Run recovery commands in order with ``sh -c`` from the sandbox root, failing on the first non-zero exit."""
    for command in commands:
        result = subprocess.run(["sh", "-c", command], cwd=d.root, env=d.env, capture_output=True, text=True, check=False, timeout=60)
        assert result.returncode == 0, f"{command}\n{result.stderr}"


@pytest.mark.parametrize("step", [4, 5, 6, 7])
def test_fail_after_step_is_reported(tmp_path: Path, step: int) -> None:
    d = make_disposable(tmp_path)
    result = run_cutover(d, "--yes", "--skip-venv", "--fail-after", str(step))
    output = result.stdout + result.stderr
    assert result.returncode == 3, output
    backup = _backup_dir(d)
    assert f"cutover failed at step {step} (" in output
    assert str(backup / "journal.txt") in output
    assert f"== step {step} ==" in output
    recover = (backup / "RECOVER.txt").read_text(encoding="utf-8")
    for line in _recover_block_lines(recover, step)[1:]:
        assert line in output, line
    journal = (backup / "journal.txt").read_text(encoding="utf-8").splitlines()
    assert journal[-1] == f"DONE {step}"


@pytest.mark.parametrize("fail_after", [5, 6, 7])
def test_recover_txt_written_and_recipes_work(tmp_path: Path, fail_after: int) -> None:
    d = make_disposable(tmp_path)
    main = d.container / "main"
    main_head = git(main, "rev-parse", "HEAD", env=d.env)
    result = run_cutover(d, "--yes", "--skip-venv", "--fail-after", str(fail_after))
    assert result.returncode == 3, result.stdout + result.stderr
    blocks = _recover_blocks((_backup_dir(d) / "RECOVER.txt").read_text(encoding="utf-8"))
    assert set(blocks) == set(range(1, 18))
    if fail_after == 7:
        # Step 7 has no undo: its block rolls the container forward to a normal checkout of main.
        _run_recovery(d, blocks[7])
        assert git(d.container, "rev-parse", "--is-bare-repository", env=d.env) == "false"
        assert git(d.container, "branch", "--show-current", env=d.env) == "main"
        assert git(d.container, "rev-parse", "HEAD", env=d.env) == main_head
        restored = d.container
    else:
        # Undo runs the block of the last DONE step and then each earlier block, last to first.
        _run_recovery(d, [command for number in range(fail_after, 0, -1) for command in blocks[number]])
        assert git(d.container, "rev-parse", "--is-bare-repository", env=d.env) == "true"
        listing = git(d.container, "worktree", "list", "--porcelain", env=d.env)
        assert f"worktree {main}\nHEAD {main_head}\n" in listing
        restored = main
    assert (restored / ".serena" / "memories" / "m.md").read_text(encoding="utf-8") == "memory\n"
    assert (restored / ".agents" / "skills" / "x.md").is_file()
    assert git(d.container, "worktree", "prune", "--dry-run", env=d.env) == ""
    git(d.container, "fsck", "--no-dangling", env=d.env)


def test_rerun_after_recovery_succeeds_for_step_5(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    failed = run_cutover(d, "--yes", "--skip-venv", "--fail-after", "5")
    assert failed.returncode == 3, failed.stdout + failed.stderr
    stale = _backup_dir(d)
    blocks = _recover_blocks((stale / "RECOVER.txt").read_text(encoding="utf-8"))
    _run_recovery(d, [command for number in range(5, 0, -1) for command in blocks[number]])
    rerun = run_cutover(d, "--yes", "--skip-venv")
    assert rerun.returncode == 0, rerun.stdout + rerun.stderr
    backups = sorted((d.root / "nova-navigator.cutover-backup").iterdir())
    assert len(backups) == 2
    assert stale in backups
    assert (stale / "journal.txt").is_file()


@pytest.mark.parametrize("fail_after", [8, 9])
def test_recover_txt_after_step_7_rolls_forward(tmp_path: Path, fail_after: int) -> None:
    d = make_disposable(tmp_path)
    result = run_cutover(d, "--yes", "--skip-venv", "--fail-after", str(fail_after))
    assert result.returncode == 3, result.stdout + result.stderr
    recover = (_backup_dir(d) / "RECOVER.txt").read_text(encoding="utf-8")
    preamble = " ".join(recover.split("== step 1 ==")[0].split())
    assert "roll forward" in preamble
    assert "do not run the blocks of steps 1 to 6" in preamble
    blocks = _recover_blocks(recover)
    # Steps 8 to 10 have no undo chain of their own: each block is a note that points to step 7.
    for number in range(8, 11):
        assert blocks[number] == [], number
        assert f"== step {number} ==" in recover
    # The chain for a last DONE step of 7 or higher is the roll-forward block of step 7 only.
    chain = blocks[7]
    assert not any("worktree add" in command for command in chain)
    assert not any(command in blocks[6] or command in blocks[5] for command in chain)


def test_recover_txt_roll_forward_block_completes_after_step_8(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    main_head = git(d.container / "main", "rev-parse", "HEAD", env=d.env)
    result = run_cutover(d, "--yes", "--skip-venv", "--fail-after", "8")
    assert result.returncode == 3, result.stdout + result.stderr
    blocks = _recover_blocks((_backup_dir(d) / "RECOVER.txt").read_text(encoding="utf-8"))
    _run_recovery(d, blocks[7])
    assert git(d.container, "rev-parse", "--is-bare-repository", env=d.env) == "false"
    assert git(d.container, "branch", "--show-current", env=d.env) == "main"
    assert git(d.container, "rev-parse", "HEAD", env=d.env) == main_head
    assert (d.container / ".serena" / "memories" / "m.md").read_text(encoding="utf-8") == "memory\n"


def _container_state(d: Disposable) -> dict[str, tuple[object, ...]]:
    """Describe the container checkout without its ``.git`` directory, and the private targets of the sandbox."""
    roots = sorted(path for path in d.container.iterdir() if path.name != ".git")
    return snapshot(*roots, d.root / "private")


@pytest.mark.parametrize(("fail_after", "main_settings"), [(9, None), (10, None), (10, "only-main"), (10, "both")])
def test_step_7_block_is_idempotent_after_carry_over(tmp_path: Path, fail_after: int, main_settings: str | None) -> None:
    d = make_disposable(tmp_path, main_settings=main_settings)
    result = run_cutover(d, "--yes", "--skip-venv", "--fail-after", str(fail_after))
    assert result.returncode == 3, result.stdout + result.stderr
    blocks = _recover_blocks((_backup_dir(d) / "RECOVER.txt").read_text(encoding="utf-8"))
    before = _container_state(d)
    _run_recovery(d, blocks[7])
    assert _container_state(d) == before
    assert not (d.container / ".agents" / ".agents").exists()
    assert not (d.container / ".serena" / ".serena").exists()


def test_step_7_block_does_not_nest_identical_entry_left_in_aside(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    result = run_cutover(d, "--yes", "--skip-venv", "--fail-after", "9")
    assert result.returncode == 3, result.stdout + result.stderr
    # Step 9 leaves the backup copy of .devkit when the container already has the same symlink. Recreate that state.
    target = d.root / "private" / "devkit-main"
    (_backup_dir(d) / "aside" / "main" / ".devkit").symlink_to(target)
    blocks = _recover_blocks((_backup_dir(d) / "RECOVER.txt").read_text(encoding="utf-8"))
    before = _container_state(d)
    _run_recovery(d, blocks[7])
    assert _container_state(d) == before
    private = d.root / "private" / "devkit-main"
    assert not (private / ".devkit").exists()
    assert not (private / ".devkit").is_symlink()


def test_step_7_block_reports_entry_missing_from_both_sides(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    result = run_cutover(d, "--yes", "--skip-venv", "--fail-after", "9")
    assert result.returncode == 3, result.stdout + result.stderr
    blocks = _recover_blocks((_backup_dir(d) / "RECOVER.txt").read_text(encoding="utf-8"))
    shutil.rmtree(d.container / ".agents")
    failing = _first_failing_command(d, blocks[7])
    assert failing is not None
    assert ".agents" in failing
    assert not (d.container / ".agents").exists()


def test_step_7_block_refuses_settings_merge_that_step_10_has_not_done(tmp_path: Path) -> None:
    d = make_disposable(tmp_path, main_settings="both")
    result = run_cutover(d, "--yes", "--skip-venv", "--fail-after", "9")
    assert result.returncode == 3, result.stdout + result.stderr
    blocks = _recover_blocks((_backup_dir(d) / "RECOVER.txt").read_text(encoding="utf-8"))
    settings = d.container / ".claude" / "settings.local.json"
    before = settings.read_bytes()
    failing = _first_failing_command(d, blocks[7])
    assert failing is not None
    assert "settings.local.json" in failing
    assert settings.read_bytes() == before


def test_step_7_block_moves_settings_that_step_9_left_in_backup(tmp_path: Path) -> None:
    d = make_disposable(tmp_path, main_settings="only-main")
    result = run_cutover(d, "--yes", "--skip-venv", "--fail-after", "9")
    assert result.returncode == 3, result.stdout + result.stderr
    aside_settings = _backup_dir(d) / "aside" / "main" / ".claude" / "settings.local.json"
    blocks = _recover_blocks((_backup_dir(d) / "RECOVER.txt").read_text(encoding="utf-8"))
    content = aside_settings.read_bytes()
    _run_recovery(d, blocks[7])
    assert (d.container / ".claude" / "settings.local.json").read_bytes() == content
    assert not aside_settings.exists()


def test_skip_venv_prints_warning_and_exits_zero(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    result = run_cutover(d, "--yes", "--skip-venv")
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    warnings = [line for line in output.splitlines() if line.startswith("WARNING: --skip-venv")]
    assert len(warnings) == 1, output
    assert f"in {d.container.resolve()} and {_target(d).resolve()}" in warnings[0]


def test_no_writes_outside_passed_paths(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    home = d.root / "home"
    private = d.root / "private"
    before = snapshot(home, private)
    result = run_cutover(d, "--yes", extra_env={"HOME": str(home)})
    assert result.returncode == 0, result.stdout + result.stderr
    assert snapshot(home, private) == before
    top_level = {path.name for path in d.root.iterdir()}
    assert top_level == {"nova-navigator", "nova-navigator.worktrees", "nova-navigator.cutover-backup", "claude", "home", "private"}


def test_sessions_moved_and_memory_kept(converted: Converted) -> None:
    d = converted.d
    container_dir = project_dir(d, d.container)
    assert (container_dir / "s1.jsonl").is_file()
    assert (container_dir / "s1" / "subagents" / "a.jsonl").is_file()
    assert (container_dir / "memory" / "note.md").read_bytes() == b"note\n"
    assert (project_dir(d, _target(d)) / "f1.jsonl").is_file()
    assert not project_dir(d, d.container / "main").exists()
    assert not project_dir(d, d.container / "focus").exists()


def test_cwd_rewritten_byte_exact(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    main_dir = project_dir(d, d.container / "main")
    old = str(d.container / "main")
    new = str(d.container)
    original = (main_dir / "s1.jsonl").read_bytes()
    plain = main_dir / "plain.jsonl"
    plain.write_bytes(b'{"type":"user"}\n')
    fixed_ns = 1_000_000_000_000_000_000
    os.utime(plain, ns=(fixed_ns, fixed_ns))
    result = run_cutover(d, "--yes", "--skip-venv")
    assert result.returncode == 0, result.stdout + result.stderr
    destination = project_dir(d, d.container)
    expected = original.replace(f'"cwd":"{old}"'.encode(), f'"cwd":"{new}"'.encode())
    expected = expected.replace(f'"cwd":"{old}/'.encode(), f'"cwd":"{new}/'.encode())
    assert (destination / "s1.jsonl").read_bytes() == expected
    assert (destination / "plain.jsonl").read_bytes() == b'{"type":"user"}\n'
    assert (destination / "plain.jsonl").stat().st_mtime_ns == fixed_ns


def test_sessions_manifest_written(converted: Converted) -> None:
    d = converted.d
    manifest = json.loads((_backup_dir(d) / "sessions.json").read_text(encoding="utf-8"))
    assert isinstance(manifest, list)
    moved = {(entry["from"], entry["to"]) for entry in manifest}
    main_dir = project_dir(d, d.container / "main")
    focus_dir = project_dir(d, d.container / "focus")
    container_dir = project_dir(d, d.container)
    target_dir = project_dir(d, _target(d))
    assert (str(main_dir / "s1.jsonl"), str(container_dir / "s1.jsonl")) in moved
    assert (str(main_dir / "s1"), str(container_dir / "s1")) in moved
    assert (str(focus_dir / "f1.jsonl"), str(target_dir / "f1.jsonl")) in moved
    for entry in manifest:
        assert isinstance(entry["rewritten"], bool)
        assert d.root in Path(entry["from"]).parents
        assert d.root in Path(entry["to"]).parents


def test_sessions_only_is_reentrant(converted: Converted) -> None:
    d = converted.d
    before = snapshot(d.projects)
    result = run_cutover(d, "--sessions-only", "--yes")
    assert result.returncode == 0, result.stdout + result.stderr
    assert snapshot(d.projects) == before


def test_sessions_only_on_fresh_layout_moves_sessions_only(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    worktrees_before = git(d.container, "worktree", "list", "--porcelain", env=d.env)
    result = run_cutover(d, "--sessions-only", "--yes")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (project_dir(d, d.container) / "s1.jsonl").is_file()
    assert (project_dir(d, _target(d)) / "f1.jsonl").is_file()
    assert git(d.container, "rev-parse", "--is-bare-repository", env=d.env) == "true"
    assert git(d.container, "worktree", "list", "--porcelain", env=d.env) == worktrees_before
    assert (d.container / "main").is_dir()
    assert (d.container / "focus").is_dir()


def test_venv_rebuilt_in_both_checkouts_stub(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    result = run_cutover(d, "--yes")
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "not implemented" not in output
    log_lines = d.uv_stub.with_name(d.uv_stub.name + ".log").read_text(encoding="utf-8").splitlines()
    container = d.container.resolve()
    target = _target(d).resolve()
    assert log_lines == [
        f"{container} sync --frozen",
        f"{container} sync --frozen --check",
        f"{target} sync --frozen",
        f"{target} sync --frozen --check",
    ]
    journal = (_backup_dir(d) / "journal.txt").read_text(encoding="utf-8").splitlines()
    assert journal.index("DONE 12") < journal.index("DONE 13")


def test_no_venv_file_refers_to_old_paths(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    result = run_cutover(d, "--yes")
    assert result.returncode == 0, result.stdout + result.stderr
    old_paths = (f"{d.container}/main".encode(), f"{d.container}/focus".encode())
    for checkout in (d.container, _target(d)):
        venv = checkout / ".venv"
        assert venv.is_dir()
        for dirpath, _, filenames in os.walk(venv):
            for name in filenames:
                data = (Path(dirpath) / name).read_bytes()
                for old in old_paths:
                    assert old not in data, f"{Path(dirpath) / name} refers to {old!r}"


def test_venv_check_failure_is_reported(tmp_path: Path) -> None:
    d = make_disposable(tmp_path)
    result = run_cutover(d, "--yes", extra_env={"STUB_UV_CHECK_FAIL": "1"})
    output = result.stdout + result.stderr
    assert result.returncode == 3, output
    assert "venv" in output
    assert "sync --frozen --check" in output
    assert (project_dir(d, d.container) / "s1.jsonl").is_file()
    assert git(d.container, "rev-parse", "--is-bare-repository", env=d.env) == "false"
    assert git(d.container, "branch", "--show-current", env=d.env) == "main"


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed")
def test_real_uv_offline_sync_and_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "pyproject.toml").write_text(
        '[project]\nname = "t"\nversion = "0"\nrequires-python = ">=3.12"\ndependencies = []\n\n[tool.uv]\npackage = false\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uvcache"))
    monkeypatch.setenv("UV_PYTHON_DOWNLOADS", "never")
    lock = subprocess.run(["uv", "lock", "--offline"], cwd=proj, capture_output=True, text=True, check=False, timeout=120)
    if lock.returncode != 0:
        pytest.skip(f"uv lock --offline cannot run here: {lock.stderr.strip()}")
    rebuilt = cutover._rebuild_venv("uv", proj, ("--offline",))
    assert rebuilt.returncode == 0, rebuilt.stderr
    checked = cutover._check_venv("uv", proj, ("--offline",))
    assert checked.returncode == 0, checked.stderr
    assert (proj / ".venv" / "pyvenv.cfg").is_file()
