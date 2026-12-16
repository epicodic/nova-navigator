"""Character layer of a rendered view: the glyph of every cell and the regions of the widgets.

The layer has no colours. Two views with equal layers draw the same characters at the same cells, and the widgets
have the same positions and sizes. ``tools.layout_dump`` writes the layer of the base commit as golden text, and the
layout tests compare the current layer with it, so both use this one extractor. It imports neither ``tests`` nor
``nova_widgets.theme``, because it must run at ``732fa39``, which has neither.
"""

from __future__ import annotations

import html
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from textual.screen import Screen
from textual.widget import Widget

DOUBLE_WIDTH = 2  # cells taken by an East Asian wide or fullwidth character
CELL_WIDTH = 12.2  # Textual's SVG export: width of one character cell in SVG units
LINE_HEIGHT = 24.4  # height of one line in SVG units
TEXT_BASELINE_Y = 20.0  # y of the text of line 0; each following line adds LINE_HEIGHT
_TEXT = re.compile(
    r'<text class="terminal-\d+-r\d+" x="([\d.]+)" y="([\d.]+)"'  # the class, then the position of the run
    r' textLength="[\d.]+" clip-path[^>]*>([^<]*)</text>',
)
# Widgets that change from one frame to the next without being part of the view's layout.
IGNORED_KINDS = frozenset({"ScrollBar", "ScrollBarCorner", "Tooltip", "Toast", "LoadingIndicator"})


@dataclass(frozen=True)
class Region:
    """One widget: its class name, id, classes and its visible rectangle on the screen (in cells)."""

    kind: str
    widget_id: str
    classes: str
    x: int
    y: int
    width: int
    height: int

    def line(self) -> str:
        """Return the one-line text form used in the golden fixtures."""
        widget_id = self.widget_id or "-"
        classes = self.classes or "-"
        return f"{self.kind} id={widget_id} classes={classes} x={self.x} y={self.y} w={self.width} h={self.height}"


@dataclass(frozen=True)
class Layer:
    """The character layer of one screen: its rows, the regions of its widgets, and the focused widget."""

    rows: tuple[str, ...]
    regions: tuple[Region, ...]
    focused: Region | None


def parse_chars(svg: str) -> dict[tuple[int, int], str]:
    """Return ``{(line, column): character}`` for every cell that the SVG draws a character in.

    Cells without a character are missing from the result. A wide character takes two cells; the second holds
    no character.

    Args:
        svg: The SVG text that Textual's ``export_screenshot`` returned.

    Returns:
        The characters by cell position.
    """
    chars: dict[tuple[int, int], str] = {}
    for x, y, text in _TEXT.findall(svg):
        line = round((float(y) - TEXT_BASELINE_Y) / LINE_HEIGHT)
        column = round(float(x) / CELL_WIDTH)
        for char in html.unescape(text).replace("\xa0", " "):
            width = DOUBLE_WIDTH if unicodedata.east_asian_width(char) in ("W", "F") else 1
            chars[(line, column)] = char
            if width == DOUBLE_WIDTH:
                chars[(line, column + 1)] = ""
            column += width
    return chars


def rows_from_svg(svg: str, height: int, width: int) -> tuple[str, ...]:
    """Return the *height* rows of the screen as text, with trailing spaces removed.

    Args:
        svg: The SVG text of the screen.
        height: Number of lines of the screen.
        width: Number of columns of the screen.

    Returns:
        One string per line.
    """
    chars = parse_chars(svg)
    return tuple("".join(chars.get((line, column), " ") for column in range(width)).rstrip() for line in range(height))


def _region(widget: Widget) -> Region:
    box = widget.region
    return Region(
        kind=type(widget).__name__,
        widget_id=widget.id or "",
        classes=" ".join(sorted(widget.classes)),
        x=box.x,
        y=box.y,
        width=box.width,
        height=box.height,
    )


def collect_regions(screen: Screen[Any]) -> tuple[tuple[Region, ...], Region | None]:
    """Return the regions of the displayed widgets of *screen*, sorted, and the region of its focused widget.

    Args:
        screen: The active screen of a running app.

    Returns:
        ``(regions, focused)``; ``focused`` is None when nothing has the focus.
    """
    widgets = [widget for widget in screen.walk_children(with_self=False) if isinstance(widget, Widget)]
    shown = [widget for widget in widgets if widget.display and type(widget).__name__ not in IGNORED_KINDS]
    regions = [_region(widget) for widget in shown]
    regions.sort(key=lambda r: (r.y, r.x, r.kind, r.widget_id, r.classes, r.width, r.height))
    focused = screen.focused
    return tuple(regions), (_region(focused) if focused is not None else None)


def make_layer(svg: str, screen: Screen[Any], height: int, width: int) -> Layer:
    """Build the layer of a running screen from its SVG export and its live widgets.

    Args:
        svg: The SVG text of *screen*, exported at the same moment.
        screen: The active screen of the running app.
        height: Number of lines of the screen.
        width: Number of columns of the screen.

    Returns:
        The character layer.
    """
    regions, focused = collect_regions(screen)
    return Layer(rows=rows_from_svg(svg, height, width), regions=regions, focused=focused)


def dump(layer: Layer) -> str:
    """Return the text fixture of *layer*: the rows, then the regions, then the focused widget.

    Args:
        layer: The layer to write.

    Returns:
        The fixture text, ending with a newline.
    """
    lines = ["# rows"]
    lines.extend(f"{index:02d}|{row}" for index, row in enumerate(layer.rows))
    lines.append("# regions")
    lines.extend(region.line() for region in layer.regions)
    lines.append("# focused")
    lines.append(layer.focused.line() if layer.focused is not None else "none")
    return "\n".join(lines) + "\n"


def describe_difference(expected: Layer, actual: Layer, limit: int = 6) -> list[str]:
    """Return the first differing rows and regions of *actual* against *expected*, for a failure message.

    Args:
        expected: The reference layer.
        actual: The layer under test.
        limit: Maximum number of lines to return per kind of difference.

    Returns:
        Human-readable lines; empty when the layers are equal.
    """
    found: list[str] = []
    for index, (want, got) in enumerate(_zip_longest(expected.rows, actual.rows, "")):
        if want != got:
            found.append(f"row {index:02d}: expected {want!r}")
            found.append(f"row {index:02d}:   actual {got!r}")
            if len(found) >= limit * 2:
                break
    want_regions = [r.line() for r in expected.regions]
    got_regions = [r.line() for r in actual.regions]
    for want, got in _zip_longest(want_regions, got_regions, "<missing>"):
        if want != got:
            found.append(f"region expected: {want}")
            found.append(f"region   actual: {got}")
            if len(found) >= limit * 4:
                break
    expected_focus = expected.focused.line() if expected.focused is not None else "none"
    actual_focus = actual.focused.line() if actual.focused is not None else "none"
    if expected_focus != actual_focus:
        found.append(f"focused expected: {expected_focus}")
        found.append(f"focused   actual: {actual_focus}")
    return found


def _zip_longest(first: Iterable[str], second: Iterable[str], fill: str) -> list[tuple[str, str]]:
    left = list(first)
    right = list(second)
    size = max(len(left), len(right))
    return [(left[i] if i < len(left) else fill, right[i] if i < len(right) else fill) for i in range(size)]
