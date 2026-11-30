"""Calibration: every threshold is justified by the original colour pairs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

import pytest
from textual.color import Color

from nova_navigator.themes.contrast_pairs import PAIRS
from nova_widgets.theme import build, load_themes, shipped_themes_dir
from nova_widgets.theme.contrast import Kind, check_theme, contrast_ratio, threshold_for
from tests.nova_navigator.themes.originals_fixture import KIND_SAMPLES, NOVA_DARK_732_UI, NOVA_DARK_732_VARS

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
    original = build.derived_variables

    def derived(ui: Mapping[str, str]) -> dict[str, str]:
        out = original(ui)
        if ui.get("primary") == NOVA_DARK_732_UI["primary"]:
            out.update(NOVA_DARK_732_VARS)
        return out

    monkeypatch.setattr(build, "derived_variables", derived)
    base = load_themes([shipped_themes_dir()]).themes["nova-dark"]
    report = check_theme(replace(base, ui=dict(NOVA_DARK_732_UI)), PAIRS)
    assert not report.errors
    assert [f.pair_id for f in report.findings] == []
