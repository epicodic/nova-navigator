"""Declared element -> (foreground, background layers, kind) pairs for the theme contrast check (REQ-21).

The table names navigator, widget and editor elements, so it lives in the navigator.
Backgrounds: the engine always starts from ``$background``; rows list only the layers above it.
Every colour-bearing CSS declaration is accounted for by ``_COVERS`` or the ignore list of the cross-check test.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from nova_widgets.theme.contrast import Kind, Layer, Pair
from nova_widgets.theme.schema import FILETYPE_KEYS, SYNTAX_TOKENS, TERMINAL_KEYS

_T = Kind.TEXT
_D = Kind.DIM
_G = Kind.GRAPHIC
_DLG: tuple[Layer, ...] = ()
_FOCUSED = (Layer("$surface"), Layer("$foreground 5%", tint=True))
_BLURRED = (Layer("$surface"),)
_CURSOR_FOCUSED = (Layer("$accent-darken-3"),)
_CURSOR_BLURRED = (Layer("$background-lighten-2"),)
_SELECTED = (Layer("$primary-darken-1"),)
_PANEL = (Layer("$panel"),)
_ROW_STATES = (
    ("focused", _FOCUSED),
    ("blurred", _BLURRED),
    ("cursor-focused", _CURSOR_FOCUSED),
    ("cursor-blurred", _CURSOR_BLURRED),
)
_ROW_SRC = "nova_navigator/widgets/directory_browser.py:943-974,1026-1055; nova_navigator/nn.tcss:17-34"
_ANSI_NAMES = tuple(key for key in TERMINAL_KEYS if key not in ("foreground", "background"))
_VARIANTS = ("success", "warning", "error")


def _layers(*exprs: str) -> tuple[Layer, ...]:
    return tuple(Layer(expr) for expr in exprs)


def _pane() -> Iterator[Pair]:
    for key in FILETYPE_KEYS:
        for state, bg in _ROW_STATES:
            yield Pair(f"pane.row.{key}.{state}", f"pane row, file type {key}, {state}", f"$ft-{key}", bg, _T, _ROW_SRC)
            yield Pair(
                f"pane.row.{key}.hidden.{state}",
                f"pane row, hidden {key}, {state}",
                f"$ft-{key}",
                bg,
                _D,
                "nova_navigator/nn.tcss:42-44",
                dim=True,
            )
    for suffix, bg in (("", _SELECTED), ("-cursor-focused", _CURSOR_FOCUSED), ("-cursor-blurred", _CURSOR_BLURRED)):
        yield Pair(
            f"pane.row.selected{suffix}",
            f"pane row, selected{suffix.replace('-', ' ')}",
            "$primary-lighten-3",
            bg,
            _T,
            "nova_navigator/nn.tcss:48-51; directory_browser.py:1054-1055",
        )
    for name, colour in (("left-only", "$warning"), ("right-only", "$accent"), ("different", "$error")):
        for state, bg in _ROW_STATES:
            yield Pair(
                f"pane.row.compare.{name}.{state}",
                f"pane row, compare {name}, {state}",
                colour,
                bg,
                _T,
                "nova_navigator/widgets/directory_browser.py:399-407,969-972",
            )
    for state, bg in _ROW_STATES[:2]:
        yield Pair(
            f"pane.header.{state}",
            f"pane column header, {state}",
            "$foreground",
            bg,
            _T,
            "nova_navigator/widgets/directory_browser.py:1032-1034",
        )
    borders = (
        ("blurred", "$border-blurred", _BLURRED, "nova_navigator/nn.tcss:161-171; directory_browser.py:396"),
        ("focused", "$accent", _FOCUSED, "nova_navigator/nn.tcss:166,175"),
        ("sync", "$success", _BLURRED, "nova_navigator/nn.tcss:179-186"),
        ("sync-focused", "$success-lighten-2", _FOCUSED, "nova_navigator/nn.tcss:179-186"),
    )
    for name, colour, bg, source in borders:
        yield Pair(f"pane.border.{name}", f"pane border, {name}", colour, bg, _G, source)
        yield Pair(
            f"pane.title.{name}",
            f"pane title, {name}",
            colour,
            bg,
            _T,
            "nova_widgets/custom_border.py:30-42 (title drawn in the top border colour)",
        )
    for name, colour in (("thumb", "$scrollbar"), ("hover", "$scrollbar-hover"), ("active", "$scrollbar-active")):
        yield Pair(
            f"pane.scrollbar.{name}",
            f"pane scrollbar {name}",
            colour,
            _layers("$scrollbar-background"),
            _G,
            "textual/design.py:424-440",
            tag="scrollbar",
        )
    filt = "nova_navigator/nn.tcss:58-71"
    yield Pair("pane.filter.label", "filter bar: label", "$foreground", _layers("$error-darken-2"), _T, filt)
    yield Pair("pane.filter.input", "filter bar: input text", "$foreground", _layers("$error"), _T, filt)
    yield Pair("pane.filter.placeholder", "filter bar: placeholder", "$text-disabled", _layers("$error"), _D, filt)
    yield Pair("pane.filter.button", "filter bar: button", "auto 90%", _layers("$error-darken-2"), _T, filt)
    yield Pair("pane.filter.input-edge", "filter bar: input edge", "$border-blurred", _layers("$error-darken-2"), _G, "textual/widgets/_input.py:191", tag="boundary")
    yield Pair("pane.filter.input-edge-focus", "filter bar: focused input edge", "$border", _layers("$error-darken-2"), _G, "textual/widgets/_input.py:207", tag="boundary")
    side = "nova_navigator/widgets/side_bar.py:7-17,30-36"
    yield Pair("sidebar.item", "side bar icon", "$foreground", _layers("$background-lighten-2"), _T, side)
    yield Pair("sidebar.item.hover", "side bar icon, hovered", "$foreground", _layers("$accent"), _T, side)


def _menus() -> Iterator[Pair]:
    menu = "nova_widgets/menu/_menu.py"
    yield Pair("menu.label", "open menu: item label", "$foreground", _layers("$primary"), _T, f"{menu}:52,360")
    yield Pair("menu.shortcut", "open menu: shortcut column", "$text-muted", _layers("$primary"), _D, f"{menu}:63-64,391-392")
    yield Pair("menu.disabled", "open menu: disabled item", "$text-disabled", _layers("$primary"), _D, f"{menu}:59-62,361-362")
    yield Pair("menu.highlight", "open menu: highlighted item", "$text", _layers("$accent"), _T, f"{menu}:54-56,363-364")
    yield Pair("menu.highlight.shortcut", "open menu: highlighted shortcut", "$text-muted", _layers("$accent"), _D, f"{menu}:63-64")
    yield Pair("menu.border", "open menu: border glyphs", "$foreground", _layers("$primary"), _G, f"{menu}:339-346")
    bar = "nova_widgets/menu/_menu_bar.py"
    yield Pair("menubar.item", "menu bar item", "$foreground", _layers("$panel"), _T, f"{bar}:73-80")
    yield Pair("menubar.item.hover", "menu bar item, hovered", "$text", _layers("$panel-lighten-2"), _T, f"{bar}:21-24")
    yield Pair("menubar.item.active", "menu bar item, active (also the logo glyph)", "$text", _layers("$primary"), _T, f"{bar}:26-29")
    yield Pair("icon.hover", "animated icon, hovered", "$text", _layers("$panel-lighten-2"), _T, "nova_widgets/animated_icon.py:19-27")


_BUTTONS = (
    ("default", "$surface", "auto 90%", "$primary"),
    ("primary", "$primary-muted", "$text-primary", "$primary"),
    ("success", "$success-muted", "$text-success", "$success"),
    ("warning", "$warning-muted", "$text-warning", "$warning"),
    ("error", "$error-muted", "$text-error", "$error"),
)


def _buttons() -> Iterator[Pair]:
    textual = "textual/widgets/_button.py:125-186"
    flat = "nova_widgets/flat_widgets.py:29-85; nova_navigator/nn.tcss:102-157"
    for name, normal_bg, normal_fg, accent in _BUTTONS:
        hover_bg = f"{accent}-lighten-2"
        states = (
            ("normal", normal_fg, normal_bg, _T, textual),
            ("focus", "$text", accent, _T, flat),
            ("hover", "$text", hover_bg, _T, flat),
        )
        for state, fg, bg, kind, source in states:
            yield Pair(f"button.{name}.{state}", f"button {name}, {state}: label", fg, _layers(bg), kind, source)
            yield Pair(f"button.{name}.{state}.edge", f"button {name}, {state}: edge against the dialog", bg, _DLG, _G, source, tag="boundary")
        yield Pair(f"button.{name}.disabled", f"button {name}, disabled: label", "auto 50%", _layers(normal_bg), _D, "textual/widgets/_button.py:142-145")


def _inputs() -> Iterator[Pair]:
    flat = "nova_widgets/flat_widgets.py:166-175"
    textual = "textual/widgets/_input.py:185-230"
    focus = (Layer("$primary 25%"),)
    yield Pair("input.text", "input: text", "$foreground", _layers("$surface"), _T, f"{textual}; {flat}")
    yield Pair("input.focus.text", "input, focused: text", "$foreground", focus, _T, flat)
    yield Pair("input.placeholder", "input: placeholder", "$text-disabled", _layers("$surface"), _D, textual)
    yield Pair("input.focus.placeholder", "input, focused: placeholder", "$text-disabled", focus, _D, textual)
    yield Pair("input.edge", "input: frame against the dialog", "$surface", _DLG, _G, flat, tag="boundary")
    yield Pair("input.focus.edge", "input, focused: frame against the dialog", "$primary 25%", _DLG, _G, flat, tag="boundary")
    yield Pair("input.invalid.edge", "input, invalid: frame", "$error 60%", _DLG, _G, "textual/widgets/_input.py:222-227")
    yield Pair("input.invalid.focus.edge", "input, invalid and focused: frame", "$error", _DLG, _G, "textual/widgets/_input.py:222-227")
    yield Pair("input.selection", "input: selected text", "$input-selection-foreground", (Layer("$surface"), Layer("$input-selection-background")), _T, "textual/design.py:477-483")
    yield Pair("input.cursor", "input: cursor", "$input-cursor-foreground", _layers("$input-cursor-background"), _T, "textual/design.py:470-475")
    yield Pair(
        "listing.edge",
        "list/table frame against the dialog (inner $surface)",
        "$surface",
        _DLG,
        _G,
        "nova_widgets/theme_picker.py:23; nova_widgets/file_dialog.py:274; nova_navigator/dialogs/files_dialog.py:29-50",
        tag="boundary",
    )


def _dialogs() -> Iterator[Pair]:
    box = "nova_widgets/dialog.py:45-50"
    yield Pair("dialog.body", "dialog: body text", "$foreground", _DLG, _T, box)
    yield Pair("dialog.border", "dialog: border", "$accent", _DLG, _G, box)
    yield Pair("dialog.title", "dialog: title", "$accent", _DLG, _T, "nova_widgets/custom_border.py:30-42")
    for variant in _VARIANTS:
        bg = _layers(f"${variant}-darken-3")
        source = "nova_widgets/message_box.py:23-33"
        yield Pair(f"dialog.{variant}.body", f"{variant} message box: body", "$foreground", bg, _T, source)
        yield Pair(f"dialog.{variant}.border", f"{variant} message box: border", "$accent", bg, _G, source)
        yield Pair(f"dialog.{variant}.title", f"{variant} message box: title", "$accent", bg, _T, source)
    response = "nova_navigator/dialogs/response_dialog.py:37-39 (as given by the design; confirm against lines 32-45)"
    yield Pair("dialog.response.body", "response dialog: body", "$text", _layers("$error-darken-2"), _T, response)
    yield Pair("dialog.response.border", "response dialog: border", "$accent", _layers("$error-darken-2"), _G, response)
    yield Pair("dialog.response.title", "response dialog: title", "$accent", _layers("$error-darken-2"), _T, response)
    popup = "nova_widgets/popup_widget.py:32-34"
    yield Pair("popup.body", "popup panel: text", "$foreground", _PANEL, _T, popup)
    yield Pair("popup.border", "popup panel: border", "$foreground", _PANEL, _G, popup)
    bm = "nova_navigator/dialogs/bookmarks_dialog.py:34-44"
    yield Pair("bookmarks.edit", "bookmarks: edit button", "$text-muted", _layers("$panel-lighten-1"), _D, bm)
    yield Pair("bookmarks.edit.hover", "bookmarks: edit button, hovered", "$text", _layers("$accent"), _T, bm)
    jobs = "nova_navigator/dialogs/jobs_dialog.py:453-470"
    yield Pair("jobs.clear-all", "jobs: clear all button", "$text-muted", _layers("$panel-lighten-1"), _D, jobs)
    states = (
        ("running", (Layer("$panel"),), "nova_navigator/dialogs/jobs_dialog.py:88"),
        ("completed", (Layer("$panel"), Layer("$success 20%")), "nova_navigator/dialogs/jobs_dialog.py:89"),
        ("canceled", (Layer("$panel"), Layer("$error 15%")), "nova_navigator/dialogs/jobs_dialog.py:90"),
        ("failed", (Layer("$panel"), Layer("$error 20%")), "nova_navigator/dialogs/jobs_dialog.py:91"),
    )
    for name, bg, source in states:
        yield Pair(f"jobs.row.{name}.text", f"jobs: {name} row text", "$foreground", bg, _T, source)
        yield Pair(f"jobs.row.{name}.muted", f"jobs: {name} row secondary text", "$text-muted", bg, _D, "nova_navigator/dialogs/jobs_dialog.py:93")
    yield Pair("jobs.row.failed.error", "jobs: error text", "$error", states[3][1], _T, "nova_navigator/dialogs/jobs_dialog.py:94")
    yield Pair("jobs.row.completed.skipped", "jobs: skipped text", "$warning", states[1][1], _T, "nova_navigator/dialogs/jobs_dialog.py:95")
    yield Pair("jobs.row.running.bar-fill", "jobs: progress bar", "$primary", states[0][1], _G, "nova_navigator/dialogs/jobs_dialog.py:96")
    yield Pair("jobs.row.completed.bar-complete", "jobs: completed bar", "$success", states[1][1], _G, "nova_navigator/dialogs/jobs_dialog.py:97")
    yield Pair("localcopies.empty", "local copies: empty text", "$text-muted", _DLG, _D, "nova_navigator/dialogs/local_copies_dialog.py:48-52")
    yield Pair("modeleditor.comment", "model editor: comment text", "$text-muted", _DLG, _D, "nova_navigator/widgets/model_editor.py:60-64")
    kb = "nova_widgets/keybindings_dialog.py"
    yield Pair("keybindings.badge", "keybindings: key badge", "$foreground", _layers("$surface-lighten-1"), _T, f"{kb}:140-144,45")
    yield Pair("keybindings.label", "keybindings: description and status label", "$text-muted", _DLG, _D, f"{kb}:128-138,42,44")
    yield Pair("keybindings.sequence", "keybindings: captured sequence", "$primary", _DLG, _T, f"{kb}:43")
    toast = "textual/widgets/_toast.py:40-90"
    yield Pair("toast.body", "toast: body text", "$foreground", _layers("$panel-lighten-1"), _T, toast)
    for severity, variant in (("information", "success"), ("warning", "warning"), ("error", "error")):
        yield Pair(f"toast.title.{severity}", f"toast {severity}: title", f"$text-{variant}", _layers("$panel-lighten-1"), _T, toast)
        yield Pair(f"toast.edge.{severity}", f"toast {severity}: left edge", f"${variant}", _layers("$panel-lighten-1"), _G, toast)


def _bars() -> Iterator[Pair]:
    hint = "nova_widgets/keymap/hint_bar.py:41-54,106-130"
    yield Pair("hintbar.text", "hint bar: labels", "$foreground", _PANEL, _T, hint)
    yield Pair("hintbar.key", "hint bar: key chip (bold reverse)", "$panel", _layers("$foreground"), _T, hint)
    yield Pair("hintbar.chord", "hint bar: chord prefix", "$warning", _PANEL, _T, hint)
    yield Pair("hintbar.hint-dim", "hint bar: dim '[Esc] cancel'", "$foreground", _PANEL, _D, hint, dim=True)
    footer = "textual/widgets/_footer.py:35-65,145-200; textual/design.py:455-468"
    yield Pair("footer.key", "footer: key", "$footer-key-foreground", _layers("$footer-background"), _T, footer)
    yield Pair("footer.description", "footer: description", "$footer-description-foreground", _layers("$footer-background"), _T, footer)


def _editor() -> Iterator[Pair]:
    widget = "nova_editor/widget/_text_area.py:2502-2513; nova_widgets/theme/build.py:71-91"
    base = _layers("$syntax-background")
    cursor_line = _layers("$syntax-background", "$syntax-cursor-line-background")
    yield Pair("editor.text", "editor: text", "$syntax-foreground", base, _T, widget)
    for group in SYNTAX_TOKENS:
        kind = _D if group == "comment" else _T
        yield Pair(f"editor.token.{group}.base", f"editor token {group}", f"$syntax-{group}", base, kind, widget)
        yield Pair(f"editor.token.{group}.cursor-line", f"editor token {group}, current line", f"$syntax-{group}", cursor_line, kind, widget)
    yield Pair("editor.gutter", "editor: line numbers", "$syntax-gutter-foreground", base, _D, widget)
    yield Pair("editor.gutter.cursor-line", "editor: current line number", "$syntax-gutter-foreground", cursor_line, _T, widget)
    yield Pair("editor.selection", "editor: selected text", "$syntax-foreground", _layers("$syntax-background", "$syntax-selection-background"), _T, widget)
    yield Pair("editor.cursor", "editor: cursor", "$syntax-cursor-foreground", _layers("$syntax-cursor-background"), _T, widget)
    yield Pair("editor.bracket", "editor: matching bracket", "$syntax-foreground", _layers("$syntax-background", "$syntax-bracket-match-background"), _T, widget)
    yield Pair("editor.border", "editor: frame", "$border-blurred", _layers("$surface"), _G, "nova_editor/widget/_text_area.py:375")
    yield Pair("editor.border.focus", "editor: frame, focused", "$border", _layers("$surface"), _G, "nova_editor/widget/_text_area.py:418")
    yield Pair("editor.status", "editor: status line", "$text", _PANEL, _T, "nova_editor/screen.py:99-103")
    hexv = "nova_editor/widget/hex_view.py:81-121 (background taken from the design, confirm)"
    yield Pair("editor.hex.offset", "hex view: offsets", "$foreground 50%", _layers("$surface"), _D, hexv)
    yield Pair("editor.hex.separator", "hex view: separators", "$foreground 40%", _layers("$surface"), _D, hexv)
    yield Pair("editor.placeholder", "editor: placeholder", "$text 40%", base, _D, "nova_editor/widget/_text_area.py:414")
    yield Pair("editor.suggestion", "editor: suggestion", "$text-muted", base, _D, "nova_editor/widget/_text_area.py:410")


def _terminal() -> Iterator[Pair]:
    source = "nova_navigator/terminal/terminal.py:264-269; nova_navigator/terminal/palette.py:46-59"
    ground = _layers("$term-background")
    yield Pair("terminal.default", "terminal: default text", "$term-foreground", ground, _T, source)
    tones = {"black": "dark", "bright-black": "dark", "white": "light", "bright-white": "light"}
    for name in _ANSI_NAMES:
        yield Pair(f"terminal.ansi.{name}", f"terminal: ANSI {name}", f"$term-{name}", ground, _G, source, tag="ansi", skip_when=tones.get(name, ""))


_COVERS: dict[str, tuple[str, ...]] = {
    "pane.row.default.blurred": ("nn.tcss|DirectoryBrowser|background|$surface", "nn.tcss|DirectoryBrowser|color|$foreground"),
    "pane.row.default.focused": ("nn.tcss|DirectoryBrowser:focus|background-tint|$foreground 5%",),
    "pane.row.default.cursor-focused": ("nn.tcss|DirectoryBrowser:focus .cursor|background|$accent-darken-3",),
    "pane.row.default.cursor-blurred": ("nn.tcss|DirectoryBrowser .cursor|background|$background-lighten-2",),
    "pane.row.default.hidden.focused": ("nn.tcss|DirectoryBrowser .highlight-hidden|text-style|dim",),
    "pane.row.executable.focused": ("nn.tcss|DirectoryBrowser .highlight-executable|color|$ft-executable",),
    "pane.row.broken-symlink.focused": ("nn.tcss|DirectoryBrowser .highlight-broken-symlink|color|$ft-broken-symlink",),
    "pane.row.selected": ("nn.tcss|DirectoryBrowser .highlight-selected|color|$primary-lighten-3", "nn.tcss|DirectoryBrowser .highlight-selected|background|$primary-darken-1"),
    "pane.row.compare.left-only.focused": ("*|*.highlight-left-only|color|$warning",),
    "pane.row.compare.right-only.focused": ("*|*.highlight-right-only|color|$accent",),
    "pane.row.compare.different.focused": ("*|*.highlight-different|color|$error",),
    "pane.border.blurred": ("*|DirectoryBrowser|border|round $border-blurred", "nn.tcss|#pane-*|border|round $border-blurred"),
    "pane.border.focused": ("nn.tcss|#pane-*|border|round $accent",),
    "pane.border.sync": ("nn.tcss|#pane-*|border|round $success",),
    "pane.border.sync-focused": ("nn.tcss|#pane-*|border|round $success-lighten-2",),
    "pane.filter.label": ("nn.tcss|FilterWidget Static|background|$error-darken-2",),
    "pane.filter.input": ("nn.tcss|FilterWidget Input|background|$error",),
    "pane.filter.button": ("nn.tcss|FilterWidget Button|background|$error-darken-2",),
    "sidebar.item": ("*SideBar:SideBar|*|background|$background-lighten-2",),
    "sidebar.item.hover": ("*SideBarButton*|*hover|background|$accent",),
}


def _all() -> Iterator[Pair]:
    for group in (_pane, _menus, _buttons, _inputs, _dialogs, _bars, _editor, _terminal):
        yield from group()


PAIRS: tuple[Pair, ...] = tuple(replace(pair, covers=_COVERS.get(pair.id, pair.covers)) for pair in _all())
"""Every declared pair; ``covers`` lists the CSS rule-id patterns each pair accounts for (Task 3)."""
