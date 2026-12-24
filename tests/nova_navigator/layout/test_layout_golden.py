"""Nova dark draws the character layer of commit 732fa39 for every matrix state, except the listed differences.

The golden fixtures in ``golden/732fa39`` are written by ``tools.layout_dump`` run against a checkout of 732fa39
(see docs/themes.md). A state whose view does not exist at 732fa39 is skipped as "not at base".
Differences are either allowed with a cause and pinned to exact rows and region lines (``ALLOWED_DIFFERENCES``,
``PINNED_DIFFERENCES``) or marked as other regressions (``OTHER_REGRESSIONS``, strict xfail).
"""

from __future__ import annotations

import difflib
import unicodedata
from pathlib import Path

import pytest

from tests.nova_navigator.layout.layers import (
    ALLOWED_DIFFERENCES,
    FOOTER_ROW,
    FOOTER_STATES,
    OTHER_REGRESSIONS,
    PINNED_DIFFERENCES,
    REFERENCE_THEME,
    LayerStore,
    difference,
)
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
            marks.append(pytest.mark.xfail(strict=True, reason=OTHER_REGRESSIONS[state.name]))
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
        assert difference(_golden(state), actual) == PINNED_DIFFERENCES[state], f"{state} differs beyond its pin"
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
    actual = dump(layers.get(REFERENCE_THEME, state))
    assert actual != _golden(state), "stale entry: the fixture no longer differs"
    assert difference(_golden(state), actual) == PINNED_DIFFERENCES[state], "the difference is not the pinned one"


# The exact content of what the added keys and menu rows change; the pins above only name the row numbers.
_FOOTER = " F1  Help   F2  User Menu   F3  View   F4  Edit   F5  Copy   F6  Move   F7  Directory   F8  Delete   Ctrl+F  Filter"
_FOOTER_TAILS = {"terminal--default": "   ▇▇"}  # the terminal draws this past the last key hint
_GEAR_MENU = (  # screen rows 1 to 10, columns 0 to 26
    "┌─────────────────────────┐",
    "│  ⚙️Settings   Ctrl+F1  │ ",  # one character more: the emoji's variation selector takes no cell of its own
    "│     Key Bindings…       │",
    "│     Theme…              │",
    "├─────────────────────────┤",
    "│     Help            F1  │",
    "│  🛈  About               │",
    "├─────────────────────────┤",
    "│     Quit        Ctrl+Q  │",
    "└─────────────────────────┘",
)
_GEAR_MENU_WIDTH = 27
# The states that show the gear menu, on its own or behind a dialog.
_GEAR_MENU_STATES = ("main--menu-open", "main--menu-highlight", "create-dir--focused", "create-dir--none")


def _split_at_column(row: str, column: int) -> tuple[str, str]:
    """Split the text of a screen row before the character at *column*, counting cells as ``_layout_layer`` does."""
    drawn = 0
    for index, char in enumerate(row):
        if drawn >= column:
            return row[:index], row[index:]
        drawn += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return row, ""


@pytest.mark.parametrize("state", [*FOOTER_STATES, "main--menu-open", "main--menu-highlight"])
def test_footer_row_is_exactly_the_one_with_help_and_view(layers: LayerStore, state: str) -> None:
    lines = dump(layers.get(REFERENCE_THEME, state)).splitlines()
    assert lines[FOOTER_ROW + 1] == f"{FOOTER_ROW:02}|{_FOOTER}{_FOOTER_TAILS.get(state, '')}"


@pytest.mark.parametrize("state", _GEAR_MENU_STATES)
def test_gear_menu_rows_are_exact_and_the_cells_right_of_it_are_the_base_ones(layers: LayerStore, state: str) -> None:
    actual = dump(layers.get(REFERENCE_THEME, state)).splitlines()
    golden = _golden(state).splitlines()
    for row, menu_row in enumerate(_GEAR_MENU, start=1):
        left, right = _split_at_column(actual[row + 1].partition("|")[2], _GEAR_MENU_WIDTH)
        assert left == menu_row, f"gear menu row {row}"
        base_right = _split_at_column(golden[row + 1].partition("|")[2], _GEAR_MENU_WIDTH)[1]
        assert right == base_right, f"row {row} right of the gear menu"


def test_every_allowed_difference_is_pinned() -> None:
    assert set(PINNED_DIFFERENCES) == set(ALLOWED_DIFFERENCES)


@pytest.mark.parametrize("state", sorted(ALLOWED_DIFFERENCES))
def test_allowed_difference_has_a_cause(state: str) -> None:
    cause = ALLOWED_DIFFERENCES[state]
    assert cause.strip(), f"{state} has an empty cause"


def test_allowed_and_other_regressions_do_not_overlap() -> None:
    assert set(ALLOWED_DIFFERENCES).isdisjoint(OTHER_REGRESSIONS), "a fixture is either allowed or an other regression"
    assert set(OTHER_REGRESSIONS) <= set(STATE_BY_NAME), "other regression for a state that is not in the matrix"
