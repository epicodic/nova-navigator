"""Consistency tests of the contrast pair table."""

from __future__ import annotations

import re

import pytest

from nova_navigator.themes.contrast_pairs import COVERS, PAIRS
from nova_widgets.theme import SHIPPED_ORDER, load_themes, shipped_themes_dir
from nova_widgets.theme.contrast import (
    Kind,
    Pair,
    check_theme,
    expression_variables,
    resolve_variables,
    theme_keys,
)
from nova_widgets.theme.schema import FILETYPE_KEYS, SYNTAX_KEYS, TERMINAL_KEYS

_THEMES = load_themes([shipped_themes_dir()]).themes
_DIM_VARIABLES = frozenset({"text-muted", "text-disabled", "foreground-muted", "foreground-disabled"})
_DIM_BY_RULING = frozenset({"editor.token.comment.base", "editor.token.comment.cursor-line", "tab.inactive"})  # tab.inactive: `$dialog-tab-inactive` is the dialog text at its alpha (50 % by default)
_ALPHA = re.compile(r"^(?:\$[\w-]+|auto)\s+(\d+(?:\.\d+)?)%$")


def _used_variables(pair: Pair) -> set[str]:
    names = set(expression_variables(pair.fg))
    for layer in pair.bg:
        names.update(expression_variables(layer.expr))
    return names


def _is_dim_source(pair: Pair) -> bool:
    if pair.dim:
        return True
    alpha = _ALPHA.match(pair.fg.strip())
    if alpha and float(alpha[1]) < 85:
        return True
    return pair.fg.strip().removeprefix("$") in _DIM_VARIABLES


def _by_id(pair_id: str) -> Pair:
    return next(pair for pair in PAIRS if pair.id == pair_id)


def test_pair_ids_are_unique() -> None:
    ids = [pair.id for pair in PAIRS]
    assert len(ids) == len(set(ids))


def test_every_pair_names_its_source_and_element() -> None:
    for pair in PAIRS:
        assert pair.source, pair.id
        assert pair.element, pair.id


def test_covers_keys_are_real_pair_ids() -> None:
    ids = {pair.id for pair in PAIRS}
    assert set(COVERS) <= ids


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_every_variable_of_every_pair_resolves(name: str) -> None:
    variables = resolve_variables(_THEMES[name])
    for pair in PAIRS:
        for variable in _used_variables(pair):
            assert variable in variables, f"{pair.id}: ${variable} is not a variable of {name}"


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_every_variable_of_every_pair_maps_to_theme_keys(name: str) -> None:
    for pair in PAIRS:
        for variable in _used_variables(pair):
            theme_keys(variable, _THEMES[name])  # raises KeyError when unmapped; () is valid for auto text


def test_every_theme_key_group_appears_in_a_pair() -> None:
    used = set().union(*(_used_variables(pair) for pair in PAIRS))
    missing = [f"ft-{key}" for key in FILETYPE_KEYS if f"ft-{key}" not in used]
    missing += [f"term-{key}" for key in TERMINAL_KEYS if f"term-{key}" not in used]
    missing += [f"syntax-{key}" for key in SYNTAX_KEYS if f"syntax-{key}" not in used]
    assert missing == []


_CALIBRATED_KINDS = frozenset({
    Kind.GRAPHIC, Kind.LABEL, Kind.MARK, Kind.FAINT, Kind.SEMANTIC, Kind.INACTIVE, Kind.FIELD, Kind.FRAME, Kind.BODY,
})  # fmt: skip


def test_calibrated_kinds_are_the_kinds_outside_the_dim_rule() -> None:
    assert frozenset(Kind) - {Kind.TEXT, Kind.DIM} == _CALIBRATED_KINDS


def test_dim_classification_is_consistent() -> None:
    for pair in PAIRS:
        if pair.kind in _CALIBRATED_KINDS:  # classified by the ACT14 calibration and the rulings, not by the dim rule
            continue
        expected = _is_dim_source(pair) or pair.id in _DIM_BY_RULING
        assert (pair.kind is Kind.DIM) == expected, pair.id


@pytest.mark.parametrize(
    ("pair_id", "kind"),
    [
        ("keybindings.badge", Kind.TEXT),  # DEC-37 ruling 1
        ("terminal.default", Kind.TEXT),  # ruling 2
        ("terminal.ansi.red", Kind.GRAPHIC),
        ("terminal.ansi.bright-cyan", Kind.GRAPHIC),
        ("button.primary.normal", Kind.TEXT),  # ruling 3
        ("button.primary.normal.edge", Kind.FIELD),  # ACT14 calibration: fill-tone edge
        ("button.error.focus.edge", Kind.FIELD),  # ACT14 calibration: fill-tone edge
        ("input.edge", Kind.FIELD),  # ACT14 calibration: fill-tone edge
        ("input.focus.edge", Kind.FIELD),  # ACT14 calibration: fill-tone edge
        ("editor.token.comment.base", Kind.DIM),  # ruling 4
        ("editor.token.string.base", Kind.TEXT),
        ("editor.gutter", Kind.FAINT),  # ACT14 Step 0: faint decoration (original gutter 2.84 to 3.63 at 732fa39)
        ("editor.gutter.cursor-line", Kind.FAINT),
        ("editor.token.marker.base", Kind.FAINT),
        ("editor.token.marker.cursor-line", Kind.FAINT),
        ("editor.selection", Kind.TEXT),
    ],
)
def test_rulings_are_encoded(pair_id: str, kind: Kind) -> None:
    assert _by_id(pair_id).kind is kind


@pytest.mark.parametrize(
    ("pair_id", "kind"),
    [
        ("menu.border", "FRAME"),  # DEC-65 C1: frames of menus, dialogs and panes use the frame kind
        ("pane.border.blurred", "FRAME"),
        ("editor.border", "FRAME"),
        ("dialog.border", "FRAME"),
        ("pane.row.default.blurred", "BODY"),  # DEC-65 C2: the pane and editor body text on its ground
        ("pane.row.default.focused", "BODY"),
        ("pane.header.blurred", "BODY"),
        ("editor.text", "BODY"),
        ("editor.hex.text", "BODY"),
    ],
)
def test_recalibrated_pairs_use_the_new_kinds(pair_id: str, kind: str) -> None:
    assert _by_id(pair_id).kind.name == kind


def test_ansi_background_tones_are_skipped_by_theme_darkness() -> None:
    assert _by_id("terminal.ansi.black").skip_when == "dark"
    assert _by_id("terminal.ansi.bright-black").skip_when == "dark"
    assert _by_id("terminal.ansi.white").skip_when == "light"
    assert _by_id("terminal.ansi.bright-white").skip_when == "light"
    assert _by_id("terminal.ansi.red").skip_when == ""


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_check_has_no_evaluation_errors_on_shipped_themes(name: str) -> None:
    report = check_theme(_THEMES[name], PAIRS)
    assert report.errors == ()
    assert report.checked > 250
