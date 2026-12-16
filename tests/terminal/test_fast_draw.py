"""Differential tests for ``TerminalPyteScreen.draw`` against the reference ``draw`` and against pyte itself.

Three screens are fed the same stream, chunk by chunk, and compared after every chunk:

* ``F``, a ``TerminalPyteScreen``: the subject.
* ``R``, a ``TerminalPyteScreen`` subclass whose ``draw`` is the A4 line plus ``pyte.Screen.draw``: no fast path.
* ``P``, a plain ``pyte.Screen``.

``F`` must equal ``R`` in every observable field, ``dirty`` and the scroll-off history included, and must equal ``P``
in everything except ``dirty`` and the history (``P`` has neither the A4 mark nor the scroll-off callback).
"""

from __future__ import annotations

import importlib.metadata
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, TypeVar

import pyte
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pyte import charsets as cs
from pyte import modes as mo
from pyte.screens import Char

from nova_navigator.terminal.terminal import TerminalPyteScreen
from tests._utils.terminal_workloads import fullscreen, plain, sgr, unicode

ESC = "\x1b"
_T = TypeVar("_T")
_ASCII_RUN = re.compile(r"[\x20-\x7e]+")


class _ReferenceScreen(TerminalPyteScreen):
    """``TerminalPyteScreen`` with the pre-fast-path ``draw``: the A4 line plus pyte's own ``Screen.draw``."""

    def draw(self, data: str) -> None:
        if self.cursor.x == 0 and self.cursor.y > 0:
            self.dirty.add(self.cursor.y - 1)
        pyte.Screen.draw(self, data)


class _Rng:
    """Tiny seeded generator (64-bit LCG), so that the tests are reproducible without ``random``."""

    def __init__(self, seed: int | str) -> None:
        self._state = (sum(ord(c) * 31**i for i, c in enumerate(seed)) if isinstance(seed, str) else seed) + 1

    def _next(self) -> int:
        self._state = (self._state * 6364136223846793005 + 1442695040888963407) % (1 << 64)
        return self._state >> 33

    def randint(self, low: int, high: int) -> int:
        return low + self._next() % (high - low + 1)

    def random(self) -> float:
        return self._next() / (1 << 31)

    def choice(self, items: Sequence[_T]) -> _T:
        return items[self._next() % len(items)]


@dataclass
class _Rig:
    """One screen, its stream, and the recorded scroll-off history."""

    screen: pyte.Screen
    stream: pyte.Stream
    history: list[dict[int, Char]] = field(default_factory=list)


def _make(cls: type[pyte.Screen], columns: int, lines: int) -> _Rig:
    rig = _Rig(pyte.Screen(1, 1), pyte.Stream(pyte.Screen(1, 1)))
    if issubclass(cls, TerminalPyteScreen):
        screen: pyte.Screen = cls(columns, lines, on_scroll_off=lambda row: rig.history.append(dict(row)))
    else:
        screen = cls(columns, lines)
    rig.screen = screen
    rig.stream = pyte.Stream(screen)
    return rig


def _cursor_state(cursor: Any) -> tuple[Any, ...]:
    return (cursor.x, cursor.y, cursor.attrs, cursor.hidden)


def _state(rig: _Rig, *, with_dirty: bool) -> dict[str, Any]:
    s = rig.screen
    state: dict[str, Any] = {
        "buffer": {y: dict(row) for y, row in s.buffer.items()},
        "cursor": _cursor_state(s.cursor),
        "mode": set(s.mode),
        "margins": s.margins,
        "charset": s.charset,
        "g0": id(s.g0_charset),
        "g1": id(s.g1_charset),
        "tabstops": set(s.tabstops),
        "savepoints": [(_cursor_state(sp.cursor), id(sp.g0_charset), id(sp.g1_charset), *sp[3:]) for sp in s.savepoints],
        "default_char": s.default_char,
        "size": (s.columns, s.lines),
    }
    if with_dirty:
        state["dirty"] = set(s.dirty)
        state["history"] = rig.history
    return state


def _assert_same(f: _Rig, r: _Rig, p: _Rig | None) -> None:
    assert _state(f, with_dirty=True) == _state(r, with_dirty=True), "F differs from R"
    if p is not None:
        assert _state(f, with_dirty=False) == _state(p, with_dirty=False), "F differs from P"


