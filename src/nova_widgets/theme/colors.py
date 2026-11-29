"""Color parsing for theme files."""

from textual.color import Color, ColorParseError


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
