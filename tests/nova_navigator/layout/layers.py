"""Character layers of the key views and control states, rendered with the real app for the layout tests.

A layer is the text of every cell and the regions of every widget (see ``tools._layout_layer``); colours are not
part of it. The sample files sit under a fixed path so that path text in the dialogs is the same in every run.
Concurrent test runs share that path, so :func:`locked_sample` serialises them with an ``fcntl`` lock.
"""

from __future__ import annotations

import asyncio
import fcntl
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from textual.pilot import Pilot
from textual.widgets import Collapsible

from nova_navigator.nova_navigator import NovaNavigator
from tests.nova_navigator.themes.svg_cells import Cell, parse_cells
from tools import theme_screenshots as ts
from tools._layout_layer import Layer, make_layer

SIZE = ts.SIZE
SAMPLE_ROOT = Path(tempfile.gettempdir()) / "nn-layout-sample"  # fixed: /tmp unless TMPDIR is set
LOCK_PATH = SAMPLE_ROOT.with_name(SAMPLE_ROOT.name + ".lock")  # kept between runs: deleting a lock file another run waits on races
REFERENCE_THEME = "nova-dark"
# Other themes are compared on this subset (Copy, message box, settings, gear menu). The full matrix took 224.7 s
# for the ten themes, over the three-minute budget; see AD/evidence/act17/timing.txt.
REDUCED_STATE_PREFIXES = ("copy--", "message--", "settings--", "main--menu-")


@dataclass(frozen=True)
class State:
    """One rendered state: a view, then optionally a Collapsible expanded and a widget focused.

    Attributes:
        name: Fixture id of the state, ``<view>--<state>``.
        view: Key of ``tools.theme_screenshots.VIEWS``.
        focus: CSS selector of the widget to focus after the view opens; ``""`` clears the focus; None keeps it.
        expand: CSS selector of a Collapsible to expand before the focus step; None keeps it collapsed.
    """

    name: str
    view: str
    focus: str | None = None
    expand: str | None = None


STATES: tuple[State, ...] = (
    State("main--default", "main"),
    State("main--marked", "marked"),
    State("main--menu-open", "menu"),
    State("main--menu-highlight", "menu-highlight"),
    State("create-dir--focused", "menu-input"),
    State("create-dir--blurred", "input-blurred"),
    State("create-dir--none", "menu-input", focus=""),
    State("message--none", "dialog", focus=""),
    State("message--yes", "dialog", focus="#YES"),
    State("message--no", "dialog", focus="#NO"),
    State("message--error", "error"),
    State("response--default", "response"),
    State("copy--initial", "copy"),
    State("copy--none", "copy", focus=""),
    State("copy--filename-input", "copy", focus="#filename_input"),
    State("copy--follow-links", "copy", focus="#follow_links"),
    State("copy--stable-symlinks", "copy", focus="#stable_symlinks"),
    State("copy--filter-title", "copy", focus="CollapsibleTitle"),
    State("copy--filter-pattern", "copy", focus="#filter_pattern", expand="Collapsible"),
    State("copy--ok", "copy", focus="#OK"),
    State("copy--cancel", "copy", focus="#CANCEL"),
    State("settings--plain", "settings"),
    State("settings--none", "settings", focus=""),
    State("settings--select", "settings", focus="Select"),
    State("settings--checkbox", "settings", focus="Checkbox"),
    State("editor--default", "editor"),
    State("terminal--default", "terminal"),
    State("theme-picker--default", "theme-picker"),
)
STATE_BY_NAME: dict[str, State] = {state.name: state for state in STATES}
assert len(STATE_BY_NAME) == len(STATES), "state names must be unique"


@contextmanager
def locked_sample() -> Iterator[Path]:
    """Hold the lock, build the sample under :data:`SAMPLE_ROOT`, and remove it when the block ends.

    Yields:
        The sample directory, the directory the app starts in.
    """
    with LOCK_PATH.open("w") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            shutil.rmtree(SAMPLE_ROOT, ignore_errors=True)
            yield ts.build_sample(SAMPLE_ROOT)
        finally:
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
    """Renders each (theme, state) once per session and keeps the layer."""

    def __init__(self, sample: Path, config_dir: Path) -> None:
        self._sample = sample
        self._config_dir = config_dir
        self._looks: dict[tuple[str, str], Look] = {}

    def look(self, theme: str, state_name: str) -> Look:
        """Return the layer and cells of *state_name* under *theme*, rendering it on first use."""
        key = (theme, state_name)
        if key not in self._looks:
            state = STATE_BY_NAME[state_name]
            self._looks[key] = asyncio.run(render_look(theme, state, self._sample, self._config_dir))
        return self._looks[key]

    def get(self, theme: str, state_name: str) -> Layer:
        """Return the layer of *state_name* under *theme*, rendering it on first use."""
        return self.look(theme, state_name).layer