def _feed_all(f: _Rig, r: _Rig, p: _Rig | None, chunks: Iterable[str]) -> None:
    """Feed every chunk to all screens, compare after each chunk, then clear ``dirty`` as the rebuild would."""
    rigs = [f, r] if p is None else [f, r, p]
    for chunk in chunks:
        for rig in rigs:
            rig.stream.feed(chunk)
        _assert_same(f, r, p)
        for rig in rigs:
            rig.screen.dirty.clear()


def _rigs(columns: int, lines: int, *, with_pyte: bool = True) -> tuple[_Rig, _Rig, _Rig | None]:
    p = _make(pyte.Screen, columns, lines) if with_pyte else None
    return _make(TerminalPyteScreen, columns, lines), _make(_ReferenceScreen, columns, lines), p


def _split(text: str, rng: _Rng, max_chunk: int) -> list[str]:
    chunks = []
    i = 0
    while i < len(text):
        n = rng.randint(1, max_chunk)
        chunks.append(text[i : i + n])
        i += n
    return chunks


# --- edge cases -------------------------------------------------------------------------------------------------

# An op is ("f", text) to feed stream text, ("m", name, *args) to call a screen method on every screen, or
# ("r", lines, columns) to resize F and R only (P is then left out of the comparison).
Op = tuple[Any, ...]


def _feed(text: str) -> Op:
    return ("f", text)


_MANY_COLORS = "".join(f"{ESC}[38;5;{i % 80}mX" for i in range(160))

_EDGE_CASES: dict[str, tuple[int, int, list[Op]]] = {
    "run_ends_at_last_column_then_draw_then_cr": (10, 6, [_feed("a" * 10), _feed("b"), _feed("\r"), _feed("c")]),
    "run_of_3_columns_plus_1": (10, 6, [_feed("x" * 31)]),
    "run_of_3_columns_plus_1_one_call": (10, 6, [_feed("0123456789" * 3 + "z")]),
    "wrap_at_bottom_no_margins": (10, 6, [_feed("\n" * 5), _feed("y" * 25)]),
    "wrap_at_bottom_of_region": (10, 12, [_feed(f"{ESC}[5;10r{ESC}[10;1H"), _feed("z" * 25)]),
    "wrap_at_bottom_of_region_from_top": (10, 12, [_feed(f"{ESC}[1;4r{ESC}[4;1H"), _feed("z" * 25)]),
    "wrap_below_region": (10, 12, [_feed(f"{ESC}[1;3r{ESC}[8;1H"), _feed("q" * 35)]),
    "wrap_above_region": (10, 12, [_feed(f"{ESC}[6;8r{ESC}[2;1H"), _feed("q" * 35)]),
    "wrap_with_lnm": (10, 6, [_feed(f"{ESC}[20h"), _feed("w" * 25)]),
    "sgr_changes_between_runs": (
        20,
        6,
        [_feed(f"{ESC}[1;31mab{ESC}[38;2;1;2;3mcd{ESC}[7mef{ESC}[0mgh" * 3)],
    ),
    "attrs_memo_past_64_entries": (20, 6, [_feed(_MANY_COLORS), _feed(_MANY_COLORS)]),
    "wide_character_after_ascii": (10, 6, [_feed("ab中")]),
    "wide_character_at_last_column": (10, 6, [_feed("a" * 9 + "中cd")]),
    "wide_characters_wrapping": (10, 6, [_feed("中" * 12)]),
    "combining_at_column_0_on_lower_row": (10, 6, [_feed("x\r\né")]),
    "combining_alone_at_column_0": (10, 6, [_feed("x" * 10 + "\r\ń")]),
    "zwj_in_run": (10, 6, [_feed("ab‍cd")]),
    "c0_control_in_run": (10, 6, [_feed("ab\x01cd")]),
    "c1_control_in_run": (10, 6, [_feed("ab\x9ccd")]),
    "basic_controls": (10, 6, [_feed("ab\r\ncd\bef\tgh" + ESC + "Mij")]),
    "irm_insert_mode": (10, 6, [_feed("abc\r"), _feed(f"{ESC}[4hXY"), _feed(f"{ESC}[4lZ")]),
    "decawm_off_with_overflow": (
        10,
        6,
        [_feed(f"{ESC}[?7l" + "a" * 25), _feed(f"{ESC}[?7h" + "b" * 25)],
    ),
    "decscnm_changes_default_char": (10, 6, [_feed(f"{ESC}[?5h"), _feed("abc" * 5)]),
    "vt100_charset_g0": (
        10,
        6,
        [("m", "define_charset", "0", "("), _feed("abc`~"), ("m", "define_charset", "B", "("), _feed("abc`~")],
    ),
    "shift_out_with_default_g1": (10, 6, [("m", "shift_out"), _feed("abc`~" * 3), ("m", "shift_in"), _feed("abc")]),
    "savepoints": (10, 6, [_feed(f"ab{ESC}7cd{ESC}8ef"), _feed(f"{ESC}7" + "g" * 25 + f"{ESC}8hi")]),
    "reset": (10, 6, [_feed(f"abc{ESC}cdef" + "g" * 25)]),
    "erase_display": (10, 6, [_feed(f"abc{ESC}[2J" + "d" * 25 + f"{ESC}[3Jef")]),
    "cursor_hidden": (10, 6, [_feed(f"{ESC}[?25l" + "abc" * 5)]),
    "cursor_move_to_last_column": (10, 6, [_feed(f"{ESC}[3;10Hxyz"), _feed(f"{ESC}[3;11Hxyz")]),
    "resize_fewer_columns_cursor_beyond": (10, 6, [_feed("a" * 10), ("r", None, 5), _feed("xyz"), _feed("w" * 12)]),
    "resize_fewer_columns_cursor_inside": (10, 6, [_feed("abc"), ("r", None, 5), _feed("x" * 12)]),
    "resize_fewer_lines": (10, 6, [_feed("1\r\n2\r\n3\r\n4\r\n5\r\n6"), ("r", 3, None), _feed("x" * 25)]),
}


