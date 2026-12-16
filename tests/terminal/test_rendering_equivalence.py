"""Prove that the production terminal renders every row like the frozen reference.

The production ``Terminal.render_line`` (the Strip the compositor paints) is walked over every document row by
scrolling and compared, text and styles, with the frozen reference model fed the same output.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass

import pytest
from rich.cells import cell_len
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.strip import Strip

from nova_navigator.terminal.pty_backend import PtyBackend
from nova_navigator.terminal.shell_driver import ZshDriver
from nova_navigator.terminal.terminal import Terminal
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
        """Feed ``data`` in chunks to both the production terminal and the reference."""
        for start in range(0, len(data), CHUNK_SIZE):
            chunk = data[start : start + CHUNK_SIZE]
            self.terminal._process_stdout(chunk)
            self.reference.feed(chunk)

    def assert_equivalent(self, case: str) -> None:
        """Assert that every document row renders identically in production and reference."""
        _assert_equivalent(case, _production_strips(self.terminal), _reference_strips(self.reference, self.terminal))


@asynccontextmanager
async def _mounted_terminal() -> AsyncIterator[Harness]:
    """Mount a production terminal (60x24 content, 100 scrollback lines) and a matching reference."""
    terminal = Terminal("/bin/sh", backend=FakePtyBackend(), driver=ZshDriver(), scrollback_lines=SCROLLBACK)
    app = TerminalTestApp(terminal)
    async with app.run_test(size=APP_SIZE) as pilot:
        await pilot.pause()
        terminal.send_queue = asyncio.Queue()
        terminal._started = True
        await terminal.on_resize(events.Resize(terminal.size, terminal.size))
        assert (terminal.ncol, terminal.nrow) == (COLUMNS, LINES)
        assert terminal.virtual_size.height == terminal.nrow
        yield Harness(terminal, ReferenceTerminal(terminal.ncol, terminal.nrow, SCROLLBACK))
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


def _normalise(strip: Strip) -> list[Segment]:
    """Drop the per-segment offset meta added by ``apply_offsets`` and merge equal-style neighbours."""
    cleaned = [Segment(s.text, s.style.clear_meta_and_links() if s.style else None, s.control) for s in strip]
    return list(Strip(cleaned).simplify())


def _describe(segments: Iterable[Segment]) -> str:
    return "\n".join(f"    {s.text!r} {s.style}" for s in segments)


def _assert_equivalent(case: str, production: list[Strip], reference: list[Strip]) -> None:
    assert len(production) == len(reference), f"{case}: production has {len(production)} rows, reference {len(reference)}"
    for index, (prod, ref) in enumerate(zip(production, reference, strict=True)):
        assert prod.cell_length == ref.cell_length, f"{case}: row {index} cell length {prod.cell_length} != reference {ref.cell_length}"
        prod_segments = _normalise(prod)
        ref_segments = _normalise(ref)
        assert prod_segments == ref_segments, f"{case}: row {index} differs\n  production:\n{_describe(prod_segments)}\n  reference:\n{_describe(ref_segments)}"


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


@pytest.mark.parametrize(
    ("case", "workload", "expect_scrollback"),
    [
        ("plain", lambda: plain(400), True),
        ("sgr", lambda: sgr(300), True),
        ("unicode", lambda: unicode(300), True),
        ("fullscreen", lambda: fullscreen(10, LINES, COLUMNS), False),
        ("plain+fullscreen", lambda: plain(150) + fullscreen(10, LINES, COLUMNS), True),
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
