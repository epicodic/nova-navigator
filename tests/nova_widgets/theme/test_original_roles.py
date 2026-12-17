"""mc-classic and the KDE themes resolve the role values their originals give (ACT15, DEC-58, DEC-65).

Each row is a role whose reference value is known: the resolved variable (``theme_variables`` plus the ``[ui]`` keys)
must equal it. The source of a row is the comment; rows the original does not give (gradients, glows) are not here.
"""

from __future__ import annotations

import pytest

from nova_widgets.theme import load_themes, shipped_themes_dir, theme_variables
from nova_widgets.theme.model import ResolvedTheme

_KONSOLE_BREEZE: dict[str, str] = {  # evidence/originals/raw/Konsole-Breeze.colorscheme, the terminal palette of breeze-dark, breeze-classic and oxygen-dark (mc-classic pins its own rows)
    "term-foreground": "#FCFCFC",  # [Foreground]
    "term-background": "#232627",  # [Background]
    "term-black": "#232627",  # [Color0]
    "term-red": "#ED1515",  # [Color1]
    "term-green": "#11D116",  # [Color2]
    "term-yellow": "#F67400",  # [Color3]
    "term-blue": "#1D99F3",  # [Color4]
    "term-magenta": "#9B59B6",  # [Color5]
    "term-cyan": "#1ABC9C",  # [Color6]
    "term-white": "#FCFCFC",  # [Color7]
    "term-bright-black": "#7F8C8D",  # [Color0Intense]
    "term-bright-red": "#C0392B",  # [Color1Intense]
    "term-bright-green": "#1CDC9A",  # [Color2Intense]
    "term-bright-yellow": "#FDBC4B",  # [Color3Intense]
    "term-bright-blue": "#3DAEE9",  # [Color4Intense]
    "term-bright-magenta": "#8E44AD",  # [Color5Intense]
    "term-bright-cyan": "#16A085",  # [Color6Intense]
    "term-bright-white": "#FFFFFF",  # [Color7Intense]
}