@pytest.mark.parametrize("case", sorted(_EDGE_CASES))
def test_edge_case_matches_reference_and_pyte(case: str) -> None:
    columns, lines, ops = _EDGE_CASES[case]
    resizes = any(op[0] == "r" for op in ops)
    f, r, p = _rigs(columns, lines, with_pyte=not resizes)
    rigs = [f, r] if p is None else [f, r, p]
    for op in ops:
        if op[0] == "f":
            _feed_all(f, r, p, [op[1]])
        elif op[0] == "m":
            for rig in rigs:
                getattr(rig.screen, op[1])(*op[2:])
            _assert_same(f, r, p)
        else:
            for rig in (f, r):
                rig.screen.resize(op[1], op[2])
            _assert_same(f, r, p)
    # A final draw after everything, to expose latent differences in the resulting state.
    _feed_all(f, r, p, ["tail" * 7])


@pytest.mark.parametrize("case", sorted(_EDGE_CASES))
def test_edge_case_fed_one_character_at_a_time(case: str) -> None:
    columns, lines, ops = _EDGE_CASES[case]
    if any(op[0] != "f" for op in ops):
        pytest.skip("needs direct method calls")
    f, r, p = _rigs(columns, lines)
    _feed_all(f, r, p, "".join(op[1] for op in ops))


# --- random sequences ---------------------------------------------------------------------------------------------

_SIZES = ((10, 4), (20, 6), (80, 24))


def _tokens(columns: int) -> list[str]:
    return [
        ESC + "[1;31m",
        ESC + "[38;2;1;2;3m",
        ESC + "[7m",
        ESC + "[0m",
        ESC + "[4h",
        ESC + "[4l",
        ESC + "[20h",
        ESC + "[20l",
        ESC + "[?7l",
        ESC + "[?7h",
        ESC + "[?5h",
        ESC + "[?5l",
        ESC + "[2;4r",
        ESC + "[r",
        ESC + "7",
        ESC + "8",
        ESC + "M",
        ESC + "c",
        ESC + "[2J",
        ESC + "[3J",
        ESC + "[K",
        ESC + "[1;1H",
        f"{ESC}[2;{columns}H",
        f"{ESC}[3;{columns + 1}H",
        "\r",
        "\n",
        "\r\n",
        "\b",
        "\t",
        "\x01",
        "\x9c",
        "中",
        "é",
        "́",
        "a‍b",
        "😀",
    ]


def _random_text(rng: _Rng, columns: int, tokens: int) -> str:
    specials = _tokens(columns)
    parts = []
    for _ in range(tokens):
        if rng.random() < 0.55:
            n = rng.choice((1, 2, 3, columns - 1, columns, columns + 1, 2 * columns, 3 * columns + 1))
            parts.append("".join(rng.choice("abcxyz 0123456789~!") for _ in range(n)))
        else:
            parts.append(rng.choice(specials))
    return "".join(parts)


