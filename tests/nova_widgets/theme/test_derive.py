"""Derived CSS variables of a theme's [ui] section (nova_widgets/theme/derive.py)."""

from __future__ import annotations

import pytest
from textual.color import Color

from nova_widgets.theme.derive import FILL_ROLES, derived_variables
from nova_widgets.theme.wcag import contrast_ratio

NOVA_DARK = {
    "primary": "#2A95EC", "secondary": "#004578", "accent": "#FFA62B", "warning": "#FFA62B", "error": "#F58AA0",
    "success": "#4EBF71", "foreground": "#E0E0E0", "background": "#121212", "surface": "#1E1E1E",
}  # fmt: skip
MC_CLASSIC = {
    "primary": "#00AAAA", "secondary": "#AAAAAA", "accent": "#FFFF55", "warning": "#FFFF55", "error": "#FF5555",
    "success": "#55FF55", "foreground": "#AAAAAA", "background": "#0000AA", "surface": "#0000AA", "on-fill": "#000000",
    "cursor": "#00AAAA", "cursor-blurred": "#000000", "selected": "#000000",
}  # fmt: skip
SOLARIZED_DARK = {
    "primary": "#2AA198", "secondary": "#586E75", "accent": "#B58900", "warning": "#B58900", "error": "#DC322F",
    "success": "#859900", "foreground": "#93A1A1", "background": "#002B36", "surface": "#002B36", "on-fill": "#FDF6E3",
}  # fmt: skip
THEMES = {"nova-dark": NOVA_DARK, "mc-classic": MC_CLASSIC}
HOVER_THEMES = {**THEMES, "solarized-dark": SOLARIZED_DARK}
GRAPHIC_MIN = 3.0
TEXT_MIN = 4.5


def _ratio(first: str, second: str) -> float:
    return contrast_ratio(Color.parse(first).rgb, Color.parse(second).rgb)


def _blend(base: str, toward: str, amount: float) -> str:
    return Color.parse(base).blend(Color.parse(toward), amount).with_alpha(1.0).hex.lower()


@pytest.mark.parametrize("name", THEMES)
@pytest.mark.parametrize("role", FILL_ROLES)
def test_text_on_every_role_fill_reaches_text_contrast(name: str, role: str) -> None:
    ui = THEMES[name]
    assert _ratio(derived_variables(ui)[f"on-{role}"], ui[role]) >= TEXT_MIN


def test_on_fill_key_adds_a_text_candidate() -> None:
    with_key = derived_variables(MC_CLASSIC)
    without_key = derived_variables({k: v for k, v in MC_CLASSIC.items() if k != "on-fill"})
    assert with_key["on-primary"].lower() == "#000000"
    assert without_key["on-primary"].lower() != "#000000"


def test_hover_keeps_at_least_the_contrast_of_the_fill() -> None:
    variables = derived_variables(NOVA_DARK)
    for role in FILL_ROLES:
        assert _ratio(variables[f"{role}-hover"], variables[f"on-{role}"]) >= _ratio(NOVA_DARK[role], variables[f"on-{role}"])


@pytest.mark.parametrize("name", HOVER_THEMES)
@pytest.mark.parametrize("role", FILL_ROLES)
def test_hover_keeps_the_fill_contrast_on_dark_grounds_up_to_the_graphic_threshold(name: str, role: str) -> None:
    ui = HOVER_THEMES[name]
    variables = derived_variables(ui)
    for ground in (ui["surface"], ui["background"]):
        base = _ratio(ui[role], ground)
        assert _ratio(variables[f"{role}-hover"], ground) >= min(base, GRAPHIC_MIN), (name, role, ground)


def test_error_hover_on_solarized_dark_stays_visible_on_the_background() -> None:
    hover = derived_variables(SOLARIZED_DARK)["error-hover"]
    assert _ratio(hover, SOLARIZED_DARK["background"]) >= GRAPHIC_MIN


def test_absent_cursor_family_uses_the_documented_blends() -> None:
    variables = derived_variables(NOVA_DARK)
    cursor = _blend(NOVA_DARK["surface"], NOVA_DARK["accent"], 0.30)
    assert variables["cursor"].lower() == cursor
    assert variables["cursor-blurred"].lower() == _blend(NOVA_DARK["surface"], cursor, 0.5)
    assert variables["selected"].lower() == _blend(NOVA_DARK["surface"], NOVA_DARK["primary"], 0.35)


