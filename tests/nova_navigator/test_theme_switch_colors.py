"""Dark→light theme switch: no widget keeps a nova-dark-only color (REQ-8, ADR-1)."""

from __future__ import annotations

import functools
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from rich.cells import cell_len
from rich.color import Color as RichColor
from rich.color import ColorTriplet
from rich.style import Style
from textual.app import App, ComposeResult
from textual.color import Color
from textual.geometry import Region
from textual.pilot import Pilot
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import Static
from textual.widgets._toast import Toast

import nova_navigator.nova_navigator as app_module
from nova_editor.screen import EditorScreen
from nova_editor.widget._text_area import NovaTextArea
from nova_navigator.config import conf_, loader
from nova_navigator.dialogs.response_dialog import ResponseDialog
from nova_navigator.filemanager.compare import DIFFERENT_CLASS, LEFT_ONLY_CLASS, RIGHT_ONLY_CLASS
from nova_navigator.nova_navigator import NovaNavigator
from nova_navigator.scheduler import Job, ResponseRequest
from nova_navigator.scheduler.context import Progress
from nova_navigator.terminal import Terminal
from nova_navigator.themes.contrast_pairs import PAIRS
from nova_navigator.themes.state_pairs import STATE_PAIRS
from nova_navigator.vfs import VPath
from nova_navigator.vfs.filesystems import LocalFilesystem
from nova_navigator.widgets import job_status_icon
from nova_widgets import Response
from nova_widgets.action import Action
from nova_widgets.keybindings_config import KeybindingsConfig
from nova_widgets.keybindings_dialog import KeybindingsDialog, KeyCaptureDialog
from nova_widgets.keymap import KeySequence
from nova_widgets.theme import build_text_area_theme, build_textual_theme
from nova_widgets.theme.contrast import check_theme
from nova_widgets.theme.contrast.model import FIELD_MIN
from nova_widgets.theme.loader import load_themes, shipped_themes_dir
from nova_widgets.theme.model import ResolvedTheme
from tests.nova_navigator.themes.contrast_expected import EXPECTED

_SHIPPED_VARIABLES = {"border-blurred", "error-darken-2", "foreground", "text", "surface-lighten-2", "warning", "accent"}
_NOVA_VARIABLES = {*_SHIPPED_VARIABLES, "ft-executable", "ft-broken-symlink"}
_SHIPPED_THEME_NAMES = {
    "nova-dark",
    "nova-light",
    "mc-classic",
    "nord",
    "solarized-dark",
    "solarized-light",
    "breeze-dark",
    "breeze-classic",
    "oxygen",
    "oxygen-dark",
}
# The contrast check decides the badge colours (pair `keybindings.badge`); a theme whose original draws a low-contrast badge
# is an accepted entry in EXPECTED (DEC-58, DEC-68.1), so the switch test follows that verdict instead of a fixed floor.
# The key capture test still holds the 4.5 floor, which every shipped theme meets there.
_MIN_BADGE_CONTRAST = 4.5
_BADGE_PAIR = "keybindings.badge"
_SHIPPED_THEMES = load_themes([shipped_themes_dir()]).themes
_PROBE_SIZE = (120, 40)
_FROZEN_PULSE_INTERVAL = 3600.0  # seconds; longer than any test, so a pulsing icon never advances its frame

# One screen cell as (foreground, background), each #rrggbb or None when the cell has no truecolor.
type _Cell = tuple[str | None, str | None]
# Every drawn cell of a screen, keyed by (x, y).
type _Grid = dict[tuple[int, int], _Cell]
type _AppFactory = Callable[[str], NovaNavigator]


@pytest.fixture
def make_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_AppFactory]:
    """Build NovaNavigator started in the named theme, on an isolated config directory (same isolation as ACT3)."""
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    monkeypatch.setattr(loader, "_APP_CONFIG_DIR", config_dir)
    monkeypatch.setattr(app_module, "find_orphans", list)
    previous_settings = conf_.settings

    def build(theme: str) -> NovaNavigator:
        # Settings are loaded from the isolated config dir when the app starts, so the saved theme is the start theme.
        (config_dir / "settings.toml").write_text(f'[general]\ntheme = "{theme}"\n', encoding="utf-8")
        return NovaNavigator(config_dir=config_dir)

    yield build
    conf_.settings = previous_settings


