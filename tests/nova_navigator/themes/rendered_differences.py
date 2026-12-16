"""The remaining differences between a rendered theme and its reference, with the cause of each (DEC-69.3).

``DIFFERENCES[theme][role] = (rendered colour, cause)``. ``test_rendered_roles`` pins each rendered colour, so a
difference can neither grow nor vanish unnoticed; ``evidence/act15-compare/index.md`` lists the same rows. No import
from ``src``.
"""

from __future__ import annotations

_GRADIENT = "named gap (DEC-65 Q5, DEC-68.5): the original draws a gradient hole, no flat colour; the derived default (accent) is kept"
_GRADIENT_TEXT = "consequence of the gradient gap: the original keeps the WindowText colour on its gradient, the text on the derived accent fill is chosen for contrast on that fill"

DIFFERENCES: dict[str, dict[str, tuple[str, str]]] = {
    "nord": {
        "sel": ("#4C566A", "analogy, port has no marked-row role (DEC-65 Q4): nord3 kept; the nearest port role, list.inactiveSelectionBackground #434C5E, is already the blurred cursor"),
        "btn-f-e": ("#88C0D0", "ACT16 task 4: the focused frame is drawn in the focus fill; task 4 sets dialog-button-ring to focusBorder #3B4252"),
        "btn-n": ("#59414C", "ACT16 task 4: the unfocused button takes the variant's muted fill; task 4 sets dialog-button to button.background #88C0D0"),
        "btn-n-t": ("#D4969C", "ACT16 task 4: the unfocused label is the variant's error text; task 4 sets on-dialog-button to button.foreground #2E3440"),
        "btn-n-e": ("#59414C", "ACT16 task 4: the frame is drawn in the variant edge; task 4 sets dialog-edge to the fill (no button.border in the port)"),
    },
    "oxygen": {
        "bar-a": ("#3AA7DD", _GRADIENT),
        "bar-a-t": ("#000000", _GRADIENT_TEXT),
        "menu-hl": ("#3AA7DD", _GRADIENT),
        "menu-hl-t": ("#000000", _GRADIENT_TEXT),
    },
    "oxygen-dark": {
        "bar-a": ("#F69F52", _GRADIENT),
        "bar-a-t": ("#000000", _GRADIENT_TEXT),
        "menu-hl": ("#F0D5C2", _GRADIENT),
        "menu-hl-t": ("#000000", _GRADIENT_TEXT),
    },
    "solarized-dark": {
        "btn-f-t": ("#002B36", "ACT16 task 4: the focused label is the variant text #002B36; task 4 sets on-dialog-button to the VS Code default #FFFFFF (DEC-76 Q3)"),
        "btn-n": ("#422D33", "ACT16 task 4: the unfocused button takes the variant's muted fill; task 4 sets dialog-button to button.background #2AA198"),
        "btn-n-t": ("#E77775", "ACT16 task 4: the unfocused label is the variant's error text; task 4 sets on-dialog-button to #FFFFFF (DEC-76 Q3)"),
        "btn-n-e": ("#422D33", "ACT16 task 4: the frame is drawn in the variant edge; task 4 sets dialog-edge to the fill #2AA198 (no button.border in the port)"),
    },
    "solarized-light": {
        "btn-f-e": ("#AB9D57", "ACT16 task 4: the focused frame is drawn in the focus fill; task 4 sets dialog-button-ring to focusBorder #B49471"),
        "btn-f-t": ("#002B36", "ACT16 task 4: the focused label is the variant text #002B36; task 4 sets on-dialog-button to the VS Code default #FFFFFF (DEC-76 Q3)"),
        "btn-n": ("#F3BBAD", "ACT16 task 4: the unfocused button takes the variant's muted fill; task 4 sets dialog-button to button.background #AC9D57"),
        "btn-n-t": ("#91211F", "ACT16 task 4: the unfocused label is the variant's error text; task 4 sets on-dialog-button to #FFFFFF (DEC-76 Q3)"),
        "btn-n-e": ("#F3BBAD", "ACT16 task 4: the frame is drawn in the variant edge; task 4 sets dialog-edge to the fill #AC9D57 (no button.border in the port)"),
    },
}
