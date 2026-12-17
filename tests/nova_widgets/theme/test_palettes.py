"""Nord, Solarized, MC classic, Breeze Dark, Breeze Classic, Oxygen and Oxygen Dark use only published palette values (ACT11-ACT13, DEC-36).

MC classic is the mc ``default.ini`` skin drawn in the terminal's colours, so its palette is Konsole Breeze (DEC-58, ACT15).
A value computed from the original by the original's own formula is listed in ``DERIVED_BY_FORMULA`` with formula and source.
"""

from __future__ import annotations

import pytest

from nova_widgets.theme import load_themes, shipped_themes_dir
from nova_widgets.theme.model import ResolvedTheme

NORD = {
    "#2E3440", "#3B4252", "#434C5E", "#4C566A", "#D8DEE9", "#E5E9F0", "#ECEFF4", "#8FBCBB", "#88C0D0", "#81A1C1",
    "#5E81AC", "#BF616A", "#D08770", "#EBCB8B", "#A3BE8C", "#B48EAD",
    "#616E88",  # nord3 bright, published as the brighter comment colour
}  # fmt: skip
SOLARIZED = {
    "#002B36", "#073642", "#586E75", "#657B83", "#839496", "#93A1A1", "#EEE8D5", "#FDF6E3",
    "#B58900", "#CB4B16", "#DC322F", "#D33682", "#6C71C4", "#268BD2", "#2AA198", "#859900",
}  # fmt: skip
BREEZE = {
    "#000000", "#11D116", "#141618", "#16A085", "#176839", "#17A262", "#186C60", "#1ABC9C", "#1B668F", "#1CDC9A",
    "#1D1F22", "#1D99F3", "#1E5774", "#202326", "#202428", "#232627", "#272C31", "#27AE60", "#292C30", "#31363B",
    "#383838", "#3DAEE9", "#614A73", "#63686D", "#706F6E", "#783228", "#7F8C8D", "#8E44AD", "#9B59B6", "#A1A9B1",
    "#B03745", "#B65619", "#C0392B", "#C65C00", "#DA4453", "#ED1515", "#EFF0F1", "#F67400", "#FCFCFC", "#FDBC4B",
    "#FFFFFF",
}  # fmt: skip
BREEZE_CLASSIC = {
    "#000000", "#11D116", "#16A085", "#176839", "#17A262", "#186C60", "#1ABC9C", "#1B668F", "#1CDC9A", "#1D99F3",
    "#1E92FF", "#232627", "#27AE60", "#2980B9", "#2ECC71", "#31363B", "#383838", "#3B4045", "#3DAEE6", "#3DAEE9",
    "#475057", "#4B4743", "#4D4D4D", "#614A73", "#63686D", "#706F6E", "#783228", "#7F8C8D", "#8E44AD", "#93CEE9",
    "#9B59B6", "#AFB0B3", "#B03745", "#B65619", "#BDC3C7", "#C0392B", "#C65C00", "#DA4453", "#E74C3C", "#ED1515",
    "#EFF0F1", "#F67400", "#FCFCFC", "#FDBC4B", "#FFFFFF",
}  # fmt: skip
OXYGEN = {
    "#000000", "#00316E", "#0057AE", "#006E28", "#181513", "#1818B2", "#18B218", "#18B2B2", "#1F1C1B", "#221F1E",
    "#30AEE8", "#383838", "#3AA7DD", "#3E8ACC", "#43ACE8", "#452886", "#4B4743", "#5454FF", "#54FF54", "#54FFFF",
    "#58ACFF", "#644A9B", "#686868", "#6C2477", "#6ED6FF", "#706F6E", "#80FF80", "#898887", "#8E8E8E", "#8E8EE0",
    "#8EE08E", "#8EE0E0", "#924C9D", "#966FE8", "#9C0E0E", "#B08000", "#B21818", "#B218B2", "#B26818", "#B2B2B2",
    "#BF0303", "#C0C0C0", "#C4E0FF", "#C7E2F8", "#D6D2D0", "#DAD9D8", "#DFDCD9", "#E08E8E", "#E08EE0", "#E0DFDE",
    "#E0E08E", "#E7FDFF", "#F8F7F6", "#FF5454", "#FF54FF", "#FF80E0", "#FFDD00", "#FFFF54", "#FFFFFF",
}  # fmt: skip
OXYGEN_DARK = {
    "#000000", "#00316E", "#0057AE", "#006E28", "#11D116", "#16A085", "#17A262", "#181513", "#181717", "#186C60",
    "#1ABC9C", "#1B668F", "#1CDC9A", "#1D99F3", "#1E1D1D", "#1F1F1F", "#211F1E", "#232627", "#262423", "#312D26",
    "#31363B", "#323130", "#383331", "#383838", "#393532", "#3A342F", "#3AA7DD", "#3D3735", "#3DAEE9", "#3E8ACC",
    "#452886", "#58ACFF", "#614A73", "#63686D", "#644A9B", "#6C2477", "#6ED6FF", "#706F6E", "#783228", "#7F8C8D",
    "#80FF80", "#898887", "#8E44AD", "#924C9D", "#966FE8", "#9B59B6", "#9C0E0E", "#B08000", "#B65619", "#BF0303",
    "#C0392B", "#DACEC3", "#E7FDFF", "#ED1515", "#EFF0F1", "#F0D5C2", "#F67400", "#F79F52", "#FCFCFC", "#FDBC4B",
    "#FF80E0", "#FFD9BE", "#FFDD00", "#FFE5D0", "#FFE6DE", "#FFE8DF", "#FFEAE1", "#FFF2E4", "#FFFFFF",
}  # fmt: skip
DERIVED_BY_FORMULA: dict[str, dict[str, str]] = {
    # Breeze kstyle (breezehelper.cpp:144,172-175,200-203,331; breezestyle.cpp:6025-6054) and kcolorscheme.cpp:372-375
    "breeze-dark": {
        "#4C4E51": "frame outline and separator: mix(Window #202326, WindowText #FCFCFC, 0.2)",
        "#1C1F22": "menu body: mix(Window, View #141618, 0.3)",
        "#264A5E": "menu highlight: Selection #3DAEE9 at alpha 0.3 over the menu body",
        "#5ABAEC": "menu highlight frame: mix(focus #3DAEE9, WindowText, 0.15)",
        "#1B4155": "inactive selection: tint(Window, Selection #3DAEE9, 0.4); Enable=false adds no effect",
        "#535659": "dialog button outline: mix(Button #292C30, ButtonText #FCFCFC, 0.2), breezehelper.cpp:705-706 (default frameContrast)",
        "#2F5367": "focused dialog button fill: Highlight #3DAEE9 at 30 % over Button #292C30, breezehelper.cpp:678-681, Blend_Value breezemetrics.h:176 (ACT18)",
        "#2D4655": "default dialog button fill: Highlight #3DAEE9 at 20 % over Button #292C30, breezehelper.cpp:700-702 (DEC-99 R3.1)",
    },
    "breeze-classic": {
        "#C6C8C9": "frame outline and separator: mix(Window #EFF0F1, WindowText #232627, 0.2)",
        "#F3F4F4": "menu body: mix(Window, View #FCFCFC, 0.3)",
        "#BCDFF1": "menu highlight: Selection #3DAEE9 at alpha 0.3 over the menu body",
        "#399ACC": "menu highlight frame: mix(focus #3DAEE9, WindowText, 0.15)",
        "#C2E0F5": "inactive selection: tint(Window, Selection #3DAEE9, 0.4); Enable=false adds no effect",
        "#BADCEF": "focused dialog button fill: Highlight #3DAEE9 at 30 % over Button #EFF0F1, breezehelper.cpp:678-681, Blend_Value breezemetrics.h:176 (ACT18)",
        "#CBE3EF": "default dialog button fill: Highlight #3DAEE9 at 20 % over Button #EFF0F1, breezehelper.cpp:700-702 (DEC-99 R3.1)",
    },
    # kcolorscheme.cpp:372-390 tint(Window, Selection, 0.4) then ColorEffect 1 with ColorAmount -0.9 (act15/blurred-cursor.md)
    "oxygen": {
        "#77CDFF": "inactive selection: tint(#D6D2D0, #43ACE8, 0.4) then the inactive colour effect",
        "#3E3C3A": "calcShadowColor(Button #DFDCD9): unfocused dialog button edge and popup frame, oxygenhelper.cpp:319-336 (RES1, evidence/act18/oxygen-shadow-derivation.md)",
    },
    "oxygen-dark": {
        "#5E3900": "inactive selection: tint(#262423, #F79F52, 0.4) then the inactive colour effect",
        "#141312": "calcShadowColor(Button #393532): unfocused dialog button edge and popup frame, oxygenhelper.cpp:319-336 (RES1, evidence/act18/oxygen-shadow-derivation.md)",
    },
}
# Values the VS Code ports set outside the palette (microsoft/vscode @ ffa69f5 solarized-*-color-theme.json; evidence/originals)
PORT_VALUES: dict[str, dict[str, str]] = {
    "solarized-dark": {
        "#00212B": "dropdown.background, statusBar.background",
        "#005A6F": "list.activeSelectionBackground",
        "#003846": "list.inactiveSelectionBackground #00445488 over the editor background",
        "#003847": "input.background",
        "#274642": "editor.selectionBackground",
        "#196E6C": "dropdown.border #2AA19899 over the dropdown background",
        "#FFFFFF": "R1 list.activeSelectionForeground unset, and DEC-76 Q3 button.foreground unset: VS Code draws white",
        "#571B26": "inputValidation.errorBackground (error and confirm box fill, ACT18 T7)",
        "#A92049": "inputValidation.errorBorder (error box frame)",
        "#FFEAEA": "errorForeground (error box text and title)",
        "#D6DBDB": "tab.activeForeground (dialog tabs, DEC-99 R3.5; solarized-dark-color-theme.json:461)",
    },
    "solarized-light": {
        "#DFCA88": "list.activeSelectionBackground",
        "#B58900": "extensionButton.prominentBackground (focused dialog button fill, DEC-99 R4; solarized-light-color-theme.json:485)",
        "#6C6C6C": "list.activeSelectionForeground",
        "#D1CBB8": "list.inactiveSelectionBackground",
        "#DDD6C1": "input.background, panel.border",
        "#D3AF86": "dropdown.border",
        "#B49471": "focusBorder",
        "#AC9D57": "button.background",
        "#FFFFFF": "DEC-76 Q3: button.foreground unset, VS Code draws white",
        "#EAE0C0": "list.hoverBackground #DFCA8844 (solarized-light-color-theme.json:365) composited over the dialog fill #EEE8D5 (json:376): icon picker hover cell (M2)",
    },
}
PALETTES = {
    "nord": NORD,
    "solarized-dark": SOLARIZED,
    "solarized-light": SOLARIZED,
    "mc-classic": BREEZE,
    "breeze-dark": BREEZE,
    "breeze-classic": BREEZE_CLASSIC,
    "oxygen": OXYGEN,
    "oxygen-dark": OXYGEN_DARK,
}


