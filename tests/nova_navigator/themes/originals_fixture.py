"""Original colour pairs of the reference set (machine-readable part of the ten originals).

The reference set (the ten `evidence/originals/<theme>.md` role tables) records the originals the
themes must reproduce: Nova dark at 732fa39, mc classic, Breeze Dark, Breeze Classic, Oxygen, Oxygen Dark,
Nord, Solarized light and dark, Nova light. This module holds the colour pairs those tables list as
checkable, so tests can recompute the calibrated thresholds of the contrast check from them. Colours are
hex strings with alpha already composited over the ground. No import from `src`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class KindSample:
    """A foreground/ground pair the original draws, grouped by pair kind."""

    kind: str
    label: str
    first: str
    second: str
    source: str


@dataclass(frozen=True)
class StateSample:
    """A state colour against the colour it sits on (`first` over `second`).

    `frame` is the frame colour when the original marks the state by a frame instead of a fill change.
    """

    group: str
    label: str
    first: str
    second: str
    tier: str
    frame: str | None
    source: str


@dataclass(frozen=True)
class KnownBadState:
    """A state pair of a shipped theme that the extended check must reject."""

    group: str
    label: str
    first: str
    second: str
    tier: str
    frame: str | None
    source: str


KIND_SAMPLES: tuple[KindSample, ...] = (
    KindSample("FRAME", "Breeze Dark menu frame on the menu body", "#4C4E51", "#1C1F22", "breezehelper.cpp:142-145,200-203 frame mix(Window, WindowText, 0.2) on body mix(Window, View, 0.3), 1.98"),
    KindSample("FRAME", "Breeze Classic menu frame on the menu body", "#C6C8C9", "#F3F4F4", "same formulas on BreezeClassic.colors, 1.52"),
    KindSample("FRAME", "Breeze Classic frame on the window", "#C6C8C9", "#EFF0F1", "frame on [Colors:Window] #EFF0F1 of BreezeClassic.colors, 1.47 (weakest FRAME)"),
    KindSample("FRAME", "mc menu frame, white on cyan", "#FCFCFC", "#1ABC9C", "default.ini [menu] _default_ white;cyan, Konsole white #FCFCFC, 2.35"),
    KindSample("BODY", "Solarized dark body text on the cursor line", "#839496", "#073642", "solarized-dark-color-theme.json editor.foreground on editor.lineHighlightBackground, 4.11 (weakest BODY)"),
    KindSample("BODY", "Solarized light body text on the editor ground", "#657B83", "#FDF6E3", "solarized-light-color-theme.json editor.foreground on editor.background, 4.13"),
    KindSample("LABEL", "mc menu item label, white on cyan", "#FCFCFC", "#1ABC9C", "default.ini [menu] white;cyan, menu text 2.35 (weakest LABEL)"),
    KindSample("LABEL", "white on the Breeze selection fill", "#FCFCFC", "#3DAEE9", "BreezeDark.colors [Colors:Selection] #3DAEE9 with #FCFCFC text, 2.43"),
    KindSample("LABEL", "text on $primary fill", "#DDEDF9", "#0178D4", "auto 87% on $primary (menu/menubar/button focus), original 3.78"),
    KindSample("LABEL", "cursor row text on focused cursor", "#F5EBDD", "#B86B00", "nn.tcss:25-28 @732 block-cursor-foreground auto 87%, 3.46"),
    KindSample("LABEL", "text on $error fill", "#F5E5E9", "#B93C5B", "auto 87% on $error (button error focus), 4.47"),
    KindSample("LABEL", "pane title in the border colour", "#808080", "#1E1E1E", "round grey pane title, 4.22"),
    KindSample("LABEL", "compare different (red) on the blurred cursor row", "#F4005F", "#313131", "directory_browser.py:405 @732 Rich red = ANSI #F4005F"),
    KindSample("LABEL", "compare left-only (yellow) on the blurred cursor row", "#FD971F", "#313131", "directory_browser.py:399 @732"),
    KindSample("LABEL", "compare right-only (cyan) on the blurred cursor row", "#58D1EB", "#313131", "directory_browser.py:402 @732"),
    KindSample("LABEL", "filter bar label", "#E0E0E0", "#8D0638", "nn.tcss:60-62 @732 $foreground on $error-darken-2"),
    KindSample("MARK", "selected row", "#6DB2FF", "#0065BE", "nn.tcss:48-51 @732 $primary-lighten-3 on $primary-darken-1, 2.62"),
    KindSample("FAINT", "hidden row on the focused cursor", "#E0BF92", "#B86B00", "text-style dim (blend 0.66) on #B86B00; the weakest original, about 2.3"),
    KindSample("FAINT", "menu shortcut", "#99C9ED", "#0178D4", "_menu.py:63-64 @732 $text-muted auto 60%, 2.57"),
    KindSample("FAINT", "editor line number on the current line", "#6B6B6B", "#262626", "Nova dark @732 gutter $foreground 40% on the cursor line, 2.84"),
    KindSample("FAINT", "editor marker token on the base line", "#6E7681", "#1E1E1E", "Nova dark @732 marker token on the base background, 3.63"),
    KindSample("FAINT", "editor marker token on the current line", "#6E7681", "#262626", "Nova dark @732 marker token on the cursor line, 3.29"),
    KindSample("FAINT", "message box frame on the success fill", "#FFA62B", "#008139", "732fa39: message box `round $accent` on `$success-darken-3`, 2.56"),
    KindSample("FAINT", "message box frame on the warning fill", "#FFA62B", "#B86B00", "732fa39: message box `round $accent` on `$warning-darken-3`, 2.09 (weakest FAINT)"),
    KindSample("FAINT", "failed job row text on the error tint", "#B93C5B", "#41313F", "732fa39: jobs_dialog.py:91 `.job-list--failed` $error 20% under $error text, 2.22"),
    KindSample("SEMANTIC", "$error text on panel", "#B93C5B", "#242F38", "jobs/goto popup/toast edge use $error as text, 2.51 (weakest 2.46 not reconstructed)"),
    KindSample("INACTIVE", "scrollbar thumb", "#003054", "#000000", "Textual built-in scrollbar, 1.55"),
    KindSample("INACTIVE", "scrollbar thumb hover", "#003C6A", "#000000", "Textual built-in, 1.85"),
    KindSample("INACTIVE", "menu disabled item", "#61ABE4", "#0178D4", "_menu.py:59-61 @732 $text-disabled auto 38%, 1.82"),
    KindSample("INACTIVE", "DataTable header cursor (Textual default)", "#E0E0E0", "#E7920D", "Textual default `$accent-darken-1` with `$foreground` (732fa39 has no nn DataTable rule), 1.87"),
    KindSample("FIELD", "field edge in the fill tone", "#1E1E1E", "#121212", "Input/Button `inner $surface` against $background, 1.12"),
    KindSample("FIELD", "toast left edge (Textual default)", "#B93C5B", "#343F49", "Textual default `Toast.-error` border-left outer $error on $panel-lighten-1 (732fa39 has no nn Toast rule), 1.98"),
)

STATE_SAMPLES: tuple[StateSample, ...] = (
    StateSample("nova-dark@732", "nova.cursor-focused", "#B86B00", "#212121", "ACTIVE", None, "nn.tcss:25 $accent-darken-3 on surface+2% tint"),
    StateSample("nova-dark@732", "nova.cursor-blurred", "#313131", "#1E1E1E", "WEAK", None, "nn.tcss:32 $background-lighten-2"),
    StateSample("nova-dark@732", "nova.selected", "#0065BE", "#1E1E1E", "ACTIVE", None, "nn.tcss:48 $primary-darken-1"),
    StateSample("nova-dark@732", "nova.menu-highlight", "#FEA62B", "#0178D4", "ACTIVE", None, "_menu.py:54 $accent on $primary"),
    StateSample("nova-dark@732", "nova.menubar-active", "#0178D4", "#242F38", "ACTIVE", None, "_menu_bar.py:26 $primary on $panel"),
    StateSample("nova-dark@732", "nova.menubar-hover", "#45505A", "#242F38", "WEAK", None, "_menu_bar.py:21 $panel-lighten-2"),
    StateSample("nova-dark@732", "nova.button-focus", "#0178D4", "#1E1E1E", "ACTIVE", None, "probe732: default flat button focus vs normal"),
    StateSample("nova-dark@732", "nova.button-primary-focus", "#0178D4", "#0C304C", "ACTIVE", None, "probe732: primary muted -> focus"),
    StateSample("nova-dark@732", "nova.button-error-focus", "#B93C5B", "#441E27", "ACTIVE", None, "probe732"),
    StateSample("nova-dark@732", "nova.input-focus", "#1F5184", "#1E1E1E", "ACTIVE", None, "probe732: Input focus vs blurred"),
    StateSample("nova-dark@732", "nova.list-cursor", "#0178D4", "#1E1E1E", "ACTIVE", None, "textual ListView cursor"),
    StateSample("nova-dark@732", "nova.list-cursor-blurred", "#153854", "#1E1E1E", "WEAK", None, "probe732 blurred highlight"),
    StateSample("nova-dark@732", "nova.list-hover", "#272727", "#1E1E1E", "WEAK", None, "probe732: ListView hover"),
    StateSample("mc-real", "mc.cursor-row", "#1ABC9C", "#1D99F3", "ACTIVE", None, "core selected black;cyan on lightgray;blue"),
    StateSample("mc-real", "mc.menu-selected", "#232627", "#1ABC9C", "ACTIVE", None, "menusel white;black on white;cyan"),
    StateSample("mc-real", "mc.menubar-active", "#232627", "#1ABC9C", "ACTIVE", None, "active bar item"),
    StateSample("mc-real", "mc.dialog-button-focus", "#232627", "#1ABC9C", "ACTIVE", None, "dfocus black;cyan on black;lightgray"),
    StateSample("mc-real", "mc.dialog-input", "#232627", "#1ABC9C", "ACTIVE", None, "input black;cyan on dialog"),
    StateSample("breeze-dark", "breeze.hover-fill", "#264A5E", "#1C1F22", "WEAK", None, "breezestyle.cpp:6025 focus alpha 0.3 over the menu body mix(Window, View, 0.3), breezehelper.cpp:200-203"),
    StateSample("breeze-dark", "breeze.hover-frame", "#3DAEE9", "#202326", "WEAK", "#3DAEE9", "DecorationHover frame"),
    StateSample("breeze-dark", "breeze.menubar-active", "#3DAEE9", "#292C30", "ACTIVE", None, "selection fill on Button bg"),
    StateSample("breeze-dark", "breeze.menubar-active-window", "#3DAEE9", "#202326", "ACTIVE", None, "selection fill on Window"),
    StateSample("breeze-dark", "breeze.selection-view", "#3DAEE9", "#141618", "ACTIVE", None, "list selection on View"),
    StateSample("breeze-dark", "breeze.button-focus-frame", "#3DAEE9", "#292C30", "ACTIVE", "#3DAEE9", "focus ring; fill unchanged"),
    StateSample("breeze-dark", "breeze.input-focus-frame", "#3DAEE9", "#141618", "ACTIVE", "#3DAEE9", "focus ring on view fill"),
    StateSample("nord-vscode", "nord.list-selection", "#88C0D0", "#2E3440", "ACTIVE", None, "list.activeSelectionBackground"),
    StateSample("nord-vscode", "nord.list-focus", "#648896", "#2E3440", "ACTIVE", None, "list.focusBackground"),
    StateSample("nord-vscode", "nord.list-hover", "#3B4252", "#2E3440", "WEAK", None, "list.hoverBackground"),
    StateSample("nord-vscode", "nord.list-inactive-selection", "#434C5E", "#2E3440", "WEAK", None, "list.inactiveSelectionBackground"),
    StateSample("nord-vscode", "nord.input", "#3B4252", "#2E3440", "WEAK", None, "input.background"),
    StateSample("nord-vscode", "nord.statusbar", "#3B4252", "#2E3440", "WEAK", None, "statusBar.background"),
    StateSample("solarized-light-vscode", "sollight.list-selection", "#DFCA88", "#FDF6E3", "ACTIVE", None, "list.activeSelectionBackground"),
    StateSample("solarized-light-vscode", "sollight.list-hover", "#F5EACB", "#FDF6E3", "WEAK", None, "list.hoverBackground"),
    StateSample("solarized-light-vscode", "sollight.list-inactive-selection", "#D1CBB8", "#FDF6E3", "WEAK", None, "list.inactiveSelectionBackground"),
    StateSample("solarized-light-vscode", "sollight.input", "#DDD6C1", "#FDF6E3", "WEAK", None, "input.background"),
    StateSample("solarized-light-vscode", "sollight.statusbar", "#EEE8D5", "#FDF6E3", "WEAK", None, "statusBar.background (base2 on base3)"),
    StateSample("solarized-dark-vscode", "soldark.list-selection", "#005A6F", "#002B36", "ACTIVE", None, "list.activeSelectionBackground"),
    StateSample("solarized-dark-vscode", "soldark.list-hover", "#003C4A", "#002B36", "WEAK", None, "list.hoverBackground"),
    StateSample("solarized-dark-vscode", "soldark.list-inactive-selection", "#003846", "#002B36", "WEAK", None, "list.inactiveSelectionBackground"),
    StateSample("solarized-dark-vscode", "soldark.input", "#003847", "#002B36", "WEAK", None, "input.background"),
    StateSample("solarized-dark-vscode", "soldark.statusbar", "#00212B", "#002B36", "WEAK", None, "statusBar.background"),
    StateSample("breeze-classic", "breeze-classic.selection-view", "#3DAEE9", "#FCFCFC", "ACTIVE", None, "BreezeClassic.colors [Colors:Selection] on [Colors:View]"),
    StateSample("breeze-classic", "breeze-classic.menu-highlight", "#BCDFF1", "#F3F4F4", "ACTIVE", None, "breezestyle.cpp:6025 focus alpha 0.3 over the menu body mix(Window, View, 0.3)"),
    StateSample("oxygen", "oxygen.selection-view", "#43ACE8", "#FFFFFF", "ACTIVE", None, "Oxygen.colors [Colors:Selection] on [Colors:View]"),
    StateSample("oxygen-dark", "oxygen-dark.selection-view", "#F79F52", "#1E1D1D", "ACTIVE", None, "OxygenDark.colors [Colors:Selection] on [Colors:View]"),
)

KNOWN_BAD_STATES: tuple[KnownBadState, ...] = (
    KnownBadState("shipped@4be6c1b", "nord.menu-highlight", "#8FBCBB", "#88C0D0", "ACTIVE", None, "nord.toml: accent on primary at 4be6c1b"),
    KnownBadState("shipped@4be6c1b", "solarized-light.menu-highlight", "#586E75", "#586E75", "ACTIVE", None, "solarized-light.toml: accent on primary at 4be6c1b"),
)


# Nova dark at 732fa39: the [ui] keys and the derived variables (Textual formulas; `auto 87%` is Textual's `$text`).
NOVA_DARK_732_UI: dict[str, str] = {  # textual-dark (Textual 8.2.8 theme.py) plus the 732 pane colours
    "primary": "#0178D4",
    "secondary": "#004578",
    "accent": "#FFA62B",
    "warning": "#FFA62B",
    "error": "#BA3C5B",
    "success": "#4EBF71",
    "foreground": "#E0E0E0",
    "background": "#121212",
    "surface": "#1E1E1E",
    "panel": "#242F38",
    "border-blurred": "#808080",
    "cursor": "#B86B00",
    "cursor-blurred": "#313131",
    "selected": "#0065BE",
}
_AUTO_87 = "auto 87%"
NOVA_DARK_732_VARS: dict[str, str] = {
    # text on fills = Textual $text
    "on-primary": _AUTO_87,
    "on-secondary": _AUTO_87,
    "on-accent": _AUTO_87,
    "on-success": _AUTO_87,
    "on-warning": _AUTO_87,
    "on-error": _AUTO_87,
    "on-cursor": _AUTO_87,
    "on-cursor-blurred": "#E0E0E0",
    "on-selected": "#6DB2FF",
    "selected": "#0065BE",
    # hover = X-lighten-2 (nn.tcss/flat_widgets @732)
    "primary-hover": "#539EFF",
    "secondary-hover": "#3B689F",
    "accent-hover": "#FFCF56",
    "warning-hover": "#FFCF56",
    "success-hover": "#7AE998",
    "error-hover": "#E76580",
    "block-cursor-foreground": _AUTO_87,
    "block-cursor-background": "#0178D4",
    "block-cursor-blurred-background": "#0178D44C",
    "block-cursor-blurred-foreground": "#E0E0E0",
    "block-hover-background": "#FFFFFF19",  # textual-dark boost; with an explicit [ui] panel Textual sets boost transparent -> black 10%
    "input-selection-background": "#368AE966",
    "input-selection-foreground": "#E0E0E0",
    "field-selection-background": "#368AE966",  # the dialog field drew Textual's input selection at 732
    "field-selection-foreground": "#E0E0E0",
    # scrollbar = Textual built-in
    "scrollbar": "#003054",
    "scrollbar-hover": "#003C6A",
    "scrollbar-background": "#000000",
    # filter bar @732: Static/Button $error-darken-2
    "error-tint": "#8D0638",
    # dialog-scoped: dialog border/title = $accent, buttons use the plain roles
    # compare colours @732 = ANSI theme colours of Textual's default dark ansi theme (yellow/cyan/red)
    "compare-left-only": "#FD971F",
    "compare-right-only": "#58D1EB",
    "compare-different": "#F4005F",
    "dialog": "#00000000",
    "on-dialog": "#E0E0E0",
    "dialog-border": "#FFA62B",
    "dialog-title": "#FFA62B",
    "dialog-edge": "#1E1E1E",
    "dialog-primary": "#0178D4",
    "dialog-success": "#4EBF71",
    "dialog-warning": "#FFA62B",
    "dialog-error": "#BA3C5B",
    "dialog-primary-hover": "#539EFF",
    "dialog-success-hover": "#7AE998",
    "dialog-warning-hover": "#FFCF56",
    "dialog-error-hover": "#E76580",
}
