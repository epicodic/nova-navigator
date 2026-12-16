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
        "btn-f": ("#3AA7DD", "ACT16 task 3: the focused fill is the focus glow; task 3 keeps the Button fill #DFDCD9 on focus and draws the glow as the ring"),
        "btn-f-t": ("#000000", "ACT16 task 3: the focused label is black; task 3 keeps on-dialog-button #221F1E on focus"),
        "btn-n": ("#CF9392", "ACT16 task 3: the unfocused button takes the variant's muted fill; task 3 sets dialog-button to Button #DFDCD9"),
        "btn-n-t": ("#7E0101", "ACT16 task 3: the unfocused label is the variant's error text; task 3 sets on-dialog-button to ButtonText #221F1E"),
        "btn-n-e": ("#CF9392", "ACT16 task 3: the frame is drawn in the variant edge; task 3 sets dialog-edge to the fill (the bevel and shadow are a named gap)"),
    },
    "oxygen-dark": {
        "bar-a": ("#F69F52", _GRADIENT),
        "bar-a-t": ("#000000", _GRADIENT_TEXT),
        "menu-hl": ("#F0D5C2", _GRADIENT),
        "menu-hl-t": ("#000000", _GRADIENT_TEXT),
        "btn-f": ("#F69F52", "ACT16 task 3: the focused fill is the variant's focus colour; task 3 keeps the Button fill #393532 on focus and draws the glow as the ring"),
        "btn-f-t": ("#000000", "ACT16 task 3: the focused label is black; task 3 keeps on-dialog-button #FFEAE1 on focus"),
        "btn-n": ("#531A19", "ACT16 task 3: the unfocused button takes the variant's muted fill; task 3 sets dialog-button to Button #393532"),
        "btn-n-t": ("#D45858", "ACT16 task 3: the unfocused label is the variant's error text; task 3 sets on-dialog-button to ButtonText #FFEAE1"),
        "btn-n-e": ("#531A19", "ACT16 task 3: the frame is drawn in the variant edge; task 3 sets dialog-edge to the fill (the bevel and shadow are a named gap)"),
    },
    "mc-classic": {
        "btn-n": ("#4D7CB7", "ACT16 task 2: the unfocused button takes the variant's muted fill; task 2 sets dialog-button to the original's light fill #FCFCFC"),
        "btn-n-t": ("#D57C73", "ACT16 task 2: the unfocused label is the variant's error text; task 2 sets on-dialog-button to black #232627"),
        "btn-n-e": ("#232627", "ACT16 task 2: the frame is drawn in dialog-edge #232627; the original has no frame, task 2 sets dialog-edge to the fill"),
    },
    "breeze-dark": {
        "btn-f": ("#3DAEE9", "ACT16 task 3: the focused fill is the Highlight; task 3 keeps the Button fill #292C30 on focus, the focus is the ring"),
        "btn-f-t": ("#000000", "ACT16 task 3: the focused label is black; task 3 sets on-dialog-button to ButtonText #FCFCFC on focus"),
        "btn-n": ("#572C33", "ACT16 task 3: the unfocused button takes the variant's muted fill; task 3 sets dialog-button to Button #292C30"),
        "btn-n-t": ("#E6838D", "ACT16 task 3: the unfocused label is the variant's error text; task 3 sets on-dialog-button to ButtonText #FCFCFC"),
        "btn-n-e": ("#572C33", "ACT16 task 3: the frame is drawn in the variant edge; task 3 sets dialog-edge to the computed outline #535659 (breezehelper.cpp:705-706)"),
    },
    "breeze-classic": {
        "btn-f": ("#3DAEE9", "ACT16 task 3: the focused fill is the Highlight; task 3 keeps the Button fill #EFF0F1 on focus, the focus is the ring"),
        "btn-n": ("#E8BCC1", "ACT16 task 3: the unfocused button takes the variant's muted fill; task 3 sets dialog-button to Button #EFF0F1"),
        "btn-n-t": ("#8F2C36", "ACT16 task 3: the unfocused label is the variant's error text; task 3 sets on-dialog-button to ButtonText #232627"),
        "btn-n-e": ("#E8BCC1", "ACT16 task 3: the frame is drawn in the variant edge; task 3 sets dialog-edge to the computed outline #C6C8C9"),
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
