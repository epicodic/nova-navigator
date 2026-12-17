"""The remaining differences between a rendered theme and its reference, with the cause of each (DEC-69.3).

``DIFFERENCES[theme][role] = (rendered colour, cause)``. ``test_rendered_roles`` pins each rendered colour, so a
difference can neither grow nor vanish unnoticed; ``evidence/act15-compare/index.md`` lists the same rows. No import
from ``src``.
"""

from __future__ import annotations

_GRADIENT = "named gap (DEC-65 Q5, DEC-68.5): the original draws a gradient hole, no flat colour; the derived default (accent) is kept"
_GRADIENT_TEXT = "consequence of the gradient gap: the original keeps the WindowText colour on its gradient, the text on the derived accent fill is chosen for contrast on that fill"

_FOCUS_FILL = "ACT18 task 2 interim: the focused button is filled with the ring colour (focus by fill, C1); the design's value for this row is set in task 5"
_FOCUS_FILL_TEXT = "ACT18 task 2 interim: the automatic text on the ring colour; the design's text colour is set in task 5 (on-dialog-button-ring)"

DIFFERENCES: dict[str, dict[str, tuple[str, str]]] = {
    "breeze-dark": {"btn-f": ("#3DAEE9", _FOCUS_FILL), "btn-f-t": ("#07161E", _FOCUS_FILL_TEXT)},
    "breeze-classic": {"btn-f": ("#3DAEE9", _FOCUS_FILL), "btn-f-t": ("#07161E", _FOCUS_FILL_TEXT)},
    "solarized-dark": {"btn-f-t": ("#E3F2F1", _FOCUS_FILL_TEXT)},
    "solarized-light": {"btn-f": ("#B49471", _FOCUS_FILL), "btn-f-t": ("#17130E", _FOCUS_FILL_TEXT)},
    "nord": {
        "btn-f": ("#3B4252", _FOCUS_FILL),
        "btn-f-t": ("#E5E6E8", _FOCUS_FILL_TEXT),
        "sel": ("#4C566A", "analogy, port has no marked-row role (DEC-65 Q4): nord3 kept; the nearest port role, list.inactiveSelectionBackground #434C5E, is already the blurred cursor"),
    },
    "oxygen": {
        "btn-f": ("#3AA7DD", _FOCUS_FILL),
        "btn-f-t": ("#07151C", _FOCUS_FILL_TEXT),
        "bar-a": ("#3AA7DD", _GRADIENT),
        "bar-a-t": ("#000000", _GRADIENT_TEXT),
        "menu-hl": ("#3AA7DD", _GRADIENT),
        "menu-hl-t": ("#000000", _GRADIENT_TEXT),
    },
    "oxygen-dark": {
        "btn-f": ("#F0D5C2", _FOCUS_FILL),
        "btn-f-t": ("#1F1B19", _FOCUS_FILL_TEXT),
        "bar-a": ("#F69F52", _GRADIENT),
        "bar-a-t": ("#000000", _GRADIENT_TEXT),
        "menu-hl": ("#F0D5C2", _GRADIENT),
        "menu-hl-t": ("#000000", _GRADIENT_TEXT),
    },
}
