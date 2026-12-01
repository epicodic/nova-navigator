"""Data model of the contrast check (no Textual)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nova_widgets.theme.contrast.state import StateFinding

TEXT_MIN = 4.5
DIM_MIN = 3.0
GRAPHIC_MIN = 3.0
LABEL_MIN = 2.30
"""Text on a state fill (cursor, focus, hover, menu highlight), pane titles and compare colours.

ACT15 lowered this from 3.0 (C3, C4): the weakest original of the fixture rows is the mc menu label, Konsole white
#FCFCFC on cyan #1ABC9C at 2.348 (the Breeze selection label #FCFCFC on #3DAEE9 measures 2.428), so 2.30 is 2.35
rounded down to 0.05. The shipped mc-classic draws the label in pure white #FFFFFF, which measures 2.41.
Nova dark @732fa39 measures 3.43 (menu label) to 4.47.
"""
FRAME_MIN = 1.45
"""Frames and borders of menus, dialogs and panes (`Kind.FRAME`, ACT15 C1).

The weakest original is the Breeze Classic window frame #C6C8C9 on #EFF0F1 at 1.47 (the Breeze Classic menu body
measures 1.52, Breeze Dark 1.98, mc menu frame #FCFCFC on #1ABC9C 2.35), so 1.45 is 1.47 rounded down to 0.05.
"""
BODY_MIN = 4.10
"""Pane and editor body text on its own ground (`Kind.BODY`, ACT15 C2).

The weakest original is Solarized dark #839496 on the cursor line #073642 at 4.11 (Solarized light #657B83 on
#FDF6E3 measures 4.13), so 4.10 is 4.11 rounded down to 0.05.
"""
MARK_MIN = 2.5
"""Marked rows (bold underlined selection text); Nova dark @732fa39 measures 2.62."""
FAINT_MIN = 2.0
"""Dimmed or muted text on state fills, shortcut columns, and the editor line-number gutter and marker tokens; Nova dark @732fa39 measures 2.34, 2.57, and 2.84 to 3.63 for the gutter and markers."""
SEMANTIC_MIN = 2.4
"""Status colour (error) used as text or edge on a panel; Nova dark @732fa39 measures 2.46 to 2.51."""
INACTIVE_MIN = 1.5
"""Disabled items and scrollbar thumbs; Nova dark @732fa39 measures 1.55 (thumb) and 1.82 (disabled menu item)."""
FIELD_MIN = 1.1
"""Fill-tone field edge against its ground (Input/Button/Select drawn as a fill); Nova dark @732fa39 measures 1.12."""
DIM_BLEND = 0.66
BG_TONE_MAX = 1.5
"""A swatch within this ratio of its ground is the ground tone itself (e.g. ANSI black on a dark terminal) and is skipped."""


class Kind(Enum):
    """What a colour pair is used for; selects the threshold."""

    TEXT = "TEXT"
    DIM = "DIM"
    GRAPHIC = "GRAPHIC"
    LABEL = "LABEL"
    MARK = "MARK"
    FAINT = "FAINT"
    SEMANTIC = "SEMANTIC"
    INACTIVE = "INACTIVE"
    FIELD = "FIELD"
    FRAME = "FRAME"
    BODY = "BODY"


_OTHER_MIN: dict[Kind, float] = {
    Kind.LABEL: LABEL_MIN,
    Kind.FRAME: FRAME_MIN,
    Kind.BODY: BODY_MIN,
    Kind.MARK: MARK_MIN,
    Kind.FAINT: FAINT_MIN,
    Kind.SEMANTIC: SEMANTIC_MIN,
    Kind.INACTIVE: INACTIVE_MIN,
    Kind.FIELD: FIELD_MIN,
}


def threshold_for(kind: Kind) -> float:
    """Return the minimum contrast ratio for a kind."""
    if kind is Kind.TEXT:
        return TEXT_MIN
    if kind is Kind.DIM:
        return DIM_MIN
    return _OTHER_MIN.get(kind, GRAPHIC_MIN)


@dataclass(frozen=True)
class Layer:
    """One background layer, composited over the layers below it in order."""

    expr: str
    tint: bool = False


@dataclass(frozen=True)
class Pair:
    """A declared foreground/background pair of one UI element."""

    id: str
    element: str
    fg: str
    bg: tuple[Layer, ...]
    kind: Kind
    source: str
    covers: tuple[str, ...] = ()
    dim: bool = False
    tag: str = ""
    skip_when: str = ""
    bg_tone: bool = False


@dataclass(frozen=True)
class Finding:
    """A pair below its threshold."""

    theme: str
    pair_id: str
    element: str
    kind: Kind
    threshold: float
    ratio: float
    fg_hex: str
    bg_hex: str
    fg_expr: str
    bg_exprs: tuple[str, ...]
    keys: tuple[str, ...]
    source: str


@dataclass(frozen=True)
class ThemeReport:
    """Result of checking one theme."""

    theme: str
    checked: int
    findings: tuple[Finding, ...]
    errors: tuple[str, ...] = ()
    state_findings: tuple[StateFinding, ...] = ()

    @property
    def ok(self) -> bool:
        """True when no pair or state is below its threshold and nothing failed to evaluate."""
        return not self.findings and not self.errors and not self.state_findings
