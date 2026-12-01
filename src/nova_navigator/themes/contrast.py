"""`nn --check-themes`: run the contrast check over themes and print a plain-text report (see ``docs/themes.md``)."""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Sequence
from dataclasses import replace
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import TextIO

from nova_navigator.themes.contrast_pairs import PAIRS
from nova_navigator.themes.state_pairs import STATE_PAIRS
from nova_widgets.theme import ThemeError, load_themes, ordered_theme_names, shipped_themes_dir
from nova_widgets.theme.contrast import (
    Finding,
    Pair,
    StateFinding,
    StatePair,
    ThemeReport,
    check_theme,
    format_ratio,
    threshold_for,
)

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_ERROR = 2
_INDENT = " " * 23


def _is_path(arg: str) -> bool:
    return "/" in arg or arg.endswith(".toml")


def format_report(report: ThemeReport) -> str:
    """Format one theme's result as a block of plain text (no trailing newline).

    Findings with identical colours, kind, theme keys and source share one row; the other members follow as
    ``also:`` with their pair id and element name. State findings (state distinguishability) follow in their own
    section. Evaluation errors are not part of the block; the caller writes them to stderr.
    """
    if not report.findings and not report.state_findings:
        status = "ERROR" if report.errors else "OK"
        return f"{report.theme}  {status}  {report.checked} pairs checked"
    lines = [f"{report.theme}  FAIL  {len(report.findings)} of {report.checked} pairs below threshold"]
    for finding, others in _collapse(report.findings):
        lines.append(_row(finding))
        lines.append(f"{_INDENT}keys: {', '.join(finding.keys)}")
        if others:
            lines.append(f"{_INDENT}also: {', '.join(others)}")
        lines.append(f"{_INDENT}source: {finding.source}")
    if report.state_findings:
        lines.append(f"  State distinguishability: {len(report.state_findings)} below threshold")
        for state in report.state_findings:
            lines.append(_state_row(state))
            lines.append(f"{_INDENT}source: {state.source}")
    return "\n".join(lines)


def _collapse(findings: Sequence[Finding]) -> list[tuple[Finding, list[str]]]:
    """Group findings that share colours, kind, theme keys and source; each member keeps its pair id and element."""
    rows: dict[tuple[str, str, str, tuple[str, ...], str], tuple[Finding, list[str]]] = {}
    for finding in findings:
        key = (finding.fg_hex, finding.bg_hex, finding.kind.value, finding.keys, finding.source)
        if key in rows:
            rows[key][1].append(f"{finding.pair_id} ({finding.element})")
        else:
            rows[key] = (finding, [])
    return list(rows.values())


def _state_row(state: StateFinding) -> str:
    label = f"  {state.tier.value:<6} ratio {format_ratio(state.ratio):>5}  dE {state.delta_e:5.1f}"
    return f"{label}  {state.state_hex} on {state.base_hex}  {state.pair_id} ({state.element})"


def _row(finding: Finding) -> str:
    label = f"  {finding.kind.value:<4} >= {threshold_for(finding.kind):.2f}  {format_ratio(finding.ratio):>5}"
    return f"{label}  {finding.fg_hex} on {finding.bg_hex}  {finding.pair_id} ({finding.element})"


def run_check_themes(
    args: Sequence[str],
    user_dir: Path,
    out: TextIO,
    err: TextIO,
    *,
    pairs: tuple[Pair, ...] = PAIRS,
    state_pairs: tuple[StatePair, ...] = STATE_PAIRS,
) -> int:
    """Check the named themes, the given theme files, or every available theme.

    Args:
        args: Theme names, ``.toml`` file paths, or nothing for every available theme.
        user_dir: The user theme directory (a missing directory is ignored).
        out: Receives the report.
        err: Receives load errors, unknown names, unreadable paths and evaluation errors.
        pairs: The pair table to check against.
        state_pairs: The state-distinguishability pairs to check against.

    Returns:
        ``0`` when nothing has findings, ``1`` when a theme has findings, ``2`` on any load error,
        unknown name, unreadable path or pair evaluation error.
    """
    names = [arg for arg in args if not _is_path(arg)]
    paths = [Path(arg) for arg in args if _is_path(arg)]
    with tempfile.TemporaryDirectory() as tmp:
        sources: list[Traversable | Path] = [shipped_themes_dir()]
        if user_dir.exists():
            sources.append(user_dir)
        for path in paths:
            if not path.is_file():
                err.write(f"{path}: file not found\n")
                return EXIT_ERROR
        stems: dict[str, Path] = {}
        for path in paths:
            if path.stem in stems:
                previous = stems[path.stem]
                message = f"theme files {previous} and {path} have the same name '{path.stem}'"
                err.write(f"{message}; check them separately\n")
                return EXIT_ERROR
            stems[path.stem] = path
        for path in paths:
            shutil.copyfile(path, Path(tmp) / f"{path.stem}.toml")
        if paths:
            sources.append(Path(tmp))
        result = load_themes(sources)
        load_lines = [_error_line(error, Path(tmp), paths) for error in result.errors]
    wanted = {*names, *(path.stem for path in paths)}
    load_failed = False
    for error, line in zip(result.errors, load_lines, strict=True):
        if not args or error.name in wanted:
            err.write(f"{line}\n")
            load_failed = True
    failed = {error.name for error in result.errors}
    for name in names:
        if name in result.themes:
            continue
        if name in failed:
            err.write(f"theme '{name}' failed to load (see the error above)\n")
        else:
            err.write(f"unknown theme '{name}'\n")
        return EXIT_ERROR
    ordered = ordered_theme_names(result.themes)
    selected = ordered if not args else [name for name in ordered if name in wanted]
    status = EXIT_OK
    with_findings = 0
    for name in selected:
        report = check_theme(result.themes[name], pairs, state_pairs)
        out.write(format_report(report) + "\n")
        for error in report.errors:
            err.write(f"{name}: {error}\n")
            status = EXIT_ERROR
        if report.findings or report.state_findings:
            with_findings += 1
            status = max(status, EXIT_FINDINGS)
    out.write(f"{len(selected)} themes checked, {with_findings} with findings\n")
    return EXIT_ERROR if load_failed else status


def _error_line(error: ThemeError, tmp: Path, paths: Sequence[Path]) -> str:
    """Show a copied path argument under the path the user typed, not the temporary copy."""
    if Path(error.source).parent == tmp:
        original = next((path for path in paths if path.stem == Path(error.source).stem), None)
        if original is not None:
            return str(replace(error, source=str(original)))
    return str(error)
