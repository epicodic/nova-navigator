"""Derived CSS variables of a theme's [ui] section (nova_widgets/theme/derive.py)."""

from __future__ import annotations

import pytest
from textual.color import Color
from textual.design import ColorSystem

from nova_widgets.theme import SHIPPED_ORDER, load_themes, shipped_themes_dir
from nova_widgets.theme.derive import FILL_ROLES, _dialog_buttons, derived_variables
from nova_widgets.theme.wcag import contrast_ratio
from tests.nova_widgets.theme.nova_derived_expected import NOVA_DERIVED
from tests.nova_widgets.theme.nova_light_expected import NOVA_LIGHT_NL_CHANGES

NOVA_DARK = {
    "primary": "#0178D4", "secondary": "#004578", "accent": "#FFA62B", "warning": "#FFA62B", "error": "#BA3C5B",
    "success": "#4EBF71", "foreground": "#E0E0E0", "background": "#121212", "surface": "#1E1E1E",
}  # fmt: skip
MC_CLASSIC = {
    "primary": "#00AAAA", "secondary": "#AAAAAA", "accent": "#FFFF55", "warning": "#FFFF55", "error": "#FF5555",
    "success": "#55FF55", "foreground": "#AAAAAA", "background": "#0000AA", "surface": "#0000AA", "on-fill": "#000000",
    "cursor": "#00AAAA", "cursor-blurred": "#000000", "selected": "#000000",
}  # fmt: skip
THEMES = {"nova-dark": NOVA_DARK, "mc-classic": MC_CLASSIC}
_SHIPPED = load_themes([shipped_themes_dir()]).themes
GRAPHIC_MIN = 3.0
TEXT_MIN = 4.5
ROLES = ("primary", "success", "warning", "error")


def _ratio(first: str, second: str) -> float:
    return contrast_ratio(Color.parse(first).rgb, Color.parse(second).rgb)


def _textual(ui: dict[str, str]) -> dict[str, str]:
    """Textual's own variables for the same colours (``ColorSystem.generate``): the reference the defaults must equal."""
    system = ColorSystem(
        primary=ui["primary"], secondary=ui["secondary"], warning=ui["warning"], error=ui["error"], success=ui["success"],
        accent=ui["accent"], foreground=ui["foreground"], background=ui["background"], surface=ui["surface"], dark=True,
    )  # fmt: skip
    return system.generate()


def _auto(fill: str) -> str:
    """Textual's ``$text`` (``auto 87%``) evaluated over ``fill`` as Textual's role variable holds it (``lighten(0)``)."""
    color = Color.parse(fill).lighten(0)
    return Color(*(color + color.get_contrast_text(0.87)).rgb).hex.lower()


def _blend(base: str, toward: str, amount: float) -> str:
    return Color.parse(base).blend(Color.parse(toward), amount).with_alpha(1.0).hex.lower()


@pytest.mark.parametrize("role", FILL_ROLES)
def test_text_on_a_fill_reaches_text_contrast_when_the_theme_has_on_fill(role: str) -> None:
    assert _ratio(derived_variables(MC_CLASSIC)[f"on-{role}"], MC_CLASSIC[role]) >= TEXT_MIN


@pytest.mark.parametrize("role", FILL_ROLES)
def test_text_on_a_fill_is_textual_auto_87_percent_without_on_fill(role: str) -> None:
    assert derived_variables(NOVA_DARK)[f"on-{role}"].lower() == _auto(NOVA_DARK[role])


def test_menu_text_is_the_foreground_when_it_reads_on_the_primary_fill_else_the_text_on_primary() -> None:
    """732fa39 drew the menu in the inherited foreground (3.43 on `$primary`); a theme where that does not read keeps `$on-primary`."""
    nova = derived_variables(NOVA_DARK)
    assert nova["on-menu"].lower() == NOVA_DARK["foreground"].lower()
    assert nova["on-menu"] != nova["on-primary"]
    mc = derived_variables(MC_CLASSIC)
    assert _ratio(MC_CLASSIC["foreground"], MC_CLASSIC["primary"]) < 3.0
    assert mc["on-menu"] == mc["on-primary"]


def test_on_fill_key_adds_a_text_candidate() -> None:
    with_key = derived_variables(MC_CLASSIC)
    without_key = derived_variables({k: v for k, v in MC_CLASSIC.items() if k != "on-fill"})
    assert with_key["on-primary"].lower() == "#000000"
    assert without_key["on-primary"].lower() == _auto(MC_CLASSIC["primary"])


