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
from nova_widgets.theme.contrast.model import (
    DIM_MIN,
    FAINT_MIN,
    FIELD_MIN,
    GRAPHIC_MIN,
    INACTIVE_MIN,
    MARK_MIN,
    SEMANTIC_MIN,
    TEXT_MIN,
)
from nova_widgets.theme.contrast.state import (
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

# (L1, a1, b1), (L2, a2, b2), published dE00: Sharma, Wu and Dalal (2005), Table I, pairs 1-34
SHARMA_ROWS: list[tuple[tuple[float, float, float], tuple[float, float, float], float]] = [
    ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
    ((50.0, 3.1571, -77.2803), (50.0, 0.0, -82.7485), 2.8615),
    ((50.0, 2.8361, -74.0200), (50.0, 0.0, -82.7485), 3.4412),
    ((50.0, -1.3802, -84.2814), (50.0, 0.0, -82.7485), 1.0000),
    ((50.0, -1.1848, -84.8006), (50.0, 0.0, -82.7485), 1.0000),
    ((50.0, -0.9009, -85.5211), (50.0, 0.0, -82.7485), 1.0000),
    ((50.0, 0.0, 0.0), (50.0, -1.0, 2.0), 2.3669),
    ((50.0, -1.0, 2.0), (50.0, 0.0, 0.0), 2.3669),
    ((50.0, 2.49, -0.0010), (50.0, -2.49, 0.0009), 7.1792),
    ((50.0, 2.49, -0.0010), (50.0, -2.49, 0.0010), 7.1792),
    ((50.0, 2.49, -0.0010), (50.0, -2.49, 0.0011), 7.2195),
    ((50.0, 2.49, -0.0010), (50.0, -2.49, 0.0012), 7.2195),
    ((50.0, -0.0010, 2.49), (50.0, 0.0009, -2.49), 4.8045),
    ((50.0, -0.0010, 2.49), (50.0, 0.0010, -2.49), 4.8045),
    ((50.0, -0.0010, 2.49), (50.0, 0.0011, -2.49), 4.7461),
    ((50.0, 2.5, 0.0), (50.0, 0.0, -2.5), 4.3065),
    ((50.0, 2.5, 0.0), (73.0, 25.0, -18.0), 27.1492),
    ((50.0, 2.5, 0.0), (61.0, -5.0, 29.0), 22.8977),
    ((50.0, 2.5, 0.0), (56.0, -27.0, -3.0), 31.9030),
    ((50.0, 2.5, 0.0), (58.0, 24.0, 15.0), 19.4535),
    ((50.0, 2.5, 0.0), (50.0, 3.1736, 0.5854), 1.0000),
    ((50.0, 2.5, 0.0), (50.0, 3.2972, 0.0), 1.0000),
    ((50.0, 2.5, 0.0), (50.0, 1.8634, 0.5757), 1.0000),
    ((50.0, 2.5, 0.0), (50.0, 3.2592, 0.3350), 1.0000),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
    ((63.0109, -31.0961, -5.8663), (62.8187, -29.7946, -4.0864), 1.2630),
    ((61.2901, 3.7196, -5.3901), (61.4292, 2.2480, -4.9620), 1.8731),
    ((35.0831, -44.1164, 3.7933), (35.0232, -40.0716, 1.5901), 1.8645),
    ((22.7233, 20.0904, -46.6940), (23.0331, 14.9730, -42.5619), 2.0373),
    ((36.4612, 47.8580, 18.3852), (36.2715, 50.5065, 21.2231), 1.4146),
    ((90.8027, -2.0831, 1.4410), (91.1528, -1.6435, 0.0447), 1.4441),
    ((90.9257, -0.5406, -0.9208), (88.6381, -0.8985, -0.7239), 1.5381),
    ((6.7747, -0.2908, -2.4247), (5.8714, -0.0985, -2.2286), 0.6377),
    ((2.0776, 0.0795, -1.1350), (0.9033, -0.0636, -0.5514), 0.9082),
]


def test_thresholds_outside_the_recalibration_are_unchanged() -> None:
    """DEC-65 R6 moves FRAME, BODY and LABEL only; every other threshold keeps its ACT14 value."""
    assert (TEXT_MIN, DIM_MIN, GRAPHIC_MIN, MARK_MIN, FAINT_MIN, SEMANTIC_MIN, INACTIVE_MIN, FIELD_MIN) == (
        4.5,
        3.0,
        3.0,
        2.5,
        2.0,
        2.4,
        1.5,
        1.1,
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
def test_state_ratio_thresholds_sit_just_below_the_weakest_original_of_each_tier(tier: Tier) -> None:
    # Every original state row clears its tier's ratio threshold, so the ratio bound applies to all of them.
    # No original relies on the delta E threshold alone (the weakest ratio is above RATIO_MIN in every tier),
    # so delta E thresholds are not bounded by the originals here.
    rows = [s for s in STATE_SAMPLES if s.tier == tier.value and not s.frame]
    weakest_ratio = min(contrast_ratio(_rgb(s.first), _rgb(s.second)) for s in rows)
    assert RATIO_MIN[tier] <= weakest_ratio, f"{tier.value}: ratio threshold {RATIO_MIN[tier]} rejects an original at {weakest_ratio:.2f}"
    assert weakest_ratio - RATIO_MIN[tier] <= MARGIN, f"{tier.value}: ratio threshold is far below the weakest original {weakest_ratio:.2f}"


@pytest.mark.parametrize(("lab1", "lab2", "expected"), SHARMA_ROWS, ids=[f"sharma-{n}" for n in range(1, len(SHARMA_ROWS) + 1)])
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
