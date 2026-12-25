"""mc-classic and the KDE themes resolve the role values their originals give (ACT15, DEC-58, DEC-65).

Each row is a role whose reference value is known: the resolved variable (``theme_variables`` plus the ``[ui]`` keys)
must equal it. The source of a row is the comment; rows the original does not give (gradients, glows) are not here.
"""

from __future__ import annotations

import pytest
from textual.color import Color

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
        "dialog-frame-error": "#1ABC9C",  # dialog-error = dfocus (ACT18 M4: no red in an mc dialog)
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
    # no external original: the shipped palette is the reference, pinned so a drift shows; ACT18 NL1-NL4 (DEC-95) moved primary/secondary/accent, the derived rows follow
    "nova-light": {
        "surface": "#F5F5F5",
        "foreground": "#1E1E1E",
        "background": "#EFEFEF",
        "cursor": "#5B2600",  # NL4: derived (accent-darken-3), no key
        "on-cursor": "#E9E2DD",
        "cursor-blurred": "#E3E3E3",
        "selected": "#0065BE",  # derived: primary-darken-1
        "on-selected": "#6DB2FF",
        "border-blurred": "#5A5A5A",
        "menu": "#0178D4",  # NL1: primary
        "on-menu": "#1E1E1E",
        "menu-highlight": "#995B00",  # NL2: accent through Textual's lighten(0)
        "on-menu-highlight": "#F1E9DD",
        "primary": "#0178D4",  # NL1
        "secondary": "#004578",  # NL1
        "accent": "#9A5B00",  # NL2
        "warning": "#7A4A00",
        "error": "#A81C3A",
        "success": "#17692F",
    },
}