def _theme(name: str) -> ResolvedTheme:
    return load_themes([shipped_themes_dir()]).themes[name]


@pytest.mark.parametrize("name", PALETTES)
def test_every_value_is_a_published_palette_entry(name: str) -> None:
    theme = _theme(name)
    stray = {
        f"{section}.{key}": value
        for section, values in (
            ("ui", theme.ui),
            ("filetype", theme.filetype),
            ("terminal", theme.terminal),
            ("syntax", theme.syntax),
        )
        for key, value in values.items()
        if key not in ("pane-focus-tint", "focus-fill-alpha", "dialog-tab-inactive-alpha")  # percentages, not colours (DEC-68.3)
        and value.upper() not in PALETTES[name] | set(DERIVED_BY_FORMULA.get(name, {})) | set(PORT_VALUES.get(name, {}))
    }
    assert stray == {}


def test_nord_surfaces_follow_the_nord_guidance() -> None:
    ui = _theme("nord").ui
    assert (ui["background"], ui["surface"], ui["panel"]) == ("#2E3440", "#2E3440", "#3B4252")


def test_breeze_dark_grounds_are_the_window_and_view_colors() -> None:
    ui = _theme("breeze-dark").ui
    assert (ui["background"], ui["surface"], ui["panel"]) == ("#202326", "#141618", "#292C30")


