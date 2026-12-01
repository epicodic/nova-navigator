"""The shipped themes hold exactly the expected contrast findings, all of them accepted exceptions (DEC-40, DEC-45)."""

from __future__ import annotations

import re

import pytest

from nova_navigator.themes.contrast_pairs import PAIRS
from nova_navigator.themes.state_pairs import STATE_PAIRS
from nova_widgets.theme import SHIPPED_ORDER, load_themes, shipped_themes_dir
from nova_widgets.theme.contrast import Finding, StateFinding, check_theme, format_ratio
from tests.nova_navigator.themes.contrast_expected import EXPECTED

_THEMES = load_themes([shipped_themes_dir()]).themes


# Findings no Task 8 reason covers yet (DEC-67): they stay proposed and are reported with the reason in
# <AD>/evidence/act15/expected-groups.md (section U). Every other entry is accepted with a named reason.
UNRESOLVED: dict[str, frozenset[str]] = {
    "mc-classic": frozenset(
        {
            "button.default.normal",
            "datatable.even-row",
            "datatable.header-hover",
            "editor.gutter.cursor-line",
            "editor.hex.offset",
            "editor.hex.separator",
            "editor.placeholder",
            "editor.suggestion",
            "editor.token.marker.base",
            "editor.token.marker.cursor-line",
            "list.hover",
            "optionlist.hover",
            "pane.header.focused",
            "pane.row.archive.focused",
            "pane.row.audio.focused",
            "pane.row.broken-symlink.focused",
            "pane.row.compare.different.focused",
            "pane.row.compare.left-only.focused",
            "pane.row.compare.right-only.focused",
            "pane.row.cpp.focused",
            "pane.row.deb.focused",
            "pane.row.default.focused",
            "pane.row.executable.focused",
            "pane.row.image.focused",
            "pane.row.model.focused",
            "pane.row.pdf.focused",
            "pane.row.python.focused",
            "pane.row.text.focused",
            "pane.row.video.focused",
            "pane.scrollbar.active",
            "pane.scrollbar.hover",
            "pane.scrollbar.thumb",
            "pane.title.sync-focused",
            "select.focus",
            "select.placeholder",
            "sidebar.item",
            "tree.hover",
        }
    ),
    "nord": frozenset(
        {
            "datatable.header-hover",
            "dialog.warning.border",
            "dialog.warning.title",
            "pane.row.broken-symlink.blurred",
            "pane.row.broken-symlink.focused",
            "pane.row.compare.different.cursor-blurred",
        }
    ),
    "breeze-dark": frozenset(
        {
            "dialog.error.border",
            "dialog.error.title",
            "dialog.success.border",
            "dialog.success.title",
            "dialog.warning.border",
            "dialog.warning.title",
            "pane.row.broken-symlink.blurred",
            "pane.row.broken-symlink.focused",
        }
    ),
    "breeze-classic": frozenset(
        {
            "editor.token.constant.cursor-line",
            "editor.token.number.cursor-line",
            "pane.row.archive.focused",
            "pane.row.compare.left-only.cursor-blurred",
            "pane.row.compare.right-only.cursor-blurred",
            "pane.row.compare.right-only.focused",
            "pane.row.deb.focused",
            "pane.row.pdf.focused",
            "pane.scrollbar.active",
            "pane.scrollbar.hover",
            "pane.scrollbar.thumb",
            "pane.title.focused",
            "pane.title.sync-focused",
            "tab.inactive",
        }
    ),
    "oxygen": frozenset(
        {
            "pane.row.compare.left-only.cursor-blurred",
            "pane.row.compare.right-only.cursor-blurred",
            "pane.scrollbar.active",
            "pane.scrollbar.hover",
            "pane.scrollbar.thumb",
            "tab.inactive",
            "terminal.ansi.bright-cyan",
            "terminal.ansi.bright-green",
            "terminal.ansi.cyan",
            "terminal.ansi.green",
        }
    ),
    "oxygen-dark": frozenset(
        {
            "datatable.header-cursor",
            "pane.row.broken-symlink.blurred",
            "pane.row.broken-symlink.focused",
            "pane.row.compare.different.cursor-blurred",
            "pane.row.compare.different.focused",
        }
    ),
    "solarized-dark": frozenset(
        {
            "datatable.even-row",
            "datatable.fixed",
            "datatable.header-cursor",
            "datatable.header-hover",
            "editor.token.builtin-type.cursor-line",
            "editor.token.class.cursor-line",
            "editor.token.comment.cursor-line",
            "editor.token.constant.cursor-line",
            "editor.token.function.cursor-line",
            "editor.token.heading.cursor-line",
            "editor.token.keyword-flow.cursor-line",
            "editor.token.keyword.cursor-line",
            "editor.token.link.cursor-line",
            "editor.token.number.cursor-line",
            "editor.token.property.cursor-line",
            "editor.token.string.cursor-line",
            "editor.token.tag.cursor-line",
            "editor.token.type.cursor-line",
            "input.focus.placeholder",
            "input.focus.text",
            "list.hover",
            "optionlist.hover",
            "pane.row.archive.focused",
            "pane.row.audio.focused",
            "pane.row.broken-symlink.blurred",
            "pane.row.broken-symlink.focused",
            "pane.row.cpp.focused",
            "pane.row.deb.focused",
            "pane.row.executable.focused",
            "pane.row.pdf.focused",
            "pane.row.python.focused",
            "pane.row.text.focused",
            "pane.row.video.focused",
            "select.focus",
            "sidebar.item",
            "tab.disabled",
            "tab.inactive",
            "terminal.ansi.bright-green",
            "tree.hover",
        }
    ),
    "solarized-light": frozenset(
        {
            "datatable.even-row",
            "datatable.fixed",
            "datatable.header-cursor",
            "datatable.header-hover",
            "dialog.muted",
            "editor.hex.offset",
            "editor.hex.separator",
            "editor.placeholder",
            "editor.suggestion",
            "editor.token.builtin-type.base",
            "editor.token.builtin-type.cursor-line",
            "editor.token.class.base",
            "editor.token.class.cursor-line",
            "editor.token.constant.base",
            "editor.token.constant.cursor-line",
            "editor.token.function.base",
            "editor.token.function.cursor-line",
            "editor.token.heading.base",
            "editor.token.heading.cursor-line",
            "editor.token.keyword-flow.base",
            "editor.token.keyword-flow.cursor-line",
            "editor.token.keyword.base",
            "editor.token.keyword.cursor-line",
            "editor.token.link.base",
            "editor.token.link.cursor-line",
            "editor.token.number.base",
            "editor.token.number.cursor-line",
            "editor.token.operator.base",
            "editor.token.operator.cursor-line",
            "editor.token.property.base",
            "editor.token.property.cursor-line",
            "editor.token.string.base",
            "editor.token.string.cursor-line",
            "editor.token.tag.base",
            "editor.token.tag.cursor-line",
            "editor.token.type.base",
            "editor.token.type.cursor-line",
            "input.focus.placeholder",
            "input.focus.text",
            "input.placeholder",
            "input.text",
            "list.hover",
            "localcopies.empty",
            "modeleditor.comment",
            "optionlist.hover",
            "pane.header.focused",
            "pane.row.archive.blurred",
            "pane.row.archive.focused",
            "pane.row.audio.blurred",
            "pane.row.audio.focused",
            "pane.row.broken-symlink.blurred",
            "pane.row.broken-symlink.focused",
            "pane.row.cpp.blurred",
            "pane.row.cpp.focused",
            "pane.row.deb.blurred",
            "pane.row.deb.focused",
            "pane.row.executable.blurred",
            "pane.row.executable.focused",
            "pane.row.image.blurred",
            "pane.row.image.focused",
            "pane.row.model.blurred",
            "pane.row.model.focused",
            "pane.row.pdf.blurred",
            "pane.row.pdf.focused",
            "pane.row.python.blurred",
            "pane.row.python.focused",
            "pane.row.video.blurred",
            "pane.row.video.focused",
            "pane.scrollbar.active",
            "pane.scrollbar.hover",
            "pane.scrollbar.thumb",
            "pane.title.sync-focused",
            "select.focus",
            "select.placeholder",
            "sidebar.item",
            "tab.disabled",
            "tab.inactive",
            "terminal.ansi.bright-green",
            "terminal.ansi.bright-yellow",
            "terminal.ansi.cyan",
            "terminal.ansi.green",
            "terminal.ansi.yellow",
            "tree.hover",
        }
    ),
}