# ACT16/ACT18: the dialog button keys of the KDE themes, Nord, Solarized and mc-classic (docs/themes.md "Dialog button keys"). ACT18 design §3: an unfocused
# button is the original's Button fill and ButtonText; its edge is the fill, except where the original shows the button only by an outline (mc: the colour
# of the `[< >]` glyphs, Breeze Classic: mix(Button, ButtonText, 0.2), Oxygen: calcShadowColor(Button), RES1); `dialog-button-ring` is the FOCUSED FILL
# (focus by fill, ACT18 C1), `on-dialog-button-ring` its text. The sources of every value are in SOURCED_VALUES below.
DIALOG_BUTTONS: dict[str, dict[str, str]] = {
    "mc-classic": {"dialog-button": "#FCFCFC", "on-dialog-button": "#232627", "dialog-button-edge": "#FCFCFC", "dialog-button-ring": "#1ABC9C", "on-dialog-button-ring": "#232627"},
    "breeze-dark": {"dialog-button": "#292C30", "on-dialog-button": "#FCFCFC", "dialog-button-edge": "#292C30", "dialog-button-ring": "#2F5367", "on-dialog-button-ring": "#FCFCFC"},
    "breeze-classic": {"dialog-button": "#EFF0F1", "on-dialog-button": "#232627", "dialog-button-edge": "#C6C8C9", "dialog-button-ring": "#BADCEF", "on-dialog-button-ring": "#232627"},
    "oxygen": {"dialog-button": "#DFDCD9", "on-dialog-button": "#221F1E", "dialog-button-edge": "#DFDCD9", "dialog-button-ring": "#3AA7DD", "on-dialog-button-ring": "#FFFFFF"},
    "oxygen-dark": {"dialog-button": "#393532", "on-dialog-button": "#FFEAE1", "dialog-button-edge": "#393532", "dialog-button-ring": "#F0D5C2", "on-dialog-button-ring": "#262423"},
    "nord": {"dialog-button": "#434C5E", "on-dialog-button": "#D8DEE9", "dialog-button-edge": "#434C5E", "dialog-button-ring": "#88C0D0", "on-dialog-button-ring": "#2E3440"},
    "solarized-dark": {"dialog-button": "#196E6C", "on-dialog-button": "#FFFFFF", "dialog-button-edge": "#196E6C", "dialog-button-ring": "#2AA198", "on-dialog-button-ring": "#FFFFFF"},
    "solarized-light": {"dialog-button": "#AC9D57", "on-dialog-button": "#FFFFFF", "dialog-button-edge": "#AC9D57", "dialog-button-ring": "#B58900", "on-dialog-button-ring": "#FFFFFF"},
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


# --- ACT18 task 5: the sourced values of ACT18-design.md §3.2-3.10 (DEC-91: every value has a source) ---


def _over(base: str, top: str, alpha: float) -> str:
    """Return ``top`` at ``alpha`` over ``base`` (VS Code / Qt alpha compositing, each channel rounded half up)."""
    mixed = [int((1 - alpha) * int(base[i : i + 2], 16) + alpha * int(top[i : i + 2], 16) + 0.5) for i in (1, 3, 5)]
    return "#{:02X}{:02X}{:02X}".format(*mixed)


def _blend(base: str, top: str, alpha: float) -> str:
    """Return the colour Textual's ``$top <alpha>%`` composites over ``base`` (the focus fill of a field)."""
    return Color.parse(base).blend(Color.parse(top), alpha).hex.upper()


_MC = "evidence/originals/raw/default.ini"
_PY = "mc 4.8.30 /usr/share/mc/syntax/python.syntax (design §3.3 M6)"
_BD = "BreezeDark.colors"
_BC = "BreezeClassic.colors"
NORD = "nord-color-theme.json"
SD = "solarized-dark-color-theme.json"
SL = "solarized-light-color-theme.json"

# ``(variable, expected, source)`` per theme; the source is the design §3 row's own Source column.
SOURCED_VALUES: dict[str, tuple[tuple[str, str, str], ...]] = {
    "mc-classic": (
        ("dialog-button-edge", "#FCFCFC", f"{_MC} [dialog] _default_:45 black;lightgray: plain text on the dialog, no frame; edge = fill (DEC-99 R1)"),
        ("dialog-button-focus-fill", "#1ABC9C", f"{_MC}:46 dfocus black;cyan"),
        ("dialog-button-focus-edge", "#1ABC9C", f"{_MC}:46 dfocus: edge = fill"),
        ("dialog-button-focus-label", "#232627", f"{_MC}:46 dfocus black;cyan"),
        ("dialog-primary", "#1ABC9C", f"{_MC}:46 dfocus (M4: every variant is the dfocus fill)"),
        ("dialog-success", "#1ABC9C", f"{_MC}:46 dfocus (M4)"),
        ("dialog-warning", "#1ABC9C", f"{_MC}:46 dfocus (M4)"),
        ("dialog-error", "#1ABC9C", f"{_MC}:46 dfocus (M4: no red)"),
        ("on-dialog", "#232627", f"{_MC}:45 _default_ black on lightgray: rule 30 % and tabs (T4, T6)"),
        ("collapsible", "#FCFCFC", f"{_MC}:45 checkbox row _default_ (T5)"),
        ("on-collapsible", "#232627", f"{_MC}:45 checkbox row _default_ (T5)"),
        ("popup", "#FCFCFC", f"{_MC} [dialog] _default_:45 (T8, M7)"),
        ("on-popup", "#232627", f"{_MC}:45 (M7)"),
        ("popup-border", "#232627", f"{_MC}:45 frame (M7)"),
        ("focus-fill", "#1ABC9C", f"{_MC} [core] input: no fill change on focus (alpha 0, T1, Q3)"),
        ("syntax-comment", "#F67400", f"{_PY}:245 `context # \\n brown`"),
        ("syntax-string", "#11D116", f"{_PY}:211,228,251,265 `green`"),
        ("syntax-keyword", "#FDBC4B", f"{_PY}:23-56 `yellow`"),
        ("syntax-keyword-flow", "#FDBC4B", f"{_PY}:23-56 `yellow` (return, import, for, if...)"),
        ("syntax-operator", "#16A085", f"{_PY}:14-20 `brightcyan` brackets and comma (the group holds operator, bracket and delimiter tokens)"),
        ("syntax-builtin-type", "#16A085", f"{_PY}:58 `brightcyan` (str, int, len...)"),
        ("syntax-number", "#FCFCFC", f"{_PY}: unlisted -> _default_ lightgray"),
        ("syntax-constant", "#FCFCFC", f"{_PY}: unlisted -> _default_"),
        ("syntax-function", "#FCFCFC", f"{_PY}: unlisted -> _default_"),
        ("syntax-class", "#FCFCFC", f"{_PY}: unlisted -> _default_"),
        ("syntax-type", "#FCFCFC", f"{_PY}: unlisted -> _default_"),
        ("popup-title", "#1D99F3", f"{_MC} [dialog] dtitle:44-50 (R2: the popup title is the dialog title)"),
        ("error-box-title", "#FDBC4B", f"{_MC} [error] errdtitle yellow = Konsole Color3Intense (design §3.3)"),
        ("response-frame", "#FFFFFF", f"{_MC} [error] _default_ white;red:51-57 (frame in the box text colour, design §3.3)"),
    ),
    "breeze-dark": (
        ("dialog-button-edge", "#292C30", f"{_BD} [Colors:Button] BackgroundNormal; the #535659 outline is a shape (B1)"),
        ("dialog-button-focus-fill", _over("#292C30", "#3DAEE9", 0.30), "#3DAEE9 30 % over #292C30; breezehelper.cpp:678-681; breezemetrics.h:176"),
        ("focus-fill", _blend("#141618", "#3DAEE9", 0.30), "#3DAEE9 30 % over View #141618; [Colors:View] DecorationFocus; breezemetrics.h:176"),
        ("error-box", "#202326", f"{_BD} [Colors:Window] BackgroundNormal (B3: Breeze message box = Window + red icon)"),
        ("on-error-box", "#FCFCFC", f"{_BD} [Colors:Window] ForegroundNormal"),
        ("dialog-error-frame", "#DA4453", f"{_BD} [Colors:Window] ForegroundNegative"),
        ("response-background", "#202326", f"{_BD} [Colors:Window] (confirm = the same Window surface)"),
        ("collapsible", "#202326", f"{_BD} [Colors:Window] BackgroundNormal (T5)"),
        ("on-collapsible", "#FCFCFC", f"{_BD} [Colors:Window] ForegroundNormal (T5)"),
        ("popup", "#141618", f"{_BD} [Colors:View] BackgroundNormal (T8)"),
        ("on-popup", "#FCFCFC", f"{_BD} [Colors:View] ForegroundNormal"),
        ("popup-border", "#4C4E51", "breezehelper.cpp:142-145 frameOutlineColor"),
        ("on-dialog", "#FCFCFC", f"{_BD} [Colors:Window] ForegroundNormal (rule, tabs)"),
        ("popup-title", "#3DAEE9", "the dialog title colour of the theme: accent = BreezeDark.colors [Colors:Selection] Highlight (R2)"),
        ("dialog-button-default", "#2D4655", "breezehelper.cpp:700-702: Highlight #3DAEE9 20 % over Button #292C30 (design §3.4)"),
        ("dialog-button-default-edge", "#2D4655", "edge = fill (design §3.4, B1): the tinted default button fill"),
        ("response-frame", "#DA4453", "BreezeDark.colors [Colors:Window] ForegroundNegative (design §3.4 error/confirm, T7)"),
    ),
    "breeze-classic": (
        ("dialog-button-edge", "#C6C8C9", "mix(Button, ButtonText, 0.2) breezehelper.cpp:705-706 (E1; the button equals the dialog fill)"),
        ("dialog-button-focus-fill", _over("#EFF0F1", "#3DAEE9", 0.30), "#3DAEE9 30 % over #EFF0F1; breezehelper.cpp:678-681; breezemetrics.h:176"),
        ("focus-fill", _blend("#FCFCFC", "#3DAEE9", 0.30), "#3DAEE9 30 % over View #FCFCFC; breezemetrics.h:176"),
        ("error-box", "#EFF0F1", f"{_BC} [Colors:Window] BackgroundNormal (B3)"),
        ("on-error-box", "#232627", f"{_BC} [Colors:Window] ForegroundNormal"),
        ("dialog-error-frame", "#DA4453", f"{_BC} [Colors:Window] ForegroundNegative"),
        ("response-background", "#EFF0F1", f"{_BC} [Colors:Window]"),
        ("collapsible", "#EFF0F1", f"{_BC} [Colors:Window] BackgroundNormal (T5)"),
        ("on-collapsible", "#232627", f"{_BC} [Colors:Window] ForegroundNormal (T5)"),
        ("popup", "#FCFCFC", f"{_BC} [Colors:View] BackgroundNormal (T8)"),
        ("on-popup", "#232627", f"{_BC} [Colors:View] ForegroundNormal"),
        ("popup-border", "#C6C8C9", "breezehelper.cpp:142-145 frameOutlineColor (design §3.5: same structure as §3.4, frame #C6C8C9)"),
        ("on-dialog", "#232627", f"{_BC} [Colors:Window] ForegroundNormal"),
        ("popup-title", "#3DAEE9", "the dialog title colour of the theme: accent = BreezeClassic.colors [Colors:Selection] Highlight (R2)"),
        ("dialog-button-default", "#CBE3EF", "breezehelper.cpp:700-702: Highlight #3DAEE9 20 % over Button #EFF0F1 (design §3.5)"),
        ("response-frame", "#DA4453", "BreezeClassic.colors [Colors:Window] ForegroundNegative (design §3.5, T7)"),
    ),
    "oxygen": (
        ("dialog-button-edge", "#DFDCD9", "edge = fill: Button BackgroundNormal, Oxygen.colors [Colors:Button] (DEC-99 R1; the RES1 calcShadowColor edge is not drawn)"),
        ("focus-fill-alpha", "25", "Nova template (design §3.6: Oxygen has no focus fill in the original)"),
        ("focus-fill", _blend("#FFFFFF", "#3AA7DD", 0.25), "#3AA7DD 25 % over View #FFFFFF; Oxygen.colors [Colors:View] DecorationFocus"),
        ("dialog-button-focus-fill", "#3AA7DD", "Oxygen.colors [Colors:View] DecorationFocus (the focus glow as fill)"),
        ("dialog-button-focus-label", "#FFFFFF", "Oxygen.colors [Colors:Selection] ForegroundNormal"),
        ("error-box", "#D6D2D0", "Oxygen.colors [Colors:Window] BackgroundNormal (Window + red icon)"),
        ("on-dialog", "#221F1E", "Oxygen.colors [Colors:Window] ForegroundNormal: dialog body text (design §3.6 'dialog body')"),
        ("on-error-box", "#221F1E", "Oxygen.colors [Colors:Window] ForegroundNormal"),
        ("dialog-error-frame", "#BF0303", "Oxygen.colors [Colors:Window] ForegroundNegative"),
        ("response-background", "#D6D2D0", "Oxygen.colors [Colors:Window]"),
        ("collapsible", "#D6D2D0", "Oxygen.colors [Colors:Window] BackgroundNormal (T5)"),
        ("on-collapsible", "#221F1E", "Oxygen.colors [Colors:Window] ForegroundNormal (T5)"),
        ("popup", "#FFFFFF", "Oxygen.colors [Colors:View] BackgroundNormal"),
        ("on-popup", "#1F1C1B", "Oxygen.colors [Colors:View] ForegroundNormal"),
        ("popup-border", "#3E3C3A", "frame = the shadow edge (RES1/F1), design §3.6"),
        ("popup-title", "#3AA7DD", "the dialog title colour of the theme: accent = Oxygen.colors View DecorationFocus (R2)"),
        ("response-frame", "#BF0303", "Oxygen.colors [Colors:Window] ForegroundNegative (design §3.6, T7)"),
    ),
    "oxygen-dark": (
        ("dialog-button-edge", "#393532", "edge = fill: Button BackgroundNormal, OxygenDark.colors [Colors:Button] (DEC-99 R1; the RES1 calcShadowColor edge is not drawn)"),
        ("focus-fill-alpha", "25", "Nova template (design §3.6/§3.7)"),
        ("focus-fill", _blend("#1E1D1D", "#F0D5C2", 0.25), "#F0D5C2 25 % over View #1E1D1D; OxygenDark.colors [Colors:View] DecorationFocus"),
        ("dialog-button-focus-fill", "#F0D5C2", "OxygenDark.colors [Colors:View] DecorationFocus (not #FFD9BE, DEC-76 Q9)"),
        ("dialog-button-focus-label", "#262423", "OxygenDark.colors [Colors:Selection] ForegroundNormal"),
        ("error-box", "#262423", "OxygenDark.colors [Colors:Window] BackgroundNormal"),
        ("on-error-box", "#FFE8DF", "OxygenDark.colors [Colors:Window] ForegroundNormal (design §3.7: as §3.6)"),
        ("dialog-error-frame", "#BF0303", "OxygenDark.colors [Colors:Window] ForegroundNegative"),
        ("response-background", "#262423", "OxygenDark.colors [Colors:Window]"),
        ("collapsible", "#262423", "design §3.7: #FFEAE1 on #262423 (T5)"),
        ("on-collapsible", "#FFEAE1", "design §3.7 (ButtonText colour); T5"),
        ("popup", "#1E1D1D", "OxygenDark.colors [Colors:View] BackgroundNormal"),
        ("on-popup", "#FFE6DE", "OxygenDark.colors [Colors:View] ForegroundNormal"),
        ("popup-border", "#141312", "frame = the shadow edge (RES1/F1), design §3.6/§3.7"),
        ("on-dialog", "#FFE8DF", "OxygenDark.colors [Colors:Window] ForegroundNormal (rule, tabs)"),
        ("popup-title", "#F0D5C2", "the dialog title colour of the theme: accent = OxygenDark.colors View DecorationFocus (R2)"),
        ("response-frame", "#BF0303", "OxygenDark.colors [Colors:Window] ForegroundNegative (design §3.7, T7)"),
    ),
    "nord": (
        ("dialog-border", "#88C0D0", "nord-color-theme.json:214 panelTitle.activeForeground"),
        ("dialog-title", "#88C0D0", "nord-color-theme.json:214 panelTitle.activeForeground"),
        ("dialog-field-edge", "#3B4252", "nord-color-theme.json:144 input.border = input.background (edge = fill)"),
        ("focus-ring", "#88C0D0", "nord-color-theme.json:165 list.focusBackground (the focus colour of a field)"),
        ("focus-fill-alpha", "60", "nord-color-theme.json list.focusBackground #88C0D099"),
        ("focus-fill", _blend("#3B4252", "#88C0D0", 0.60), "#88C0D0 60 % over #3B4252; nord-color-theme.json:165"),
        ("dialog-button-focus-fill", "#88C0D0", "nord-color-theme.json:17 button.background"),
        ("dialog-button-focus-label", "#2E3440", "nord-color-theme.json:18 button.foreground"),
        ("collapsible", "#2E3440", "nord-color-theme.json:7 foreground on editorWidget.background (T5)"),
        ("on-collapsible", "#D8DEE9", "nord-color-theme.json:7 foreground"),
        ("error-box", "#BF616A", "nord-color-theme.json:194 notification.errorBackground"),
        ("on-error-box", "#2E3440", "nord-color-theme.json:195 notification.errorForeground"),
        ("dialog-error-frame", "#BF616A", "nord-color-theme.json:194 (frame = fill, S4)"),
        ("response-background", "#BF616A", "nord-color-theme.json:194 notification.errorBackground"),
        ("popup", "#3B4252", "nord-color-theme.json:42 dropdown.background"),
        ("on-popup", "#D8DEE9", "nord-color-theme.json:44 dropdown.foreground"),
        ("popup-border", "#3B4252", "nord-color-theme.json:43 dropdown.border"),
        ("on-dialog", "#D8DEE9", "nord-color-theme.json:7 foreground (rule, tabs)"),
        ("popup-title", "#88C0D0", f"{NORD}:214 panelTitle.activeForeground (R2: the dialog title)"),
        ("response-frame", "#BF616A", f"{NORD}:194 notification.errorBackground (frame = fill, S4, T7)"),
        ("dialog-tab", "#D8DEE9", f"{NORD}:262 tab.activeForeground"),
    ),
    "solarized-dark": (
        ("dialog-border", "#2AA198", "solarized-dark-color-theme.json:367 dropdown.border (#2AA19899, alpha stripped; = focusBorder hue)"),
        ("dialog-title", "#2AA198", "solarized-dark-color-theme.json:335 focusBorder hue (design §3.9)"),
        ("input", "#003847", "solarized-dark-color-theme.json:348 input.background"),
        ("on-input", "#93A1A1", "solarized-dark-color-theme.json:349 input.foreground (D1)"),
        ("dialog-field-edge", "#003847", "edge = fill (design §3.9 D1)"),
        ("focus-ring", "#2AA198", "solarized-dark-color-theme.json:335 focusBorder #2AA19899 (the focus colour of a field)"),
        ("focus-fill-alpha", "60", "solarized-dark-color-theme.json:335 focusBorder #2AA19899 (0x99)"),
        ("focus-fill", _blend("#003847", "#2AA198", 0.60), "#2AA198 60 % over #003847; json:335"),
        ("dialog-button-focus-fill", "#2AA198", "json:335 focusBorder, alpha dropped"),
        ("dialog-button-focus-label", "#FFFFFF", "button.foreground unset (json:371): VS Code default white (DEC-76 Q3)"),
        ("collapsible", "#00212B", "json:389 editorWidget.background (T5)"),
        ("on-collapsible", "#839496", "json:6 foreground"),
        ("error-box", "#571B26", "json:358 inputValidation.errorBackground"),
        ("on-error-box", "#FFEAEA", "json:361 errorForeground"),
        ("dialog-error-frame", "#A92049", "json:359 inputValidation.errorBorder"),
        ("response-background", "#571B26", "json:358 inputValidation.errorBackground"),
        ("popup", "#00212B", "json:366 dropdown.background"),
        ("popup-title", "#2AA198", f"{SD}:335 focusBorder hue (R2: the dialog title)"),
        ("response-frame", "#A92049", f"{SD}:359 inputValidation.errorBorder (T7)"),
        ("dialog", "#00212B", f"{SD}:389 editorWidget.background (design §3.9)"),
        ("on-dialog", "#839496", f"{SD}:6 foreground (design §3.9)"),
        ("dialog-tab", "#D6DBDB", f"{SD}:461 tab.activeForeground"),
    ),
    "solarized-light": (
        ("dialog-border", "#B49471", "solarized-light-color-theme.json:334 focusBorder"),
        ("dialog-title", "#B58900", "json:367 list.highlightForeground (SL2, Q6)"),
        ("dialog-primary", "#B49471", "json:334 focusBorder = F: the frame of a focused dialog field (design §5)"),
        ("input", "#DDD6C1", "json:343 input.background"),
        ("on-input", "#586E75", "json:345 input.foreground"),
        ("dialog-field-edge", "#DDD6C1", "edge = fill (design §3.10 SL2)"),
        ("focus-ring", "#B49471", "solarized-light-color-theme.json:334 focusBorder (the focus colour of a field)"),
        ("focus-fill-alpha", "60", "analogy to the dark port's 0x99 (design §3.10, Q5)"),
        ("focus-fill", _blend("#DDD6C1", "#B49471", 0.60), "#B49471 60 % over #DDD6C1; json:334 (Q5)"),
        ("dialog-button-focus-fill", "#B58900", "json:485 extensionButton.prominentBackground (DEC-99 R4)"),
        ("dialog-button-focus-label", "#FFFFFF", "extensionButton.prominentForeground unset (json:485): VS Code default white (DEC-76 Q3; DEC-99 R4)"),
        ("collapsible", "#EEE8D5", "json:376 editorWidget.background (T5)"),
        ("on-collapsible", "#657B83", "json:374 foreground"),
        ("error-box", "#EEE8D5", "json:376 editorWidget.background (no error key in the port, SL3)"),
        ("on-error-box", "#586E75", "design §3.10 title #586E75 (json:439 tab.inactiveForeground)"),
        ("dialog-error-frame", "#DC322F", "json:39 token `invalid` (Q7)"),
        ("response-background", "#EEE8D5", "json:376 editorWidget.background"),
        ("popup", "#EEE8D5", "json:356 dropdown.background"),
        ("popup-title", "#B58900", f"{SL}:367 list.highlightForeground (R2: the dialog title, Q6)"),
        ("error-box-title", "#586E75", "design §3.10 error/confirm title #586E75 (json:345 input.foreground)"),
        ("icon-hover", "#EAE0C0", f"{SL}:365 list.hoverBackground #DFCA8844 composited over the dialog fill #EEE8D5 ({SL}:376) (M2)"),
        ("response-frame", "#DC322F", f"{SL}:39 token `invalid` (Q7, T7)"),
        ("dialog", "#EEE8D5", f"{SL}:376 editorWidget.background (design §3.10)"),
        ("on-dialog", "#657B83", f"{SL}:6 foreground (design §3.10)"),
        ("dialog-tab", "#586E75", f"design §3.10 tabs 100 % #586E75 (the port sets no tab.activeForeground; {SL}:439 tab.inactiveForeground)"),
    ),
    "nova-light": (
        ("primary", "#0178D4", "NL1 (DEC-95): Nova dark's blue, today `secondary`"),
        ("secondary", "#004578", "NL1 (DEC-95): today `primary`"),
        ("accent", "#9A5B00", "NL2 (DEC-95): the warm colour of the palette (Nova dark accent is warm)"),
        ("menu-highlight", "#995B00", "NL2: the menu highlight follows the accent #9A5B00 through Textual's lighten(0)"),
    ),
}


_SYNTAX_PREFIX = "syntax-"

# the sourced rows are original rows (DEC-65 Q2): `test_contrast_roles` keeps them out of the Nova-only group B and the pool of
# "original renders it so" colours includes them; the syntax rows are not [ui] variables and the alpha percentages are no colours: both stay in SOURCED_VALUES only
for _name, _rows in SOURCED_VALUES.items():
    ORIGINAL_ROLES[_name].update({variable: expected for variable, expected, _source in _rows if expected.startswith("#") and not variable.startswith(_SYNTAX_PREFIX)})


def _resolved(name: str) -> dict[str, str]:
    theme = _load(name)
    syntax = {f"{_SYNTAX_PREFIX}{key}": value for key, value in theme.syntax.items()}
    return {**theme.ui, **theme_variables(theme), **syntax}


_SOURCED_ROWS = [(theme, variable, expected, source) for theme, rows in SOURCED_VALUES.items() for variable, expected, source in rows]


@pytest.mark.parametrize(("theme_name", "variable", "expected", "source"), _SOURCED_ROWS, ids=[f"{row[0]}-{row[1]}" for row in _SOURCED_ROWS])
def test_theme_takes_the_sourced_design_value(theme_name: str, variable: str, expected: str, source: str) -> None:
    variables = _resolved(theme_name)
    assert variables.get(variable, "").upper() == expected.upper(), f"{theme_name} {variable}: {source}"


_ROLE_SUFFIXES = ("", "-primary", "-success", "-warning", "-error")
_NON_NOVA = ("mc-classic", "breeze-dark", "breeze-classic", "oxygen", "oxygen-dark", "nord", "solarized-dark", "solarized-light")


def test_mc_every_dialog_variant_equals_dfocus() -> None:
    """mc draws one dialog button look: every variant is the unfocused `_default_` button and the `dfocus` cyan one when focused (M4)."""
    variables = _resolved("mc-classic")
    for suffix in _ROLE_SUFFIXES:
        assert variables[f"dialog-button-fill{suffix}"].upper() == "#FCFCFC", suffix
        assert variables[f"dialog-button-edge{suffix}"].upper() == "#FCFCFC", suffix  # edge = fill (DEC-99 R1)
        assert variables[f"dialog-button-focus-fill{suffix}"].upper() == "#1ABC9C", suffix
        assert variables[f"dialog-button-focus-edge{suffix}"].upper() == "#1ABC9C", suffix
        assert variables[f"dialog-button-focus-label{suffix}"].upper() == "#232627", suffix
    for role in ("primary", "success", "warning", "error"):
        assert variables[f"dialog-{role}"].upper() == "#1ABC9C", role


@pytest.mark.parametrize("theme_name", _NON_NOVA)
def test_no_red_cancel_outside_nova(theme_name: str) -> None:
    """Outside the Nova themes the error (Cancel) variant is the plain button, unfocused and focused: no original paints a red Cancel (S6, M4)."""
    variables = _resolved(theme_name)
    for part in ("dialog-button-fill", "dialog-button-label", "dialog-button-edge", "dialog-button-focus-fill", "dialog-button-focus-label", "dialog-button-focus-edge"):
        assert variables[f"{part}-error"].upper() == variables[part].upper(), part
        if theme_name.startswith("breeze") and part in ("dialog-button-fill", "dialog-button-edge") and "dialog-button-default" in _load(theme_name).ui:
            continue  # Breeze tints the default (accepting) button, breezehelper.cpp:700-702 (DEC-99 R3.1); Cancel stays plain
        assert variables[f"{part}-primary"].upper() == variables[part].upper(), part


@pytest.mark.parametrize("theme_name", sorted(load_themes([shipped_themes_dir()]).themes))
def test_unfocused_button_visible(theme_name: str) -> None:
    """An unfocused dialog button differs from the dialog fill by its fill or by its edge (S5).

    Exception: mc-classic. mc draws an unfocused button as plain text on the dialog (default.ini [dialog] _default_
    black;lightgray, DEC-99 R1), so its fill and edge equal the dialog fill.
    """
    if theme_name == "mc-classic":
        variables = _resolved(theme_name)
        assert variables["dialog-button-fill"].upper() == variables["dialog-button-edge"].upper() == "#FCFCFC"
        return
    theme = _load(theme_name)
    variables = _resolved(theme_name)
    dialog = theme.ui.get("dialog", theme.ui["background"]).upper()
    for suffix in ("", "-error"):
        fill, edge = variables[f"dialog-button-fill{suffix}"].upper(), variables[f"dialog-button-edge{suffix}"].upper()
        assert fill != dialog or edge != dialog, f"{theme_name}{suffix}: button {fill} edge {edge} on dialog {dialog}"


def _luminance(colour: str) -> float:
    color = Color.parse(colour)
    channels = [value / 255 for value in (color.r, color.g, color.b)]
    linear = [value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first: str, second: str) -> float:
    light, dark = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def test_solarized_light_focused_button_is_the_more_prominent_state() -> None:
    """The focused dialog button stands out from the dialog fill more than the unfocused one (DEC-99 R4)."""
    theme = _load("solarized-light")
    variables = _resolved("solarized-light")
    dialog = theme.ui.get("dialog", theme.ui["background"])
    focused = _contrast(variables["dialog-button-focus-fill"], dialog)
    unfocused = _contrast(variables["dialog-button-fill"], dialog)
    assert focused > unfocused, f"focused {focused:.2f} must exceed unfocused {unfocused:.2f}"