def test_breeze_dark_terminal_follows_konsole() -> None:
    terminal = _theme("breeze-dark").terminal
    assert (terminal["foreground"], terminal["background"], terminal["red"], terminal["bright-white"]) == (
        "#FCFCFC",
        "#232627",
        "#ED1515",
        "#FFFFFF",
    )


def test_breeze_classic_grounds_are_the_window_view_and_panel_colors() -> None:
    ui = _theme("breeze-classic").ui
    assert (ui["background"], ui["surface"], ui["panel"]) == ("#EFF0F1", "#FCFCFC", "#EFF0F1")


def test_breeze_classic_terminal_follows_konsole_breeze() -> None:
    terminal = _theme("breeze-classic").terminal
    assert (terminal["foreground"], terminal["background"], terminal["red"], terminal["bright-white"]) == (
        "#FCFCFC",
        "#232627",
        "#ED1515",
        "#FFFFFF",
    )


def test_oxygen_grounds_are_the_window_view_and_panel_colors() -> None:
    ui = _theme("oxygen").ui
    assert (ui["background"], ui["surface"], ui["panel"]) == ("#D6D2D0", "#FFFFFF", "#DFDCD9")


def test_oxygen_dark_grounds_are_the_window_view_and_panel_colors() -> None:
    ui = _theme("oxygen-dark").ui
    assert (ui["background"], ui["surface"], ui["panel"]) == ("#262423", "#1E1D1D", "#393532")


