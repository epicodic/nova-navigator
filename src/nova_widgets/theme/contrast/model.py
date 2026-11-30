"""Data model of the contrast check (no Textual)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

TEXT_MIN = 4.5
DIM_MIN = 3.0
GRAPHIC_MIN = 3.0
DIM_BLEND = 0.66
BG_TONE_MAX = 1.5
"""A swatch within this ratio of its ground is the ground tone itself (e.g. ANSI black on a dark terminal) and is skipped."""


class Kind(Enum):
    """What a colour pair is used for; selects the threshold."""

    TEXT = "TEXT"
    DIM = "DIM"
    GRAPHIC = "GRAPHIC"


def threshold_for(kind: Kind) -> float:
    """Return the minimum contrast ratio for a kind."""
    if kind is Kind.TEXT:
        return TEXT_MIN
    if kind is Kind.DIM:
        return DIM_MIN
    return GRAPHIC_MIN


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

    @property
    def ok(self) -> bool:
        """True when nothing is below its threshold and no pair failed to evaluate."""
        return not self.findings and not self.errors
