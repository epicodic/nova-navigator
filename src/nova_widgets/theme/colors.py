"""Color and percentage parsing for theme files."""

import math

from textual.color import Color, ColorParseError

_PERCENT_MAX = 100


class ColorError(ValueError):
    """A theme color value could not be accepted."""


def parse_color(value: object) -> str:
    """Normalise a theme color to uppercase ``#RRGGBB``.

    Raises:
        ColorError: for non-strings, unparsable text, ANSI/auto colors and colors with alpha.
    """
    if not isinstance(value, str):
        raise ColorError(f"expected a color string, got {type(value).__name__} {value!r}")
    try:
        color = Color.parse(value)
    except ColorParseError as exc:
        raise ColorError(f"cannot parse color {value!r}") from exc
    if color.ansi is not None or color.auto:
        raise ColorError(f"ANSI or automatic color {value!r} is not allowed")
    if color.a < 1:
        raise ColorError(f"color {value!r} must not have an alpha channel")
    return color.hex.upper()


def parse_percent(value: object) -> str:
    """Normalise a theme percentage (an integer or float from 0 to 100) to its shortest decimal text, e.g. ``"5"`` or ``"2.5"``.

    Raises:
        ColorError: for booleans, strings and other non-numbers, and for numbers outside 0..100.
    """
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ColorError(f"expected a percentage from 0 to 100 as a number, got {type(value).__name__} {value!r}")
    if math.isnan(value) or not 0 <= value <= _PERCENT_MAX:
        raise ColorError(f"percentage {value!r} must be a number from 0 to 100")
    return f"{value:.6f}".rstrip("0").rstrip(".")