@pytest.mark.parametrize("name", SHIPPED_ORDER)
@pytest.mark.parametrize("role", FILL_ROLES)
def test_hover_is_the_role_lightened_twice_as_textual_does(name: str, role: str) -> None:
    ui = _SHIPPED[name].ui
    expected = ColorSystem(
        primary=ui["primary"], secondary=ui["secondary"], warning=ui["warning"], error=ui["error"], success=ui["success"],
        accent=ui["accent"], foreground=ui["foreground"], background=ui["background"], surface=ui["surface"], dark=_SHIPPED[name].dark,
    ).generate()[f"{role}-lighten-2"]  # fmt: skip
    assert derived_variables(ui)[f"{role}-hover"].lower() == expected.lower()


@pytest.mark.parametrize("name", ["nova-dark", "nova-light"])
def test_nova_derived_variables_equal_the_pinned_values(name: str) -> None:
    derived = derived_variables(_SHIPPED[name].ui)
    expected = {**NOVA_DERIVED[name], **(NOVA_LIGHT_NL_CHANGES if name == "nova-light" else {})}  # ACT18 NL1-NL4 moved nova-light's palette
    assert {key: derived[key] for key in NOVA_DERIVED[name]} == expected
    assert set(derived) - set(NOVA_DERIVED[name]) <= {  # ACT18 C4/C7 additions, DEC-99 R2/R3 additions (their defaults are asserted in test_act18_fix_keys.py)
        "collapsible", "on-collapsible", "on-popup", "popup-border", "popup-title", "error-box-title", "response-title", "response-frame", "dialog-tab", "dialog-tab-inactive",
    }  # fmt: skip


def test_absent_cursor_family_uses_textuals_formulas() -> None:
    variables = derived_variables(NOVA_DARK)
    textual = _textual(NOVA_DARK)
    assert variables["cursor"].lower() == textual["accent-darken-3"].lower() == "#b86b00"
    assert variables["on-cursor"].lower() == _auto(variables["cursor"])
    assert variables["cursor-blurred"].lower() == textual["background-lighten-2"].lower() == "#313131"
    assert variables["on-cursor-blurred"].lower() == NOVA_DARK["foreground"].lower()
    assert variables["selected"].lower() == textual["primary-darken-1"].lower() == "#0065be"
    assert variables["on-selected"].lower() == textual["primary-lighten-3"].lower() == "#6db2ff"


def test_absent_selected_leaves_textuals_block_cursor_and_selection_colours() -> None:
    variables = derived_variables(NOVA_DARK)
    textual = _textual(NOVA_DARK)
    for name in ("block-cursor-blurred-background", "block-cursor-blurred-foreground", "input-selection-background", "input-selection-foreground"):
        assert variables[name].lower() == textual[name].lower(), name
    assert variables["block-cursor-foreground"].lower() == variables["on-primary"].lower()


def test_scrollbar_colours_are_textuals_built_ins() -> None:
    variables = derived_variables(NOVA_DARK)
    assert not [name for name in variables if name.startswith("scrollbar")]


def test_given_cursor_family_wins() -> None:
    ui = {**NOVA_DARK, "cursor": "#42301A", "cursor-blurred": "#101010", "selected": "#303030"}
    variables = derived_variables(ui)
    assert (variables["cursor"].lower(), variables["cursor-blurred"].lower(), variables["selected"].lower()) == ("#42301a", "#101010", "#303030")


def test_on_cursor_key_is_used_as_given_and_absent_key_keeps_the_derived_text() -> None:
    derived = derived_variables(NOVA_DARK)
    assert derived["on-cursor"].lower() == _auto(derived["cursor"])
    given = derived_variables({**NOVA_DARK, "on-cursor": "#FFFFFF"})
    assert given["on-cursor"].lower() == "#ffffff"
    assert given["cursor"].lower() == derived["cursor"].lower()


def test_given_family_gets_a_readable_text_colour() -> None:
    variables = derived_variables(MC_CLASSIC)
    for fill, text in (("cursor", "on-cursor"), ("cursor-blurred", "on-cursor-blurred"), ("selected", "on-selected")):
        assert _ratio(variables[text], variables[fill]) >= TEXT_MIN, fill


