"""Prove that the production terminal renders every row like the frozen reference.

The production ``Terminal.render_line`` (the Strip the compositor paints) is walked over every document row by
scrolling and compared, text and styles, with the frozen reference model fed the same output.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from unittest.mock import patch

import pytest
from pyte.screens import Char
from rich.cells import cell_len
from rich.color import ColorParseError
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.strip import Strip

from nova_navigator.terminal.palette import TerminalPalette
from nova_navigator.terminal.pty_backend import PtyBackend
from nova_navigator.terminal.shell_driver import ZshDriver
from nova_navigator.terminal.terminal import Terminal
from tests._utils import terminal_rendering_reference as reference_module
from tests._utils.terminal_rendering_reference import ReferenceTerminal
from tests._utils.terminal_workloads import fullscreen, plain, sgr, unicode

COLUMNS = 60
LINES = 24
SCROLLBACK = 100
APP_SIZE = (COLUMNS + 2, LINES)  # two cells of scrollbar gutter
CHUNK_SIZE = 4096


class FakePtyBackend(PtyBackend):
    """Test double for PtyBackend that does not fork a process."""

    def open(self, command: str, rows: int, cols: int) -> int | None:
        return None

    def write(self, data: bytes) -> None:
        pass

    def resize(self, rows: int, cols: int) -> None:
        pass

    def resume(self) -> None:
        pass

    def attach_readers(self, loop: asyncio.AbstractEventLoop, recv_queue: asyncio.Queue[list[object]]) -> None:
        pass

    def detach_readers(self) -> None:
        pass

    def teardown(self) -> None:
        pass


class TerminalTestApp(App[None]):
    def __init__(self, terminal: Terminal) -> None:
        super().__init__()
        self._terminal = terminal

    def compose(self) -> ComposeResult:
        yield self._terminal


@dataclass
class Harness:
    """A mounted production terminal plus a reference model that receive the same output."""

    terminal: Terminal
    reference: ReferenceTerminal

    def feed(self, data: str) -> None:
        """Feed ``data`` in chunks to both the production terminal and the reference.

        Adapt this feed path (and ``_mounted_terminal``) if production internals change; do not edit
        ``terminal_rendering_reference.py`` or the comparator.
        """
        for start in range(0, len(data), CHUNK_SIZE):
            chunk = data[start : start + CHUNK_SIZE]
            self.terminal._process_stdout(chunk)
            self.reference.feed(chunk)

    def assert_equivalent(self, case: str) -> None:
        """Assert that every document row renders identically in production and reference."""
        _assert_equivalent(case, _production_strips(self.terminal), _reference_strips(self.reference, self.terminal))


def _themed_char_style(palette: TerminalPalette) -> Callable[[Char], Style]:
    """Return the frozen ``ref_char_style`` with colour names resolved through ``palette``.

    The reference froze the colour table of story 010; story 008 moved colours into the theme, so only the colour
    lookup differs. Attribute handling and span structure stay those of the frozen reference.
    """

    def char_style(char: Char) -> Style:
        try:
            return Style(
                color=palette.resolve(char.fg, background=False),
                bgcolor=palette.resolve(char.bg, background=True),
                bold=char.bold,
                italic=char.italics,
                underline=char.underscore,
                strike=char.strikethrough,
                reverse=char.reverse,
                blink=char.blink,
            )
        except ColorParseError:
            return Style()

    return char_style


@asynccontextmanager
async def _mounted_terminal() -> AsyncIterator[Harness]:
    """Mount a production terminal (60x24 content, 100 scrollback lines) and a matching reference."""
    terminal = Terminal("/bin/sh", backend=FakePtyBackend(), driver=ZshDriver(), scrollback_lines=SCROLLBACK)
    app = TerminalTestApp(terminal)
    async with app.run_test(size=APP_SIZE) as pilot:
        await pilot.pause()
        # Mirrors Terminal.start without a PTY.
        terminal.send_queue = asyncio.Queue()
        terminal._started = True
        await terminal.on_resize(events.Resize(terminal.size, terminal.size))
        try:
            assert (terminal.ncol, terminal.nrow) == (COLUMNS, LINES)
            assert terminal.virtual_size.height == terminal.nrow
            with patch.object(reference_module, "ref_char_style", _themed_char_style(terminal._palette)):
                yield Harness(terminal, ReferenceTerminal(terminal.ncol, terminal.nrow, SCROLLBACK))
        finally:
            terminal.stop()


def _production_strips(terminal: Terminal) -> list[Strip]:
    """Return ``render_line`` output for every document row, scrollback first, by paging through the widget."""
    total = int(terminal.virtual_size.height)
    height = terminal.size.height
    strips: list[Strip] = []
    for page in range(0, total, height):
        target = min(page, total - height)
        terminal.scroll_to(y=target, animate=False, immediate=True, force=True)
        assert int(terminal.scroll_offset.y) == target
        first_new = len(strips) - target
        strips.extend(terminal.render_line(y) for y in range(first_new, height))
    assert len(strips) == total
    return strips


def _reference_strips(reference: ReferenceTerminal, terminal: Terminal) -> list[Strip]:
    """Convert the reference rows with the same Textual/Rich steps the widget applies."""
    console = terminal.app.console
    return [Strip(text.render(console), cell_len(text.plain)).crop_extend(0, terminal.size.width, terminal.rich_style) for text in reference.document_rows()]


def _without_meta(style: Style | None) -> Style | None:
    """Remove meta and links from ``style``; return ``None`` if nothing else is left."""
    if style is None:
        return None
    cleaned = style.clear_meta_and_links()
    # ``clear_meta_and_links`` leaves a style that is equal to, but not flagged as, the null style, so compare.
    return None if cleaned == Style.null() else cleaned


def _normalise(strip: Strip) -> list[Segment]:
    """Drop the per-segment offset meta added by ``apply_offsets`` and merge equal-style neighbours.

    ``apply_offsets`` gives every production segment a ``Style(meta=...)``, even those that had no style. Once the
    meta is removed such a style is empty, which is the same as no style, so it is mapped back to ``None``.
    """
    cleaned = [Segment(s.text, _without_meta(s.style), s.control) for s in strip]
    return list(Strip(cleaned).simplify())


def _describe(segments: Iterable[Segment]) -> str:
    return "\n".join(f"    {s.text!r} {s.style}" for s in segments)


def _assert_equivalent(case: str, production: list[Strip], reference: list[Strip]) -> None:
    assert len(production) == len(reference), f"{case}: production has {len(production)} rows, reference {len(reference)}"
    for index, (prod, ref) in enumerate(zip(production, reference, strict=True)):
        assert prod.cell_length == ref.cell_length, f"{case}: row {index} cell length {prod.cell_length} != reference {ref.cell_length}"
        prod_segments = _normalise(prod)
        ref_segments = _normalise(ref)
        assert prod_segments == ref_segments, (
            f"{case}: row {index} differs (reference is frozen, see tests/_utils/terminal_rendering_reference.py)\n  production:\n{_describe(prod_segments)}\n  reference:\n{_describe(ref_segments)}"
        )


@pytest.mark.asyncio
async def test_comparator_detects_style_difference() -> None:
    async with _mounted_terminal() as harness:
        harness.feed(plain(5))
        production = _production_strips(harness.terminal)
        reference = _reference_strips(harness.reference, harness.terminal)
        _assert_equivalent("self-test baseline", production, reference)

        text = Text("0000000 x", style=Style(color="red"))
        reference[0] = Strip(text.render(harness.terminal.app.console), cell_len(text.plain)).crop_extend(0, harness.terminal.size.width, harness.terminal.rich_style)
        with pytest.raises(AssertionError, match="row 0 differs"):
            _assert_equivalent("self-test", production, reference)


@pytest.mark.asyncio
async def test_comparator_detects_single_cell_style_difference() -> None:
    async with _mounted_terminal() as harness:
        harness.feed(plain(5))
        production = _production_strips(harness.terminal)
        reference = _reference_strips(harness.reference, harness.terminal)
        segments = list(reference[1])
        first = segments[0]
        altered = Segment(first.text[:1], Style(bold=True)), Segment(first.text[1:], first.style)
        reference[1] = Strip([*altered, *segments[1:]])
        with pytest.raises(AssertionError, match="row 1 differs"):
            _assert_equivalent("self-test", production, reference)


def test_comparator_distinguishes_colour_from_no_style() -> None:
    """Mapping an empty style to ``None`` must not hide a real colour on one side and no style on the other."""
    unstyled = [Strip([Segment("x", Style(meta={"offset": (0, 0)}))])]
    coloured = [Strip([Segment("x", Style(color="red"))])]
    _assert_equivalent("null style equals no style", unstyled, [Strip([Segment("x", None)])])
    with pytest.raises(AssertionError, match="row 0 differs"):
        _assert_equivalent("self-test", unstyled, coloured)


@pytest.mark.parametrize(
    ("case", "workload", "expect_scrollback"),
    [
        pytest.param("plain", lambda: plain(400), True, id="plain"),
        pytest.param("sgr", lambda: sgr(300), True, id="sgr"),
        pytest.param("unicode", lambda: unicode(300), True, id="unicode"),
        pytest.param("fullscreen", lambda: fullscreen(10, LINES, COLUMNS), False, id="fullscreen"),
        pytest.param("plain+fullscreen", lambda: plain(150) + fullscreen(10, LINES, COLUMNS), True, id="plain+fullscreen"),
    ],
)
@pytest.mark.asyncio
async def test_workload_rendering_equals_reference(case: str, workload: Callable[[], str], expect_scrollback: bool) -> None:
    async with _mounted_terminal() as harness:
        harness.feed(workload())
        history = len(harness.reference.history)
        assert history == (SCROLLBACK if expect_scrollback else 0)
        assert int(harness.terminal.virtual_size.height) == history + harness.reference.nrow
        if case == "sgr":
            assert any(isinstance(span.style, Style) and span.style.color is not None and span.style.color.name != "default" for text in harness.reference.document_rows() for span in text.spans)
        harness.assert_equivalent(case)


def _targeted_cases() -> list[tuple[str, str, str]]:
    """Return ``(id, prefix, payload)`` triples; ``prefix`` positions the cursor, ``payload`` is written after it."""
    esc = "\x1b"

    def code(*params: int | str) -> str:
        return f"{esc}[{';'.join(str(p) for p in params)}m"

    def run(codes: Iterable[int | str], reset: int | str = 0) -> str:
        return " ".join(f"{code(c)}c{c}{code(reset)}" for c in codes)

    cases: list[tuple[str, str, str]] = []
    # Foreground and background: every code once in a row of its own (bright names include the Style() fallback).
    cases.append(("fg-normal-30-37-39", "", run([*range(30, 38), 39])))
    cases.append(("fg-bright-90-97", "", run(range(90, 98))))
    cases.append(("bg-normal-40-47-49", "", run([*range(40, 48), 49])))
    cases.append(("bg-bright-100-107", "", run(range(100, 108))))
    # Attributes on and off.
    for name, on, off in [("bold", 1, 22), ("italic", 3, 23), ("underscore", 4, 24), ("blink", 5, 25), ("reverse", 7, 27), ("strikethrough", 9, 29)]:
        cases.append((f"attr-{name}-on-off", "", f"{code(on)}ON {code(off)}OFF {code(on)}ON{code(0)} reset"))
    all_on = code(1, 3, 4, 5, 7, 9)
    all_off = code(22, 23, 24, 25, 27, 29)
    cases.append(("attr-all-combined", "", f"{all_on}ALL {code(31, 42)}COLOURED {all_off}OFF {all_on}AGAIN{code(0)} reset"))
    cases.append(("attr-all-reset-0", "", f"{all_on}{code(33, 44)}styled{code(0)} after reset"))
    # Default colours.
    cases.append(("default-no-sgr", "", "plain text without any sgr"))
    cases.append(("default-after-reset", "", f"{code(31, 1)}red{code(0)} default again{code(39, 49)} still default"))
    # 256 colours.
    indexes = (0, 7, 8, 15, 16, 123, 196, 231, 232, 255)
    cases.append(("256-fg", "", " ".join(f"{code(38, 5, n)}f{n}" for n in indexes) + code(0)))
    cases.append(("256-bg", "", " ".join(f"{code(48, 5, n)}b{n}" for n in indexes) + code(0)))
    # Truecolour.
    colours = ((0, 0, 0), (255, 128, 1), (18, 52, 86))
    cases.append(("truecolour-fg", "", " ".join(f"{code(38, 2, *c)}f{c[0]}-{c[1]}-{c[2]}" for c in colours) + code(0)))
    cases.append(("truecolour-bg", "", " ".join(f"{code(48, 2, *c)}b{c[0]}-{c[1]}-{c[2]}" for c in colours) + code(0)))
    cases.append(("truecolour-fg-bg", "", f"{code(38, 2, 255, 128, 1)}{code(48, 2, 18, 52, 86)}both{code(0)}"))
    # Wide characters.
    cases.append(("wide-cjk-mid-row", "", f"ab {code(31)}日本語{code(0)} cd"))
    cases.append(("wide-at-ncol-1", f"{esc}[1;{COLUMNS - 1}H", f"{code(1, 32)}日{code(0)}"))
    cases.append(("wide-at-ncol", f"{esc}[1;{COLUMNS}H", f"{code(1, 32)}日{code(0)}x"))
    cases.append(("wide-emoji", "", f"a😀b {code(34)}😀{code(0)}"))
    cases.append(("wide-combining", "", f"é x{code(35)}é{code(0)}y"))
    # Last column.
    cases.append(("last-col-styled-char", f"{esc}[1;{COLUMNS}H", f"{code(1, 31, 44)}X{code(0)}"))
    cases.append(("last-col-exactly-ncol-then-more", "", "x" * COLUMNS + "more"))
    cases.append(("last-col-style-change", "", "y" * (COLUMNS - 1) + f"{code(31)}A{code(1, 42)}B{code(0)}C"))
    return cases


@pytest.mark.parametrize(("prefix", "payload"), [pytest.param(p, d, id=i) for i, p, d in _targeted_cases()])
@pytest.mark.asyncio
async def test_targeted_rendering_equals_reference(prefix: str, payload: str) -> None:
    async with _mounted_terminal() as harness:
        harness.feed(prefix + payload)
        harness.assert_equivalent("live")
        assert not harness.reference.history

        harness.feed("\r\n" * LINES)
        assert harness.reference.history, "targeted row did not move into scrollback"
        assert int(harness.terminal.virtual_size.height) == len(harness.reference.history) + harness.reference.nrow
        harness.assert_equivalent("scrollback")
