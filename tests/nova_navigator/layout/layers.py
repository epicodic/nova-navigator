"""Character layers of the key views and control states, rendered with the real app for the layout tests.

A layer is the text of every cell and the regions of every widget (see ``tools._layout_layer``); colours are not
part of it. The sample files sit under a fixed path so that path text in the dialogs is the same in every run.
Parallel workers and test runs share that path. Rendering only reads the sample, so they use it at the same time:
:func:`shared_sample` holds a shared ``fcntl`` lock, and the sample is built and removed only while nobody else does.
"""

from __future__ import annotations

import asyncio
import fcntl
import shutil
import tempfile
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from textual.pilot import Pilot
from textual.widgets import Collapsible

from nova_navigator.nova_navigator import NovaNavigator
from tests._utils.shared_results import shared_result
from tests.nova_navigator.layout.settings_pins import SETTINGS_PINS
from tests.nova_navigator.themes.svg_cells import Cell, parse_cells
from tools import theme_screenshots as ts
from tools._layout_layer import Layer, make_layer
from tools._layout_matrix import STATE_BY_NAME, State

SIZE = ts.SIZE
SAMPLE_ROOT = Path(tempfile.gettempdir()) / "nn-layout-sample"  # fixed: /tmp unless TMPDIR is set
# Held shared by every user of the sample. Kept between runs: deleting a lock file that another run waits on races.
LOCK_PATH = SAMPLE_ROOT.with_name(SAMPLE_ROOT.name + ".lock")
REFERENCE_THEME = "nova-dark"
# Other themes are compared on this subset (Copy, message box, settings, gear menu). The full matrix took 224.7 s
# for the ten themes, over the three-minute budget of the layout tests.
REDUCED_STATE_PREFIXES = ("copy--", "message--", "settings--", "main--menu-")


def sentence(*parts: str) -> str:
    """Join *parts* with spaces: a long reason text, written as several lines of at most 120 columns."""
    return " ".join(parts)


# Causes of the allowed differences (one constant per cause).
CAUSE_MENU_THEME_ROW = sentence(
    "the 'Theme...' row of the gear menu: the menu is one row taller (8 -> 9)",
    "and the background rows below it shift",
)
CAUSE_MENU_BEHIND_DIALOG = "gear menu 'Theme...' row behind the dialog (rows 4-9)"
CAUSE_NAME_FIELD_CLASS = sentence(
    "the name input carries the class dialog-field of the themes;",
    "class only, geometry unchanged",
)
CAUSE_NAME_FIELD_INNER = sentence(
    "the unfocused name input draws the inner border of the dialog-field look (rows 17-19)",
    "instead of 732fa39's tall border; the input carries class dialog-field",
)
CAUSE_SETTINGS_SELECTS = sentence(
    "the Select controls of the settings dialog draw the inner border of the dialog-field look",
    "instead of 732fa39's tall border; the 'Theme' row exists, so the box is `height: auto; max-height: 90%`",
    "(27 rows, 6-32, was 60 % = 23 rows) and shows all six rows and OK/Cancel at rest;",
    "every row below the tabs, the tab bar and the buttons shift by the taller box",
)
CAUSE_FOOTER_KEYS = "the main footer offers F1 Help and F3 View, so its last entries move right and 'Ctrl+B Bookmarks' no longer fits (row 39)"
CAUSE_MENU_HELP_ROW = sentence(
    "the gear menu also has the 'Help' row: the menu is two rows taller than at 732fa39 (8 -> 10)",
    "and the background rows below it shift",
)
SETTINGS_STATES = ("settings--plain", "settings--none", "settings--select", "settings--checkbox")
COPY_STATES = (
    "copy--initial",
    "copy--none",
    "copy--filename-input",
    "copy--follow-links",
    "copy--stable-symlinks",
    "copy--filter-title",
    "copy--ok",
    "copy--cancel",
)


@dataclass(frozen=True)
class Pinned:
    """The exact difference of a fixture from its golden fixture.

    Attributes:
        rows: Numbers of the rows of the screen that differ.
        removed: Region lines (``Region.line()``, or the focused line) only the golden fixture has.
        added: Region lines only the actual layer has.
    """

    rows: tuple[int, ...]
    removed: tuple[str, ...]
    added: tuple[str, ...]


