"""Disposable git sandboxes and helpers for the cutover script tests.

Every helper works on paths below a pytest ``tmp_path``; nothing here touches a real checkout or a real Claude projects directory.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "src" / "tools" / "cutover.py"
FIXTURE_FOCUS_BRANCH = "activity/X-1"

GITIGNORE = ".venv\n.cache\n.hypothesis\n.pytest_cache\n.serena/\n.agents\n.devkit\n.claude/skills\n.claude/settings.local.json\n__pycache__/\n"
EXCLUDE = "/.devkit\n/.agents\n/.claude/skills\n**/.claude/worktrees/\n**/.claude/settings.local.json\n"
UV_STUB = r"""#!/bin/sh
echo "$PWD $*" >> "$0.log"
case "$*" in
  *--check*) if [ -n "$STUB_UV_CHECK_FAIL" ]; then exit 1; fi; exit 0 ;;
esac
case "$1" in
  sync) mkdir -p .venv && printf '%s\n' "$PWD" > .venv/pyvenv.cfg ;;
esac
exit 0
"""


@dataclass
class Disposable:
    """Paths of one disposable sandbox built by ``make_disposable``."""

    root: Path
    container: Path
    worktrees: Path
    projects: Path
    uv_stub: Path
    env: dict[str, str]


def git(cwd: Path, *args: str, env: dict[str, str]) -> str:
    """Run git in ``cwd``, fail the test on a non-zero exit, and return stripped stdout."""
    result = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=False)
    assert result.returncode == 0, f"git {' '.join(args)} failed: {result.stderr}"
    return result.stdout.strip()


def _project_dir_name(path: Path) -> str:
    """Return the Claude projects directory name for a path (independent reference copy of the rule)."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def project_dir(d: Disposable, path: Path) -> Path:
    """Return the fake Claude projects directory that belongs to ``path``."""
    return d.projects / _project_dir_name(path)


def _populate(worktree: Path, name: str, d: Disposable) -> None:
    """Add ignored private, cache and venv content to a main or focus worktree."""
    (worktree / ".agents" / "skills").mkdir(parents=True)
    (worktree / ".agents" / "skills" / "x.md").write_text("skill\n", encoding="utf-8")
    private = d.root / "private" / f"devkit-{name}"
    private.mkdir(parents=True)
    (worktree / ".devkit").symlink_to(private)
    (worktree / ".serena" / "memories").mkdir(parents=True)
    (worktree / ".serena" / "memories" / "m.md").write_text("memory\n", encoding="utf-8")
    (worktree / ".claude").mkdir()
    (worktree / ".claude" / "skills").symlink_to("../.agents/skills")
    (worktree / ".venv" / "bin").mkdir(parents=True)
    (worktree / ".venv" / "pyvenv.cfg").write_text(f"home = /usr/bin\nworkdir = {worktree}\n", encoding="utf-8")
    (worktree / ".venv" / "bin" / "activate").write_text(f'VIRTUAL_ENV="{worktree}/.venv"\n', encoding="utf-8")
    for cache in (".cache", ".hypothesis", ".pytest_cache"):
        (worktree / cache).mkdir()
        (worktree / cache / "x").write_text("x\n", encoding="utf-8")
    (worktree / "__pycache__").mkdir()
    (worktree / "__pycache__" / "m.pyc").write_bytes(b"\0" * 16)


def _write_projects(d: Disposable) -> None:
    """Create the fake Claude projects directories with tiny session files."""
    main = d.container / "main"
    focus = d.container / "focus"
    main_dir = project_dir(d, main)
    main_dir.mkdir(parents=True)
    (main_dir / "s1.jsonl").write_text(
        f'{{"cwd":"{main}","type":"user"}}\n{{"cwd":"{main}/src","type":"user"}}\n{{"type":"text","text":"héllo ünïcode"}}\n',
        encoding="utf-8",
    )
    (main_dir / "s1" / "subagents").mkdir(parents=True)
    (main_dir / "s1" / "subagents" / "a.jsonl").write_text(f'{{"cwd":"{main}"}}\n', encoding="utf-8")
    focus_dir = project_dir(d, focus)
    focus_dir.mkdir(parents=True)
    (focus_dir / "f1.jsonl").write_text(f'{{"cwd":"{focus}"}}\n', encoding="utf-8")
    container_dir = project_dir(d, d.container)
    (container_dir / "memory").mkdir(parents=True)
    (container_dir / "memory" / "note.md").write_text("note\n", encoding="utf-8")