@st.composite
def _scenario(draw: st.DrawFn) -> tuple[int, int, list[str]]:
    columns, lines = draw(st.sampled_from(_SIZES))
    specials = _tokens(columns)
    word = st.text(alphabet=st.characters(min_codepoint=0x20, max_codepoint=0x7E), min_size=1, max_size=3 * columns)
    tokens = draw(st.lists(st.one_of(word, st.sampled_from(specials)), min_size=1, max_size=40))
    text = "".join(tokens)
    sizes = draw(st.lists(st.integers(min_value=1, max_value=3 * columns), min_size=1, max_size=20))
    chunks: list[str] = []
    i = 0
    k = 0
    while i < len(text):
        n = sizes[k % len(sizes)]
        chunks.append(text[i : i + n])
        i += n
        k += 1
    return columns, lines, chunks


@settings(derandomize=True, max_examples=400, deadline=None)
@given(_scenario())
def test_random_token_sequences_match_reference_and_pyte(scenario: tuple[int, int, list[str]]) -> None:
    columns, lines, chunks = scenario
    f, r, p = _rigs(columns, lines)
    _feed_all(f, r, p, chunks)


@pytest.mark.parametrize("seed", range(50))
def test_seeded_long_sequences_match_reference_and_pyte(seed: int) -> None:
    rng = _Rng(seed)
    columns, lines = _SIZES[seed % len(_SIZES)]
    text = _random_text(rng, columns, 2000)
    f, r, p = _rigs(columns, lines)
    _feed_all(f, r, p, _split(text, rng, 4 * columns))


# --- workloads --------------------------------------------------------------------------------------------------

_WORKLOAD_COLUMNS = 118
_WORKLOAD_LINES = 40
_WORKLOADS: dict[str, Callable[[], str]] = {
    "plain": lambda: plain(150),
    "sgr": lambda: sgr(150),
    "fullscreen": lambda: fullscreen(6, _WORKLOAD_LINES, _WORKLOAD_COLUMNS),
    "unicode": lambda: unicode(150),
}


def _fixed_chunks(text: str, size: int) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)]


@pytest.mark.parametrize("name", sorted(_WORKLOADS))
def test_workload_in_4096_character_chunks(name: str) -> None:
    f, r, p = _rigs(_WORKLOAD_COLUMNS, _WORKLOAD_LINES)
    _feed_all(f, r, p, _fixed_chunks(_WORKLOADS[name](), 4096))
    assert f.history or name == "fullscreen"


@pytest.mark.parametrize("name", sorted(_WORKLOADS))
def test_workload_in_random_chunks(name: str) -> None:
    rng = _Rng(name)
    f, r, p = _rigs(_WORKLOAD_COLUMNS, _WORKLOAD_LINES)
    _feed_all(f, r, p, _split(_WORKLOADS[name](), rng, 700))


# --- sensitivity of the comparator ----------------------------------------------------------------------------------


class _CorrectFastScreen(TerminalPyteScreen):
    """A straightforward fast path, written per the design, used as the positive control for the comparator.

    The three hooks (``_make_cell``, ``_wrap``, ``_finish_row``) are where the defective subclasses deviate.
    """

    def _eligible_prefix(self, data: str) -> int:
        cursor = self.cursor
        if (
            mo.DECAWM not in self.mode
            or mo.IRM in self.mode
            or (self.g1_charset if self.charset else self.g0_charset) is not cs.LAT1_MAP
            or not (0 <= cursor.x <= self.columns and 0 <= cursor.y < self.lines)
        ):
            return 0
        match = _ASCII_RUN.match(data)
        return match.end() if match else 0

    def _make_cell(self, char: str) -> Char:
        return self.cursor.attrs._replace(data=char)

    def _wrap(self) -> None:
        self.dirty.add(self.cursor.y)
        self.carriage_return()
        self.linefeed()

    def _finish_row(self) -> None:
        self.dirty.add(self.cursor.y)

    def draw(self, data: str) -> None:
        if self.cursor.x == 0 and self.cursor.y > 0:
            self.dirty.add(self.cursor.y - 1)
        n = self._eligible_prefix(data)
        if n == 0:
            pyte.Screen.draw(self, data)
            return
        cursor = self.cursor
        for char in data[:n]:
            if cursor.x == self.columns:
                self._wrap()
            self.buffer[cursor.y][cursor.x] = self._make_cell(char)
            cursor.x += 1
        if n == len(data):
            self._finish_row()
        else:
            pyte.Screen.draw(self, data[n:])