_MENU_ROWS = (4, 5, 6, 7, 8, 9, 10)
_MENU_REMOVED = ("Menu id=- classes=- x=0 y=1 w=27 h=8",) * 2
_MENU_ADDED = ("Menu id=- classes=- x=0 y=1 w=27 h=10",) * 2
FOOTER_ROW = 39
# The states that differ from 732fa39 in the footer only.
FOOTER_STATES = ("main--default", "main--marked", "response--default", "terminal--default")
_NAME_INPUT = "Input id=name_input classes=-valid{} x=37 y=17 w=46 h=3"
_NAME_REMOVED = (_NAME_INPUT.format(""),)
_NAME_ADDED = (_NAME_INPUT.format(" dialog-field"),)

# Nova dark differs from the golden fixtures of 732fa39 (test_layout_golden.py) only in these fixtures, each for a
# feature added since (or a Textual version change, none so far: base and head both pin textual 8.2.8). A fixture
# listed here must still differ from its golden fixture, and in exactly the rows and region lines pinned in
# PINNED_DIFFERENCES: the test fails when it stops differing and when it differs anywhere else.
ALLOWED_DIFFERENCES: dict[str, str] = {
    **dict.fromkeys(FOOTER_STATES, CAUSE_FOOTER_KEYS),
    "main--menu-open": f"{CAUSE_MENU_THEME_ROW}; {CAUSE_MENU_HELP_ROW}; {CAUSE_FOOTER_KEYS}",
    "main--menu-highlight": f"{CAUSE_MENU_THEME_ROW}; {CAUSE_MENU_HELP_ROW}; {CAUSE_FOOTER_KEYS}",
    "create-dir--focused": f"{CAUSE_MENU_BEHIND_DIALOG}; {CAUSE_MENU_HELP_ROW}; {CAUSE_NAME_FIELD_CLASS}",
    "create-dir--none": f"{CAUSE_MENU_BEHIND_DIALOG}; {CAUSE_MENU_HELP_ROW}; {CAUSE_NAME_FIELD_INNER}",
    "create-dir--blurred": CAUSE_NAME_FIELD_INNER,
    **dict.fromkeys(SETTINGS_STATES, CAUSE_SETTINGS_SELECTS),
}

PINNED_DIFFERENCES: dict[str, Pinned] = {
    **dict.fromkeys(FOOTER_STATES, Pinned((FOOTER_ROW,), (), ())),
    "main--menu-open": Pinned((*_MENU_ROWS, FOOTER_ROW), _MENU_REMOVED, _MENU_ADDED),
    "main--menu-highlight": Pinned((*_MENU_ROWS, FOOTER_ROW), _MENU_REMOVED, _MENU_ADDED),
    "create-dir--focused": Pinned(_MENU_ROWS, _NAME_REMOVED * 2, _NAME_ADDED * 2),
    "create-dir--none": Pinned((*_MENU_ROWS, 17, 18, 19), _NAME_REMOVED, _NAME_ADDED),
    "create-dir--blurred": Pinned((17, 18, 19), _NAME_REMOVED, _NAME_ADDED),
    **{state: Pinned(*pin) for state, pin in SETTINGS_PINS.items()},
}

# Fixtures with a difference no feature explains. Each is an xfail(strict=True) case: it stays out of
# ALLOWED_DIFFERENCES, and it turns into a failure once the difference is gone, so the marker is removed then.
OTHER_REGRESSIONS: dict[str, str] = {}


def difference(golden: str, actual: str) -> Pinned:
    """Return the exact difference between two dumped layers (see :func:`tools._layout_layer.dump`).

    Args:
        golden: The fixture text of the golden layer.
        actual: The fixture text of the layer under test.

    Returns:
        The differing row numbers and the region lines that only one of the two has.
    """
    want, got = golden.splitlines(), actual.splitlines()
    split = want.index("# regions")
    if got.index("# regions") != split:
        return Pinned((-1,), (), ())  # different row counts: no pin can match
    rows = tuple(index - 1 for index in range(1, split) if want[index] != got[index])
    removed = Counter(want[split + 1 :]) - Counter(got[split + 1 :])
    added = Counter(got[split + 1 :]) - Counter(want[split + 1 :])
    return Pinned(rows, tuple(sorted(removed.elements())), tuple(sorted(added.elements())))


