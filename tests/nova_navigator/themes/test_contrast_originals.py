"""Calibration: every threshold is justified by the original colour pairs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

import pytest
from textual.color import Color

from nova_navigator.themes.contrast_pairs import PAIRS
from nova_navigator.themes.state_pairs import STATE_PAIRS
from nova_widgets.theme import build, load_themes, shipped_themes_dir
from nova_widgets.theme.contrast import Kind, ThemeReport, check_theme, contrast_ratio, threshold_for
from nova_widgets.theme.contrast.state import (
    DELTA_E_MIN,
    RATIO_MIN,
    StatePair,
    Tier,
    delta_e2000,
    delta_e2000_lab,
    state_ok,
)
from tests.nova_navigator.themes.originals_fixture import (
    KIND_SAMPLES,
    KNOWN_BAD_STATES,
    NOVA_DARK_732_UI,
    NOVA_DARK_732_VARS,
    STATE_SAMPLES,
    KnownBadState,
    StateSample,
)

MARGIN = 0.25  # a threshold may sit at most this far below the weakest original of its kind
# FAINT = 2.0 is fixed by DEC-60 and the design (row 3) against the observed weakest original 2.34: a gap of 0.34 is by design.
MARGIN_BY_KIND = {"FAINT": 0.35}


def _ratio(first: str, second: str) -> float:
    return contrast_ratio(Color.parse(first).rgb, Color.parse(second).rgb)


@pytest.mark.parametrize("kind", sorted({sample.kind for sample in KIND_SAMPLES}))
def test_threshold_is_just_below_weakest_original(kind: str) -> None:
    weakest = min(_ratio(s.first, s.second) for s in KIND_SAMPLES if s.kind == kind)
    threshold = threshold_for(Kind(kind))
    assert threshold <= weakest, f"{kind}: threshold {threshold} rejects an original at {weakest:.2f}"
    margin = MARGIN_BY_KIND.get(kind, MARGIN)
    assert weakest - threshold <= margin, f"{kind}: threshold {threshold} is far below the weakest original {weakest:.2f}"


@pytest.mark.xfail(strict=True, reason="ACT14: the original editor gutter and marker colours fall below TEXT 4.5; calibration decision open")
def test_nova_dark_at_732_has_no_findings(monkeypatch: pytest.MonkeyPatch) -> None:
    report = _nova_dark_732_report(monkeypatch, ())
    assert [f.pair_id for f in report.findings] == []


def _rgb(colour: str) -> tuple[int, int, int]:
    return Color.parse(colour).rgb


@pytest.mark.parametrize("sample", STATE_SAMPLES, ids=lambda s: f"{s.group}:{s.label}")
def test_every_original_state_passes(sample: StateSample) -> None:
    ratio = contrast_ratio(_rgb(sample.first), _rgb(sample.second))
    delta = delta_e2000(_rgb(sample.first), _rgb(sample.second))
    frame = contrast_ratio(_rgb(sample.frame), _rgb(sample.second)) if sample.frame else None
    assert state_ok(ratio, delta, Tier(sample.tier), frame), (sample.label, ratio, delta)


@pytest.mark.parametrize("bad", KNOWN_BAD_STATES, ids=lambda s: s.label)
def test_known_bad_states_fail(bad: KnownBadState) -> None:
    ratio = contrast_ratio(_rgb(bad.first), _rgb(bad.second))
    delta = delta_e2000(_rgb(bad.first), _rgb(bad.second))
    assert not state_ok(ratio, delta, Tier(bad.tier), None)


@pytest.mark.parametrize("tier", list(Tier))
def test_state_thresholds_sit_below_the_weakest_original_of_each_tier(tier: Tier) -> None:
    rows = [s for s in STATE_SAMPLES if s.tier == tier.value and not s.frame]
    weakest_ratio = min(contrast_ratio(_rgb(s.first), _rgb(s.second)) for s in rows)
    weakest_delta = min(delta_e2000(_rgb(s.first), _rgb(s.second)) for s in rows)
    # a row passes on either metric, so only the pair of thresholds together is bounded by the weakest row
    assert RATIO_MIN[tier] <= weakest_ratio or DELTA_E_MIN[tier] <= weakest_delta


@pytest.mark.parametrize(
    ("lab1", "lab2", "expected"),
    [
        # Sharma, Wu and Dalal (2005), CIEDE2000 test data, first two rows (Lab in, dE00 out)
        ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
        ((50.0, 3.1571, -77.2803), (50.0, 0.0, -82.7485), 2.8615),
    ],
)
def test_delta_e2000_matches_published_sharma_pairs(lab1: tuple[float, float, float], lab2: tuple[float, float, float], expected: float) -> None:
    assert delta_e2000_lab(lab1, lab2) == pytest.approx(expected, abs=1e-4)


def _nova_dark_732_report(monkeypatch: pytest.MonkeyPatch, state_pairs: tuple[StatePair, ...]) -> ThemeReport:
    original = build.derived_variables

    def derived(ui: Mapping[str, str]) -> dict[str, str]:
        out = original(ui)
        if ui.get("primary") == NOVA_DARK_732_UI["primary"]:
            out.update(NOVA_DARK_732_VARS)
        return out

    monkeypatch.setattr(build, "derived_variables", derived)
    base = load_themes([shipped_themes_dir()]).themes["nova-dark"]
    report = check_theme(replace(base, ui=dict(NOVA_DARK_732_UI)), PAIRS, state_pairs)
    assert not report.errors
    return report


def test_nova_dark_732_has_no_state_findings(monkeypatch: pytest.MonkeyPatch) -> None:
    report = _nova_dark_732_report(monkeypatch, STATE_PAIRS)
    assert report.state_findings == ()
