"""A ``bg_tone`` pair is skipped when its swatch is the ground tone itself (ACT11)."""

from __future__ import annotations

from nova_widgets.theme import load_themes, shipped_themes_dir
from nova_widgets.theme.contrast import Kind, Layer, Pair, check_theme


def _swatch(*, bg_tone: bool) -> Pair:
    return Pair("t.swatch", "swatch", "#101010", (Layer("#121212"),), Kind.GRAPHIC, "test", bg_tone=bg_tone)


def test_bg_tone_pair_with_a_swatch_equal_to_its_ground_is_skipped() -> None:
    theme = load_themes([shipped_themes_dir()]).themes["nova-dark"]
    report = check_theme(theme, [_swatch(bg_tone=True)])
    assert (report.checked, list(report.findings), report.errors) == (0, [], ())


def test_the_same_pair_without_bg_tone_is_a_finding() -> None:
    theme = load_themes([shipped_themes_dir()]).themes["nova-dark"]
    report = check_theme(theme, [_swatch(bg_tone=False)])
    assert [finding.pair_id for finding in report.findings] == ["t.swatch"]
