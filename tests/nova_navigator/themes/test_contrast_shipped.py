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


# A finding that is known to occur until a later ACT14 task fixes the cause; removed by that task (with its xfail test).
_PENDING_TASK4: dict[str, frozenset[str]] = {"nova-dark": frozenset({"state.list.hover"})}


def _found(name: str) -> set[str]:
    report = check_theme(_THEMES[name], PAIRS, STATE_PAIRS)
    assert report.errors == ()
    found = {finding.pair_id for finding in report.findings}
    found |= {state.pair_id for state in report.state_findings}
    return found - _PENDING_TASK4.get(name, frozenset())


def test_pending_findings_still_occur() -> None:
    for name, pending in _PENDING_TASK4.items():
        report = check_theme(_THEMES[name], PAIRS, STATE_PAIRS)
        assert pending <= {state.pair_id for state in report.state_findings}, name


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
