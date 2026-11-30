"""State distinguishability: a state fill (highlight, cursor, focus, hover) must differ from the fill it replaces.

Metric: WCAG luminance ratio and CIEDE2000 delta E (inline, no dependency) of state fill versus base fill; a pair passes
when EITHER metric clears its tier threshold, or the original look marks the state with a frame colour that clears
``FRAME_MIN`` against the base fill.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum

from nova_widgets.theme.contrast.model import Layer
from nova_widgets.theme.contrast.resolve import effective_background, evaluate, resolve_variables
from nova_widgets.theme.model import ResolvedTheme
from nova_widgets.theme.wcag import contrast_ratio

_LINEAR_CUTOFF = 0.04045
_HALF_TURN = 180.0
_FULL_TURN = 360.0


class Tier(Enum):
    """How strong the state must look."""

    ACTIVE = "ACTIVE"  # the thing the user is on: menu highlight, cursor, focused control, selection
    WEAK = "WEAK"  # secondary: hover, blurred/inactive selection, field fill against its ground


RATIO_MIN = {Tier.ACTIVE: 1.20, Tier.WEAK: 1.10}
DELTA_E_MIN = {Tier.ACTIVE: 15.0, Tier.WEAK: 2.5}
FRAME_MIN = 3.0


@dataclass(frozen=True)
class StatePair:
    """A state fill and the fill it sits on or replaces, optionally with the frame colour that also marks the state."""

    id: str
    element: str
    state: tuple[Layer, ...]
    base: tuple[Layer, ...]
    tier: Tier
    source: str
    frame: str = ""


@dataclass(frozen=True)
class StateFinding:
    """A state pair that fails both metrics (and the frame, if any)."""

    theme: str
    pair_id: str
    element: str
    tier: Tier
    ratio: float
    delta_e: float
    state_hex: str
    base_hex: str
    source: str


def _linear(value: float) -> float:
    value /= 255
    return value / 12.92 if value <= _LINEAR_CUTOFF else ((value + 0.055) / 1.055) ** 2.4


def _lab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    r, g, b = (_linear(c) for c in rgb)
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e2000(first: tuple[int, int, int], second: tuple[int, int, int]) -> float:
    """Return CIEDE2000 between two sRGB colours."""
    return delta_e2000_lab(_lab(first), _lab(second))


def delta_e2000_lab(first: tuple[float, float, float], second: tuple[float, float, float]) -> float:
    """Return CIEDE2000 between two CIELAB colours (L, a, b)."""
    l1, a1, b1 = first
    l2, a2, b2 = second
    cm = (math.hypot(a1, b1) + math.hypot(a2, b2)) / 2
    g = 0.5 * (1 - math.sqrt(cm**7 / (cm**7 + 25**7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1, h2 = math.degrees(math.atan2(b1, a1p)) % 360, math.degrees(math.atan2(b2, a2p)) % 360
    dl, dc = l2 - l1, c2p - c1p
    dh = 0.0
    if c1p * c2p:
        dh = h2 - h1
        dh = dh - _FULL_TURN if dh > _HALF_TURN else dh + _FULL_TURN if dh < -_HALF_TURN else dh
    dhh = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dh / 2))
    lm, cmp_ = (l1 + l2) / 2, (c1p + c2p) / 2
    if not c1p * c2p:
        hm = h1 + h2
    elif abs(h1 - h2) <= _HALF_TURN:
        hm = (h1 + h2) / 2
    else:
        hm = (h1 + h2 + _FULL_TURN) / 2 if h1 + h2 < _FULL_TURN else (h1 + h2 - _FULL_TURN) / 2
    t = (
        1 - 0.17 * math.cos(math.radians(hm - 30)) + 0.24 * math.cos(math.radians(2 * hm))
        + 0.32 * math.cos(math.radians(3 * hm + 6)) - 0.20 * math.cos(math.radians(4 * hm - 63))
    )  # fmt: skip
    sl = 1 + 0.015 * (lm - 50) ** 2 / math.sqrt(20 + (lm - 50) ** 2)
    sc, sh = 1 + 0.045 * cmp_, 1 + 0.015 * cmp_ * t
    rt = -2 * math.sqrt(cmp_**7 / (cmp_**7 + 25**7)) * math.sin(math.radians(60 * math.exp(-(((hm - 275) / 25) ** 2))))
    return math.sqrt((dl / sl) ** 2 + (dc / sc) ** 2 + (dhh / sh) ** 2 + rt * (dc / sc) * (dhh / sh))


def state_ok(ratio: float, delta_e: float, tier: Tier, frame_ratio: float | None = None) -> bool:
    """Return True when either metric clears the tier threshold or the frame clears ``FRAME_MIN``."""
    if frame_ratio is not None and frame_ratio >= FRAME_MIN:
        return True
    return ratio >= RATIO_MIN[tier] or delta_e >= DELTA_E_MIN[tier]


def check_states(theme: ResolvedTheme, pairs: Iterable[StatePair]) -> tuple[list[StateFinding], list[str]]:
    """Check every state pair of a theme; returns (findings, errors)."""
    variables: Mapping[str, str] = resolve_variables(theme)
    findings: list[StateFinding] = []
    errors: list[str] = []
    for pair in pairs:
        try:
            state = effective_background(pair.state, variables)
            base = effective_background(pair.base, variables)
            frame_ratio = None
            if pair.frame:
                frame = evaluate(pair.frame, base, variables)
                frame_ratio = contrast_ratio(frame.rgb, base.rgb)
        except (KeyError, ValueError) as error:
            errors.append(f"{pair.id}: {error!r}")
            continue
        ratio = contrast_ratio(state.rgb, base.rgb)
        delta = delta_e2000(state.rgb, base.rgb)
        if not state_ok(ratio, delta, pair.tier, frame_ratio):
            findings.append(StateFinding(theme.name, pair.id, pair.element, pair.tier, ratio, delta, state.hex, base.hex, pair.source))
    return findings, errors
