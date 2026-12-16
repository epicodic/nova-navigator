"""Nova dark draws the character layer of commit 732fa39 for every matrix state, except the listed differences.

The golden fixtures in ``golden/732fa39`` are written by ``tools.layout_dump`` at 732fa39 (see
AD/evidence/act17/golden-generation.txt). A state whose view does not exist at 732fa39 is skipped as "not at base".
Differences are either allowed with a cause (``ALLOWED_DIFFERENCES``) or marked as other regressions
(``OTHER_REGRESSIONS``, strict xfail).
"""

from __future__ import annotations

import difflib
from pathlib import Path

import pytest

from tests.nova_navigator.layout.layers import ALLOWED_DIFFERENCES, OTHER_REGRESSIONS, REFERENCE_THEME, LayerStore
from tools._layout_layer import dump
from tools._layout_matrix import STATE_BY_NAME, STATES

GOLDEN_DIR = Path(__file__).parent / "golden" / "732fa39"
ABSENT_FILE = GOLDEN_DIR / "absent.txt"
DIFF_LINES = 60  # lines of unified diff shown on a failure


def _absent_at_base() -> dict[str, str]:
    """Return ``{state: reason}`` for the states whose view does not exist at 732fa39, from ``absent.txt``."""
    absent: dict[str, str] = {}
    for line in ABSENT_FILE.read_text(encoding="utf-8").splitlines():
        name, _, reason = line.partition("\t")
        absent[name] = reason
    return absent


ABSENT = _absent_at_base()


def _golden(name: str) -> str:
    return (GOLDEN_DIR / f"{name}.txt").read_text(encoding="utf-8")


def _state_params() -> list[object]:
    params: list[object] = []
    for state in STATES:
        marks = []
        if state.name in OTHER_REGRESSIONS:
            marks.append(pytest.mark.xfail(strict=True, reason="other regression, see other-regressions.md"))
        params.append(pytest.param(state.name, marks=marks, id=state.name))
    return params


@pytest.mark.parametrize("state", _state_params())
def test_nova_dark_matches_base(layers: LayerStore, state: str) -> None:
    golden_path = GOLDEN_DIR / f"{state}.txt"
    if not golden_path.exists():
        if state in ABSENT:
            pytest.skip(f"not at base: {ABSENT[state]}")
        pytest.fail(f"no golden fixture for {state} and it is not listed in absent.txt")
    actual = dump(layers.get(REFERENCE_THEME, state))
    if state in ALLOWED_DIFFERENCES:
        assert actual != _golden(state), f"{state} is listed in ALLOWED_DIFFERENCES but equals 732fa39"
        return
    diff = "".join(
        difflib.unified_diff(
            _golden(state).splitlines(keepends=True),
            actual.splitlines(keepends=True),
            fromfile=f"732fa39/{state}.txt",
            tofile=f"nova-dark/{state}",
        )
    )
    assert not diff, "".join(diff.splitlines(keepends=True)[:DIFF_LINES])


def test_every_fixture_belongs_to_the_matrix() -> None:
    names = {state.name for state in STATES}
    fixtures = {path.stem for path in GOLDEN_DIR.glob("*.txt") if path.name != "absent.txt"}
    assert fixtures - names == set(), "fixtures without a matrix state"
    assert names - fixtures - set(ABSENT) == set(), "matrix states with neither a fixture nor an absent entry"
    assert set(ABSENT) <= names, "absent entries that are not matrix states"


@pytest.mark.parametrize("state", sorted(ALLOWED_DIFFERENCES))
def test_allowed_difference_really_differs(layers: LayerStore, state: str) -> None:
    assert state in STATE_BY_NAME, f"{state} is not a matrix state"
    assert (GOLDEN_DIR / f"{state}.txt").exists(), f"{state} has no golden fixture"
    assert dump(layers.get(REFERENCE_THEME, state)) != _golden(state), "stale entry: the fixture no longer differs"


@pytest.mark.parametrize("state", sorted(ALLOWED_DIFFERENCES))
def test_allowed_difference_has_a_cause(state: str) -> None:
    cause = ALLOWED_DIFFERENCES[state]
    assert cause.strip(), f"{state} has an empty cause"


def test_allowed_and_other_regressions_do_not_overlap() -> None:
    assert set(ALLOWED_DIFFERENCES).isdisjoint(OTHER_REGRESSIONS), "a fixture is either allowed or an other regression"
    assert set(OTHER_REGRESSIONS) <= set(STATE_BY_NAME), "other regression for a state that is not in the matrix"
