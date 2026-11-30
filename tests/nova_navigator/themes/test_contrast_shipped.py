"""The shipped themes hold exactly the expected contrast findings, all of them accepted exceptions (DEC-40, DEC-45)."""

from __future__ import annotations

import re

import pytest

from nova_navigator.themes.contrast_pairs import PAIRS
from nova_navigator.themes.state_pairs import STATE_PAIRS
from nova_widgets.theme import SHIPPED_ORDER, load_themes, shipped_themes_dir
from nova_widgets.theme.contrast import check_theme
from tests.nova_navigator.themes.contrast_expected import EXPECTED

_THEMES = load_themes([shipped_themes_dir()]).themes


# Nova dark at the 732fa39 values still reports these until their cause is removed; each is listed with its owner.
# A theme value is never changed for the check (DEC-58): the button hover labels are the current flat Button CSS (ACT14 task 5
# restores Textual's Button), the editor pairs are the original gutter and marker colours measured against TEXT 4.5
# (calibration open: needs the Story Lead's decision). The still-occur test makes this set shrink, never grow, silently.
_PENDING_NOVA_DARK: frozenset[str] = frozenset({
    "button.default.hover",
    "button.error.hover",
    "button.primary.hover",
    "editor.gutter.cursor-line",
    "editor.token.marker.base",
    "editor.token.marker.cursor-line",
})  # fmt: skip


def _found(name: str) -> set[str]:
    report = check_theme(_THEMES[name], PAIRS, STATE_PAIRS)
    assert report.errors == ()
    found = {finding.pair_id for finding in report.findings}
    found |= {state.pair_id for state in report.state_findings}
    return found - _PENDING_NOVA_DARK if name == "nova-dark" else found


def test_pending_nova_dark_findings_still_occur() -> None:
    report = check_theme(_THEMES["nova-dark"], PAIRS, STATE_PAIRS)
    assert {finding.pair_id for finding in report.findings} == _PENDING_NOVA_DARK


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


def test_no_temporary_entries() -> None:
    temporary = sorted(f"{name}: {pair_id}" for name, entries in EXPECTED.items() for pair_id, expected in entries.items() if expected.status == "temporary")
    assert temporary == []


def test_nova_dark_has_no_expected_findings() -> None:
    assert not EXPECTED.get("nova-dark")
