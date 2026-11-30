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
import errno
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

type JsonValue = dict[str, JsonValue] | list[JsonValue] | str | int | float | bool | None

CARRY_TOP = (".agents", ".devkit", ".serena")
CARRY_NAMES = (*CARRY_TOP, ".claude")
DELETE_NAMES = (".cache", ".hypothesis", ".pytest_cache", ".venv")
DROPPABLE = (".ruff_cache", "__pycache__")
MAX_PROJECT_DIR_NAME = 200

MAIN_REF = "refs/heads/main"
JOURNAL_NAME = "journal.txt"
RECOVER_NAME = "RECOVER.txt"
STOP_THROUGH_STEP = 10
NOT_IMPLEMENTED_RECIPE = ("# not implemented in this build: nothing to undo",)
CONTAINER_EXTRA_ENTRIES = (".claude", ".git")
IN_PROGRESS_MARKERS = ("index.lock", "MERGE_HEAD", "rebase-merge", "rebase-apply", "BISECT_LOG")
SETTINGS_REL = Path(".claude", "settings.local.json")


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
    """One planned action. ``text`` is shown in the dry run, ``run`` performs it and ``recipe`` undoes it."""

    number: int
    kind: str
    text: str
    run: Callable[[], None]
    recipe: tuple[str, ...] = ()


def _noop() -> None:
    """Placeholder run for a planned step that is not implemented yet."""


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


def _pointer_part(key: str) -> str:
    """Escape one object key for use in a JSON pointer."""
    return key.replace("~", "~0").replace("/", "~1")


def merge_settings(a: JsonValue, b: JsonValue, pointer: str = "") -> tuple[JsonValue, list[str]]:
    """Merge the main settings ``b`` into the container settings ``a``.

    Dicts merge key by key over the union of keys, ``a``'s keys first. Lists are ``a`` followed by the items of
    ``b`` not already in ``a``. Equal scalars are kept. Anything else is a conflict: the merged value keeps ``a``
    and the returned message names the JSON pointer.
    """
    if isinstance(a, dict) and isinstance(b, dict):
        merged: dict[str, JsonValue] = {}
        conflicts: list[str] = []
        for key in a:
            if key in b:
                value, sub = merge_settings(a[key], b[key], f"{pointer}/{_pointer_part(key)}")
                merged[key] = value
                conflicts.extend(sub)
            else:
                merged[key] = a[key]
        for key in b:
            if key not in a:
                merged[key] = b[key]
        return merged, conflicts
    if isinstance(a, list) and isinstance(b, list):
        return a + [item for item in b if item not in a], []
    if type(a) is type(b) and a == b:
        return a, []
    return a, [f"{pointer or '/'}: container={a!r} main={b!r}"]


def _exists(path: Path) -> bool:
    """Return True when ``path`` exists, including a broken symlink."""
    return path.exists() or path.is_symlink()


def _unknown_ignored_problems(cfg: Config) -> list[Problem]:
    """Check 4: every ignored item of main is carried, deleted, dropped as a cache, or discarded.

    Items are discarded only when ``--discard-unlisted`` is given.
    """
    if cfg.discard_unlisted:
        return []
    result = _git(cfg.main, "status", "--ignored", "--porcelain", "-z", "--untracked-files=all")
    if result.returncode != 0:
        return [Problem("REQ-11", f"git status failed in {cfg.main}: {result.stderr.strip()}")]
    unknown: set[str] = set()
    for entry in result.stdout.split("\0"):
        if not entry.startswith("!! "):
            continue
        parts = PurePosixPath(entry[3:]).parts
        if parts[0] in CARRY_NAMES or parts[0] in DELETE_NAMES or any(part in DROPPABLE for part in parts):
            continue
        unknown.add(parts[0])
    return [Problem("REQ-11", f"unknown ignored item {name} would be lost") for name in sorted(unknown)]


def _carry_paths(main: Path) -> list[Path]:
    """Return the paths relative to the container that move from main into the container."""
    paths = [Path(name) for name in CARRY_TOP]
    claude = main / ".claude"
    if claude.is_dir():
        entries = sorted(claude.iterdir())
        paths.extend(Path(".claude", entry.name) for entry in entries if entry.name != SETTINGS_REL.name)
    return paths


def _same_entry(a: Path, b: Path) -> bool:
    """Return True when two entries are symlinks to the same target or regular files with identical bytes."""
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and os.readlink(a) == os.readlink(b)
    if a.is_file() and b.is_file():
        return a.read_bytes() == b.read_bytes()
    return False