def _head(reason: str) -> str:
    """The ratio and colour part of an expected reason: up to the ':' before the role or rationale note."""
    return reason.removeprefix("ACT15: ").split(": ", 1)[0]


def _finding_head(finding: Finding) -> str:
    return f"{finding.kind.value} {format_ratio(finding.ratio)} < {finding.threshold:.2f}, {finding.fg_hex} on {finding.bg_hex}"


def _state_head(state: StateFinding) -> str:
    return f"STATE {state.tier.value} ratio {format_ratio(state.ratio)} dE {state.delta_e:.1f}, {state.state_hex} on {state.base_hex}"


def _found(name: str) -> set[str]:
    report = check_theme(_THEMES[name], PAIRS, STATE_PAIRS)
    assert report.errors == ()
    found = {finding.pair_id for finding in report.findings}
    found |= {state.pair_id for state in report.state_findings}
    return found


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_no_unexpected_contrast_findings(name: str) -> None:
    new = sorted(_found(name) - set(EXPECTED.get(name, {})))
    assert new == [], f"{name}: new contrast findings (fix the theme or the CSS):\n" + "\n".join(new)


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_expected_findings_are_not_stale(name: str) -> None:
    stale = sorted(set(EXPECTED.get(name, {})) - _found(name))
    assert stale == [], f"{name}: expected findings that no longer occur (delete them):\n" + "\n".join(stale)


