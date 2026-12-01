"""Shape of the original-colour fixture (the reference set's machine-readable part)."""

from __future__ import annotations

import re

from tests.nova_navigator.themes.originals_fixture import (
    KIND_SAMPLES,
    KNOWN_BAD_STATES,
    STATE_SAMPLES,
)

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$")
_KINDS = {"LABEL", "MARK", "FAINT", "SEMANTIC", "INACTIVE", "FIELD"}


def test_kind_samples_cover_every_new_kind() -> None:
    assert {sample.kind for sample in KIND_SAMPLES} == _KINDS


def test_every_sample_has_valid_colours_and_a_source() -> None:
    for sample in (*KIND_SAMPLES, *STATE_SAMPLES, *KNOWN_BAD_STATES):
        for colour in (sample.first, sample.second):
            assert _HEX.match(colour), sample
        assert sample.source, sample


def test_state_samples_cover_all_original_themes() -> None:
    assert len(STATE_SAMPLES) >= 40
    groups = {sample.group for sample in STATE_SAMPLES}
    assert {
        "nova-dark@732",
        "mc-real",
        "breeze-dark",
        "nord-vscode",
        "solarized-light-vscode",
        "solarized-dark-vscode",
    } <= groups


def test_known_bad_are_nord_and_solarized_light_menu_highlights() -> None:
    assert {(bad.first, bad.second) for bad in KNOWN_BAD_STATES} >= {("#8FBCBB", "#88C0D0"), ("#586E75", "#586E75")}
