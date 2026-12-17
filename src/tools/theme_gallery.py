"""Render a gallery of SVG screenshots: 26 scenes (menus, copy and mkdir dialogs, settings, editor, terminal) per theme.

Usage:
    uv run theme_gallery --out DIR [--themes a,b] [--scenes 01,02] [--root DIR]

Each scene is written as ``<out>/<theme>/<NN-name>.svg``. Scenes are isolated: each one gets its own sample tree and
config directory under ``<out>/.work`` (or ``--root``), removed after the scene is rendered.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
import traceback
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

from textual.pilot import Pilot
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Select
from textual.widgets._collapsible import CollapsibleTitle

import nova_editor.screen as editor_screen
import nova_navigator.nova_navigator as app_module
from nova_navigator.config import conf_
from nova_navigator.dialogs.settings_dialog import SettingsDialog
from nova_navigator.widgets.directory_browser import DirectoryBrowser
from tools import theme_screenshots as ts

type _Scene = Callable[[app_module.NovaNavigator, Pilot[None]], Awaitable[None]]


def _focus_by(screen: Screen[object], predicate: Callable[[Widget], bool], what: str) -> Widget:
    """Focus the first focusable widget of ``screen`` that satisfies ``predicate`` (described by ``what``) and return it."""
    for widget in screen.query("*"):
        if widget.focusable and predicate(widget):
            screen.set_focus(widget)
            return widget
    raise RuntimeError(f"no focusable widget matching {what} on {type(screen).__name__}")


async def _to_file(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    app._main_screen.query(DirectoryBrowser).first().focus()
    await pilot.press("down", "down", "down", "down", "down")
    await pilot.pause()


async def _insert_marked(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await _to_file(app, pilot)
    await pilot.press("insert")
    await pilot.pause()


async def _insert_tab(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await _insert_marked(app, pilot)
    await pilot.press("tab")
    await pilot.pause()


async def _top_menu_second_row(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    items = list(app._main_screen.query("MenuBarItem"))
    await pilot.click(items[1])
    await pilot.pause()
    await pilot.press("down", "down")
    await pilot.pause()


async def _gear_menu_open(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await pilot.click(app._main_screen.query("MenuBarItem").first())
    await pilot.pause()
    await pilot.press("down")
    await pilot.pause()


def _copy(kind: str) -> _Scene:
    async def scene(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
        await _to_file(app, pilot)
        await pilot.press("f5")
        await pilot.pause(0.3)
        screen = app.screen
        if kind == "follow":
            _focus_by(screen, lambda w: getattr(w, "id", None) == "follow_links", "id=follow_links")
        elif kind == "filtering":
            _focus_by(screen, lambda w: isinstance(w, CollapsibleTitle), "CollapsibleTitle")
        elif kind == "filt_input":
            title = _focus_by(screen, lambda w: isinstance(w, CollapsibleTitle), "CollapsibleTitle")
            assert isinstance(title, CollapsibleTitle)
            await pilot.pause()
            title.action_toggle_collapsible()
            await pilot.pause(0.3)
            screen.set_focus(screen.query_one("#filter_pattern"))
        elif kind == "ok":
            _focus_by(screen, lambda w: getattr(w, "id", None) == "OK", "id=OK")
        elif kind == "cancel":
            _focus_by(screen, lambda w: getattr(w, "id", None) == "CANCEL", "id=CANCEL")
        await pilot.pause()

    return scene


def _mkdir(confirm: bool) -> _Scene:
    async def scene(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
        await pilot.press("f7")
        await pilot.pause(0.3)
        if confirm:
            _focus_by(app.screen, lambda w: getattr(w, "id", None) == "OK", "id=OK")
        await pilot.pause()

    return scene


async def _delete_confirm(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await _to_file(app, pilot)
    await pilot.press("f8")
    await pilot.pause(0.3)


async def _push_settings(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    app.push_screen(SettingsDialog(conf_.settings))
    await pilot.pause(0.3)


async def _settings_checkbox(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await _push_settings(app, pilot)
    _focus_by(app.screen, lambda w: type(w).__name__ == "Checkbox", "Checkbox")
    await pilot.pause()


async def _settings_select(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await _push_settings(app, pilot)
    _focus_by(app.screen, lambda w: isinstance(w, Select), "Select")
    await pilot.pause()


async def _settings_select_open(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await _settings_select(app, pilot)
    focused = app.screen.focused
    assert isinstance(focused, Select)
    focused.action_show_overlay()
    await pilot.pause(0.3)


async def _theme_picker(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await app._main_screen.run_action("theme_picker")
    await pilot.pause(0.5)


async def _bookmarks(_app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await pilot.press("ctrl+b")
    await pilot.pause(0.5)


async def _editor_menu(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await ts.VIEWS["editor"](app, pilot)
    editor = app.screen
    assert isinstance(editor, editor_screen.EditorScreen)
    items = list(editor.menu_bar.query("MenuBarItem"))
    await pilot.click(items[min(1, len(items) - 1)])
    await pilot.pause()
    await pilot.press("down")
    await pilot.pause()


def _ls_output() -> str:
    return subprocess.run(["ls", "-la", "--color=always"], capture_output=True, text=True, check=False).stdout


async def _terminal_ls(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    main = app._main_screen
    main.action_toggle_maximized_terminal()
    await pilot.pause()
    out = await asyncio.to_thread(_ls_output)
    main._terminal_pool.active_terminal._process_stdout("$ ls -la --color=always\r\n" + out.replace("\n", "\r\n"))
    await pilot.pause()


async def _user_menu(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await _to_file(app, pilot)
    await pilot.press("f2")
    await pilot.pause(0.5)


async def _keybindings(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    await app._main_screen.run_action("keybindings")
    await pilot.pause(0.5)


async def _jobs(app: app_module.NovaNavigator, pilot: Pilot[None]) -> None:
    app._main_screen.action_show_processes()
    await pilot.pause(0.5)


SCENES: dict[str, _Scene] = {
    "01-main-left-active": _insert_marked,
    "02-main-right-active": _insert_tab,
    "03-top-menu-open": _top_menu_second_row,
    "04-gear-menu-open": _gear_menu_open,
    "05-copy-input": _copy("input"),
    "06-copy-follow-links": _copy("follow"),
    "07-copy-filtering-collapsed": _copy("filtering"),
    "08-copy-filtering-expanded-input": _copy("filt_input"),
    "09-copy-ok": _copy("ok"),
    "10-copy-cancel": _copy("cancel"),
    "11-mkdir-input": _mkdir(False),
    "12-mkdir-ok": _mkdir(True),
    "13-delete-confirm": _delete_confirm,
    "14-error-box": ts.VIEWS["error"],
    "15-response-dialog": ts.VIEWS["response"],
    "16-settings-checkbox": _settings_checkbox,
    "17-settings-select": _settings_select,
    "18-settings-select-open": _settings_select_open,
    "19-theme-picker": _theme_picker,
    "20-bookmarks": _bookmarks,
    "21-editor": ts.VIEWS["editor"],
    "22-editor-menu": _editor_menu,
    "23-terminal-ls": _terminal_ls,
    "24-user-menu": _user_menu,
    "25-keybindings": _keybindings,
    "26-jobs": _jobs,
}


async def _render_scene(theme: str, name: str, scene: _Scene, work: Path, out: Path) -> None:
    """Render one scene of one theme into ``out/<theme>/<name>.svg`` with its own sample tree and config."""
    root = work / f"{theme}-{name}"
    sample = ts.build_sample(root)
    (sample / "sub").mkdir(exist_ok=True)
    config_dir = root / "config"
    shutil.rmtree(config_dir, ignore_errors=True)
    config_dir.mkdir(parents=True)
    try:
        with ts._isolated(config_dir, sample):
            app = app_module.NovaNavigator(config_dir=config_dir)
            async with app.run_test(size=ts.SIZE) as pilot:
                await pilot.pause()
                app.apply_theme(theme)
                await pilot.pause()
                try:
                    await scene(app, pilot)
                except RuntimeError as error:
                    message = f"scene {theme}/{name}: {error}"
                    raise RuntimeError(message) from error
                await pilot.pause(0.3)
                theme_dir = out / theme
                theme_dir.mkdir(parents=True, exist_ok=True)
                (theme_dir / f"{name}.svg").write_text(app.export_screenshot(), encoding="utf-8")
    finally:
        shutil.rmtree(root, ignore_errors=True)


async def _write_gallery(themes: list[str], prefixes: list[str], work: Path, out: Path) -> None:
    for theme in themes:
        for name, scene in SCENES.items():
            if prefixes and name[:2] not in prefixes:
                continue
            await _render_scene(theme, name, scene, work, out)
            print(f"wrote {out / theme / f'{name}.svg'}", flush=True)


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def main(argv: Sequence[str] | None = None) -> int:
    """Write the scene gallery for the selected themes and scenes. A scene that fails stops the run with its traceback."""
    parser = argparse.ArgumentParser(prog="theme_gallery", description="Render the 26-scene SVG gallery of the themes.")
    parser.add_argument("--out", type=Path, required=True, help="directory the gallery is written to")
    parser.add_argument("--themes", default=",".join(ts.THEMES), help="comma-separated theme names (default: all ten)")
    parser.add_argument("--scenes", default="", help="comma-separated two-digit scene prefixes (default: all 26)")
    parser.add_argument("--root", type=Path, default=None, help="work directory for scene samples (default: OUT/.work)")
    args = parser.parse_args(argv)

    themes = _split(args.themes)
    unknown_themes = [theme for theme in themes if theme not in ts.THEMES]
    if unknown_themes:
        parser.error(f"unknown theme(s): {', '.join(unknown_themes)}")
    prefixes = _split(args.scenes)
    known_prefixes = {name[:2] for name in SCENES}
    unknown_prefixes = [prefix for prefix in prefixes if prefix not in known_prefixes]
    if unknown_prefixes:
        parser.error(f"unknown scene prefix(es): {', '.join(unknown_prefixes)}")

    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    work: Path = args.root if args.root is not None else out / ".work"
    created = not work.exists()  # a work directory the run did not create keeps what it held; the scenes remove their own roots
    try:
        asyncio.run(_write_gallery(themes, prefixes, work, out))
    finally:
        if created:
            shutil.rmtree(work, ignore_errors=True)
    return 0


def run() -> None:
    """Script entry point: the Textual app leaves worker threads behind, so the process ends with ``os._exit``.

    An exception prints its traceback and ends the process with status 1; a usage error keeps its own status.
    """
    code = 1
    try:
        code = main()
    except SystemExit as exit_request:
        code = exit_request.code if isinstance(exit_request.code, int) else 1
    finally:
        failure = sys.exception()  # set only while an exception other than the handled SystemExit is on its way out
        if failure is not None:
            traceback.print_exception(failure)
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)


if __name__ == "__main__":
    run()