def test_every_expected_entry_is_accepted_or_proposed_with_a_reason_and_ratio() -> None:
    for name, entries in EXPECTED.items():
        assert name in SHIPPED_ORDER
        for pair_id, expected in entries.items():
            assert expected.status in ("accepted", "proposed"), (name, pair_id)
            assert expected.reason.strip(), (name, pair_id)
            assert re.search(r"\d+\.\d\d", expected.reason), (name, pair_id, "the reason names the ratio")
            if expected.status == "proposed":
                assert expected.reason.startswith("ACT15"), (name, pair_id, "proposed entries belong to ACT15")


ALLOWED_REASONS = (
    "original renders it so (DEC-58)",
    "no original (REQ-21)",
    "mechanism gap: ",
    "hidden row drawn dim, kept by DEC-40 rule 1",
)


def test_accepted_entries_carry_a_named_reason() -> None:
    for theme, entries in EXPECTED.items():
        for pair_id, entry in entries.items():
            if entry.status == "accepted":
                assert entry.reason.split(": ", 1)[1].startswith(ALLOWED_REASONS), f"{theme}: {pair_id}"


def test_only_the_named_unresolved_findings_are_not_accepted() -> None:
    for theme in SHIPPED_ORDER:
        proposed = {pair_id for pair_id, entry in EXPECTED.get(theme, {}).items() if entry.status == "proposed"}
        assert proposed == UNRESOLVED.get(theme, frozenset()), f"{theme}: unresolved findings changed; classify them and update UNRESOLVED"


def test_no_temporary_entries() -> None:
    temporary = sorted(f"{name}: {pair_id}" for name, entries in EXPECTED.items() for pair_id, expected in entries.items() if expected.status == "temporary")
    assert temporary == []


def test_nova_dark_has_no_expected_findings() -> None:
    assert not EXPECTED.get("nova-dark")


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_proposed_entries_are_exactly_the_unaccepted_findings(name: str) -> None:
    entries = EXPECTED.get(name, {})
    accepted = {pair_id for pair_id, expected in entries.items() if expected.status == "accepted"}
    proposed = {pair_id for pair_id, expected in entries.items() if expected.status == "proposed"}
    assert proposed == _found(name) - accepted, f"{name}: proposed entries must be the ACT15 findings and nothing else"


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_expected_ratio_and_colour_match_the_findings(name: str) -> None:
    report = check_theme(_THEMES[name], PAIRS, STATE_PAIRS)
    actual = {finding.pair_id: _finding_head(finding) for finding in report.findings}
    actual |= {state.pair_id: _state_head(state) for state in report.state_findings}
    drift = [
        f"{pair_id}: expected '{_head(expected.reason)}', actual '{actual[pair_id]}'"
        for pair_id, expected in EXPECTED.get(name, {}).items()
        if pair_id in actual and _head(expected.reason) != actual[pair_id]
    ]
    assert drift == [], f"{name}: expected reasons drifted from the findings (regenerate them):\n" + "\n".join(drift)
