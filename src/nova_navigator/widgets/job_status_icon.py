from __future__ import annotations

from enum import Enum, auto
from typing import TYPE_CHECKING

from textual.app import App, ComposeResult
from textual.color import Color
from textual.timer import Timer
from textual.widget import Widget

if TYPE_CHECKING:
    from nova_navigator.dialogs.job_registry import JobRegistry

from nova_navigator.icons import ico_
from nova_navigator.scheduler import Job
from nova_widgets.animated_icon import AnimatedIcon
from nova_widgets.icon import Icon

_RUNNING_INTERVAL: float = 0.15
_FAILED_DIM_MIX: float = 0.6  # share of $background in the dim pulse color
_FAILED_N: int = 12
_FAILED_INTERVAL: float = 0.1


def _theme_color(app: App[object], name: str) -> Color:
    """Parse one color variable of the active theme."""
    return Color.parse(app.get_css_variables()[name])


class _State(Enum):
    IDLE = auto()
    RUNNING = auto()
    FAILED = auto()


class JobStatusIcon(Widget):
    """Menu-bar icon that reflects the current job registry state.

    Polls the registry every 0.5 seconds and drives an AnimatedIcon:
    - IDLE: static idle glyph
    - RUNNING: animated spinner
    - FAILED: static error glyph (persists until failed job is dismissed)
    """

    DEFAULT_CSS = """
    JobStatusIcon {
        width: auto;
        height: 1;
    }
    """

    _registry: JobRegistry
    _action: str
    _current_state: _State | None
    _animated_icon: AnimatedIcon
    _poll_timer: Timer | None

    def __init__(self, registry: JobRegistry, action: str) -> None:
        super().__init__()
        self._registry = registry
        self._action = action
        self._current_state = _State.IDLE
        self._poll_timer = None

    def compose(self) -> ComposeResult:
        self._animated_icon = AnimatedIcon(
            ico_("job-spinner_full", default=Icon.of("●")),
            action=self._action,
        )
        yield self._animated_icon

    def on_mount(self) -> None:
        self._poll_timer = self.set_interval(0.5, self._update)
        self.watch(self.app, "theme", self._on_theme_changed, init=False)

    def _on_theme_changed(self, _theme: str) -> None:
        if self._current_state == _State.FAILED:
            self._current_state = None  # force the next _update to rebuild the frames
            self._update()

    def pulse_colors(self) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
        """Return the (bright, dim) RGB pulse colors of the failed state, from ``$error`` and ``$background``."""
        bright = _theme_color(self.app, "error")
        dim = bright.blend(_theme_color(self.app, "background"), _FAILED_DIM_MIX)
        return bright.rgb, dim.rgb

    def _on_unmount(self) -> None:
        if self._poll_timer is not None:
            self._poll_timer.stop()
            self._poll_timer = None

    def _compute_state(self) -> _State:
        finished = self._registry.finished_jobs
        if any(j.state == Job.State.FAILED for j in finished):
            return _State.FAILED
        if self._registry.running_jobs:
            return _State.RUNNING
        return _State.IDLE

    def _update(self) -> None:
        new_state = self._compute_state()
        if new_state == self._current_state:
            return
        self._current_state = new_state
        match new_state:
            case _State.IDLE:
                self._animated_icon.icon_static(ico_("job-spinner_full", default=Icon.of("●")))
            case _State.RUNNING:
                self._animated_icon.icon_animate(
                    ico_("job-spinner", default=Icon.from_glyphs(["○", "◔", "◑", "◕", "●"])),
                    _RUNNING_INTERVAL,
                )
            case _State.FAILED:
                bright, dim = self.pulse_colors()
                self._animated_icon.icon_pulse(
                    ico_("job-error", default=Icon.of("⚠")),
                    bright=bright,
                    dim=dim,
                    n=_FAILED_N,
                    interval=_FAILED_INTERVAL,
                )
