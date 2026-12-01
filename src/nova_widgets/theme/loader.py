"""Load theme TOML files, resolve ``base`` inheritance and report per-file errors."""

import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

from nova_widgets.theme.colors import ColorError, parse_color, parse_percent
from nova_widgets.theme.model import ResolvedTheme, ThemeError, ThemeLoadResult
from nova_widgets.theme.schema import REQUIRED_KEYS, SECTION_KEYS, UI_PERCENT_KEYS

_SUFFIX = ".toml"


@dataclass(frozen=True)
class _Candidate:
    name: str
    source: str
    base: str | None
    dark: bool | None
    sections: dict[str, dict[str, str]]


def shipped_themes_dir() -> Traversable:
    """Return the package directory holding the shipped theme files."""
    return files("nova_widgets.theme").joinpath("themes")


def load_themes(sources: Sequence[Traversable | Path]) -> ThemeLoadResult:
    """Load every ``<name>.toml`` of the given directories, later sources replacing earlier same-name themes.

    An invalid replacement is reported and the earlier definition stays active.
    """
    errors: list[ThemeError] = []
    stacks: dict[str, list[_Candidate]] = {}
    known: set[str] = set()
    for source in sources:
        for candidate in _read_source(source, errors, known):
            stacks.setdefault(candidate.name, []).append(candidate)
    while True:
        active = {name: stack[-1] for name, stack in stacks.items() if stack}
        themes: dict[str, ResolvedTheme] = {}
        failures: dict[str, list[ThemeError]] = {}
        for name, candidate in active.items():
            result = _resolve(candidate, active, known)
            if isinstance(result, ResolvedTheme):
                themes[name] = result
            elif isinstance(result, list):
                failures[name] = result
        if not failures:
            return ThemeLoadResult(themes=themes, errors=errors)
        for name, found in failures.items():
            errors.extend(found)
            stacks[name].pop()


def _read_source(source: Traversable | Path, errors: list[ThemeError], known: set[str]) -> list[_Candidate]:
    """Parse the theme files of one directory; every file stem is added to ``known``, parsed or not."""
    try:
        entries = sorted(source.iterdir(), key=lambda entry: entry.name)
    except OSError as exc:
        errors.append(ThemeError(str(source), "", None, None, f"cannot read theme directory: {exc}"))
        return []
    candidates: list[_Candidate] = []
    for entry in entries:
        if not entry.name.endswith(_SUFFIX) or len(entry.name) == len(_SUFFIX) or not entry.is_file():
            continue
        name = entry.name[: -len(_SUFFIX)]
        known.add(name)
        try:
            text = entry.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(ThemeError(str(entry), name, None, None, f"cannot read file: {exc}"))
            continue
        candidate = _parse_candidate(name, str(entry), text, errors)
        if candidate is not None:
            candidates.append(candidate)
    return candidates


def _parse_candidate(name: str, source: str, text: str, errors: list[ThemeError]) -> _Candidate | None:
    start = len(errors)
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        errors.append(ThemeError(source, name, None, None, f"TOML syntax error: {exc}"))
        return None
    base: str | None = None
    dark: bool | None = None
    sections: dict[str, dict[str, str]] = {section: {} for section in SECTION_KEYS}
    for key, value in data.items():
        if key == "base":
            if isinstance(value, str) and value:
                base = value
            else:
                errors.append(ThemeError(source, name, None, "base", "base must be a non-empty string"))
        elif key == "dark":
            if isinstance(value, bool):
                dark = value
            else:
                errors.append(ThemeError(source, name, None, "dark", "dark must be true or false"))
        elif key in SECTION_KEYS:
            if isinstance(value, dict):
                _parse_section(name, source, key, value, sections[key], errors)
            else:
                errors.append(ThemeError(source, name, None, key, f"[{key}] must be a table"))
        else:
            errors.append(ThemeError(source, name, None, key, "unknown key or section"))
    if len(errors) > start:
        return None
    return _Candidate(name, source, base, dark, sections)


def _parse_section(name: str, source: str, section: str, table: dict[str, object], out: dict[str, str], errors: list[ThemeError]) -> None:
    allowed = SECTION_KEYS[section]
    for key, value in table.items():
        if key not in allowed:
            errors.append(ThemeError(source, name, section, key, "unknown key"))
            continue
        try:
            out[key] = parse_percent(value) if section == "ui" and key in UI_PERCENT_KEYS else parse_color(value)
        except ColorError as exc:
            errors.append(ThemeError(source, name, section, key, str(exc)))


def _resolve(candidate: _Candidate, active: dict[str, _Candidate], known: set[str]) -> ResolvedTheme | list[ThemeError] | None:
    """Resolve one active candidate.

    Returns the theme, the candidate's own errors, or ``None`` when the problem lies in another theme of its base chain
    (that theme reports it; this one is re-evaluated after the other is dropped).
    """
    chain = [candidate]
    seen = {candidate.name}
    while chain[-1].base is not None:
        base = chain[-1].base
        if base in seen:
            if base == candidate.name:
                path = " -> ".join([link.name for link in chain] + [base])
                return [ThemeError(candidate.source, candidate.name, None, "base", f"base cycle: {path}")]
            return None
        if base not in active:
            if chain[-1] is not candidate:
                return None
            text = f"base {base!r} is not available" if base in known else f"unknown base {base!r}"
            return [ThemeError(candidate.source, candidate.name, None, "base", text)]
        chain.append(active[base])
        seen.add(base)
    merged: dict[str, dict[str, str]] = {section: {} for section in SECTION_KEYS}
    dark: bool | None = None
    for link in reversed(chain):
        for section in SECTION_KEYS:
            merged[section].update(link.sections[section])
        if link.dark is not None:
            dark = link.dark
    problems = [
        ThemeError(candidate.source, candidate.name, section, key, f"missing required color '{section}.{key}'")
        for section, required in REQUIRED_KEYS.items()
        for key in required
        if key not in merged[section]
    ]
    if dark is None:
        problems.append(ThemeError(candidate.source, candidate.name, None, "dark", "missing required key 'dark'"))
    if problems or dark is None:
        return problems

    def ordered(section: str) -> dict[str, str]:
        return {key: merged[section][key] for key in SECTION_KEYS[section] if key in merged[section]}

    return ResolvedTheme(candidate.name, dark, ordered("ui"), ordered("filetype"), ordered("terminal"), ordered("syntax"))