def test_given_cursor_family_wins() -> None:
    ui = {**NOVA_DARK, "cursor": "#42301A", "cursor-blurred": "#101010", "selected": "#303030"}
    variables = derived_variables(ui)
    assert (variables["cursor"].lower(), variables["cursor-blurred"].lower(), variables["selected"].lower()) == ("#42301a", "#101010", "#303030")


@pytest.mark.parametrize("name", THEMES)
def test_text_on_cursor_and_selected_reaches_text_contrast(name: str) -> None:
    variables = derived_variables(THEMES[name])
    for fill, text in (("cursor", "on-cursor"), ("cursor-blurred", "on-cursor-blurred"), ("selected", "on-selected")):
        assert _ratio(variables[text], variables[fill]) >= TEXT_MIN, (name, fill)


def test_absent_border_blurred_is_derived_and_given_one_wins() -> None:
    derived = derived_variables(NOVA_DARK)["border-blurred"]
    assert _ratio(derived, NOVA_DARK["surface"]) >= 4.6
    assert _ratio(derived, NOVA_DARK["background"]) >= 4.6
    assert derived_variables({**NOVA_DARK, "border-blurred": "#8A8A8A"})["border-blurred"].lower() == "#8a8a8a"


def test_tints_blend_the_role_into_the_background() -> None:
    variables = derived_variables(NOVA_DARK)
    assert variables["error-tint"].lower() == _blend(NOVA_DARK["background"], NOVA_DARK["error"], 0.12)
    assert variables["success-strong"].lower() == _blend(NOVA_DARK["success"], NOVA_DARK["foreground"], 0.25)


def test_absent_dialog_key_keeps_the_dialog_transparent_with_foreground_text() -> None:
    variables = derived_variables(NOVA_DARK)
    assert variables["dialog"].lower() == "#00000000"
    assert variables["on-dialog"].lower() == NOVA_DARK["foreground"].lower()


def test_given_dialog_key_sets_the_fill_and_a_readable_text_colour() -> None:
    variables = derived_variables({**MC_CLASSIC, "dialog": "#AAAAAA"})
    assert variables["dialog"].lower() == "#aaaaaa"
    assert variables["on-dialog"].lower() == "#000000"
    assert _ratio(variables["on-dialog"], variables["dialog"]) >= TEXT_MIN


def test_footer_key_uses_accent_only_when_readable_on_the_panel() -> None:
    assert derived_variables({**NOVA_DARK, "panel": "#242F38"})["footer-key-foreground"].lower() == NOVA_DARK["accent"].lower()
    assert derived_variables({**NOVA_DARK, "accent": "#303030", "panel": "#242F38"})["footer-key-foreground"].lower() == NOVA_DARK["foreground"].lower()


DIALOG_SCOPED = {
    "dialog-border": "accent",
    "dialog-title": "accent",
    "dialog-primary": "primary",
    "dialog-success": "success",
    "dialog-warning": "warning",
    "dialog-error": "error",
}


@pytest.mark.parametrize("name", THEMES)
def test_absent_dialog_scoped_keys_fall_back_to_the_previous_colours(name: str) -> None:
    ui = THEMES[name]
    variables = derived_variables(ui)
    for variable, source in DIALOG_SCOPED.items():
        assert variables[variable].lower() == Color.parse(ui[source]).hex.lower(), variable
    assert variables["dialog-edge"] == variables["border-blurred"]
    for role in ("primary", "success", "warning", "error"):
        assert variables[f"dialog-{role}-hover"] == variables[f"{role}-hover"]


@pytest.mark.parametrize("name", THEMES)
def test_dialog_scoped_keys_leave_every_other_variable_unchanged(name: str) -> None:
    ui = THEMES[name]
    before = derived_variables(ui)
    scoped = dict.fromkeys((*DIALOG_SCOPED, "dialog-edge"), "#123456")
    after = derived_variables({**ui, **scoped})
    assert {key: value for key, value in after.items() if not key.startswith("dialog-")} == {key: value for key, value in before.items() if not key.startswith("dialog-")}


def test_given_dialog_scoped_keys_set_the_variables_and_their_hover_shade() -> None:
    scoped = {
        "dialog-border": "#010101", "dialog-title": "#020202", "dialog-edge": "#030303", "dialog-primary": "#040404",
        "dialog-success": "#050505", "dialog-warning": "#060606", "dialog-error": "#070707",
    }  # fmt: skip
    variables = derived_variables({**MC_CLASSIC, **scoped})
    for key, value in scoped.items():
        assert variables[key].lower() == value
    for role in ("primary", "success", "warning", "error"):
        assert variables[f"dialog-{role}-hover"] == variables[f"dialog-{role}"]