def make_disposable(tmp_path: Path, main_settings: str | None = None) -> Disposable:
    """Build a tiny bare-container layout with main, focus and an extra worktree under ``tmp_path``.

    ``main_settings`` picks the settings variant: ``None`` (only the container has settings), ``"only-main"``
    (only main has settings) or ``"both"`` (both have settings that merge).
    """
    root = tmp_path / "sandbox"
    home = root / "home"
    home.mkdir(parents=True)
    env = {
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_SYSTEM": "/dev/null",
        "GIT_AUTHOR_NAME": "Fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "PATH": "/usr/bin:/bin",
        "HOME": str(home),
    }
    container = root / "nova-navigator"
    worktrees = root / "nova-navigator.worktrees"
    # The source repository and the uv stub live outside the sandbox root, so the root holds only what the cutover writes.
    scaffold = tmp_path / "scaffold"
    uv_stub = scaffold / "bin" / "uv"
    d = Disposable(root=root, container=container, worktrees=worktrees, projects=root / "claude" / "projects", uv_stub=uv_stub, env=env)

    source = scaffold / "source"
    source.mkdir(parents=True)
    git(source, "init", "-q", "-b", "main", env=env)
    (source / "README.md").write_text("# fixture\n", encoding="utf-8")
    (source / "src.txt").write_text("x\n", encoding="utf-8")
    (source / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    git(source, "add", "-A", env=env)
    git(source, "commit", "-q", "-m", "init", env=env)

    container.mkdir()
    git(root, "clone", "--bare", "-q", str(source), str(container / ".git"), env=env)
    git(container, "worktree", "add", "-q", str(container / "main"), "main", env=env)
    git(container, "worktree", "add", "-q", "-b", FIXTURE_FOCUS_BRANCH, str(container / "focus"), "main", env=env)
    (container / "focus" / "focus.txt").write_text("focus\n", encoding="utf-8")
    git(container / "focus", "add", "focus.txt", env=env)
    git(container / "focus", "commit", "-q", "-m", "focus work", env=env)
    git(container, "branch", "other", "main", env=env)
    worktrees.mkdir(parents=True)
    git(container, "worktree", "add", "-q", str(worktrees / "other"), "other", env=env)
    (worktrees / "other" / ".cache").mkdir()
    (worktrees / "other" / ".cache" / "keep").write_text("keep\n", encoding="utf-8")
    (worktrees / "other" / "README.md").write_text("# stashed\n", encoding="utf-8")
    git(worktrees / "other", "stash", "-q", env=env)
    git(container, "tag", "v1", "main", env=env)
    (container / ".git" / "info").mkdir(exist_ok=True)
    (container / ".git" / "info" / "exclude").write_text(EXCLUDE, encoding="utf-8")

    _populate(container / "main", "main", d)
    _populate(container / "focus", "focus", d)

    (container / ".claude" / "worktrees").mkdir(parents=True)
    if main_settings != "only-main":
        (container / ".claude" / "settings.local.json").write_text('{"permissions": {"allow": ["Bash(ls)"]}}\n', encoding="utf-8")
    if main_settings is not None:
        (container / "main" / ".claude" / "settings.local.json").write_text('{"permissions": {"allow": ["Bash(git)"]}}\n', encoding="utf-8")

    uv_stub.parent.mkdir(parents=True)
    uv_stub.write_text(UV_STUB, encoding="utf-8")
    uv_stub.chmod(0o755)

    _write_projects(d)
    return d


def _entry(path: Path) -> tuple[object, ...]:
    """Describe one filesystem entry without following symlinks."""
    st = path.lstat()
    if path.is_symlink():
        kind = "link"
    elif path.is_dir():
        kind = "dir"
    elif path.is_file():
        kind = "file"
    else:
        kind = "other"
    target = os.readlink(path) if kind == "link" else None
    return (kind, st.st_mode, st.st_size, st.st_mtime_ns, target)


def snapshot(*roots: Path) -> dict[str, tuple[object, ...]]:
    """Return a sorted description of every entry under ``roots``, never following symlinks."""
    entries: dict[str, tuple[object, ...]] = {}
    for root in roots:
        if not root.exists() and not root.is_symlink():
            entries[str(root)] = ("missing",)
            continue
        stack = [root]
        while stack:
            current = stack.pop()
            entries[str(current)] = _entry(current)
            if current.is_dir() and not current.is_symlink():
                stack.extend(sorted(current.iterdir(), reverse=True))
    return dict(sorted(entries.items()))


def run_cutover(
    d: Disposable,
    *args: str,
    extra_env: dict[str, str] | None = None,
    cwd: Path | None = None,
    input_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run the cutover script against the sandbox with the stub uv and the sandbox projects directory.

    ``input_text`` is written to stdin; without it stdin is empty, so a confirmation prompt sees end of input.
    """
    env = {**d.env, **(extra_env or {})}
    command = [
        sys.executable,
        "-B",
        str(SCRIPT),
        "--container",
        str(d.container),
        "--claude-projects",
        str(d.projects),
        "--uv",
        str(d.uv_stub),
        *args,
    ]
    return subprocess.run(command, cwd=cwd or d.root, env=env, input=input_text or "", capture_output=True, text=True, check=False, timeout=60)
