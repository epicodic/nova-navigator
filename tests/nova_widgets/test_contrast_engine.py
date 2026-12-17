"""Tests for the theme contrast engine (REQ-21)."""

from __future__ import annotations

import dataclasses

import pytest
from textual.app import App
from textual.color import Color

from nova_widgets.theme import ResolvedTheme, install_themes, load_themes, shipped_themes_dir, variable_defaults
from nova_widgets.theme.contrast import (
    DIM_MIN,
    GRAPHIC_MIN,
    TEXT_MIN,
    Kind,
    Layer,
    Pair,
    check_theme,
    contrast_ratio,
    effective_background,
    evaluate,
    expression_variables,
    format_ratio,
    pair_colors,
    relative_luminance,
    resolve_variables,
    theme_keys,
    threshold_for,
)

VARS = {
    "background": "#000000",
    "foreground": "#FFFFFF",
    "surface": "#000000",
    "text": "auto 87%",
    "text-muted": "auto 60%",
}


def _themes() -> dict[str, ResolvedTheme]:
    return load_themes([shipped_themes_dir()]).themes


def _assert_rgb(color: Color, expected: tuple[int, int, int], tolerance: int = 1) -> None:
    for got, want in zip(color.rgb, expected, strict=True):
        assert abs(got - want) <= tolerance, f"{color.rgb} != {expected}"


def test_thresholds_are_pinned() -> None:
    assert (TEXT_MIN, DIM_MIN, GRAPHIC_MIN) == (4.5, 3.0, 3.0)
    assert threshold_for(Kind.TEXT) == 4.5
    assert threshold_for(Kind.DIM) == 3.0
    assert threshold_for(Kind.GRAPHIC) == 3.0