ORIGINAL_ROLES: dict[str, dict[str, str]] = {
    # default.ini [core]/[menu]/[dialog]/[error]/[buttonbar]/[filehighlight] in the Konsole Breeze palette (evidence/originals/mc-classic.md)
    "mc-classic": {
        "surface": "#1D99F3",  # [core] _default_ lightgray;blue
        "foreground": "#FCFCFC",
        "cursor": "#1ABC9C",  # [core] selected black;cyan
        "on-cursor": "#232627",
        "cursor-blurred": "#1D99F3",  # not drawn in the unfocused panel: the row keeps the panel ground
        "list-cursor-blurred": "#1ABC9C",  # a listbox always draws its cursor
        "dialog-primary": "#1ABC9C",  # [dialog] dfocus black;cyan: a focused dialog control is cyan, as is the input field ([core] input)
        "selected": "#1D99F3",  # [core] marked yellow;blue: text only
        "on-selected": "#FDBC4B",
        "border-blurred": "#FCFCFC",
        "pane-header": "#FDBC4B",  # [core] header yellow;blue
        "menubar": "#1ABC9C",  # [menu] menuinactive black;cyan
        "on-menubar": "#232627",
        "menubar-active": "#232627",  # [menu] menusel white;black
        "on-menubar-active": "#FFFFFF",
        "menu": "#1ABC9C",  # [menu] _default_ white;cyan
        "on-menu": "#FFFFFF",
        "menu-frame": "#FFFFFF",
        "menu-disabled": "#FFFFFF",
        "menu-shortcut": "#FFFFFF",
        "menu-highlight": "#232627",
        "on-menu-highlight": "#FFFFFF",
        "dialog": "#FCFCFC",  # [dialog] _default_ black;lightgray
        "dialog-border": "#232627",
        "dialog-title": "#1D99F3",  # [dialog] dtitle blue;lightgray
        "input": "#1ABC9C",  # [core] input black;cyan
        "focus-ring": "#1ABC9C",  # a focused field keeps the input cyan instead of the primary tint (DEC-58)
        "on-input": "#232627",
        "dialog-field-edge": "#1ABC9C",  # [core] input black;cyan: no frame around the field, the edge is its own cyan
        "field-selection": "#1ABC9C",  # [core] inputunchanged gray;cyan
        "on-field-selection": "#7F8C8D",  # inputunchanged gray = Konsole Color0Intense
        "hintbar-label": "#232627",  # [buttonbar] button black;cyan (the footer fill is the cyan panel)
        "hintbar-key": "#232627",  # [buttonbar] hotkey white;black
        "on-hintbar-key": "#FFFFFF",
        "error-box": "#ED1515",  # [error] _default_ white;red (Color1)
        "dialog-error-frame": "#FFFFFF",  # [error] _default_ white (the frame; the title is drawn in on-error-box, ACT18 C6, errdtitle yellow stays a named gap)
        "on-error-box": "#FFFFFF",  # [error] _default_ white (Color7Intense)
        "footer-key-background": "#232627",  # [buttonbar] hotkey white;black
        "footer-key-foreground": "#FFFFFF",  # [buttonbar] hotkey white (default.ini:88 = Color7Intense)
        "response-background": "#ED1515",  # [error] _default_ white;red
        "dialog-frame-error": "#ED1515",
        "error": "#C0392B",  # [filehighlight] stalelink brightred
        "success": "#1CDC9A",  # executable brightgreen
        "ft-default": "#FCFCFC",
        "ft-executable": "#1CDC9A",
        "ft-broken-symlink": "#C0392B",
        "ft-archive": "#8E44AD",
        "ft-text": "#F67400",  # doc brown
        "ft-python": "#1ABC9C",  # source cyan
        "ft-image": "#16A085",  # graph brightcyan (real mc render, act15/mc-image.md)
        "ft-video": "#11D116",  # media green
        "term-background": "#232627",
        "term-blue": "#1D99F3",
        "term-cyan": "#1ABC9C",
    },
    # BreezeDark.colors, breezestyle.cpp, breezehelper.cpp (evidence/originals/breeze-dark.md)
    "breeze-dark": {
        "surface": "#141618",  # [Colors:View] BackgroundNormal
        "foreground": "#FCFCFC",
        "cursor": "#3DAEE9",  # [Colors:Selection] BackgroundNormal
        "on-cursor": "#FCFCFC",
        "cursor-blurred": "#1B4155",  # kcolorscheme.cpp:372-375 tint(Window, Selection, 0.4), Enable=false adds no effect
        "selected": "#1E5774",
        "border-blurred": "#4C4E51",  # breezehelper.cpp:144,331 mix(Window, WindowText, 0.2)
        "accent": "#3DAEE9",  # DecorationFocus
        "border-focused": "#3DAEE9",
        "focus-frame": "#3DAEE9",
        "menubar": "#202326",  # Window
        "on-menubar": "#FCFCFC",
        "menubar-active": "#3DAEE9",  # breezestyle.cpp:5871-5873
        "on-menubar-active": "#FCFCFC",
        "menu": "#1C1F22",  # breezehelper.cpp:200-203 mix(Window, View, 0.3)
        "on-menu": "#FCFCFC",
        "menu-frame": "#4C4E51",
        "menu-disabled": "#A1A9B1",  # ForegroundInactive
        "menu-shortcut": "#FCFCFC",
        "menu-highlight": "#264A5E",  # breezestyle.cpp:6025-6054 focus alpha 0.3 over the menu body
        "on-menu-highlight": "#FCFCFC",
        "menu-highlight-frame": "#5ABAEC",  # breezehelper.cpp:172-175
        "dialog": "#202326",
        "dialog-border": "#4C4E51",
        "secondary": "#1D99F3",  # ForegroundLink
        "warning": "#F67400",
        "error": "#DA4453",
        "success": "#27AE60",
    },
    # BreezeClassic.colors (evidence/originals/breeze-classic.md)
    "breeze-classic": {
        "surface": "#FCFCFC",
        "foreground": "#232627",
        "cursor": "#3DAEE9",
        "on-cursor": "#FCFCFC",
        "cursor-blurred": "#C2E0F5",  # kcolorscheme.cpp:372-375 tint(#EFF0F1, #3DAEE9, 0.4)
        "selected": "#1D99F3",
        "border-blurred": "#C6C8C9",
        "accent": "#3DAEE9",
        "border-focused": "#3DAEE9",
        "focus-frame": "#3DAEE9",
        "menubar": "#EFF0F1",
        "on-menubar": "#232627",
        "menubar-active": "#3DAEE9",
        "on-menubar-active": "#FCFCFC",
        "menu": "#F3F4F4",
        "on-menu": "#232627",
        "menu-frame": "#C6C8C9",
        "menu-disabled": "#7F8C8D",
        "menu-shortcut": "#232627",
        "menu-highlight": "#BCDFF1",
        "on-menu-highlight": "#232627",
        "menu-highlight-frame": "#399ACC",
        "dialog": "#EFF0F1",
        "dialog-border": "#C6C8C9",
        "secondary": "#2980B9",
        "warning": "#F67400",
        "error": "#DA4453",
        "success": "#27AE60",
    },
    # Oxygen.colors, kcolorscheme.cpp, liboxygen (evidence/act15/oxygen-menu.md; menu highlight, frame and active title are gradients: derived default, a named gap);
    # the term-* rows are the Konsole BlackOnWhite.colorscheme values (DEC-58), the scheme the original terminal follows
    "oxygen": {
        "surface": "#FFFFFF",
        "foreground": "#1F1C1B",
        "background": "#D6D2D0",  # [Colors:Window] BackgroundNormal
        "cursor": "#43ACE8",
        "on-cursor": "#FFFFFF",
        "cursor-blurred": "#77CDFF",  # kcolorscheme.cpp:372-390 tint, then ColorEffect 1 (act15/blurred-cursor.md)
        "selected": "#43ACE8",
        "accent": "#3AA7DD",  # DecorationFocus
        "border-focused": "#3AA7DD",
        "focus-frame": "#3AA7DD",
        "menubar": "#D6D2D0",  # Window
        "on-menubar": "#221F1E",
        "menu": "#D6D2D0",  # menu body gradient (liboxygen): flat at its mid-point, the Window colour (named gap)
        "on-menu": "#221F1E",
        "menu-shortcut": "#221F1E",
        "menu-disabled": "#898887",  # ForegroundInactive
        "dialog": "#D6D2D0",
        "panel": "#DFDCD9",  # [Colors:Button] BackgroundNormal
        "secondary": "#0057AE",
        "warning": "#B08000",
        "error": "#BF0303",
        "success": "#006E28",
        "term-foreground": "#000000",  # Konsole BlackOnWhite.colorscheme [Foreground] Color=0,0,0
        "term-background": "#FFFFFF",  # [Background] Color=255,255,255
        "term-black": "#000000",  # [Color0]
        "term-red": "#B21818",  # [Color1]
        "term-green": "#18B218",  # [Color2]
        "term-yellow": "#B26818",  # [Color3]
        "term-blue": "#1818B2",  # [Color4]
        "term-magenta": "#B218B2",  # [Color5]
        "term-cyan": "#18B2B2",  # [Color6]
        "term-white": "#B2B2B2",  # [Color7]
        "term-bright-black": "#686868",  # [Color0Intense]
        "term-bright-red": "#FF5454",  # [Color1Intense]
        "term-bright-green": "#54FF54",  # [Color2Intense]
        "term-bright-yellow": "#FFFF54",  # [Color3Intense]
        "term-bright-blue": "#5454FF",  # [Color4Intense]
        "term-bright-magenta": "#FF54FF",  # [Color5Intense]
        "term-bright-cyan": "#54FFFF",  # [Color6Intense]
        "term-bright-white": "#FFFFFF",  # [Color7Intense]
    },
    # OxygenDark.colors, kcolorscheme.cpp (evidence/act15/blurred-cursor.md)
    "oxygen-dark": {
        "surface": "#1E1D1D",
        "foreground": "#FFE8DF",
        "background": "#262423",
        "cursor": "#F79F52",
        "on-cursor": "#262423",
        "cursor-blurred": "#5E3900",
        "selected": "#F79F52",
        "accent": "#F0D5C2",
        "border-focused": "#F0D5C2",
        "focus-frame": "#F0D5C2",
        "dialog-primary": "#F0D5C2",  # DecorationFocus: the focus ring of a dialog control, as `focus-ring` for the pane fields
        "menubar": "#262423",
        "on-menubar": "#FFE8DF",
        "menu": "#262423",  # menu body gradient (liboxygen): flat at its mid-point, the Window colour (named gap)
        "on-menu": "#FFE8DF",
        "menu-shortcut": "#FFE8DF",
        "menu-disabled": "#898887",
        "dialog": "#262423",
        "panel": "#393532",
        "secondary": "#0057AE",
        "warning": "#B08000",
        "error": "#BF0303",
        "success": "#006E28",
    },
    # nordtheme/visual-studio-code @ 8ead098; the port has no menu.* keys, so menu roles follow dropdown.* and list.* (DEC-60 Q1, analogy)
    "nord": {
        "surface": "#2E3440",
        "foreground": "#D8DEE9",
        "cursor": "#88C0D0",  # list.activeSelectionBackground
        "on-cursor": "#2E3440",
        "cursor-blurred": "#434C5E",  # list.inactiveSelectionBackground
        "selected": "#4C566A",  # kept, named, analogy (Q4): marked rows have no port role
        "border-blurred": "#3B4252",  # panel.border (= focusBorder); pane border, blurred
        "border-focused": "#88C0D0",  # button.background #88C0D0EE (the rendered reference row "brd-f")
        "panel": "#3B4252",  # statusBar.background
        "secondary": "#88C0D0",  # textLink.foreground
        "menu": "#3B4252",  # dropdown.background (analogy)
        "on-menu": "#D8DEE9",
        "menu-frame": "#3B4252",  # dropdown.border = body
        "menu-highlight": "#88C0D0",  # list.activeSelectionBackground (analogy)
        "on-menu-highlight": "#2E3440",
        "menubar-active": "#88C0D0",
        "on-menubar-active": "#2E3440",
        "input": "#3B4252",  # input.background
        "on-input": "#D8DEE9",  # input.foreground
    },
    # microsoft/vscode @ ffa69f5 solarized-dark-color-theme.json (evidence/originals/solarized-dark.md)
    "solarized-dark": {
        "surface": "#002B36",
        "foreground": "#839496",  # editor.foreground
        "cursor": "#005A6F",
        "on-cursor": "#FFFFFF",  # R1: list.activeSelectionForeground is unset, VS Code draws white
        "cursor-blurred": "#003846",  # list.inactiveSelectionBackground #00445488 over the editor ground
        "selected": "#274642",  # editor.selectionBackground (analogy)
        "panel": "#00212B",  # statusBar.background
        "menu": "#00212B",  # dropdown.background (analogy)
        "on-menu": "#839496",
        "menu-frame": "#196E6C",  # dropdown.border
        "menu-highlight": "#005A6F",
        "on-menu-highlight": "#FFFFFF",
        "menubar-active": "#005A6F",
        "on-menubar-active": "#FFFFFF",
        "input": "#003847",  # input.background
        "on-input": "#93A1A1",  # input.foreground
        "accent": "#2AA198",  # focusBorder
    },
    # microsoft/vscode @ ffa69f5 solarized-light-color-theme.json (evidence/originals/solarized-light.md)
    "solarized-light": {
        "surface": "#FDF6E3",
        "foreground": "#657B83",
        "cursor": "#DFCA88",
        "on-cursor": "#6C6C6C",
        "cursor-blurred": "#D1CBB8",
        "selected": "#EEE8D5",
        "border-blurred": "#DDD6C1",  # panel.border
        "panel": "#EEE8D5",
        "primary": "#AC9D57",  # button.background
        "accent": "#B49471",  # focusBorder
        "menu": "#EEE8D5",
        "on-menu": "#657B83",
        "menu-frame": "#D3AF86",  # dropdown.border
        "menu-highlight": "#DFCA88",
        "on-menu-highlight": "#6C6C6C",
        "menubar-active": "#DFCA88",
        "on-menubar-active": "#6C6C6C",
        "input": "#DDD6C1",
        "on-input": "#586E75",
    },
    # no external original: the shipped palette is the reference, pinned so a drift shows; only cursor-blurred moved (ACT15)
    "nova-light": {
        "surface": "#F5F5F5",
        "foreground": "#1E1E1E",
        "background": "#EFEFEF",
        "cursor": "#DAD0E9",
        "on-cursor": "#1E1E1E",
        "cursor-blurred": "#E3E3E3",
        "selected": "#003465",
        "on-selected": "#507BB3",
        "border-blurred": "#5A5A5A",
        "menu": "#004578",
        "on-menu": "#DDE6ED",
        "menu-highlight": "#6A3FA0",
        "on-menu-highlight": "#EBE6F2",
        "primary": "#004578",
        "secondary": "#0A63AD",
        "accent": "#6A3FA0",
        "warning": "#7A4A00",
        "error": "#A81C3A",
        "success": "#17692F",
    },
}

