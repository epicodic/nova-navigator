#!/usr/bin/env python3
"""Convert the bare-container checkout layout into a normal checkout of main.

Run this once, by path, with the system interpreter. The container is a bare
repository with a ``main`` and a ``focus`` worktree next to it. The script turns
the container into a normal ``main`` checkout and moves the focus worktree into
``<container>.worktrees``. Nothing is changed unless every check passes.

Prerequisites:
    - End every session and shell whose working directory is ``main`` or ``focus``.
      Running processes block the run.
    - Run the script from a directory outside ``main`` and ``focus``.
    - Use the system ``python3`` with ``-B``, not ``uv run``.
    - Both worktrees must be clean: no uncommitted or untracked changes.

Usage:
    Dry run first. It runs every check, prints the plan and changes nothing::

        python3 -B cutover.py --container PATH --dry-run

    Real run::

        python3 -B cutover.py --container PATH

    Add ``--yes`` to skip the confirmation prompt.

Exit codes:
    0  success, or a dry run that passed every check
    1  the confirmation prompt was declined
    2  a check failed; nothing was written
    3  an execution step failed; use the backup to recover

Each failed check prints one line of the form ``CHECK FAILED [<code>] <message>``.
Fix the reported item and run the script again.

Backup:
    Before anything is changed, the affected files are copied into the backup
    directory, ``<container>.cutover-backup`` unless ``--backup-dir`` is given.
    Keep it until you are satisfied with the result. ``RECOVER.txt`` in that
    directory explains how to restore from it.

After the run:
    - Re-allow the environment loader for the new checkout (for example ``direnv allow``).
    - Reinstall the launchers if you use them.
    - Reopen your shells in the new layout.
    - Keep the backup until you are satisfied with the result.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

CARRY_TOP = (".agents", ".devkit", ".serena")
DELETE_NAMES = (".cache", ".hypothesis", ".pytest_cache", ".venv")
DROPPABLE = (".ruff_cache", "__pycache__")
MAX_PROJECT_DIR_NAME = 200

MAIN_REF = "refs/heads/main"
CONTAINER_EXTRA_ENTRIES = (".claude", ".git")
IN_PROGRESS_MARKERS = ("index.lock", "MERGE_HEAD", "rebase-merge", "rebase-apply", "BISECT_LOG")


@dataclass(frozen=True)
class Config:
    """Resolved inputs for one run.

    The main and focus checkouts are derived from ``container``. The focus target
    is derived from the branch the focus worktree has checked out, see ``focus_target_for``.
    """

    container: Path
    worktrees_dir: Path
    claude_projects: Path
    backup_root: Path
    uv: str = "uv"
    dry_run: bool = False
    yes: bool = False
    discard_unlisted: bool = False
    skip_venv: bool = False
    sessions_only: bool = False
    fail_after: int | None = None
    main_name: str = "main"
    focus_name: str = "focus"

    @property
    def main(self) -> Path:
        """Return the main checkout path."""
        return self.container / self.main_name

    @property
    def focus(self) -> Path:
        """Return the current focus worktree path."""
        return self.container / self.focus_name


@dataclass(frozen=True)
class Problem:
    """A failed check: the requirement code and a message for the owner."""

    req: str
    message: str


@dataclass(frozen=True)
class Step:
    """One planned action. ``text`` is shown in the dry run and ``run`` performs it."""

    number: int
    kind: str
    text: str
    run: Callable[[], None]


def project_dir_name(path: Path) -> str:
    """Return the Claude projects directory name used for a path."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def focus_target_for(cfg: Config, branch: str) -> Path:
    """Return where the focus worktree goes for a branch: ``worktrees_dir`` plus the branch with ``/`` replaced by ``-``."""
    return cfg.worktrees_dir / branch.replace("/", "-")


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run a read-only git query in ``repo`` without taking optional locks."""
    return subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args], capture_output=True, text=True, check=False)


def _parse_worktrees(text: str) -> dict[Path, dict[str, str]]:
    """Parse ``git worktree list --porcelain`` into a mapping from resolved path to its attributes."""
    entries: dict[Path, dict[str, str]] = {}
    current: dict[str, str] | None = None
    for line in text.splitlines():
        if not line:
            current = None
            continue
        key, _, value = line.partition(" ")
        if key == "worktree":
            current = {}
            entries[Path(value).resolve()] = current
        elif current is not None:
            current[key] = value
    return entries


def _worktree_entries(cfg: Config) -> dict[Path, dict[str, str]]:
    """Return the worktrees of the container, or an empty mapping when git cannot list them."""
    result = _git(cfg.container, "worktree", "list", "--porcelain")
    return _parse_worktrees(result.stdout) if result.returncode == 0 else {}


def focus_branch(cfg: Config) -> str | None:
    """Return the branch checked out in the focus worktree, or None when it is detached or missing."""
    entry = _worktree_entries(cfg).get(cfg.focus.resolve())
    if entry is None or "branch" not in entry:
        return None
    return entry["branch"].removeprefix("refs/heads/")


def _within(path: Path, roots: tuple[Path, ...]) -> bool:
    """Return True when ``path`` equals or lies below one of ``roots``."""
    return any(path == root or root in path.parents for root in roots)


def _cmdline(entry: Path, pid: int) -> str:
    """Return the command line of a process, falling back to its short name."""
    try:
        raw = (entry / "cmdline").read_bytes()
    except OSError:
        raw = b""
    text = raw.replace(b"\0", b" ").decode(errors="replace").strip()
    if text:
        return text
    try:
        return (entry / "comm").read_text(encoding="utf-8").strip()
    except OSError:
        return f"pid {pid}"


def _blocking_entries(cfg: Config, proc_root: Path) -> list[tuple[int, str, Path]]:
    """Return (pid, command line, working directory) for processes working inside main or focus."""
    roots = (cfg.main.resolve(), cfg.focus.resolve())
    own_pid = os.getpid()
    found: list[tuple[int, str, Path]] = []
    for entry in sorted(proc_root.iterdir()):
        if not entry.name.isdigit() or int(entry.name) == own_pid:
            continue
        try:
            cwd = (entry / "cwd").readlink()
        except OSError:
            continue
        if _within(cwd, roots):
            pid = int(entry.name)
            found.append((pid, _cmdline(entry, pid), cwd))
    own_cwd = Path.cwd()
    if _within(own_cwd, roots):
        found.append((own_pid, _cmdline(proc_root / str(own_pid), own_pid), own_cwd))
    return found


def find_blocking_processes(cfg: Config, proc_root: Path = Path("/proc")) -> list[tuple[int, str]]:
    """Return (pid, command line) for every process whose working directory is main or focus or lies below them."""
    return [(pid, cmd) for pid, cmd, _ in _blocking_entries(cfg, proc_root)]


def _process_problems(cfg: Config) -> list[Problem]:
    """Check 1: no process may work inside main or focus."""
    return [Problem("REQ-6", f"process {pid} ({cmd}) has its working directory in {cwd}") for pid, cmd, cwd in _blocking_entries(cfg, Path("/proc"))]


def _dirty_problems(cfg: Config) -> list[Problem]:
    """Check 2: main and focus must have no uncommitted or untracked changes."""
    problems: list[Problem] = []
    for wt in (cfg.main, cfg.focus):
        if not wt.is_dir():
            continue
        result = _git(wt, "status", "--porcelain")
        if result.returncode != 0:
            problems.append(Problem("REQ-6", f"{wt}: git status failed: {result.stderr.strip()}"))
            continue
        lines = [line for line in result.stdout.splitlines() if line]
        if lines:
            problems.append(Problem("REQ-6", f"{wt} is not clean: {'; '.join(lines[:5])}"))
    return problems


def _in_progress_problems(wt: Path) -> list[Problem]:
    """Check that no git operation or lock is in progress in a worktree."""
    problems: list[Problem] = []
    for marker in IN_PROGRESS_MARKERS:
        out = _git(wt, "rev-parse", "--git-path", marker).stdout.strip()
        if out and (wt / out).exists():
            problems.append(Problem("REQ-2", f"{wt} has an unfinished git operation or lock: {marker}"))
    return problems


def _worktree_problems(cfg: Config, entries: dict[Path, dict[str, str]]) -> list[Problem]:
    """Check 3 (worktrees): main is on the main branch, focus is on a branch, and the focus target is free."""
    problems: list[Problem] = []
    main_entry = entries.get(cfg.main.resolve())
    if main_entry is None or main_entry.get("branch") != MAIN_REF or "locked" in main_entry:
        problems.append(Problem("REQ-2", f"{cfg.main} must be a worktree checked out on {MAIN_REF}, and not locked"))
    focus_entry = entries.get(cfg.focus.resolve())
    if focus_entry is None or "branch" not in focus_entry or "locked" in focus_entry:
        problems.append(Problem("REQ-2", f"{cfg.focus} must be a worktree on a branch (not detached, not locked)"))
    else:
        target = focus_target_for(cfg, focus_entry["branch"].removeprefix("refs/heads/"))
        if target.exists() or target.is_symlink():
            problems.append(Problem("REQ-2", f"the focus target {target} already exists"))
    for wt in (cfg.main, cfg.focus):
        problems.extend(_in_progress_problems(wt))
    return problems


def _container_problems(cfg: Config) -> list[Problem]:
    """Check 3 (container): only known entries, and no tracked name of main collides with an existing entry."""
    problems: list[Problem] = []
    allowed = {cfg.main_name, cfg.focus_name, *CONTAINER_EXTRA_ENTRIES}
    names = {p.name for p in cfg.container.iterdir()}
    stray = sorted(names - allowed)
    if stray:
        problems.append(Problem("REQ-3", f"unexpected entries in the container: {', '.join(stray)}"))
    tracked = _git(cfg.container, "ls-tree", "--name-only", MAIN_REF)
    if tracked.returncode != 0:
        problems.append(Problem("REQ-3", f"could not list the tracked files of {MAIN_REF}: {tracked.stderr.strip()}"))
    else:
        collisions = sorted(set(tracked.stdout.splitlines()) & names)
        if collisions:
            problems.append(Problem("REQ-3", f"tracked names of {MAIN_REF} collide with container entries: {', '.join(collisions)}"))
    return problems


def _layout_problems(cfg: Config) -> list[Problem]:
    """Check 3: the container is a bare repository whose HEAD is the main branch, with the expected worktrees."""
    problems: list[Problem] = []
    if _git(cfg.container, "config", "--bool", "core.bare").stdout.strip() != "true":
        problems.append(Problem("REQ-1", "the container repository is not bare (core.bare is not true)"))
    head = _git(cfg.container, "symbolic-ref", "-q", "HEAD").stdout.strip()
    if head != MAIN_REF:
        problems.append(Problem("REQ-1", f"the container HEAD is {head or 'detached'}, expected {MAIN_REF}"))
    problems.extend(_worktree_problems(cfg, _worktree_entries(cfg)))
    problems.extend(_container_problems(cfg))
    return problems


def _tool_problems(cfg: Config) -> list[Problem]:
    """Check 4: the external tools this run needs must be on PATH."""
    problems: list[Problem] = []
    if shutil.which("git") is None:
        problems.append(Problem("REQ-9", "git was not found on PATH"))
    if not cfg.skip_venv and shutil.which(cfg.uv) is None:
        problems.append(Problem("REQ-9", f"uv was not found: {cfg.uv}"))
    return problems


def _name_length_problems(cfg: Config) -> list[Problem]:
    """Check 6 (part): the Claude project directory names of the container, main and focus must fit the length limit."""
    problems: list[Problem] = []
    for path in (cfg.container, cfg.main, cfg.focus):
        name = project_dir_name(path)
        if len(name) > MAX_PROJECT_DIR_NAME:
            problems.append(Problem("REQ-10", f"the Claude project directory name for {path} is {len(name)} characters; the limit is {MAX_PROJECT_DIR_NAME}"))
    return problems


def run_checks(cfg: Config) -> list[Problem]:
    """Run every pre-flight check and return the problems found. An empty list means the run may proceed."""
    problems = _process_problems(cfg)
    if (cfg.container / ".git").is_dir():
        problems.extend(_dirty_problems(cfg))
        problems.extend(_layout_problems(cfg))
    else:
        problems.append(Problem("REQ-1", f"{cfg.container} is not a bare container: the .git directory is missing"))
    problems.extend(_tool_problems(cfg))
    problems.extend(_name_length_problems(cfg))
    return problems


def _default_claude_projects() -> Path:
    """Return the Claude projects directory: ``$CLAUDE_CONFIG_DIR/projects`` when set, else ``~/.claude/projects``."""
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    base = Path(config_dir) if config_dir else Path.home() / ".claude"
    return base / "projects"


def build_parser() -> argparse.ArgumentParser:
    """Return the command line parser. ``--container`` has no default: the owner must name it."""
    parser = argparse.ArgumentParser(description="Convert a bare container into a normal checkout of main. Read the module docstring first.")
    parser.add_argument("--container", type=Path, required=True, help="the bare container directory")
    parser.add_argument("--worktrees-dir", type=Path, default=None, help="directory that receives the focus worktree (default: <container>.worktrees)")
    parser.add_argument("--claude-projects", type=Path, default=None, help="Claude projects directory (default: $CLAUDE_CONFIG_DIR/projects or ~/.claude/projects)")
    parser.add_argument("--backup-dir", type=Path, default=None, help="backup directory (default: <container>.cutover-backup)")
    parser.add_argument("--main-name", default="main", help="directory name of the main checkout (default: main)")
    parser.add_argument("--focus-name", default="focus", help="directory name of the focus worktree (default: focus)")
    parser.add_argument("--uv", default="uv", help="uv executable used to rebuild the virtual environment (default: uv)")
    parser.add_argument("--dry-run", action="store_true", help="run every check and show the plan; change nothing")
    parser.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    parser.add_argument("--discard-unlisted", action="store_true", help="discard files that are not carried over, without asking")
    parser.add_argument("--skip-venv", action="store_true", help="do not rebuild the virtual environment")
    parser.add_argument("--sessions-only", action="store_true", help="only move Claude session data; no git or file changes")
    parser.add_argument("--fail-after", type=int, default=None, help=argparse.SUPPRESS)
    return parser


def _config_from_args(args: argparse.Namespace) -> Config:
    """Build the resolved configuration from parsed arguments and their defaults."""
    container: Path = args.container.resolve()
    worktrees_dir: Path = args.worktrees_dir.resolve() if args.worktrees_dir else container.parent / f"{container.name}.worktrees"
    backup_root: Path = args.backup_dir.resolve() if args.backup_dir else container.parent / f"{container.name}.cutover-backup"
    claude_projects: Path = args.claude_projects.resolve() if args.claude_projects else _default_claude_projects()
    return Config(
        container=container,
        worktrees_dir=worktrees_dir,
        claude_projects=claude_projects,
        backup_root=backup_root,
        uv=args.uv,
        dry_run=args.dry_run,
        yes=args.yes,
        discard_unlisted=args.discard_unlisted,
        skip_venv=args.skip_venv,
        sessions_only=args.sessions_only,
        fail_after=args.fail_after,
        main_name=args.main_name,
        focus_name=args.focus_name,
    )


def main(argv: list[str] | None = None) -> int:
    """Run the checks, then stop after a dry run. Returns the process exit code."""
    args = build_parser().parse_args(argv)
    cfg = _config_from_args(args)
    problems = run_checks(cfg)
    if problems:
        for problem in problems:
            print(f"CHECK FAILED [{problem.req}] {problem.message}", file=sys.stderr)
        return 2
    if cfg.dry_run:
        print("all checks passed; dry run, nothing changed")
        return 0
    print("all checks passed, but the cutover steps are not implemented in this build; nothing changed", file=sys.stderr)
    return 3


if __name__ == "__main__":
    sys.exit(main())
