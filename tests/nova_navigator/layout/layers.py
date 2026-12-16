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
from tools._layout_matrix import STATE_BY_NAME, State

SIZE = ts.SIZE
SAMPLE_ROOT = Path(tempfile.gettempdir()) / "nn-layout-sample"  # fixed: /tmp unless TMPDIR is set
LOCK_PATH = SAMPLE_ROOT.with_name(SAMPLE_ROOT.name + ".lock")  # kept between runs: deleting a lock file another run waits on races
REFERENCE_THEME = "nova-dark"
# Other themes are compared on this subset (Copy, message box, settings, gear menu). The full matrix took 224.7 s
# for the ten themes, over the three-minute budget; see AD/evidence/act17/timing.txt.
REDUCED_STATE_PREFIXES = ("copy--", "message--", "settings--", "main--menu-")

# Nova dark differs from the golden fixtures of 732fa39 (test_layout_golden.py) only in these fixtures, each for a
# story 008 feature (or a Textual version change, none so far: base and head both pin textual 8.2.8). The value is the
# cause. A fixture listed here must still differ from its golden fixture; the test fails when it stops differing.
# Coarse by design: a listed fixture is not compared line by line, so its cause must cover every difference in it.
ALLOWED_DIFFERENCES: dict[str, str] = {
    "main--menu-open": ("story 008 e1276e3 adds the 'Theme...' row to the gear menu: the menu is one row taller (8 -> 9) and the background rows below it shift"),
    "main--menu-highlight": ("story 008 e1276e3 adds the 'Theme...' row to the gear menu: the menu is one row taller (8 -> 9) and the background rows below it shift"),
    "create-dir--focused": (
        "story 008 e1276e3 gear menu 'Theme...' row behind the dialog (rows 4-9), and the name input carries the class dialog-field (story 008 a056939/3f21a78/46503eb; class only, geometry unchanged)"
    ),
    "create-dir--none": (
        "story 008 e1276e3 gear menu 'Theme...' row behind the dialog (rows 4-9); the unfocused name input draws the "
        "inner border of the dialog-field look (rows 17-19; story 008 a056939/3f21a78/46503eb) instead of 732fa39's "
        "tall border"
    ),
    "create-dir--blurred": (
        "the unfocused name input draws the inner border of the dialog-field look (rows 17-19; story 008 "
        "a056939/3f21a78/46503eb) instead of 732fa39's tall border; the input carries class dialog-field"
    ),
    "copy--initial": ("the destination and filter inputs carry class dialog-field (story 008 46503eb: copy and move dialog fields take the dialog field look); rows and geometry unchanged"),
    "copy--none": ("the destination and filter inputs carry class dialog-field (story 008 46503eb); rows and geometry unchanged"),
    "copy--filename-input": ("the destination and filter inputs carry class dialog-field (story 008 46503eb); rows and geometry unchanged"),
    "copy--follow-links": ("the destination and filter inputs carry class dialog-field (story 008 46503eb); rows and geometry unchanged"),
    "copy--stable-symlinks": ("the destination and filter inputs carry class dialog-field (story 008 46503eb); rows and geometry unchanged"),
    "copy--filter-title": ("the destination and filter inputs carry class dialog-field (story 008 46503eb); rows and geometry unchanged"),
    "copy--ok": ("the destination and filter inputs carry class dialog-field (story 008 46503eb); rows and geometry unchanged"),
    "copy--cancel": ("the destination and filter inputs carry class dialog-field (story 008 46503eb); rows and geometry unchanged"),
}

# Fixtures with a difference no feature explains (listed in AD/evidence/act17/other-regressions.md). Each is an
# xfail(strict=True) case: it stays out of ALLOWED_DIFFERENCES, and it turns into a failure once the difference is
# gone, so the marker is removed then.
OTHER_REGRESSIONS: dict[str, str] = {
    "copy--filter-pattern": "focused filter field draws tall where 732fa39 draws inner; see other-regressions.md #1",
    "settings--plain": "new theme row is laid under the OK/Cancel buttons; see other-regressions.md #2",
    "settings--none": "new theme row is laid under the OK/Cancel buttons; see other-regressions.md #2",
    "settings--select": "new theme row is laid under the OK/Cancel buttons; see other-regressions.md #2",
    "settings--checkbox": "new theme row is laid under the OK/Cancel buttons; see other-regressions.md #2",
}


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