# ACT16: the dialog button keys of the KDE themes and mc-classic (docs/themes.md "Dialog button keys"): fill and label are Button / ButtonText,
# the frame is the computed Breeze outline mix(Button, ButtonText, 0.2) (breezehelper.cpp:705-706) or, for Oxygen, the fill
# (bevel and shadow are a named gap), the ring is the focus colour (Breeze Highlight, Oxygen View DecorationFocus).
DIALOG_BUTTONS: dict[str, dict[str, str]] = {
    "mc-classic": {"dialog-button": "#FCFCFC", "on-dialog-button": "#232627", "dialog-button-edge": "#FCFCFC"},
    "breeze-dark": {"dialog-button": "#292C30", "on-dialog-button": "#FCFCFC", "dialog-button-edge": "#535659", "dialog-button-ring": "#3DAEE9"},
    "breeze-classic": {"dialog-button": "#EFF0F1", "on-dialog-button": "#232627", "dialog-button-edge": "#C6C8C9", "dialog-button-ring": "#3DAEE9"},
    "oxygen": {"dialog-button": "#DFDCD9", "on-dialog-button": "#221F1E", "dialog-button-edge": "#DFDCD9", "dialog-button-ring": "#3AA7DD"},
    "oxygen-dark": {"dialog-button": "#393532", "on-dialog-button": "#FFEAE1", "dialog-button-edge": "#393532", "dialog-button-ring": "#F0D5C2"},
    "nord": {"dialog-button": "#88C0D0", "on-dialog-button": "#2E3440", "dialog-button-edge": "#88C0D0", "dialog-button-ring": "#3B4252"},
    "solarized-dark": {"dialog-button": "#2AA198", "on-dialog-button": "#FFFFFF", "dialog-button-edge": "#2AA198", "dialog-button-ring": "#2AA198"},
    "solarized-light": {"dialog-button": "#AC9D57", "on-dialog-button": "#FFFFFF", "dialog-button-edge": "#AC9D57", "dialog-button-ring": "#B49471"},
}


for _name, _buttons in DIALOG_BUTTONS.items():
    ORIGINAL_ROLES[_name].update(_buttons)

for _name in ("breeze-dark", "breeze-classic", "oxygen-dark"):
    ORIGINAL_ROLES[_name].update(_KONSOLE_BREEZE)


def _load(name: str) -> ResolvedTheme:
    return load_themes([shipped_themes_dir()]).themes[name]


@pytest.mark.parametrize("theme_name", sorted(ORIGINAL_ROLES))
def test_theme_reproduces_the_reference_roles(theme_name: str) -> None:
    theme = _load(theme_name)
    variables = {**theme.ui, **theme_variables(theme)}
    wrong = {name: (variables.get(name), expected) for name, expected in ORIGINAL_ROLES[theme_name].items() if variables.get(name, "").upper() != expected}
    assert wrong == {}
