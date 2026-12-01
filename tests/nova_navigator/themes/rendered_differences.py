"""The remaining differences between a rendered theme and its reference, with the cause of each (DEC-69.3).

``DIFFERENCES[theme][role] = (rendered colour, cause)``. ``test_rendered_roles`` pins each rendered colour, so a
difference can neither grow nor vanish unnoticed; ``evidence/act15-compare/index.md`` lists the same rows. No import
from ``src``.
"""

from __future__ import annotations

_HINT_BAR = (
    "mechanism: the main footer is the HintBar, which draws every label in `$foreground` and every key as bold reverse video "
    "of it; `footer-key` and `on-footer-key` colour only Textual's `Footer` (the dialog footer), and no key sets a label colour"
)
_GRADIENT = "named gap (DEC-65 Q5, DEC-68.5): the original draws a gradient hole, no flat colour; the derived default (accent) is kept"
_GRADIENT_TEXT = "consequence of the gradient gap: the original keeps the WindowText colour on its gradient, the text on the derived accent fill is chosen for contrast on that fill"

DIFFERENCES: dict[str, dict[str, tuple[str, str]]] = {
    "mc-classic": {
        "foot-t": ("#FCFCFC", _HINT_BAR),
        "foot-k": ("#1ABC9C", _HINT_BAR),
        "foot-k-bg": ("#FCFCFC", _HINT_BAR),
    },
    "nord": {
        "sel": ("#4C566A", "analogy, port has no marked-row role (DEC-65 Q4): nord3 kept; the nearest port role, list.inactiveSelectionBackground #434C5E, is already the blurred cursor"),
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
}