def test_absent_response_background_is_error_darken_2_and_given_one_wins() -> None:
    assert derived_variables(NOVA_DARK)["response-background"].lower() == _textual(NOVA_DARK)["error-darken-2"].lower()
    assert derived_variables({**NOVA_DARK, "response-background": "#8B0000"})["response-background"].lower() == "#8b0000"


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
    textual = _textual(ui)  # the dialog used `$accent` etc., which Textual passes through lighten(0): 732fa39 drew #FEA62B, not #FFA62B
    for variable, source in DIALOG_SCOPED.items():
        assert variables[variable].lower() == textual[source].lower(), variable
    assert variables["dialog-edge"].lower() == Color.parse(ui["surface"]).hex.lower()  # pre-ACT11 fields had no frame
    for role in ("primary", "success", "warning", "error"):
        assert variables[f"dialog-{role}-hover"] == variables[f"{role}-hover"]
    for role in ("success", "warning", "error"):
        assert variables[f"dialog-frame-{role}"].lower() == textual["accent"].lower()  # 732fa39 frame, DEC-46 key absent


@pytest.mark.parametrize("name", THEMES)
def test_absent_dialog_edge_gives_each_role_button_its_muted_fill_as_edge(name: str) -> None:
    """732fa39: a flat role button's block border is `$<role>-muted`, the colour of its fill; only the default button used `$surface`."""
    ui = THEMES[name]
    variables = derived_variables(ui)
    textual = _textual(ui)
    for role in ("primary", "success", "warning", "error"):
        assert variables[f"dialog-edge-{role}"].lower() == textual[f"{role}-muted"].lower(), role
    assert derived_variables({**ui, "dialog-edge": "#123456"})["dialog-edge-error"].lower() == "#123456"


def test_text_on_the_response_background_is_readable_and_the_foreground_when_it_is() -> None:
    """732fa39 drew the response dialog text in the inherited foreground (`darkred` carries #E0E0E0 at 6.4)."""
    variables = derived_variables({**NOVA_DARK, "response-background": "#8B0000"})
    assert variables["on-response-background"].lower() == NOVA_DARK["foreground"].lower()
    light = {**NOVA_DARK, "foreground": "#232627", "background": "#FCFCFC", "surface": "#EFF0F1"}
    assert _ratio(derived_variables(light)["on-response-background"], derived_variables(light)["response-background"]) >= TEXT_MIN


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


def test_absent_compare_keys_default_to_warning_accent_and_error() -> None:
    derived = derived_variables(NOVA_DARK)
    assert (derived["compare-left-only"].lower(), derived["compare-right-only"].lower(), derived["compare-different"].lower()) == (
        NOVA_DARK["warning"].lower(),
        NOVA_DARK["accent"].lower(),
        NOVA_DARK["error"].lower(),
    )


def test_given_compare_keys_win() -> None:
    ui = {**NOVA_DARK, "compare-left-only": "#FD971F", "compare-right-only": "#58D1EB", "compare-different": "#F4005F"}
    derived = derived_variables(ui)
    assert (derived["compare-left-only"].lower(), derived["compare-right-only"].lower(), derived["compare-different"].lower()) == (
        "#fd971f",
        "#58d1eb",
        "#f4005f",
    )


@pytest.mark.parametrize("name", THEMES)
def test_absent_button_keys_give_textuals_muted_fill_and_role_text(name: str) -> None:
    """Without `dialog-button` / `on-dialog-button` a role button draws `$<role>-muted` and `$text-<role>`, the default one `$surface`."""
    ui = THEMES[name]
    variables = derived_variables(ui)
    textual = _textual(ui)
    for role in ("primary", "success", "warning", "error"):
        assert variables[f"dialog-button-fill-{role}"].lower() == textual[f"{role}-muted"].lower(), role
        assert variables[f"dialog-button-label-{role}"].lower() == textual[f"text-{role}"].lower(), role
    assert variables["dialog-button-fill"].lower() == textual["surface"].lower()
    assert variables["dialog-button-label"] == "auto 90%"


@pytest.mark.parametrize("name", THEMES)
def test_given_button_keys_set_fill_and_label_of_every_variant(name: str) -> None:
    variables = derived_variables({**THEMES[name], "dialog-button": "#FCFCFC", "on-dialog-button": "#232627"})
    for suffix in ("", "-primary", "-success", "-warning", "-error"):
        assert variables[f"dialog-button-fill{suffix}"] == "#FCFCFC"
        assert variables[f"dialog-button-label{suffix}"] == "#232627"