class _NoFinalDirtyScreen(_CorrectFastScreen):
    def _finish_row(self) -> None:
        pass


class _WrapWithoutLinefeedScreen(_CorrectFastScreen):
    def _wrap(self) -> None:
        self.dirty.add(self.cursor.y)
        self.cursor.x = 0
        self.cursor.y = min(self.cursor.y + 1, self.lines - 1)


class _CellWithoutAttrsScreen(_CorrectFastScreen):
    def _make_cell(self, char: str) -> Char:
        return Char(char)


_SENSITIVITY_TEXT: Sequence[str] = (
    "plain text " * 3,
    f"{ESC}[1;31mred bold {ESC}[0m" + "x" * 25,
    "\r\n" * 5 + "scrolling " * 6,
    f"{ESC}[2;1H",
    "no wrap",
)


def _run_sensitivity(cls: type[TerminalPyteScreen]) -> None:
    f = _make(cls, 10, 4)
    r = _make(_ReferenceScreen, 10, 4)
    p = _make(pyte.Screen, 10, 4)
    _feed_all(f, r, p, _SENSITIVITY_TEXT)


def test_comparator_accepts_a_correct_fast_path() -> None:
    _run_sensitivity(_CorrectFastScreen)


@pytest.mark.parametrize(
    "defective",
    [_NoFinalDirtyScreen, _WrapWithoutLinefeedScreen, _CellWithoutAttrsScreen],
    ids=lambda cls: cls.__name__,
)
def test_comparator_rejects_a_defective_fast_path(defective: type[TerminalPyteScreen]) -> None:
    with pytest.raises(AssertionError):
        _run_sensitivity(defective)


# --- engagement and upgrade guards -------------------------------------------------------------------------------


def _count_pyte_draws(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Wrap ``pyte.Screen.draw`` and return the list that records every ``data`` it receives."""
    calls: list[str] = []
    original = pyte.Screen.draw

    def counting(self: pyte.Screen, data: str) -> None:
        calls.append(data)
        original(self, data)

    monkeypatch.setattr(pyte.Screen, "draw", counting)
    return calls


def _screen(columns: int = 10, lines: int = 4) -> TerminalPyteScreen:
    return TerminalPyteScreen(columns, lines)


def test_ascii_run_does_not_reach_pyte_draw(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _count_pyte_draws(monkeypatch)
    _screen().draw("hello world, this wraps")
    assert calls == []


def test_ascii_prefix_is_drawn_fast_and_rest_is_delegated(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _count_pyte_draws(monkeypatch)
    _screen().draw("ab中cd")
    assert calls == ["中cd"]


def test_non_ascii_run_is_delegated_whole(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _count_pyte_draws(monkeypatch)
    _screen().draw("\x01ab")
    assert calls == ["\x01ab"]


def test_irm_delegates_whole_run(monkeypatch: pytest.MonkeyPatch) -> None:
    screen = _screen()
    screen.set_mode(mo.IRM)
    calls = _count_pyte_draws(monkeypatch)
    screen.draw("abc")
    assert calls == ["abc"]


def test_decawm_off_delegates_whole_run(monkeypatch: pytest.MonkeyPatch) -> None:
    screen = _screen()
    screen.reset_mode(mo.DECAWM)
    calls = _count_pyte_draws(monkeypatch)
    screen.draw("abc")
    assert calls == ["abc"]


def test_vt100_charset_delegates_whole_run(monkeypatch: pytest.MonkeyPatch) -> None:
    screen = _screen()
    screen.define_charset("0", "(")
    calls = _count_pyte_draws(monkeypatch)
    screen.draw("abc")
    assert calls == ["abc"]


def test_cursor_beyond_columns_delegates_whole_run(monkeypatch: pytest.MonkeyPatch) -> None:
    screen = _screen(10, 4)
    screen.cursor.x = 12
    calls = _count_pyte_draws(monkeypatch)
    screen.draw("abc")
    assert calls == ["abc"]


def test_pyte_version_pinned() -> None:
    assert importlib.metadata.version("pyte") == "0.8.2", "re-check the fast draw path, see docs/terminal.md"


def test_ascii_printable_is_width_one() -> None:
    for code in range(0x20, 0x7F):
        assert pyte.screens.wcwidth(chr(code)) == 1, hex(code)