def _carry_conflict_problems(cfg: Config) -> list[Problem]:
    """Check 5 (entries): a carried entry must not exist in the container with different content."""
    problems: list[Problem] = []
    for rel in _carry_paths(cfg.main):
        src = cfg.main / rel
        dst = cfg.container / rel
        if _exists(src) and _exists(dst) and not _same_entry(src, dst):
            problems.append(Problem("REQ-5", f"{dst} already exists in the container and differs from {src}"))
    return problems


def _settings_problems(cfg: Config) -> list[Problem]:
    """Check 5 (settings): the container and main settings must merge without conflict."""
    dst = cfg.container / SETTINGS_REL
    src = cfg.main / SETTINGS_REL
    if not (dst.is_file() and src.is_file()):
        return []
    try:
        container_settings: JsonValue = json.loads(dst.read_text(encoding="utf-8"))
        main_settings: JsonValue = json.loads(src.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [Problem("REQ-5", f"cannot merge the settings: {dst} or {src} is not readable JSON ({exc})")]
    _, conflicts = merge_settings(container_settings, main_settings)
    return [Problem("REQ-5", f"settings conflict between {dst} and {src}: {conflict}") for conflict in conflicts]


def _session_clash_problems(cfg: Config) -> list[Problem]:
    """Check 6: no session file of main or focus may already exist under its destination project directory."""
    moves = [(cfg.main, cfg.container)]
    branch = focus_branch(cfg)
    if branch is not None:
        moves.append((cfg.focus, focus_target_for(cfg, branch)))
    problems: list[Problem] = []
    for source, destination in moves:
        src_dir = cfg.claude_projects / project_dir_name(source)
        if not src_dir.is_dir():
            continue
        dst_dir = cfg.claude_projects / project_dir_name(destination)
        for entry in sorted(src_dir.iterdir()):
            clash = dst_dir / entry.name
            if _exists(clash):
                problems.append(Problem("REQ-10", f"session data {entry} clashes with {clash}"))
    return problems


def run_checks(cfg: Config) -> list[Problem]:
    """Run every pre-flight check and return the problems found. An empty list means the run may proceed."""
    problems = _process_problems(cfg)
    if (cfg.container / ".git").is_dir():
        problems.extend(_dirty_problems(cfg))
        problems.extend(_layout_problems(cfg))
        if cfg.main.is_dir():
            problems.extend(_unknown_ignored_problems(cfg))
        problems.extend(_carry_conflict_problems(cfg))
        problems.extend(_settings_problems(cfg))
        problems.extend(_session_clash_problems(cfg))
    else:
        problems.append(Problem("REQ-1", f"{cfg.container} is not a bare container: the .git directory is missing"))
    problems.extend(_tool_problems(cfg))
    problems.extend(_name_length_problems(cfg))
    return problems


def _session_rewrite_summary(cfg: Config) -> tuple[int, int]:
    """Return (files, bytes) of the session files that mention the old main or focus path.

    Only the main and focus project directories are searched.
    """
    old_paths = (str(cfg.main).encode(), str(cfg.focus).encode())
    files = 0
    size = 0
    for source in (cfg.main, cfg.focus):
        root = cfg.claude_projects / project_dir_name(source)
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.jsonl")):
            data = path.read_bytes()
            if any(old in data for old in old_paths):
                files += 1
                size += len(data)
    return files, size


def build_plan(cfg: Config, backup_dir: Path) -> list[Step]:
    """Return the numbered plan, one line per action, with the function that performs each action. Nothing is changed.

    Only the session files are read, to size the cwd rewrite summary. Raises ``ValueError`` when the focus
    worktree has no branch; the checks reject that case before a plan is built.
    """
    branch = focus_branch(cfg)
    if branch is None:
        raise ValueError(f"{cfg.focus} has no branch; run the checks first")
    target = focus_target_for(cfg, branch)
    container = str(cfg.container)
    main = str(cfg.main)
    focus = str(cfg.focus)
    target_text = str(target)
    aside = backup_dir / "aside" / "main"
    carry_text = ", ".join((*CARRY_TOP, ".claude/*"))
    cache_text = ", ".join(DELETE_NAMES)
    files, size = _session_rewrite_summary(cfg)
    sessions = f"move Claude sessions of {main} and {focus} to {container} and {target_text}"
    rewrite = f"rewrite cwd in {files} files ({size} bytes)"
    uv = cfg.uv
    skip = "skipped (--skip-venv): " if cfg.skip_venv else ""
    lines: list[tuple[str, str]] = [
        ("backup", f"backup {backup_dir}"),
        ("git", f"git -C {container} worktree move {focus} {target_text}"),
        ("mv", f"set aside {carry_text} from {main} into {aside}"),
        ("rm", f"delete caches {cache_text} in {main}"),
        ("git", f"git -C {container} worktree remove {main}"),
        ("git", f"git -C {container} config core.bare false"),
        ("git", f"git -C {container} symbolic-ref HEAD {MAIN_REF}"),
        ("git", f"git -C {container} reset -q --hard HEAD"),
        ("mv", f"carry {carry_text} from {aside} back into {container}"),
        ("merge", f"merge {main}/.claude/settings.local.json into {container}/.claude/settings.local.json"),
        ("rm", f"delete caches {cache_text} in {target_text}"),
        ("session", f"{sessions}; {rewrite}"),
        ("uv", f"{skip}{uv} sync --frozen --project {container}"),
        ("uv", f"{skip}{uv} sync --frozen --check --project {container}"),
        ("uv", f"{skip}{uv} sync --frozen --project {target_text}"),
        ("uv", f"{skip}{uv} sync --frozen --check --project {target_text}"),
        ("git", f"git -C {container} worktree list --porcelain; report the result"),
    ]
    plan_text = "".join(f"{number}. {kind}: {text}\n" for number, (kind, text) in enumerate(lines, start=1))
    recipes = _recipes(cfg, backup_dir, target)
    runs: list[Callable[[], None]] = [
        partial(_write_backup, cfg, backup_dir, plan_text, _recover_text(lines, recipes, backup_dir)),
        partial(_move_focus, cfg, target),
        partial(_set_aside, cfg.main, aside),
        partial(_remove_caches, cfg.main),
        partial(_git_write, cfg.container, "worktree", "remove", str(cfg.main)),
        partial(_git_write, cfg.container, "config", "core.bare", "false"),
        partial(_git_write, cfg.container, "symbolic-ref", "HEAD", MAIN_REF),
        partial(_git_write, cfg.container, "reset", "-q", "--hard", "HEAD"),
        partial(_carry_aside, cfg.container, aside),
        partial(_merge_settings_file, cfg.container, aside / SETTINGS_REL),
        partial(_remove_caches, target),
    ]
    steps: list[Step] = []
    for number, (kind, text) in enumerate(lines, start=1):
        run = runs[number - 1] if number <= len(runs) else _noop
        steps.append(Step(number, kind, text, run, recipes.get(number, NOT_IMPLEMENTED_RECIPE)))
    return steps


def _new_backup_dir(root: Path) -> Path:
    """Return a new backup directory below ``root``, named by the UTC time. A collision adds ``-2``, ``-3`` and so on."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    candidate = root / stamp
    number = 2
    while _exists(candidate):
        candidate = root / f"{stamp}-{number}"
        number += 1
    return candidate


def _aside_paths(root: Path) -> list[Path]:
    """Return the paths relative to ``root`` that are set aside from main: the carried top-level names and every ``.claude`` entry.

    A ``.claude`` symlink is not entered; it is not listed, so it is never followed.
    """
    paths = [Path(name) for name in CARRY_TOP if _exists(root / name)]
    claude = root / ".claude"
    if claude.is_dir() and not claude.is_symlink():
        paths.extend(Path(".claude", entry.name) for entry in sorted(claude.iterdir()))
    return paths


def _recipes(cfg: Config, backup_dir: Path, target: Path) -> dict[int, tuple[str, ...]]:
    """Return the undo block of each plan line. Every path is absolute and shell-quoted."""
    q = shlex.quote
    container = str(cfg.container)
    main_dir = cfg.main
    focus = str(cfg.focus)
    aside = backup_dir / "aside" / "main"
    rels = _aside_paths(main_dir)
    carried = [rel for rel in rels if rel != SETTINGS_REL]
    parents = sorted({str(main_dir / rel.parent) for rel in rels if rel.parent != Path()})
    settings_in_container = (cfg.container / SETTINGS_REL).is_file()
    settings_in_main = (main_dir / SETTINGS_REL).is_file()
    if settings_in_container and settings_in_main:
        settings_undo = f"$ cp -- {q(str(backup_dir / 'container-settings.local.json'))} {q(str(cfg.container / SETTINGS_REL))}"
    elif settings_in_main:
        settings_undo = f"$ mv -- {q(str(cfg.container / SETTINGS_REL))} {q(str(aside / SETTINGS_REL))}"
    else:
        settings_undo = "# nothing to undo: no settings file was changed"
    return {
        1: ("# nothing to undo: this step only writes the backup directory",),
        2: (f"$ git -C {q(container)} worktree move {q(str(target))} {q(focus)}",),
        3: (
            *(f"$ mkdir -p -- {q(parent)}" for parent in parents),
            *(f"$ mv -- {q(str(aside / rel))} {q(str(main_dir / rel))}" for rel in rels),
        ),
        4: ("# caches are not restored: uv sync and the test tools recreate them",),
        5: (f"$ git -C {q(container)} worktree add {q(str(main_dir))} main",),
        6: (f"$ cp -- {q(str(backup_dir / 'git-config'))} {q(str(cfg.container / '.git' / 'config'))}",),
        7: ("# symbolic-ref HEAD was already refs/heads/main: nothing to undo",),
        8: (
            "# reset wrote the tracked files of main into the container root: remove them before running step 6 undo",
            f"# the names are listed by: git -C {q(container)} ls-tree --name-only main",
        ),
        9: tuple(f"$ mv -- {q(str(cfg.container / rel))} {q(str(aside / rel))}" for rel in carried) or ("# nothing to undo: nothing was carried",),
        10: (settings_undo,),
        11: ("# caches are not restored: uv sync and the test tools recreate them",),
    }


def _recover_text(lines: list[tuple[str, str]], recipes: dict[int, tuple[str, ...]], backup_dir: Path) -> str:
    """Return the RECOVER.txt text: one ``== step <n> ==`` block per plan line, with its undo commands."""
    parts = [
        f"Cutover backup: {backup_dir}",
        "",
        "To undo a partial run: take the last DONE line of journal.txt, run its block, then run the block of each",
        "earlier step down to step 1. A step that is not in journal.txt did not complete and needs no undo.",
        "Commands start with '$ '; lines starting with '#' are notes.",
        "",
    ]
    for number, (kind, text) in enumerate(lines, start=1):
        parts.append(f"== step {number} ==")
        parts.append(f"{kind}: {text}")
        parts.extend(recipes.get(number, NOT_IMPLEMENTED_RECIPE))
        parts.append("")
    return "\n".join(parts) + "\n"


def _git_output(repo: Path, *args: str) -> str:
    """Return the stdout of a read-only git query in ``repo``, or raise ``RuntimeError`` when it fails."""
    result = _git(repo, *args)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {result.stderr.strip()}")
    return result.stdout


def _git_write(repo: Path, *args: str) -> None:
    """Run a git command that changes ``repo``, or raise ``RuntimeError`` when it fails."""
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")


def _move(src: Path, dst: Path) -> None:
    """Move ``src`` to ``dst`` without following symlinks. A move across devices is copied and removed."""
    try:
        os.rename(src, dst)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        shutil.move(str(src), str(dst))


def _remove_caches(root: Path) -> None:
    """Delete the cache names in ``root``. A symlink is unlinked, never followed."""
    for name in DELETE_NAMES:
        path = root / name
        if path.is_symlink():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()


def _write_backup(cfg: Config, backup_dir: Path, plan_text: str, recover_text: str) -> None:
    """Step 1: write the backup that recovery needs. Git state is read here, before anything changes."""
    backup_dir.mkdir(parents=True)
    shutil.copyfile(cfg.container / ".git" / "config", backup_dir / "git-config")
    worktrees = _git_output(cfg.container, "worktree", "list", "--porcelain")
    (backup_dir / "worktrees.porcelain").write_text(worktrees, encoding="utf-8")
    (backup_dir / "refs.txt").write_text(_git_output(cfg.container, "for-each-ref"), encoding="utf-8")
    stash = _git(cfg.container, "reflog", "show", "refs/stash")
    (backup_dir / "stash.txt").write_text(stash.stdout if stash.returncode == 0 else "", encoding="utf-8")
    heads = {str(path): entry.get("HEAD", "") for path, entry in _parse_worktrees(worktrees).items()}
    (backup_dir / "heads.json").write_text(json.dumps(heads, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (backup_dir / "plan.txt").write_text(plan_text, encoding="utf-8")
    (backup_dir / RECOVER_NAME).write_text(recover_text, encoding="utf-8")
    if (cfg.container / SETTINGS_REL).is_file():
        shutil.copyfile(cfg.container / SETTINGS_REL, backup_dir / "container-settings.local.json")
    (backup_dir / JOURNAL_NAME).touch()


def _move_focus(cfg: Config, target: Path) -> None:
    """Step 2: move the focus worktree to its target, creating the worktrees directory first."""
    cfg.worktrees_dir.mkdir(parents=True, exist_ok=True)
    _git_write(cfg.container, "worktree", "move", str(cfg.focus), str(target))


def _set_aside(main_dir: Path, aside: Path) -> None:
    """Step 3: move the carried entries of main, and every entry of its ``.claude`` directory, into the backup."""
    for rel in _aside_paths(main_dir):
        dst = aside / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        _move(main_dir / rel, dst)


def _carry_aside(container: Path, aside: Path) -> None:
    """Step 9: move the set-aside entries into the container, except the settings file, which step 10 handles.

    An entry that already exists in the container is left in the backup when identical; a different one stops the run.
    """
    for rel in _aside_paths(aside):
        if rel == SETTINGS_REL:
            continue
        src = aside / rel
        dst = container / rel
        if _exists(dst):
            if _same_entry(src, dst):
                continue
            raise RuntimeError(f"{dst} exists in the container and differs from the backup copy; nothing was overwritten")
        dst.parent.mkdir(parents=True, exist_ok=True)
        _move(src, dst)


def _merge_settings_file(container: Path, aside_settings: Path) -> None:
    """Step 10: merge the main settings into the container settings, or move the single existing one unchanged."""
    dst = container / SETTINGS_REL
    if not _exists(aside_settings):
        return
    if not _exists(dst):
        dst.parent.mkdir(parents=True, exist_ok=True)
        _move(aside_settings, dst)
        return
    if not (aside_settings.is_file() and dst.is_file()):
        raise RuntimeError(f"cannot merge {dst} with {aside_settings}: one of them is not a regular file")
    container_settings: JsonValue = json.loads(dst.read_text(encoding="utf-8"))
    main_settings: JsonValue = json.loads(aside_settings.read_text(encoding="utf-8"))
    merged, conflicts = merge_settings(container_settings, main_settings)
    if conflicts:
        raise RuntimeError(f"settings conflict in {dst}: {'; '.join(conflicts)}")
    temp = dst.with_name(f"{dst.name}.cutover-tmp")
    temp.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temp, dst)


def _append_journal(journal: Path, line: str) -> None:
    """Append one line to the journal and flush it to disk."""
    with journal.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _report_failure(step: Step, exc: BaseException, backup_dir: Path) -> None:
    """Print the failed step, the journal path and the undo commands of that step."""
    print(f"cutover failed at step {step.number} ({step.kind}): {exc}", file=sys.stderr)
    print(f"journal: {backup_dir / JOURNAL_NAME}", file=sys.stderr)
    print(f"recovery: {backup_dir / RECOVER_NAME}, section == step {step.number} ==", file=sys.stderr)
    for line in step.recipe:
        print(f"  {line}", file=sys.stderr)


def execute(cfg: Config, steps: list[Step], backup_dir: Path) -> int:
    """Run the steps in order and journal each one as ``DONE <n>``. Returns the process exit code.

    A failure in a step up to ``STOP_THROUGH_STEP`` stops the run. A later failure is reported and the run continues.
    """
    journal = backup_dir / JOURNAL_NAME
    failed = False
    unfinished: list[int] = []
    for step in steps:
        if step.run is _noop:
            unfinished.append(step.number)
            continue
        try:
            step.run()
            _append_journal(journal, f"DONE {step.number}")
            if cfg.fail_after == step.number:
                raise RuntimeError(f"stopped after step {step.number} by --fail-after")
        except (OSError, RuntimeError, ValueError, shutil.Error) as exc:
            _report_failure(step, exc, backup_dir)
            failed = True
            if step.number <= STOP_THROUGH_STEP:
                return 3
    if failed:
        print(f"cutover finished with failures; backup kept in {backup_dir}", file=sys.stderr)
        return 3
    if unfinished:
        print(
            f"steps {unfinished[0]} to {unfinished[-1]} are not implemented in this build and were not run; backup kept in {backup_dir}",
            file=sys.stderr,
        )
    else:
        print(f"cutover finished; backup kept in {backup_dir}")
    return 0


def print_plan(steps: list[Step]) -> None:
    """Print each step as ``N. <kind>: <text>``."""
    for step in steps:
        print(f"{step.number}. {step.kind}: {step.text}")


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
    backup_dir = _new_backup_dir(cfg.backup_root)
    steps = build_plan(cfg, backup_dir)
    if cfg.dry_run:
        print("all checks passed; dry run, nothing changed")
        print_plan(steps)
        return 0
    print_plan(steps)
    if not cfg.yes and not _confirmed():
        print("cutover cancelled; nothing changed", file=sys.stderr)
        return 1
    return execute(cfg, steps, backup_dir)


def _confirmed() -> bool:
    """Ask the owner to type ``cutover``. Any other answer, or a closed input, means no."""
    try:
        return input('type "cutover" to proceed: ').strip() == "cutover"
    except EOFError:
        return False


if __name__ == "__main__":
    sys.exit(main())