def _relative_luminance(color: ColorTriplet) -> float:
    """WCAG relative luminance of an sRGB color."""
    channels = [component / 255 for component in (color.red, color.green, color.blue)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(first: ColorTriplet, second: ColorTriplet) -> float:
    """WCAG contrast ratio between two sRGB colors, from 1.0 (identical) to 21.0 (black on white)."""
    lighter, darker = sorted((_relative_luminance(first), _relative_luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


@functools.cache
def _theme_hexes(name: str) -> frozenset[str]:
    theme: ResolvedTheme = load_themes([shipped_themes_dir()]).themes[name]
    values = [*theme.ui.values(), *theme.filetype.values(), *theme.terminal.values(), *theme.syntax.values()]
    return frozenset(value.lower() for value in values)


def _dark_only_colors() -> set[str]:
    return set(_theme_hexes("nova-dark") - _theme_hexes("nova-light"))


def _hex_or_none(color: RichColor | None) -> str | None:
    """``#rrggbb`` (lower case) of a Rich color, or None when it has no truecolor."""
    if color is None or color.triplet is None:
        return None
    return color.triplet.hex.lower()


def _live_terminal_cells(app: App[None]) -> set[tuple[int, int]]:
    """Cells whose topmost widget is a Terminal (a PTY shell), i.e. cells that show live shell output.

    The shell prompt is drawn by the shell after startup, so the same probe can show a prompt in one render and an
    empty row in the next. Only the cells the terminal itself paints are excluded; a dialog drawn on top of a
    terminal is still compared. A modal screen shows the screens below it through its tint, so the terminals of the
    whole screen stack count, wherever the top screen does not draw anything over them.
    """
    cells: set[tuple[int, int]] = set()
    top = app.screen
    for screen in app.screen_stack:
        for terminal in screen.query(Terminal):
            region = terminal.region
            for y in range(region.y, region.bottom):
                for x in range(region.x, region.right):
                    widget, _ = screen.get_widget_at(x, y)
                    if not any(isinstance(node, Terminal) for node in widget.ancestors_with_self):
                        continue
                    if screen is not top and top.get_widget_at(x, y)[0] is not top:
                        continue
                    cells.add((x, y))
    return cells


def _drawn_cells(app: App[None]) -> _Grid:
    """Foreground and background of every drawn cell of the current screen, keyed by (x, y), live terminal cells included."""
    grid: _Grid = {}
    for y, strip in enumerate(app.screen._compositor.render_strips()):
        x = 0
        for segment in strip:
            style = segment.style
            cell: _Cell = (_hex_or_none(style.color), _hex_or_none(style.bgcolor)) if style else (None, None)
            for char in segment.text:
                width = cell_len(char)
                if width:
                    grid[(x, y)] = cell
                    x += width
    return grid


def _screen_cells(app: App[None]) -> _Grid:
    """Foreground and background of every drawn cell of the current screen, keyed by (x, y).

    Live terminal cells are left out (see ``_live_terminal_cells``) because their text is shell output that differs
    between renders. The consequence is that this file does not check the terminal's own palette.
    """
    grid = _drawn_cells(app)
    for pos in _live_terminal_cells(app):
        grid.pop(pos, None)
    return grid


def _strip_colors(strips: list[Strip]) -> set[str]:
    """Every foreground and background hex color drawn in ``strips``."""
    found: set[str] = set()
    for strip in strips:
        for segment in strip:
            style = segment.style
            if style is None:
                continue
            for color in (style.color, style.bgcolor):
                hex_value = _hex_or_none(color)
                if hex_value is not None:
                    found.add(hex_value)
    return found


def _leaks(before: _Grid, after: _Grid, reference: _Grid, *, probe_name: str) -> list[str]:
    """Cells of the switched screen that do not follow the theme; an empty list means the switch is clean.

    Two rules, both per cell, neither using a global color exclusion:

    * stale: the cell differs from the same probe rendered fresh in nova-light. Any color that a previous nova-dark
      state left behind is caught here, even when that color happens to be one nova-light also uses elsewhere.
    * unchanged: the cell is identical before and after the switch and draws a nova-dark-only color. Nothing redrew
      it, so the color did not follow the theme. A fresh render cannot catch this case because a hard-coded color
      is also drawn by nova-light's fresh render.
    """
    dark_only = _dark_only_colors()
    findings: list[str] = []
    for pos in sorted(after, key=lambda p: (p[1], p[0])):
        cell = after[pos]
        if cell != reference.get(pos):
            findings.append(f"{probe_name} {pos}: {cell} after the switch, {reference.get(pos)} fresh in nova-light")
        elif before.get(pos) == cell and any(color in dark_only for color in cell if color is not None):
            findings.append(f"{probe_name} {pos}: {cell} is nova-dark-only and unchanged by the switch")
    return findings


async def _switch_findings(app: App[None], pilot: Pilot[None], *, probe_name: str, reference: _Grid) -> list[str]:
    """Switch the app from nova-dark to nova-light and return the leaking cells (see ``_leaks``).

    Assumes the app is on nova-dark with the probe already up. Setting ``app.theme`` is what
    ``NovaNavigator.apply_theme`` does after its availability check, so the same path serves plain apps and the
    navigator.
    """
    await pilot.pause()
    assert app.theme == "nova-dark", f"{probe_name}: the probe must start on nova-dark"
    before = _screen_cells(app)
    app.theme = "nova-light"
    await pilot.pause()
    after = _screen_cells(app)
    assert after != before, f"{probe_name}: nothing changed on switch"
    return _leaks(before, after, reference, probe_name=probe_name)


async def _assert_switch_clean(app: App[None], pilot: Pilot[None], *, probe_name: str, reference: _Grid) -> None:
    findings = await _switch_findings(app, pilot, probe_name=probe_name, reference=reference)
    assert not findings, f"{len(findings)} cell(s) do not follow the switch, first: {findings[:5]}"


async def _fresh_reference[AppT: App[None]](
    factory: Callable[[], AppT],
    setup: Callable[[AppT, Pilot[None]], Awaitable[None]],
    *,
    notifications: bool = False,
) -> _Grid:
    """The probe rendered from scratch in nova-light: the reference every post-switch cell is compared with."""
    app = factory()
    async with app.run_test(size=_PROBE_SIZE, notifications=notifications) as pilot:
        assert app.theme == "nova-light", "the reference must start directly in nova-light"
        await setup(app, pilot)
        await pilot.pause()
        return _screen_cells(app)


async def _settle(_app: App[None], pilot: Pilot[None]) -> None:
    """Setup for a probe that needs no state beyond the app's own mount."""
    await pilot.pause()


async def _check_switch(
    make_app: _AppFactory,
    setup: Callable[[NovaNavigator, Pilot[None]], Awaitable[None]],
    *,
    probe_name: str,
) -> None:
    reference = await _fresh_reference(lambda: make_app("nova-light"), setup)
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        await setup(app, pilot)
        await _assert_switch_clean(app, pilot, probe_name=probe_name, reference=reference)


def _job(state: Job.State, title: str) -> MagicMock:
    job = MagicMock(spec=Job)
    job.title = title
    job.state = state
    job.error = "boom" if state == Job.State.FAILED else None
    job.skipped = ()
    job.progress = Progress(total=10, completed=5, step_total=100, step_completed=50, current_item="file.txt")
    return job


@pytest.mark.asyncio
async def test_main_screen_switch(make_app: _AppFactory) -> None:
    await _check_switch(make_app, _settle, probe_name="main screen")


@pytest.mark.asyncio
async def test_open_menu_switch(make_app: _AppFactory) -> None:
    async def open_menu(app: NovaNavigator, pilot: Pilot[None]) -> None:
        await pilot.pause()
        await pilot.click(app._main_screen.query("MenuBarItem").first())
        await pilot.pause()

    await _check_switch(make_app, open_menu, probe_name="open menu")


def _resolved(name: str) -> ResolvedTheme:
    return load_themes([shipped_themes_dir()]).themes[name]


def _def_keyword_hex(area: NovaTextArea) -> str:
    """Foreground of the rendered character inside the keyword 'def' (the highlighter splits it into segments)."""
    strip = area.render_line(0)
    column = strip.text.index("def") + 1
    offset = 0
    for segment in strip:
        end = offset + len(segment.text)
        if offset <= column < end and segment.style is not None and segment.style.color is not None:
            return segment.style.color.get_truecolor().hex.lower()
        offset = end
    raise AssertionError("no segment covers the keyword 'def'")


def _present(style: Style | None) -> Style:
    assert style is not None
    return style


@pytest.mark.asyncio
async def test_editor_syntax_colors_follow_theme_switch(make_app: _AppFactory, tmp_path: Path) -> None:
    source = tmp_path / "sample.py"
    source.write_text("def f() -> int:\n    return 1\n")

    async def open_editor(app: NovaNavigator, pilot: Pilot[None]) -> None:
        app.push_screen(EditorScreen(source))
        for _ in range(100):  # bounded: the editor mounts within a few event-loop ticks
            if app.screen.query(NovaTextArea):
                break
            await pilot.pause()

    reference = await _fresh_reference(lambda: make_app("nova-light"), open_editor)
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        await pilot.pause()
        await open_editor(app, pilot)
        area = app.screen.query_one(NovaTextArea)
        await _assert_switch_clean(app, pilot, probe_name="editor", reference=reference)
        for name in ("nova-light", "nova-dark"):
            app.theme = name
            await pilot.pause()
            expected = build_text_area_theme(_resolved(name))
            actual = area._theme  # no public accessor for the resolved theme; the test reads the private field
            assert actual.syntax_styles["keyword"].color == expected.syntax_styles["keyword"].color, name
            assert _present(actual.gutter_style).color == _present(expected.gutter_style).color, name
            assert _present(actual.cursor_style).bgcolor == _present(expected.cursor_style).bgcolor, name
            assert _present(actual.selection_style).bgcolor == _present(expected.selection_style).bgcolor, name
            assert _present(actual.base_style).bgcolor == _present(expected.base_style).bgcolor, name
            keyword = _resolved(name).syntax["keyword-flow"].lower()
            rendered = _strip_colors([area.render_line(y) for y in range(area.size.height)])
            assert keyword in rendered, f"{name}: rendered lines keep old colors"
            assert _def_keyword_hex(area) == keyword, f"{name}: 'def' keeps old color"


@pytest.mark.asyncio
async def test_response_dialog_switch(make_app: _AppFactory) -> None:
    async def show_dialog(app: NovaNavigator, pilot: Pilot[None]) -> None:
        request = ResponseRequest(title="Confirm", expected_responses=[Response.YES, Response.NO], message="Are you sure?")
        app.push_screen(ResponseDialog(request))
        await pilot.pause()

    reference = await _fresh_reference(lambda: make_app("nova-light"), show_dialog)
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        await pilot.pause()
        await show_dialog(app, pilot)
        dialog_box = app.screen.query_one("#dialog_box")
        dark_border = dialog_box.styles.border_top[1]
        await _assert_switch_clean(app, pilot, probe_name="response dialog", reference=reference)
        assert dialog_box.styles.border_top[1] != dark_border, "response dialog keeps its nova-dark accent border"
        _assert_dialog_follows_active_theme(app, dialog_box, "response-background", "on-response-background")


def _assert_dialog_follows_active_theme(app: NovaNavigator, dialog_box: Widget, fill: str = "dialog", text: str = "on-dialog") -> None:
    """The dialog box draws its fill and text in the active theme's ``$<fill>`` and ``$<text>``.

    A message box uses ``$dialog`` and ``$on-dialog``; the response dialog is dark red in every theme and uses
    ``$response-background`` and ``$on-response-background`` (732fa39: ``darkred``).
    """
    variables = app.get_css_variables()
    assert dialog_box.styles.background.rgb == Color.parse(variables[fill]).rgb, f"dialog fill is not the theme's ${fill}"
    assert dialog_box.styles.background.a == Color.parse(variables[fill]).a, f"dialog fill alpha is not the theme's ${fill}"
    assert dialog_box.styles.color.rgb == Color.parse(variables[text]).rgb, f"dialog text is not the theme's ${text}"


@pytest.mark.asyncio
@pytest.mark.parametrize("target", ["nova-light", "mc-classic", "nord", "solarized-light"])
async def test_response_dialog_follows_theme(make_app: _AppFactory, target: str) -> None:
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        await pilot.pause()
        app.push_screen(ResponseDialog(ResponseRequest(title="Confirm", expected_responses=[Response.YES, Response.NO], message="Are you sure?")))
        await pilot.pause()
        app.theme = target
        await pilot.pause()
        dialog_box = app.screen.query_one("#dialog_box")
        _assert_dialog_follows_active_theme(app, dialog_box, "response-background", "on-response-background")
        assert dialog_box.styles.background.a == 1.0, "the response dialog fill is opaque in every theme"


@pytest.mark.asyncio
async def test_jobs_dialog_switch(make_app: _AppFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    # The failed-job icon in the menu bar pulses every 0.1 s, so its cells differ between two renders taken at
    # different moments. Stretching the pulse interval freezes it on its first frame for both renders; the icon's
    # colors are still checked through ``pulse_colors`` below. The jobs dialog's 1 s tick redraws identical rows.
    monkeypatch.setattr(job_status_icon, "_FAILED_INTERVAL", _FROZEN_PULSE_INTERVAL)

    async def show_jobs(app: NovaNavigator, pilot: Pilot[None]) -> None:
        registry = app.job_registry
        registry.add_job(_job(Job.State.RUNNING, "Copy"))
        registry.add_job(_job(Job.State.FAILED, "Delete"))
        registry.update()
        app._main_screen._jobs_dialog.show()
        # The icon polls the registry every 0.5 s; refresh it now so both renders show the failed state, not whichever
        # state the poll had reached when the render was taken.
        app._main_screen._job_status_icon._update()
        await pilot.pause()

    reference = await _fresh_reference(lambda: make_app("nova-light"), show_jobs)
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        await pilot.pause()
        await show_jobs(app, pilot)
        screen = app._main_screen
        icon = screen._job_status_icon
        dark_error = Color.parse(app.get_css_variables()["error"]).rgb
        assert icon.pulse_colors()[0] == dark_error
        await _assert_switch_clean(app, pilot, probe_name="jobs dialog", reference=reference)
        # The failed-job icon pulses in the $error of the theme now active (nova-light), not the old one.
        light_error = Color.parse(app.get_css_variables()["error"]).rgb
        assert light_error != dark_error
        assert icon.pulse_colors()[0] == light_error


@pytest.mark.asyncio
async def test_hint_bar_chord_switch(make_app: _AppFactory) -> None:
    async def show_chord(app: NovaNavigator, pilot: Pilot[None]) -> None:
        app._main_screen._hint_bar.show_chord_pending(KeySequence.parse("ctrl+x"), [])
        await pilot.pause()

    reference = await _fresh_reference(lambda: make_app("nova-light"), show_chord)
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        await pilot.pause()
        hint_bar = app._main_screen._hint_bar
        await show_chord(app, pilot)
        await _assert_switch_clean(app, pilot, probe_name="hint bar chord", reference=reference)
        await _assert_component_follows_theme(app, pilot, lambda: hint_bar.get_component_rich_style("hint-bar--chord", partial=True).color)


async def _assert_component_follows_theme(
    app: NovaNavigator,
    pilot: Pilot[None],
    read: Callable[[], Color | None],
) -> None:
    """Check a component style reads differently under nova-dark and nova-light.

    nova-light gives $accent, $warning, $error and $success their own light values, so the dark-to-light pair shows
    these changes; a style that ignores the theme would read the same color in both.
    """
    app.theme = "nova-dark"
    await pilot.pause()
    dark = read()
    app.theme = "nova-light"
    await pilot.pause()
    light = read()
    assert dark is not None
    assert light is not None
    assert dark != light, "component style did not follow the theme"


@pytest.mark.asyncio
async def test_notification_switch(make_app: _AppFactory) -> None:
    async def notify(app: NovaNavigator, pilot: Pilot[None]) -> None:
        # A long timeout keeps the toast up for the whole test; the bounded loop waits for it to be mounted.
        app.notify("x", severity="warning", timeout=60)
        for _ in range(100):  # bounded: the toast mounts within a few event-loop ticks
            if app.screen.query(Toast):
                break
            await pilot.pause(0.05)
        await pilot.pause(0.5)  # let the entrance animation finish so both renders show the same toast

    # run_test disables notifications unless asked: without this no ToastRack mounts and no toast can exist.
    reference = await _fresh_reference(lambda: make_app("nova-light"), notify, notifications=True)
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE, notifications=True) as pilot:
        await pilot.pause()
        await notify(app, pilot)
        toasts = list(app.screen.query(Toast))
        assert len(toasts) == 1, "the notification did not mount a toast"
        toast = toasts[0]
        before = toast.styles.background
        await _assert_switch_clean(app, pilot, probe_name="notification", reference=reference)
        assert toast.styles.background != before


@pytest.mark.asyncio
async def test_popup_widget_switch(make_app: _AppFactory) -> None:
    async def show_jobs(app: NovaNavigator, pilot: Pilot[None]) -> None:
        app._main_screen._jobs_dialog.show()
        await pilot.pause()

    reference = await _fresh_reference(lambda: make_app("nova-light"), show_jobs)
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        await pilot.pause()
        await show_jobs(app, pilot)
        jobs_dialog = app._main_screen._jobs_dialog
        top_before = _strip_colors(jobs_dialog.render_lines(Region(0, 0, jobs_dialog.outer_size.width, 1)))
        await _assert_switch_clean(app, pilot, probe_name="popup widget", reference=reference)
        top_after = _strip_colors(jobs_dialog.render_lines(Region(0, 0, jobs_dialog.outer_size.width, 1)))
        assert top_before != top_after
        assert not (top_after & _dark_only_colors()), "popup border keeps a nova-dark color"


@pytest.mark.asyncio
async def test_compare_highlights_switch(make_app: _AppFactory, tmp_path: Path) -> None:
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    (src / "left_only.txt").write_bytes(b"left")
    (dst / "right_only.txt").write_bytes(b"right")
    (src / "both.txt").write_bytes(b"one")
    (dst / "both.txt").write_bytes(b"different size")

    async def enable_compare(app: NovaNavigator, pilot: Pilot[None]) -> None:
        await pilot.pause()
        screen = app._main_screen
        fs = LocalFilesystem.singleton()
        screen._left_panel.set_path(VPath(src, fs))
        screen._right_panel.set_path(VPath(dst, fs))
        await pilot.pause(0.5)
        screen._act("view.compare_enable").set_checked(True)
        screen._action_toggle_compare_enable()
        await pilot.pause(0.5)

    reference = await _fresh_reference(lambda: make_app("nova-light"), enable_compare)
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        await enable_compare(app, pilot)
        panel = app._main_screen._left_panel
        classes = (LEFT_ONLY_CLASS, RIGHT_ONLY_CLASS, DIFFERENT_CLASS)
        await _assert_switch_clean(app, pilot, probe_name="compare highlights", reference=reference)
        for name in classes:
            await _assert_component_follows_theme(app, pilot, lambda name=name: panel.get_component_rich_style(name, partial=True).color)


def _assert_badge_verdict(name: str) -> None:
    """The contrast check's verdict on ``keybindings.badge``: a finding must be an accepted EXPECTED entry, else it passes."""
    report = check_theme(_SHIPPED_THEMES[name], PAIRS, STATE_PAIRS)
    if not any(finding.pair_id == _BADGE_PAIR for finding in report.findings):
        return
    entry = EXPECTED.get(name, {}).get(_BADGE_PAIR)
    assert entry is not None, f"{name}: the check reports {_BADGE_PAIR} but EXPECTED has no entry for it"
    assert entry.status == "accepted", f"{name}: the check reports {_BADGE_PAIR} but its EXPECTED entry is not accepted"


@pytest.mark.asyncio
async def test_keybindings_dialog_badge_switch(make_app: _AppFactory, tmp_path: Path) -> None:
    copy = Action("Copy", id="browser.copy", action="copy_or_move_files(False)", shortcut="f5", show=True)

    async def show_dialog(app: NovaNavigator, pilot: Pilot[None]) -> None:
        app.push_screen(KeybindingsDialog(actions=[copy], config=KeybindingsConfig(tmp_path)))
        await pilot.pause()

    reference = await _fresh_reference(lambda: make_app("nova-light"), show_dialog)
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        await pilot.pause()
        await show_dialog(app, pilot)
        dialog = app.screen
        assert isinstance(dialog, KeybindingsDialog)
        dark_badge = dialog.get_component_rich_style("keybindings-dialog--key-badge", partial=True).bgcolor
        await _assert_switch_clean(app, pilot, probe_name="keybindings dialog", reference=reference)
        # The badge cells are drawn with the light theme's badge background, not the one they were built with.
        light_badge = dialog.get_component_rich_style("keybindings-dialog--key-badge", partial=True).bgcolor
        assert dark_badge is not None
        assert light_badge is not None
        assert dark_badge.triplet is not None
        assert light_badge.triplet is not None
        assert light_badge != dark_badge, "nova-dark and nova-light share a badge background; the probe cannot tell them apart"
        backgrounds = await _settled_badge_backgrounds(pilot, dialog._table, stale=dark_badge, current=light_badge)
        assert backgrounds, "no badge cell is drawn after the switch"
        assert backgrounds == {light_badge.triplet.hex.lower()}, f"badge cells keep a stale background: {backgrounds}"
        await _assert_component_follows_theme(app, pilot, lambda: dialog.get_component_rich_style("keybindings-dialog--key-badge", partial=True).color)
        # Regression: the badge text was $text (auto contrast), which rendered white on the white light surface.
        for name in sorted(_SHIPPED_THEME_NAMES):
            app.theme = name
            await pilot.pause()
            badge = dialog.get_component_rich_style("keybindings-dialog--key-badge", partial=True)
            assert badge.color is not None
            assert badge.bgcolor is not None
            ratio = _contrast_ratio(badge.color.get_truecolor(), badge.bgcolor.get_truecolor())
            # Guard: text must stay distinguishable from its background (white on white is the regression).
            assert ratio >= FIELD_MIN, f"{name}: key badge text is indistinguishable from its background ({ratio:.2f})"
            _assert_badge_verdict(name)


def _drawn_badge_backgrounds(widget: Widget, stale: RichColor, current: RichColor) -> set[str]:
    """Background of every drawn badge cell, i.e. of each text segment painted with the stale or the current badge color."""
    region = Region(0, 0, widget.outer_size.width, widget.outer_size.height)
    badge_backgrounds = {_hex_or_none(stale), _hex_or_none(current)}
    found: set[str] = set()
    for strip in widget.render_lines(region):
        for segment in strip:
            style = segment.style
            background = _hex_or_none(style.bgcolor) if style is not None else None
            if segment.text.strip() and background in badge_backgrounds and background is not None:
                found.add(background)
    return found


async def _settled_badge_backgrounds(pilot: Pilot[None], widget: Widget, *, stale: RichColor, current: RichColor) -> set[str]:
    """Backgrounds of the drawn badge cells once the current one is drawn and the stale one is not.

    A theme change redraws the badge cells on a later refresh, so the first frames can show no badge cell at all or
    mix stale and current cells. Waits (bounded, 100 x 0.02 s) until a drawn badge cell uses the current background and
    none uses the stale one, and returns the drawn badge backgrounds. The caller asserts that they are all the current
    one. Fails with a clear message when the stale background is still drawn, or the current one never is, at the
    timeout.
    """
    current_hex = _hex_or_none(current)
    stale_hex = _hex_or_none(stale)
    backgrounds: set[str] = set()
    for _ in range(100):  # bounded: 100 x 0.02 s
        await pilot.pause(0.02)
        backgrounds = _drawn_badge_backgrounds(widget, stale, current)
        if current_hex in backgrounds and stale_hex not in backgrounds:
            return backgrounds
    pytest.fail(f"badge cells did not settle to the current background {current_hex} after 2 s: {backgrounds}")


def _drawn_badge_ratios(widget: Widget, badge: Style) -> list[float]:
    """Contrast of every drawn badge cell (segments painted with the badge background) as the widget is drawn now."""
    region = Region(0, 0, widget.outer_size.width, widget.outer_size.height)
    ratios: list[float] = []
    for strip in widget.render_lines(region):
        for segment in strip:
            style = segment.style
            if not segment.text.strip() or style is None or style.bgcolor != badge.bgcolor:
                continue
            assert style.color is not None, "drawn badge cell has no foreground"
            assert style.bgcolor is not None, "drawn badge cell has no background"
            ratios.append(_contrast_ratio(style.color.get_truecolor(), style.bgcolor.get_truecolor()))
    return ratios


async def _settled_badge_ratios(pilot: Pilot[None], dialog: KeyCaptureDialog) -> tuple[Style, list[float]]:
    """The badge style of the active theme and the contrast of its drawn cells, once the display has redrawn.

    A theme change refreshes the captured sequence on the next refresh (``call_after_refresh``), so the badge cells
    still carry the previous theme's background for a moment. Wait, bounded, until a drawn badge cell uses the active
    style; a single pause is not guaranteed to outlast that refresh under load.
    """
    badge = dialog.get_component_rich_style("keybindings-dialog--key-badge", partial=True)
    for _ in range(100):  # bounded
        badge = dialog.get_component_rich_style("keybindings-dialog--key-badge", partial=True)
        ratios = _drawn_badge_ratios(dialog._sequence_display, badge)
        if ratios:
            return badge, ratios
        await pilot.pause(0.02)
    return badge, []


@pytest.mark.asyncio
async def test_key_capture_dialog_badge_contrast(make_app: _AppFactory) -> None:
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        await pilot.pause()
        copy = Action("Copy", id="browser.copy", action="copy_or_move_files(False)", shortcut="f5", show=True)
        app.push_screen(KeyCaptureDialog(copy))
        await pilot.pause()
        dialog = app.screen
        assert isinstance(dialog, KeyCaptureDialog)
        # The badge is only built once a key is captured (before that the display reads "(none)"). The dialog may not
        # hold focus yet, so a key can reach the screen instead; press again until the dialog has captured one.
        for _ in range(100):  # bounded
            if dialog.value is not None:
                break
            await pilot.press("f5")
            await pilot.pause()
        assert dialog.value is not None, "the key capture dialog never received the key press"
        for name in sorted(_SHIPPED_THEME_NAMES):
            app.theme = name
            badge, ratios = await _settled_badge_ratios(pilot, dialog)
            assert badge.color is not None
            assert badge.bgcolor is not None
            assert ratios, f"{name}: no key badge cell is drawn after a key press"
            worst = min(ratios)
            assert worst >= _MIN_BADGE_CONTRAST, f"{name}: drawn key capture badge contrast {worst:.2f} below {_MIN_BADGE_CONTRAST}"


@pytest.mark.asyncio
async def test_every_shipped_theme_exposes_nova_variables_and_border_blurred_override(make_app: _AppFactory) -> None:
    """Every shipped theme resolves the Nova variables, and an explicit ``[ui] border-blurred`` wins over Textual's.

    Textual always derives ``$border-blurred``, so presence alone proves nothing. The nova-dark override (#808080, the 732fa39 pane frame) is
    what the directory browser and editor borders draw, so its resolved value is compared, not just its existence.
    """
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        await pilot.pause()
        shipped = [name for name in app.available_themes if name in _SHIPPED_THEME_NAMES]
        assert set(shipped) == _SHIPPED_THEME_NAMES
        for name in shipped:
            app.theme = name
            await pilot.pause()
            variables = app.get_css_variables()
            assert set(variables) >= _NOVA_VARIABLES, f"{name}: missing Nova variables"
            declared = _resolved(name).ui.get("border-blurred")
            if declared is not None:
                assert variables["border-blurred"].lower() == declared.lower(), f"{name}: border-blurred override not applied"
        app.theme = "nova-dark"
        await pilot.pause()
        assert app.get_css_variables()["border-blurred"].lower() == "#808080"


# A nova-dark-only color (asserted below), hard-coded on purpose: a widget that ignores the theme keeps it on switch.
_LEAKED_HEX = "#e0e0e0"


class _LeakyApp(App[None]):
    """A plain App on the Nova themes (same registration as ``install_themes``) with one leaking widget."""

    def __init__(self, theme: str) -> None:
        super().__init__()
        for registered in load_themes([shipped_themes_dir()]).themes.values():
            self.register_theme(build_textual_theme(registered))
        self.theme = theme

    def compose(self) -> ComposeResult:
        yield _Leaky("leak")


class _Leaky(Static):
    DEFAULT_CSS = f"_Leaky {{ width: 20; height: 3; color: #1a1a1a; background: {_LEAKED_HEX}; }}"


@pytest.mark.asyncio
async def test_switch_check_reports_a_leaked_nova_dark_color() -> None:
    assert _LEAKED_HEX in _dark_only_colors(), "the control color must be nova-dark-only"
    reference = await _fresh_reference(lambda: _LeakyApp("nova-light"), _settle)
    app = _LeakyApp("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        findings = await _switch_findings(app, pilot, probe_name="leaky widget", reference=reference)
    assert any(_LEAKED_HEX in finding for finding in findings), f"the switch check missed a hard-coded nova-dark color: {findings[:5]}"


class _StaleLeaky(Static):
    """Paints the theme's terminal foreground as it was at mount and never updates it on a theme change."""

    DEFAULT_CSS = "_StaleLeaky { width: 20; height: 3; color: #1a1a1a; }"

    def on_mount(self) -> None:
        self.styles.background = Color.parse(self.app.get_css_variables()["term-foreground"])


class _StaleLeakyApp(_LeakyApp):
    def compose(self) -> ComposeResult:
        yield _StaleLeaky("leak")


@pytest.mark.asyncio
async def test_switch_check_reports_a_stale_mount_time_color() -> None:
    """The stale rule: a color captured under nova-dark is reported because it differs from the fresh nova-light cell.

    The captured value is nova-dark's ``term-foreground`` (#d9d9d9). Nothing here is hard-coded and nova-dark-only
    membership is not needed to catch it, so this control exercises the per-cell comparison alone.
    """
    stale = "#d9d9d9"
    assert stale == _resolved("nova-dark").terminal["foreground"].lower()
    reference = await _fresh_reference(lambda: _StaleLeakyApp("nova-light"), _settle)
    app = _StaleLeakyApp("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        findings = await _switch_findings(app, pilot, probe_name="stale widget", reference=reference)
    assert any(stale in finding for finding in findings), f"the stale rule missed a mount-time nova-dark color: {findings[:5]}"


@pytest.mark.asyncio
async def test_live_terminal_cells_under_a_modal_are_not_compared(make_app: _AppFactory) -> None:
    """The shell output a modal screen dims is excluded too, so a prompt arriving between two renders cannot leak in.

    With a dialog on top, ``app.screen`` is the dialog and holds no Terminal. The terminal of the screen below still
    shows through the dialog's tint, and its prompt arrives whenever the shell is ready (later when the machine is
    busy), so one render can show a prompt where the other shows an empty row.
    """
    request = ResponseRequest(title="Confirm", expected_responses=[Response.YES, Response.NO], message="Are you sure?")
    app = make_app("nova-dark")
    async with app.run_test(size=_PROBE_SIZE) as pilot:
        await pilot.pause()
        terminal = app._main_screen.query_one(Terminal)
        app.push_screen(ResponseDialog(request))
        await pilot.pause()
        assert terminal.region.y > _PROBE_SIZE[1] * 3 // 4, "the probe expects the terminal at the bottom, clear of the centered dialog"
        corner = (terminal.region.x, terminal.region.y)
        terminal._stream.feed("\x1b[1;1H\x1b[44mprompt")
        terminal.refresh()
        await pilot.pause()
        # Precondition: the corner is painted under the modal and classified as live output, so excluding it is what
        # the final assertion tests. Without this, the corner could be absent from the grid and the check pass vacuously.
        assert corner in _drawn_cells(app), "the terminal corner is not painted under the modal; the probe is vacuous"
        assert corner in _live_terminal_cells(app), "the terminal corner under the modal is not classed as live output"
        assert corner not in _screen_cells(app), "a live terminal cell under the modal is compared"
