"""WCAG 2.x relative luminance and contrast ratio (no Textual)."""

from __future__ import annotations

import math

_LINEAR_CUTOFF = 0.03928


def linear_channel(channel: int) -> float:
    value = channel / 255
    return value / 12.92 if value <= _LINEAR_CUTOFF else ((value + 0.055) / 1.055) ** 2.4


def relative_luminance(r: int, g: int, b: int) -> float:
    """Return the WCAG relative luminance of an 8-bit sRGB colour."""
    return 0.2126 * linear_channel(r) + 0.7152 * linear_channel(g) + 0.0722 * linear_channel(b)


def contrast_ratio(first: tuple[int, int, int], second: tuple[int, int, int]) -> float:
    """Return the WCAG contrast ratio (1.0 to 21.0) between two sRGB colours."""
    a = relative_luminance(*first)
    b = relative_luminance(*second)
    lighter, darker = (a, b) if a >= b else (b, a)
    return (lighter + 0.05) / (darker + 0.05)


def format_ratio(ratio: float) -> str:
    """Format a ratio truncated (not rounded) to two decimals, so 4.50 never shows beside a failure."""
    return f"{math.floor(round(ratio * 100, 9)) / 100:.2f}"  # round first: 1.15 * 100 is 114.99999999999999