@pytest.mark.parametrize("name", THEMES)
def test_absent_ring_keeps_the_role_focus_look(name: str) -> None:
    ui = THEMES[name]
    variables = derived_variables({**ui, "dialog-button": "#FCFCFC", "on-dialog-button": "#232627", "dialog-primary": "#1ABC9C"})
    textual = _textual(ui)
    assert variables["dialog-button-focus-fill-error"].lower() == textual["error"].lower()
    assert variables["dialog-button-focus-label-error"].lower() == variables["on-error"].lower()
    assert variables["dialog-button-focus-edge"] == variables["dialog-button-focus-edge-primary"] == "#1ABC9C"
    assert variables["dialog-button-focus-fill"].lower() == textual["primary"].lower()


@pytest.mark.parametrize("name", THEMES)
def test_given_ring_is_the_focused_fill_and_edge_of_every_variant(name: str) -> None:
    """Focus shows by fill (ACT18, C1): the ring colour is the focused fill and its edge; the label is `on-dialog-button-ring`."""
    ui = {**THEMES[name], "dialog-button": "#FCFCFC", "on-dialog-button": "#232627", "dialog-button-ring": "#3DAEE9", "on-dialog-button-ring": "#101112"}
    variables = derived_variables(ui)
    for suffix in ("", "-primary", "-success", "-warning", "-error"):
        assert variables[f"dialog-button-focus-fill{suffix}"] == "#3DAEE9"
        assert variables[f"dialog-button-focus-label{suffix}"] == "#101112"
        assert variables[f"dialog-button-focus-edge{suffix}"] == "#3DAEE9"


def test_ring_alone_is_the_focused_fill_with_the_automatic_label() -> None:
    variables = derived_variables({**NOVA_DARK, "dialog-button-ring": "#3DAEE9"})
    assert variables["dialog-button-focus-fill-error"] == "#3DAEE9"
    assert variables["dialog-button-focus-edge-error"] == "#3DAEE9"
    assert variables["dialog-button-focus-label-error"] == variables["dialog-button-focus-label"]


@pytest.mark.parametrize("name", THEMES)
def test_absent_button_edge_is_the_dialog_edge(name: str) -> None:
    """Without `dialog-button-edge` an unfocused button frame is today's `dialog-edge` / `dialog-edge-<role>`."""
    for extra in ({}, {"dialog-edge": "#030303"}):
        variables = derived_variables({**THEMES[name], **extra})
        assert variables["dialog-button-edge"] == variables["dialog-edge"]
        for role in ("primary", "success", "warning", "error"):
            assert variables[f"dialog-button-edge-{role}"] == variables[f"dialog-edge-{role}"]


@pytest.mark.parametrize("name", THEMES)
def test_given_button_edge_frames_every_unfocused_button_and_nothing_else(name: str) -> None:
    ui = {**THEMES[name], "dialog-edge": "#030303"}
    without = derived_variables(ui)
    variables = derived_variables({**ui, "dialog-button-edge": "#FCFCFC"})
    for suffix in ("", "-primary", "-success", "-warning", "-error"):
        assert variables[f"dialog-button-edge{suffix}"] == "#FCFCFC"
    for key in ("dialog-edge", "dialog-field-edge", "dialog-edge-primary", "dialog-edge-error"):
        assert variables[key] == without[key]


@pytest.mark.parametrize(
    ("extra", "dimmed"),
    [({}, False), ({"dialog-button": "#112233"}, True), ({"on-dialog-button": "#445566"}, True), ({"dialog-button-ring": "#778899"}, False)],
)
def test_disabled_button_label_dims_when_either_button_key_is_set(extra: dict[str, str], dimmed: bool) -> None:
    ui = {**NOVA_DARK, **extra}
    variables = _dialog_buttons(ui, {name: Color.parse("#000000") for name in ("dialog-edge", *(f"dialog-edge-{r}" for r in ROLES), *(f"on-{r}" for r in ROLES), *(f"dialog-{r}" for r in ROLES))})
    assert variables["dialog-button-label-disabled"] == "auto 50%"
    for role in ROLES:
        assert (variables[f"dialog-button-label-disabled-{role}"] == "auto 50%") is dimmed
        if not dimmed:
            assert variables[f"dialog-button-label-disabled-{role}"] == variables[f"dialog-button-label-{role}"]
