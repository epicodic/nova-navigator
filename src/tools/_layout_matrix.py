"""The view and control-state matrix of the layout tests: which views are rendered, and how each is focused.

The matrix is data only, so ``tools.layout_dump`` (which runs at the base commit) and the tests (which run at the
head) iterate over the same entries. Fixture ids are the state names.
"""

from __future__ import annotations

from dataclasses import dataclass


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