def test_oxygen_dark_terminal_follows_konsole_breeze() -> None:
    terminal = _theme("oxygen-dark").terminal
    assert (terminal["foreground"], terminal["background"], terminal["red"], terminal["bright-white"]) == (
        "#FCFCFC",
        "#232627",
        "#ED1515",
        "#FFFFFF",
    )


def test_oxygen_terminal_follows_konsole_blackonwhite() -> None:
    terminal = _theme("oxygen").terminal
    assert (terminal["foreground"], terminal["background"], terminal["red"], terminal["bright-white"]) == (
        "#000000",
        "#FFFFFF",
        "#B21818",
        "#FFFFFF",
    )


def test_solarized_foreground_is_base1_on_dark_and_base02_on_light() -> None:
    assert _theme("solarized-dark").ui["foreground"] == "#839496"
    assert _theme("solarized-light").ui["foreground"] == "#657B83"


def test_solarized_light_uses_the_official_light_terminal_mapping() -> None:
    terminal = _theme("solarized-light").terminal
    assert (terminal["black"], terminal["white"], terminal["bright-black"], terminal["bright-white"]) == (
        "#EEE8D5",
        "#073642",
        "#FDF6E3",
        "#002B36",
    )


def test_mc_classic_dialogs_are_black_on_lightgray_and_menus_white_on_cyan() -> None:
    ui = _theme("mc-classic").ui
    assert (ui["dialog"], ui["on-fill"], ui["primary"], ui["on-menu"]) == ("#FCFCFC", "#232627", "#1ABC9C", "#FFFFFF")


def test_solarized_light_text_on_fills_is_base03() -> None:
    assert _theme("solarized-light").ui["on-fill"] == "#002B36"


def test_mc_classic_editor_comments_are_brown_and_strings_green() -> None:
    """mc 4.8.30 python.syntax: `context # \\n brown` (:245) and `context " " green` (:251), in the Konsole Breeze palette (ACT18 M6)."""
    syntax = _theme("mc-classic").syntax
    assert (syntax["comment"], syntax["string"]) == ("#F67400", "#11D116")