def test_black_on_white_is_21() -> None:
    assert contrast_ratio((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0)


def test_equal_colours_have_ratio_1() -> None:
    assert contrast_ratio((120, 30, 200), (120, 30, 200)) == pytest.approx(1.0)


def test_known_grey_on_white() -> None:
    assert contrast_ratio((0x77, 0x77, 0x77), (255, 255, 255)) == pytest.approx(4.48, abs=0.01)
    assert relative_luminance(255, 255, 255) == pytest.approx(1.0)


def test_format_ratio_truncates_instead_of_rounding() -> None:
    assert format_ratio(4.499) == "4.49"
    assert format_ratio(4.5) == "4.50"
    assert format_ratio(1.0) == "1.00"


def test_format_ratio_has_no_float_error_at_exact_hundredths() -> None:
    assert format_ratio(1.15) == "1.15"  # 1.15 * 100 is 114.99999999999999 in floating point
    assert format_ratio(2.3) == "2.30"
    assert format_ratio(4.35) == "4.35"


def test_auto_text_on_black_is_white_blended_by_alpha() -> None:
    _assert_rgb(evaluate("$text-muted", Color.parse("#000000"), VARS), (153, 153, 153))


def test_auto_text_on_white_is_black_blended_by_alpha() -> None:
    _assert_rgb(evaluate("$text", Color.parse("#FFFFFF"), VARS), (33, 33, 33))


def test_literal_auto_expression() -> None:
    _assert_rgb(evaluate("auto 90%", Color.parse("#000000"), VARS), (230, 230, 230))


def test_alpha_variable_composites_over_backdrop() -> None:
    _assert_rgb(evaluate("$foreground 40%", Color.parse("#000000"), VARS), (102, 102, 102))


def test_opaque_variable_replaces_backdrop() -> None:
    assert evaluate("$foreground", Color.parse("#123456"), VARS).hex == "#FFFFFF"


def test_unknown_variable_raises_key_error() -> None:
    with pytest.raises(KeyError):
        evaluate("$nope", Color.parse("#000000"), VARS)


def test_unsupported_expression_raises_value_error() -> None:
    with pytest.raises(ValueError, match="unsupported"):
        evaluate("rgb(1,2,3) 50% extra", Color.parse("#000000"), VARS)


def test_effective_background_starts_at_background_and_tints() -> None:
    plain = effective_background((), VARS)
    assert plain.hex == "#000000"
    tinted = effective_background((Layer("$surface"), Layer("$foreground 5%", tint=True)), VARS)
    _assert_rgb(tinted, (13, 13, 13))


def test_expression_variables_lists_references() -> None:
    assert expression_variables("$foreground 40%") == ("foreground",)
    assert expression_variables("auto 90%") == ()
    assert expression_variables("#112233") == ()


def test_dim_pair_blends_foreground_toward_background() -> None:
    pair = Pair("t.dim", "dim", "$foreground", (), Kind.DIM, "test", dim=True)
    fg, bg = pair_colors(pair, VARS)
    assert bg.hex == "#000000"
    _assert_rgb(fg, (168, 168, 168))


@pytest.mark.parametrize("name", ["nord", "nova-light", "solarized-dark"])
def test_resolve_variables_match_the_running_app(name: str) -> None:
    class _VarApp(App[None]):
        def get_theme_variable_defaults(self) -> dict[str, str]:
            return variable_defaults()

    theme = _themes()[name]
    app = _VarApp()
    install_themes(app, {name: theme}, name)
    ours = resolve_variables(theme)
    theirs = app.get_css_variables()
    assert len(ours) > 200
    assert {key: theirs[key] for key in ours} == ours


def test_check_theme_reports_a_failing_pair_with_keys() -> None:
    theme = _themes()["nord"]
    flat = dataclasses.replace(theme, ui={**theme.ui, "foreground": "#2E3440", "background": "#2E3440"})
    pair = Pair("t.flat", "flat", "$foreground", (), Kind.TEXT, "test.py:1")
    report = check_theme(flat, [pair])
    assert not report.ok
    assert report.checked == 1
    finding = report.findings[0]
    assert finding.pair_id == "t.flat"
    assert finding.ratio == pytest.approx(1.0)
    assert finding.threshold == 4.5
    assert finding.keys == ("ui.foreground",)
    assert finding.fg_hex == "#2E3440"
    assert finding.bg_hex == "#2E3440"


def test_check_theme_passes_a_good_pair() -> None:
    pair = Pair("t.ok", "ok", "$foreground", (Layer("$background"),), Kind.TEXT, "test.py:1")
    assert check_theme(_themes()["nord"], [pair]).ok


def test_check_theme_skips_pairs_by_dark_flag() -> None:
    bg = (Layer("$background"),)
    skip_dark = Pair("t.sd", "x", "$background", bg, Kind.GRAPHIC, "t", skip_when="dark")
    skip_light = Pair("t.sl", "x", "$background", bg, Kind.GRAPHIC, "t", skip_when="light")
    dark = _themes()["nord"]
    light = _themes()["nova-light"]
    assert dark.dark
    assert not light.dark
    dark_report = check_theme(dark, [skip_dark, skip_light])
    assert dark_report.checked == 1
    assert [f.pair_id for f in dark_report.findings] == ["t.sl"]
    light_report = check_theme(light, [skip_dark, skip_light])
    assert [f.pair_id for f in light_report.findings] == ["t.sd"]


def test_check_theme_collects_errors_instead_of_raising() -> None:
    pair = Pair("t.bad", "bad", "$does-not-exist", (), Kind.TEXT, "test.py:1")
    report = check_theme(_themes()["nord"], [pair])
    assert not report.ok
    assert report.findings == ()
    assert "t.bad" in report.errors[0]


def test_failure_uses_unrounded_ratio() -> None:
    # a pair exactly at the threshold passes, one just below fails: build both from known greys
    theme = _themes()["nord"]
    grey = dataclasses.replace(theme, ui={**theme.ui, "foreground": "#767676", "background": "#FFFFFF"})
    ok = Pair("t.at", "at", "$foreground", (), Kind.TEXT, "t")  # #767676 on white is 4.54
    assert check_theme(grey, [ok]).ok
    darker_bg = dataclasses.replace(theme, ui={**theme.ui, "foreground": "#777777", "background": "#FFFFFF"})
    assert not check_theme(darker_bg, [ok]).ok  # #777777 on white is 4.48


@pytest.mark.parametrize(
    ("variable", "expected"),
    [
        ("ft-python", ("filetype.python",)),
        ("term-red", ("terminal.red",)),
        ("syntax-string", ("syntax.string",)),
        ("foreground", ("ui.foreground",)),
        ("primary-darken-1", ("ui.primary",)),
        ("background-lighten-2", ("ui.background",)),
        ("text-error", ("ui.error", "ui.background")),
        ("primary-muted", ("ui.primary", "ui.background")),
        ("text", ()),
        ("text-muted", ()),
        ("border", ("ui.primary",)),
        ("scrollbar-background", ("ui.background",)),
    ],
)
def test_theme_keys_direct_and_derived(variable: str, expected: tuple[str, ...]) -> None:
    assert theme_keys(variable, _themes()["nord"]) == expected


def test_theme_keys_optional_ui_keys_follow_the_theme() -> None:
    theme = _themes()["nord"]
    without = dataclasses.replace(theme, ui={k: v for k, v in theme.ui.items() if k not in ("panel", "border-blurred", "dialog")})
    assert theme_keys("panel", without) == ("ui.surface", "ui.primary")
    assert theme_keys("panel-lighten-1", without) == ("ui.surface", "ui.primary")
    assert theme_keys("border-blurred", without) == ("ui.surface", "ui.background", "ui.error", "ui.foreground")
    assert theme_keys("dialog", without) == ("ui.background",)
    assert theme_keys("on-dialog", without) == ("ui.foreground",)
    withkeys = dataclasses.replace(theme, ui={**theme.ui, "panel": "#111111", "border-blurred": "#222222", "dialog": "#AAAAAA"})
    assert theme_keys("panel", withkeys) == ("ui.panel",)
    assert theme_keys("border-blurred", withkeys) == ("ui.border-blurred",)
    assert theme_keys("dialog", withkeys) == ("ui.dialog",)
    assert theme_keys("on-dialog", withkeys) == ("ui.dialog", "ui.foreground", "ui.background", "ui.on-fill")  # nord has on-fill (button.foreground)


def test_on_cursor_provenance_is_the_ui_key_when_the_theme_sets_it() -> None:
    nova = _themes()["nova-dark"]
    assert "on-cursor" in nova.ui
    assert theme_keys("on-cursor", nova) == ("ui.on-cursor",)
    nord = dataclasses.replace(_themes()["nord"], ui={k: v for k, v in _themes()["nord"].ui.items() if k != "on-cursor"})
    assert "on-cursor" not in nord.ui
    assert "ui.on-cursor" not in theme_keys("on-cursor", nord)


def test_theme_keys_unknown_variable_raises() -> None:
    with pytest.raises(KeyError):
        theme_keys("no-such-variable", _themes()["nord"])


def test_dialog_frame_falls_back_to_dialog_border() -> None:
    theme = _themes()["nord"]
    no_role = {k: v for k, v in theme.ui.items() if k != "dialog-success"}
    bordered = dataclasses.replace(theme, ui={**no_role, "dialog-border": "#123456"})
    assert theme_keys("dialog-frame-success", bordered) == ("ui.dialog-border",)
    assert theme_keys("dialog-frame-success", dataclasses.replace(theme, ui={**no_role, "dialog-success": "#654321"})) == ("ui.dialog-success",)
    bare = dataclasses.replace(theme, ui={k: v for k, v in no_role.items() if k != "dialog-border"})
    assert theme_keys("dialog-frame-success", bare) == ("ui.accent",)


def _without(theme: ResolvedTheme, *keys: str) -> ResolvedTheme:
    return dataclasses.replace(theme, ui={k: v for k, v in theme.ui.items() if k not in keys})


def test_focus_fill_provenance_follows_the_derivation_with_and_without_a_ring() -> None:
    theme = _themes()["solarized-dark"]
    assert "input" in theme.ui
    no_ring = _without(theme, "focus-ring", "focus-fill-alpha")  # the shipped theme sets both since ACT18 task 5
    ring = dataclasses.replace(no_ring, ui={**no_ring.ui, "focus-ring": "#123456"})
    # Without a ring the fill is `$primary 25%`: the input colour plays no part, so it is not a source.
    assert theme_keys("focus-fill", no_ring) == ("ui.primary",)
    # With a ring the fill is the input colour as it is unfocused with the ring colour blended over it (at `focus-fill-alpha`).
    assert theme_keys("focus-fill", ring) == ("ui.input", "ui.focus-ring")
    assert theme_keys("focus-edge", ring) == ("ui.input", "ui.focus-ring")
    alpha = dataclasses.replace(ring, ui={**ring.ui, "focus-fill-alpha": "40"})
    assert theme_keys("focus-fill", alpha) == ("ui.input", "ui.focus-ring", "ui.focus-fill-alpha")
    assert resolve_variables(alpha)["focus-fill"] != resolve_variables(ring)["focus-fill"]
    other_hue = dataclasses.replace(ring, ui={**ring.ui, "focus-ring": "#654321"})
    assert resolve_variables(other_hue)["focus-fill"] != resolve_variables(ring)["focus-fill"]
    other = dataclasses.replace(no_ring, ui={**no_ring.ui, "input": "#ABCDEF"})
    assert resolve_variables(other)["focus-fill"] == resolve_variables(no_ring)["focus-fill"]
    other_ring = dataclasses.replace(ring, ui={**ring.ui, "input": "#ABCDEF"})
    assert resolve_variables(other_ring)["focus-fill"] != resolve_variables(ring)["focus-fill"]


def test_menubar_without_menubar_and_panel_names_the_generated_panel_sources() -> None:
    """Textual's generated dark panel is surface blended with primary.

    A boost from the background's contrast text is added on top.
    """
    theme = _without(_themes()["nord"], "menubar", "panel")
    assert theme.dark
    assert theme_keys("menubar", theme) == ("ui.surface", "ui.primary", "ui.background")
    lighter = dataclasses.replace(theme, ui={**theme.ui, "background": "#FFFFFF"})
    assert resolve_variables(lighter)["menubar"] != resolve_variables(theme)["menubar"]
    light = dataclasses.replace(theme, dark=False)
    assert theme_keys("menubar", light) == ("ui.surface", "ui.primary")