@contextmanager
def _setup_lock() -> Iterator[None]:
    """Serialise joining and leaving the sample; held only for that, never during a render."""
    with LOCK_PATH.with_name(LOCK_PATH.name + ".setup").open("w") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield


def _try_exclusive(descriptor: int) -> bool:
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def _join(descriptor: int) -> None:
    """Take the shared lock on a complete sample under :data:`SAMPLE_ROOT`; the first user builds it."""
    ready = SAMPLE_ROOT / "ready"
    while True:
        with _setup_lock():
            if _try_exclusive(descriptor):
                shutil.rmtree(SAMPLE_ROOT, ignore_errors=True)  # a killed run may have left one behind
                ts.build_sample(SAMPLE_ROOT)
                ready.touch()
            fcntl.flock(descriptor, fcntl.LOCK_SH)  # waits only for ``tools.layout_dump``, one state at most
            if ready.exists():  # the dump removes the sample, also between the two locks above
                return
            fcntl.flock(descriptor, fcntl.LOCK_UN)


@contextmanager
def shared_sample() -> Iterator[Path]:
    """Use the sample under :data:`SAMPLE_ROOT` together with other users; the last one to leave removes it.

    Yields:
        The sample directory, the directory the app starts in.
    """
    with LOCK_PATH.open("w") as lock:
        _join(lock.fileno())
        try:
            yield SAMPLE_ROOT / "sample"
        finally:
            with _setup_lock():
                if _try_exclusive(lock.fileno()):
                    shutil.rmtree(SAMPLE_ROOT, ignore_errors=True)


async def _apply(state: State, app: NovaNavigator, pilot: Pilot[None]) -> None:
    screen = app.screen
    if state.expand is not None:
        screen.query_one(state.expand, Collapsible).collapsed = False
        await pilot.pause()
    if state.focus is None:
        return
    if state.focus == "":
        screen.set_focus(None)
    else:
        screen.query_one(state.focus).focus()
    await pilot.pause()


@dataclass(frozen=True)
class Look:
    """A rendered state: its character layer and the painted cells (character, text colour, fill colour)."""

    layer: Layer
    cells: dict[tuple[int, int], Cell]


async def render_look(theme: str, state: State, sample: Path, config_dir: Path) -> Look:
    """Render *state* with *theme* and return its character layer and its cells."""

    async def apply(app: NovaNavigator, pilot: Pilot[None]) -> None:
        await _apply(state, app, pilot)

    def inspect(app: NovaNavigator, svg: str) -> Look:
        return Look(make_layer(svg, app.screen, SIZE[1], SIZE[0]), parse_cells(svg))

    return await ts.render_session(theme, state.view, sample, config_dir, inspect, after_view=apply)


async def render_layer(theme: str, state: State, sample: Path, config_dir: Path) -> Layer:
    """Render *state* with *theme* and return its character layer."""
    return (await render_look(theme, state, sample, config_dir)).layer


class LayerStore:
    """Renders each (theme, state) once per test run and keeps the layer; the xdist workers share the renders."""

    def __init__(self, sample: Path, config_dir: Path, renders: Path) -> None:
        self._renders = renders
        self._sample = sample
        self._config_dir = config_dir
        self._looks: dict[tuple[str, str], Look] = {}

    def look(self, theme: str, state_name: str) -> Look:
        """Return the layer and cells of *state_name* under *theme*, rendering it on first use."""
        key = (theme, state_name)
        if key not in self._looks:
            state = STATE_BY_NAME[state_name]

            def render() -> Look:
                return asyncio.run(render_look(theme, state, self._sample, self._config_dir))

            self._looks[key] = shared_result(self._renders, f"{theme}--{state_name}", render)
        return self._looks[key]

    def get(self, theme: str, state_name: str) -> Layer:
        """Return the layer of *state_name* under *theme*, rendering it on first use."""
        return self.look(theme, state_name).layer
