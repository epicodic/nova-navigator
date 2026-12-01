"""mc-classic and the KDE themes resolve the role values their originals give (ACT15, DEC-58, DEC-65).

Each row is a role whose reference value is known: the resolved variable (``theme_variables`` plus the ``[ui]`` keys)
must equal it. The source of a row is the comment; rows the original does not give (gradients, glows) are not here.
"""

from __future__ import annotations

import pytest

from nova_widgets.theme import load_themes, shipped_themes_dir, theme_variables
from nova_widgets.theme.model import ResolvedTheme

ORIGINAL_ROLES: dict[str, dict[str, str]] = {
    # default.ini [core]/[menu]/[dialog]/[error]/[buttonbar]/[filehighlight] in the Konsole Breeze palette (evidence/originals/mc-classic.md)
    "mc-classic": {
        "surface": "#1D99F3",  # [core] _default_ lightgray;blue
        "foreground": "#FCFCFC",
        "cursor": "#1ABC9C",  # [core] selected black;cyan
        "on-cursor": "#232627",
        "cursor-blurred": "#1D99F3",  # not drawn in the unfocused panel: the row keeps the panel ground
        "list-cursor-blurred": "#1ABC9C",  # a listbox always draws its cursor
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
        "on-input": "#232627",
        "footer-key-background": "#232627",  # [buttonbar] hotkey white;black
        "footer-key-foreground": "#FCFCFC",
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
    # Oxygen.colors, kcolorscheme.cpp, liboxygen (evidence/act15/oxygen-menu.md; menu highlight, frame and active title are gradients: derived default, a named gap)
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
}


def _load(name: str) -> ResolvedTheme:
    return load_themes([shipped_themes_dir()]).themes[name]


@pytest.mark.parametrize("theme_name", sorted(ORIGINAL_ROLES))
def test_theme_reproduces_the_reference_roles(theme_name: str) -> None:
    theme = _load(theme_name)
    variables = {**theme.ui, **theme_variables(theme)}
    wrong = {name: (variables.get(name), expected) for name, expected in ORIGINAL_ROLES[theme_name].items() if variables.get(name, "").upper() != expected}
    assert wrong == {}
