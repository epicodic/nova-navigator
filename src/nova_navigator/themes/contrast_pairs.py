"""Declared element -> (foreground, background layers, kind) pairs for the theme contrast check (REQ-21).

The table names navigator, widget and editor elements, so it lives in the navigator.
Backgrounds: the engine always starts from ``$background``; rows list only the layers above it.
Every colour-bearing CSS declaration is accounted for by ``COVERS`` or the ignore list of the cross-check test.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from nova_widgets.theme.contrast import Kind, Layer, Pair
from nova_widgets.theme.schema import FILETYPE_KEYS, SYNTAX_TOKENS, TERMINAL_KEYS

_T = Kind.TEXT
_D = Kind.DIM
_G = Kind.GRAPHIC
_LABEL = Kind.LABEL
_MARK = Kind.MARK
_FAINT = Kind.FAINT
_SEMANTIC = Kind.SEMANTIC
_INACTIVE = Kind.INACTIVE
_FIELD = Kind.FIELD
_FOCUSED = (Layer("$surface"), Layer("$foreground 2%", tint=True))
_BLURRED = (Layer("$surface"),)
_CURSOR_FOCUSED = (Layer("$cursor"),)
_CURSOR_BLURRED = (Layer("$cursor-blurred"),)
_SELECTED = (Layer("$selected"),)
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


_DLG: tuple[Layer, ...] = _layers("$dialog")


def _pane() -> Iterator[Pair]:
    for key in FILETYPE_KEYS:
        for state, bg in _ROW_STATES:
            fg = "$on-" + state.replace("cursor-focused", "cursor") if state.startswith("cursor") else f"$ft-{key}"
            yield Pair(f"pane.row.{key}.{state}", f"pane row, file type {key}, {state}", fg, bg, _T, _ROW_SRC)
            yield Pair(
                f"pane.row.{key}.hidden.{state}",
                f"pane row, hidden {key}, {state}",
                fg,
                bg,
                _D,
                "nova_navigator/nn.tcss:42-44",
                dim=True,
            )
    for suffix, bg in (("", _SELECTED), ("-cursor-focused", _CURSOR_FOCUSED), ("-cursor-blurred", _CURSOR_BLURRED)):
        yield Pair(
            f"pane.row.selected{suffix}",
            f"pane row, selected{suffix.replace('-', ' ')}",
            "$on-selected" if suffix == "" else "$on-" + suffix[1:].replace("cursor-focused", "cursor"),
            bg,
            _T,
            "nova_navigator/nn.tcss:48-51; directory_browser.py:1054-1055",
        )
    for name, colour in (("left-only", "$compare-left-only"), ("right-only", "$compare-right-only"), ("different", "$compare-different")):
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
        ("sync-focused", "$success-strong", _FOCUSED, "nova_navigator/nn.tcss:179-186"),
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
    yield Pair("pane.filter.label", "filter bar: label", "$foreground", _layers("$error-tint"), _T, filt)
    input_bg = (Layer("$surface"), Layer("$foreground 5%", tint=True))  # Textual Input:focus background-tint, verified by rendering
    yield Pair("pane.filter.input", "filter bar: input text", "$foreground", input_bg, _T, filt)
    yield Pair("pane.filter.placeholder", "filter bar: placeholder", "$foreground 70%", input_bg, _D, filt)
    yield Pair("pane.filter.button", "filter bar: button", "auto 90%", _layers("$error-tint"), _T, filt)
    yield Pair("pane.filter.input-edge", "filter bar: input edge", "$border-blurred", _layers("$error-tint"), _G, "textual/widgets/_input.py:191", tag="boundary")
    yield Pair("pane.filter.input-edge-focus", "filter bar: focused input edge", "$border", _layers("$error-tint"), _G, "textual/widgets/_input.py:207", tag="boundary")
    side = "nova_navigator/widgets/side_bar.py:7-17,30-36"
    yield Pair("sidebar.item", "side bar icon", "$foreground", _layers("$surface"), _T, side)
    yield Pair("sidebar.item.hover", "side bar icon, hovered", "$on-accent", _layers("$accent"), _T, side)


def _menus() -> Iterator[Pair]:
    menu = "nova_widgets/menu/_menu.py"
    yield Pair("menu.label", "open menu: item label", "$on-primary", _layers("$primary"), _T, f"{menu}:52,360")
    yield Pair("menu.shortcut", "open menu: shortcut column", "$on-primary 80%", _layers("$primary"), _D, f"{menu}:63-64,391-392")
    yield Pair("menu.disabled", "open menu: disabled item", "$on-primary 72%", _layers("$primary"), _D, f"{menu}:59-62,361-362")
    yield Pair("menu.highlight", "open menu: highlighted item", "$on-accent", _layers("$accent"), _T, f"{menu}:54-56,363-364")
    yield Pair("menu.highlight.shortcut", "open menu: highlighted shortcut", "$on-accent", _layers("$accent"), _T, f"{menu}:63-64")
    yield Pair("menu.border", "open menu: border glyphs", "$on-primary", _layers("$primary"), _G, f"{menu}:339-346")
    bar = "nova_widgets/menu/_menu_bar.py"
    yield Pair("menubar.item", "menu bar item", "$foreground", _layers("$panel"), _T, f"{bar}:73-80")
    yield Pair("menubar.item.hover", "menu bar item, hovered", "$on-secondary", _layers("$secondary"), _T, f"{bar}:21-24")
    yield Pair("menubar.item.active", "menu bar item, active (also the logo glyph)", "$on-primary", _layers("$primary"), _T, f"{bar}:26-29")
    yield Pair("icon.hover", "animated icon, hovered", "$on-secondary", _layers("$secondary"), _T, "nova_widgets/animated_icon.py:19-27")


_BUTTONS = (
    ("default", "$surface", "primary"),
    ("primary", "$primary-tint", "primary"),
    ("success", "$success-tint", "success"),
    ("warning", "$warning-tint", "warning"),
    ("error", "$error-tint", "error"),
)


def _buttons() -> Iterator[Pair]:
    textual = "textual/widgets/_button.py:125-186; nova_widgets/flat_widgets.py:29-45"
    flat = "nova_widgets/flat_widgets.py:46-96"
    for name, normal_bg, role in _BUTTONS:
        accent = f"${role}"
        states = (
            ("normal", "$foreground", normal_bg, _T, textual, "$dialog-edge"),
            ("focus", f"$on-{role}", accent, _T, flat, f"$dialog-{role}"),
            ("hover", f"$on-{role}", f"${role}-hover", _T, flat, f"$dialog-{role}-hover"),
        )
        for state, fg, bg, kind, source, edge in states:
            yield Pair(f"button.{name}.{state}", f"button {name}, {state}: label", fg, _layers(bg), kind, source)
            yield Pair(f"button.{name}.{state}.edge", f"button {name}, {state}: edge against the dialog", edge, _DLG, _G, source, tag="boundary")
        yield Pair(f"button.{name}.disabled", f"button {name}, disabled: label", "$foreground 70%", _layers(normal_bg), _D, "nova_widgets/flat_widgets.py:29-35")


def _inputs() -> Iterator[Pair]:
    flat = "nova_widgets/flat_widgets.py:166-175"
    textual = "textual/widgets/_input.py:185-230"
    focus = (Layer("$primary 12%"),)
    yield Pair("input.text", "input: text", "$foreground", _layers("$surface"), _T, f"{textual}; {flat}")
    yield Pair("input.focus.text", "input, focused: text", "$foreground", focus, _T, flat)
    yield Pair("input.placeholder", "input: placeholder", "$foreground 70%", _layers("$surface"), _D, flat)
    yield Pair("input.focus.placeholder", "input, focused: placeholder", "$foreground 70%", focus, _D, flat)
    yield Pair("input.edge", "input: frame against the dialog", "$dialog-edge", _DLG, _G, flat, tag="boundary")
    yield Pair("input.focus.edge", "input, focused: frame against the dialog", "$dialog-primary", _DLG, _G, flat, tag="boundary")
    yield Pair("input.invalid.edge", "input, invalid: frame", "$dialog-error", _DLG, _G, flat)
    yield Pair("input.invalid.focus.edge", "input, invalid and focused: frame", "$dialog-error", _DLG, _G, flat)
    yield Pair("input.selection", "input: selected text", "$input-selection-foreground", (Layer("$surface"), Layer("$input-selection-background")), _T, "textual/design.py:477-483")
    yield Pair("input.cursor", "input: cursor", "$input-cursor-foreground", _layers("$input-cursor-background"), _T, "textual/design.py:470-475")
    yield Pair(
        "listing.edge",
        "list/table frame against the dialog",
        "$dialog-edge",
        _DLG,
        _G,
        "nova_widgets/theme_picker.py:23; nova_widgets/file_dialog.py:274; nova_navigator/dialogs/files_dialog.py:29-50",
        tag="boundary",
    )


def _dialogs() -> Iterator[Pair]:
    box = "nova_widgets/dialog.py:45-50"
    yield Pair("dialog.body", "dialog: body text", "$on-dialog", _DLG, _T, box)
    yield Pair("dialog.border", "dialog: border", "$dialog-border", _DLG, _G, box)
    yield Pair("dialog.title", "dialog: title", "$dialog-title", _DLG, _T, "nova_widgets/dialog.py:45-50")
    for variant in _VARIANTS:
        source = "nova_widgets/message_box.py:23-33"
        yield Pair(f"dialog.{variant}.border", f"{variant} message box: border", f"$dialog-{variant}", _DLG, _G, source)
        yield Pair(f"dialog.{variant}.title", f"{variant} message box: title", f"$dialog-{variant}", _DLG, _T, source)
    response = "nova_navigator/dialogs/response_dialog.py:37-39 (as given by the design; confirm against lines 32-45)"
    yield Pair("dialog.response.body", "response dialog: body", "$on-dialog", _DLG, _T, response)
    yield Pair("dialog.response.border", "response dialog: border", "$dialog-error", _DLG, _G, response)
    yield Pair("dialog.response.title", "response dialog: title", "$dialog-error", _DLG, _T, response)
    popup = "nova_widgets/popup_widget.py:32-34"
    yield Pair("popup.body", "popup panel: text", "$foreground", _PANEL, _T, popup)
    yield Pair("popup.border", "popup panel: border", "$foreground", _PANEL, _G, popup)
    yield Pair("popup.title", "popup panel: title (drawn in the border colour)", "$foreground", _PANEL, _T, "nova_widgets/custom_border.py:30-42; popup_widget.py:34")
    bm = "nova_navigator/dialogs/bookmarks_dialog.py:34-44"
    yield Pair("bookmarks.edit", "bookmarks: edit button", "$on-secondary", _layers("$secondary"), _T, bm)
    yield Pair("bookmarks.edit.hover", "bookmarks: edit button, hovered", "$on-accent", _layers("$accent"), _T, bm)
    jobs = "nova_navigator/dialogs/jobs_dialog.py:453-470"
    yield Pair("jobs.clear-all", "jobs: clear all button", "$on-secondary", _layers("$secondary"), _T, jobs)
    states = (
        ("running", (Layer("$panel"),), "nova_navigator/dialogs/jobs_dialog.py:88"),
        ("completed", (Layer("$panel"), Layer("$success 5%")), "nova_navigator/dialogs/jobs_dialog.py:89"),
        ("canceled", (Layer("$panel"), Layer("$error 5%")), "nova_navigator/dialogs/jobs_dialog.py:90"),
        ("failed", (Layer("$panel"), Layer("$error 5%")), "nova_navigator/dialogs/jobs_dialog.py:91"),
    )
    for name, bg, source in states:
        yield Pair(f"jobs.row.{name}.text", f"jobs: {name} row text", "$foreground", bg, _T, source)
        yield Pair(f"jobs.row.{name}.muted", f"jobs: {name} row secondary text", "$foreground 75%", bg, _D, "nova_navigator/dialogs/jobs_dialog.py:93")
    yield Pair("jobs.row.failed.error", "jobs: error text", "$error", states[3][1], _T, "nova_navigator/dialogs/jobs_dialog.py:94")
    yield Pair("jobs.row.completed.skipped", "jobs: skipped text", "$warning", states[1][1], _T, "nova_navigator/dialogs/jobs_dialog.py:95")
    yield Pair("jobs.row.running.bar-fill", "jobs: progress bar", "$primary", states[0][1], _G, "nova_navigator/dialogs/jobs_dialog.py:96")
    yield Pair("jobs.row.completed.bar-complete", "jobs: completed bar", "$success", states[1][1], _G, "nova_navigator/dialogs/jobs_dialog.py:97")
    yield Pair("localcopies.empty", "local copies: empty text", "$on-dialog 75%", _DLG, _D, "nova_navigator/dialogs/local_copies_dialog.py:48-52")
    yield Pair("modeleditor.comment", "model editor: comment text", "$on-dialog 75%", _DLG, _D, "nova_navigator/widgets/model_editor.py:60-64")
    kb = "nova_widgets/keybindings_dialog.py"
    yield Pair("keybindings.badge", "keybindings: key badge", "$foreground", _layers("$panel"), _T, f"{kb}:140-144,45")
    yield Pair("keybindings.label", "keybindings: description and status label", "$on-dialog 75%", _DLG, _D, f"{kb}:128-138,42,44")
    yield Pair("keybindings.sequence", "keybindings: captured sequence", "$on-dialog", _DLG, _T, f"{kb}:43")
    toast = "nova_widgets/theme/textual_widgets.tcss:Toast; textual/widgets/_toast.py:40-90"
    yield Pair("toast.body", "toast: body text", "$foreground", _PANEL, _T, toast)
    for severity, variant in (("information", "success"), ("warning", "warning"), ("error", "error")):
        yield Pair(f"toast.title.{severity}", f"toast {severity}: title", f"${variant}", _PANEL, _T, toast)
        yield Pair(f"toast.edge.{severity}", f"toast {severity}: left edge", f"${variant}", _PANEL, _G, toast)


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
    yield Pair("editor.status", "editor: status line", "$foreground", _PANEL, _T, "nova_editor/screen.py:99-103")
    hexv = "nova_editor/widget/hex_view.py:81-121 (background taken from the design, confirm)"
    yield Pair("editor.hex.offset", "hex view: offsets", "$foreground 75%", _layers("$surface"), _D, hexv)
    yield Pair("editor.hex.separator", "hex view: separators", "$foreground 70%", _layers("$surface"), _D, hexv)
    yield Pair("editor.placeholder", "editor: placeholder", "$foreground 70%", base, _D, "nova_editor/widget/_text_area.py:414")
    yield Pair("editor.suggestion", "editor: suggestion", "$foreground 75%", base, _D, "nova_editor/widget/_text_area.py:410")


def _terminal() -> Iterator[Pair]:
    source = "nova_navigator/terminal/terminal.py:264-269; nova_navigator/terminal/palette.py:46-59"
    ground = _layers("$term-background")
    yield Pair("terminal.default", "terminal: default text", "$term-foreground", ground, _T, source)
    tones = {"black": "dark", "bright-black": "dark", "white": "light", "bright-white": "light"}
    for name in _ANSI_NAMES:
        yield Pair(f"terminal.ansi.{name}", f"terminal: ANSI {name}", f"$term-{name}", ground, _G, source, tag="ansi", skip_when=tones.get(name, ""), bg_tone=name in tones)


def _extra() -> Iterator[Pair]:
    hexv = "nova_editor/widget/hex_view.py:81-121"
    yield Pair("editor.hex.text", "hex view: bytes", "$foreground", _layers("$surface"), _T, hexv)
    yield Pair("editor.hex.mark", "hex view: marked bytes", "$on-selected", _layers("$surface", "$selected"), _T, hexv)
    yield Pair("editor.hex.selection", "hex view: selected bytes", "$input-selection-foreground", _layers("$surface", "$input-selection-background"), _T, hexv)
    yield Pair("editor.hex.cursor", "hex view: cursor", "$input-cursor-foreground", _layers("$surface", "$input-cursor-background"), _T, hexv)
    flat = "nova_widgets/flat_widgets.py:Select|Checkbox|Input"
    yield Pair("select.focus", "select: current value, focused", "$foreground", _layers("$surface", "$primary 12%"), _T, flat)
    yield Pair("select.edge", "select: edge, blurred", "$dialog-edge", _DLG, _G, flat, tag="boundary")
    yield Pair("select.focus.edge", "select: edge, focused", "$dialog-primary", _DLG, _G, flat, tag="boundary")
    yield Pair("checkbox.focus", "checkbox: label, focused", "$foreground", _layers("$primary 12%"), _T, flat)
    yield Pair("checkbox.focus.edge", "checkbox: edge, focused", "$dialog-primary", _DLG, _G, flat, tag="boundary")
    yield Pair("listing.text", "file listing: row text", "$foreground", _layers("$surface"), _T, "nova_navigator/dialogs/files_dialog.py:29-50")
    yield Pair("dialog.muted", "dialog: muted status text", "$on-dialog 75%", _DLG, _D, "nova_navigator/dialogs/icon_picker_dialog.py:76-78")
    goto = "nova_editor/goto_popup.py:131-137"
    yield Pair("popup.message", "goto popup: message text", "$foreground 75%", _PANEL, _D, goto)
    yield Pair("popup.message.error", "goto popup: error message", "$error", _PANEL, _T, goto)
    jobs = "nova_navigator/dialogs/jobs_dialog.py:99-100,200-201,277-280"
    yield Pair("jobs.row.action", "jobs: row action button", "$on-secondary", _layers("$secondary"), _T, jobs)
    yield Pair("jobs.row.action.hover", "jobs: row action button, hovered", "$on-primary", _layers("$primary"), _T, jobs)
    yield Pair("icon.cell.selected", "icon picker: selected cell", "$on-primary", _layers("$primary"), _T, "nova_navigator/dialogs/icon_picker_dialog.py:72-74")
    yield Pair("icon.cell.hover", "icon picker: hovered cell", "$foreground", _layers("$accent 15%"), _T, "nova_navigator/dialogs/icon_picker_dialog.py:68-70")


COVERS: dict[str, tuple[str, ...]] = {
    "pane.row.default.blurred": ("nn.tcss|DirectoryBrowser|background|$surface", "nn.tcss|DirectoryBrowser|color|$foreground"),
    "pane.row.default.focused": ("nn.tcss|DirectoryBrowser:focus|background-tint|$foreground 2%",),
    "pane.row.default.cursor-focused": ("nn.tcss|DirectoryBrowser:focus .cursor|background|$cursor", "nn.tcss|DirectoryBrowser:focus .cursor|color|$on-cursor"),
    "pane.row.default.cursor-blurred": ("nn.tcss|DirectoryBrowser .cursor|background|$cursor-blurred", "nn.tcss|DirectoryBrowser .cursor|color|$on-cursor-blurred"),
    "pane.row.default.hidden.focused": ("nn.tcss|DirectoryBrowser .highlight-hidden|text-style|dim",),
    "pane.row.executable.focused": ("nn.tcss|DirectoryBrowser .highlight-executable|color|$ft-executable",),
    "pane.row.broken-symlink.focused": ("nn.tcss|DirectoryBrowser .highlight-broken-symlink|color|$ft-broken-symlink",),
    "pane.row.selected": ("nn.tcss|DirectoryBrowser .highlight-selected|color|$on-selected", "nn.tcss|DirectoryBrowser .highlight-selected|background|$selected"),
    "pane.row.compare.left-only.focused": ("*|*.highlight-left-only|color|$compare-left-only",),
    "pane.row.compare.right-only.focused": ("*|*.highlight-right-only|color|$compare-right-only",),
    "pane.row.compare.different.focused": ("*|*.highlight-different|color|$compare-different",),
    "pane.border.blurred": ("*|DirectoryBrowser|border|round $border-blurred", "nn.tcss|#pane-*|border|round $border-blurred"),
    "pane.border.focused": ("nn.tcss|#pane-*|border|round $accent",),
    "pane.border.sync": ("nn.tcss|#pane-*|border|round $success",),
    "pane.border.sync-focused": ("nn.tcss|#pane-*|border|round $success-strong",),
    "pane.filter.label": ("nn.tcss|FilterWidget Static|background|$error-tint",),
    "pane.filter.button": ("nn.tcss|FilterWidget Button|background|$error-tint",),
    "sidebar.item": ("*|SideBar|background|$surface",),
    "sidebar.item.hover": ("*SideBarButton*|*hover|background|$accent", "*SideBarButton*|*hover|color|$on-accent"),
    "menu.label": ("*|Menu|background|$primary", "*|Menu|color|$on-primary"),
    "menu.highlight": ("*|Menu .highlight|background|$accent", "*|Menu .highlight|color|$on-accent"),
    "menu.disabled": ("*|Menu .disabled|color|$on-primary 72%",),
    "menu.shortcut": ("*|Menu .shortcut|color|$on-primary 80%",),
    "menubar.item": ("*|MenuBar|background|$panel", "*|MenuBar|color|$foreground"),
    "menubar.item.hover": ("*|MenuBarItem:hover|background|$secondary", "*|MenuBarItem:hover|color|$on-secondary"),
    "menubar.item.active": ("*|MenuBarItem.-active|background|$primary", "*|MenuBarItem.-active|color|$on-primary"),
    "icon.hover": ("*|AnimatedIcon:hover|background|$secondary", "*|AnimatedIcon:hover|color|$on-secondary"),
    "icon.cell.selected": ("*|IconPickerDialog .icon-cell.-selected|background|$primary", "*|IconPickerDialog .icon-cell.-selected|color|$on-primary"),
    "icon.cell.hover": ("*|IconPickerDialog .icon-cell:hover|background|$accent 15%",),
    "input.text": ("*|CopyMoveFilesDialog #destination|background|$surface", "*|CopyMoveFilesDialog #filter_pattern|background|$surface"),
    "input.focus.text": ("*|Input:focus|background|$primary 12%",),
    "input.edge": (
        "*|Input|border|inner $border-blurred",
        "*|#dialog_box Input|border|inner $dialog-edge",
        "*|CopyMoveFilesDialog #destination|border|inner $dialog-edge",
        "*|CopyMoveFilesDialog #filter_pattern|border|inner $dialog-edge",
    ),
    "input.focus.edge": ("*|Input:focus|border|inner $primary", "*|#dialog_box Input:focus|border|inner $dialog-primary"),
    "select.focus": ("*|Select:focus > SelectCurrent|background|$primary 12%",),
    "select.edge": ("*|Select > SelectCurrent|border|inner $border-blurred", "*|#dialog_box Select > SelectCurrent|border|inner $dialog-edge"),
    "select.focus.edge": ("*|Select:focus > SelectCurrent|border|inner $primary", "*|#dialog_box Select:focus > SelectCurrent|border|inner $dialog-primary"),
    "checkbox.focus": ("*|Checkbox:focus|background|$primary 12%",),
    "checkbox.focus.edge": ("*|Checkbox:focus|border|inner $primary", "*|#dialog_box Checkbox:focus|border|inner $dialog-primary"),
    "listing.edge": (
        "*|ConnectToDialog #remote_list|border|inner $dialog-edge",
        "*|EditRemotesDialog #remote_list|border|inner $dialog-edge",
        "*|CopyMoveFilesDialog NoSelectListView|border|inner $dialog-edge",
        "*|ThemePicker ListView|border|inner $dialog-edge",
        "*|FileDialog _FileListing|border|inner $dialog-edge",
    ),
    "listing.text": ("*|CopyMoveFilesDialog NoSelectListView|background|$surface",),
    "dialog.body": ("*|Dialog #dialog_box|background|$dialog", "*|Dialog #dialog_box|color|$on-dialog"),
    "dialog.border": ("*|Dialog #dialog_box|border|round $dialog-border",),
    "dialog.title": ("*|Dialog #dialog_box|border-title-color|$dialog-title",),
    "dialog.error.border": ("*|MessageBox #dialog_box.-error|border|round $dialog-error",),
    "dialog.error.title": ("*|MessageBox #dialog_box.-error|border-title-color|$dialog-error",),
    "dialog.success.border": ("*|MessageBox #dialog_box.-success|border|round $dialog-success",),
    "dialog.success.title": ("*|MessageBox #dialog_box.-success|border-title-color|$dialog-success",),
    "dialog.warning.border": ("*|MessageBox #dialog_box.-warning|border|round $dialog-warning",),
    "dialog.warning.title": ("*|MessageBox #dialog_box.-warning|border-title-color|$dialog-warning",),
    "dialog.response.body": (
        "*|ResponseDialog #dialog_box|background|$dialog",
        "*|ResponseDialog #dialog_box|color|$on-dialog",
        "*|OverwriteResponseDialog #file_info|color|$on-dialog",
    ),
    "dialog.response.border": ("*|ResponseDialog #dialog_box|border|round $dialog-error",),
    "dialog.response.title": ("*|ResponseDialog #dialog_box|border-title-color|$dialog-error",),
    "dialog.muted": ("*|IconPickerDialog #icon_status|color|$on-dialog 75%",),
    "popup.body": ("*|PopupWidget|background|$panel", "*|PopupWidget|color|$foreground"),
    "popup.border": ("*|PopupWidget|border|solid $foreground",),
    "popup.message": ("*|GotoPopup #goto_message|color|$foreground 75%",),
    "popup.message.error": ("*|GotoPopup #goto_message.-error|color|$error",),
    "bookmarks.edit": ("*|BookmarksDialog #btn_edit|background|$secondary", "*|BookmarksDialog #btn_edit|color|$on-secondary"),
    "bookmarks.edit.hover": ("*|BookmarksDialog #btn_edit:hover|background|$accent", "*|BookmarksDialog #btn_edit:hover|color|$on-accent"),
    "jobs.clear-all": ("*|JobsDialog #btn_clear_all|background|$secondary", "*|JobsDialog #btn_clear_all|color|$on-secondary"),
    "jobs.row.running.text": ("*|JobListView .job-list--running|background|$panel",),
    "jobs.row.completed.text": ("*|JobListView .job-list--completed|background|$success 5%",),
    "jobs.row.canceled.text": ("*|JobListView .job-list--canceled|background|$error 5%",),
    "jobs.row.failed.text": ("*|JobListView .job-list--failed|background|$error 5%",),
    "jobs.row.running.muted": ("*|JobListView .job-list--muted|color|$foreground 75%",),
    "jobs.row.completed.muted": ("*|JobListView .job-list--muted|color|$foreground 75%",),
    "jobs.row.canceled.muted": ("*|JobListView .job-list--muted|color|$foreground 75%",),
    "jobs.row.failed.muted": ("*|JobListView .job-list--muted|color|$foreground 75%",),
    "jobs.row.failed.error": ("*|JobListView .job-list--error|color|$error",),
    "jobs.row.completed.skipped": ("*|JobListView .job-list--skipped|color|$warning",),
    "jobs.row.running.bar-fill": ("*|JobListView .job-list--bar-fill|color|$primary",),
    "jobs.row.completed.bar-complete": ("*|JobListView .job-list--bar-complete|color|$success",),
    "jobs.row.action": ("*|JobListView .job-list--btn|background|$secondary",),
    "jobs.row.action.hover": ("*|JobListView .job-list--btn-hover|background|$primary",),
    "keybindings.badge": (
        "*|KeybindingsDialog .keybindings-dialog--key-badge|background|$panel",
        "*|KeybindingsDialog .keybindings-dialog--key-badge|color|$foreground",
        "*|KeyCaptureDialog .keybindings-dialog--key-badge|background|$panel",
        "*|KeyCaptureDialog .keybindings-dialog--key-badge|color|$foreground",
    ),
    "keybindings.label": (
        "*|KeybindingsDialog #description_label|color|$on-dialog 75%",
        "*|KeybindingsDialog #status_label|color|$on-dialog 75%",
        "*|KeyCaptureDialog #action_label|color|$on-dialog 75%",
        "*|KeyCaptureDialog #capture_hint|color|$on-dialog 75%",
    ),
    "keybindings.sequence": ("*|KeyCaptureDialog #sequence_display|color|$on-dialog",),
    "localcopies.empty": ("*|LocalCopiesDialog #local_copies_empty|color|$on-dialog 75%",),
    "modeleditor.comment": ("*|ModelEditor .me-comment|color|$on-dialog 75%",),
    "hintbar.text": ("*|HintBar|background|$panel", "*|HintBar|color|$foreground"),
    "hintbar.chord": ("*|HintBar .hint-bar--chord|color|$warning",),
    "terminal.default": ("*|Terminal|background|$term-background", "*|Terminal|color|$term-foreground"),
    "editor.status": ("*|#status_line|background|$panel", "*|#status_line|color|$foreground"),
    "editor.border": ("*|NovaTextArea|border|tall $border-blurred",),
    "editor.border.focus": ("*|NovaTextArea:focus|border|tall $border",),
    "editor.hex.text": ("*|HexView|background|$surface", "*|HexView|color|$foreground"),
    "editor.hex.offset": ("*|HexView .hex-view--offset|color|$foreground 75%",),
    "editor.hex.separator": ("*|HexView .hex-view--separator|color|$foreground 70%",),
    "editor.hex.selection": ("*|HexView .hex-view--selection|background|$input-selection-background", "*|HexView .hex-view--selection|color|$input-selection-foreground"),
    "editor.hex.cursor": (
        "*|HexView:ansi .hex-view--cursor|background|$input-cursor-background",
        "*|HexView:ansi .hex-view--cursor|color|$input-cursor-foreground",
        "*|HexView .hex-view--cursor|background|$input-cursor-background",
        "*|HexView .hex-view--cursor|color|$input-cursor-foreground",
    ),
    "editor.placeholder": ("nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea .text-area--placeholder|color|$foreground 70%",),
    "editor.suggestion": ("nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea .text-area--suggestion|color|$foreground 75%",),
}


def _button_covers() -> dict[str, tuple[str, ...]]:
    covers: dict[str, tuple[str, ...]] = {}
    for variant, role, base in (
        ("default", "primary", "Button.-style-flat"),
        ("primary", "primary", "Button.-style-flat.-primary"),
        ("success", "success", "Button.-style-flat.-success"),
        ("warning", "warning", "Button.-style-flat.-warning"),
        ("error", "error", "Button.-style-flat.-error"),
    ):
        normal = (f"*|{base}|color|$foreground",) + ((f"*|{base}|background|${role}-tint",) if variant != "default" else ())
        covers[f"button.{variant}.normal"] = normal
        covers[f"button.{variant}.normal.edge"] = (f"*|{base}|border|block $border-blurred", f"*|#dialog_box {base}|border|block $dialog-edge")
        covers[f"button.{variant}.focus"] = (f"*|{base}:focus|background|${role}", f"*|{base}:focus|color|$on-{role}")
        covers[f"button.{variant}.focus.edge"] = (f"*|{base}:focus|border|block ${role}", f"*|#dialog_box {base}:focus|border|block $dialog-{role}")
        covers[f"button.{variant}.hover"] = (f"*|{base}:hover|background|${role}-hover", f"*|{base}:hover|color|$on-{role}")
        covers[f"button.{variant}.hover.edge"] = (f"*|{base}:hover|border|block ${role}-hover", f"*|#dialog_box {base}:hover|border|block $dialog-{role}-hover")
    covers["button.default.disabled"] = ("*|Button.-style-flat:disabled|color|$foreground 70%",)
    return covers


COVERS.update(_button_covers())
COVERS.update(
    {
        "select.placeholder": ("*|SelectCurrent Static#label|color|$foreground 70%", "*|SelectCurrent .arrow|color|$foreground 70%"),
        "select.overlay.edge": ("*|#dialog_box Select > SelectOverlay|border|tall $dialog-edge",),
        "optionlist.disabled": ("*|SelectOverlay > .option-list--option-disabled|color|$foreground 70%",),
        "checkbox.glyph": (
            "*|Checkbox > .toggle--button|color|$foreground",
            "*|Checkbox > .toggle--button|background|transparent",
            "*|Checkbox.-on > .toggle--button|color|$foreground",
            "*|#dialog_box Checkbox > .toggle--button|color|$on-dialog",
            "*|#dialog_box Checkbox.-on > .toggle--button|color|$on-dialog",
        ),
        "datatable.header-cursor": ("*|DataTable > .datatable--header-cursor|background|$accent", "*|DataTable > .datatable--header-cursor|color|$on-accent"),
        "datatable.fixed": ("*|DataTable > .datatable--fixed|background|$secondary-tint",),
        "datatable.header-hover": ("*|DataTable > .datatable--header-hover|background|$secondary", "*|DataTable > .datatable--header-hover|color|$on-secondary"),
        "tab.inactive": ("textual_widgets.tcss|Tab|color|$on-dialog 75%",),
        "tab.active": ("textual_widgets.tcss|Tab:hover|color|$on-dialog", "textual_widgets.tcss|Tab.-active|color|$on-dialog"),
        "tab.disabled": ("textual_widgets.tcss|Tab:disabled|color|$on-dialog 70%",),
    },
)
COVERS.update(
    {
        "pane.filter.placeholder": ("nn.tcss|FilterWidget Input>.input--placeholder|color|$foreground 70%",),
        "input.placeholder": ("*|Input>.input--placeholder|color|$foreground 70%", "*|Input>.input--suggestion|color|$foreground 70%"),
        "input.invalid.edge": ("*|Input.-invalid|border|inner $error", "*|#dialog_box Input.-invalid|border|inner $dialog-error"),
        "input.invalid.focus.edge": ("*|Input.-invalid:focus|border|inner $error", "*|#dialog_box Input.-invalid:focus|border|inner $dialog-error"),
        "toast.body": ("textual_widgets.tcss|Toast|background|$panel",),
        "toast.title.information": ("textual_widgets.tcss|Toast.-information .toast--title|color|$success",),
        "toast.title.warning": ("textual_widgets.tcss|Toast.-warning .toast--title|color|$warning",),
        "toast.title.error": ("textual_widgets.tcss|Toast.-error .toast--title|color|$error",),
        "editor.hex.mark": ("*|HexView .hex-view--mark|background|$selected", "*|HexView .hex-view--mark|color|$on-selected"),
    },
)


def _textual() -> Iterator[Pair]:
    """Textual-owned widgets the navigator shows; their colours come from the ``$block-cursor-*`` family and ``$surface``."""
    cursor = (Layer("$block-cursor-background"),)
    blurred = (Layer("$block-cursor-blurred-background"),)
    hover = (Layer("$surface"), Layer("$block-hover-background"))
    lst = "textual/widgets/_list_view.py:25-60"
    for widget, source, bg in (
        ("list", lst, "$surface"),
        ("tree", "textual/widgets/_tree.py:60-120; nova_navigator/dialogs/bookmarks_dialog.py:25-30", "$panel"),
        ("optionlist", "textual/widgets/_option_list.py:60-120 (Select overlay)", "$surface"),
    ):
        yield Pair(f"{widget}.text", f"{widget}: row text", "$foreground", _layers(bg), _T, source)
        yield Pair(f"{widget}.cursor", f"{widget}: cursor row, focused", "$block-cursor-foreground", cursor, _T, source)
        yield Pair(f"{widget}.cursor.blurred", f"{widget}: cursor row, blurred", "$block-cursor-blurred-foreground", blurred, _T, source)
        yield Pair(f"{widget}.hover", f"{widget}: hovered row", "$foreground", (Layer(bg), Layer("$block-hover-background")), _T, source)
    data = "textual/widgets/_data_table.py:80-170"
    yield Pair("datatable.header", "table: header", "$foreground", _PANEL, _T, data)
    yield Pair("datatable.fixed", "table: fixed columns", "$foreground", _layers("$secondary-tint"), _T, data)
    yield Pair("datatable.even-row", "table: even row", "$foreground", _layers("$surface", "$surface-lighten-1 50%"), _T, data)
    yield Pair("datatable.cursor", "table: cursor, focused", "$block-cursor-foreground", cursor, _T, data)
    yield Pair("datatable.cursor.blurred", "table: cursor, blurred", "$block-cursor-blurred-foreground", blurred, _T, data)
    yield Pair("datatable.header-cursor", "table: header cursor", "$on-accent", _layers("$accent"), _T, data)
    yield Pair("datatable.header-hover", "table: header hover", "$on-secondary", _layers("$secondary"), _T, data)
    coll = "textual/widgets/_collapsible.py:20-70"
    yield Pair("collapsible.title", "collapsible: title", "$block-cursor-blurred-foreground", _layers("$surface"), _T, coll)
    yield Pair("collapsible.title.focus", "collapsible: title, focused", "$block-cursor-foreground", cursor, _T, coll)
    yield Pair("collapsible.title.hover", "collapsible: title, hovered", "$foreground", hover, _T, coll)
    sel = "textual/widgets/_select.py:150-260; nova_widgets/flat_widgets.py:Select"
    yield Pair("select.placeholder", "select: placeholder label and arrow", "$foreground 70%", _layers("$surface"), _D, sel)
    yield Pair("select.overlay.edge", "select: dropdown frame against the dialog", "$dialog-edge", _DLG, _G, sel, tag="boundary")
    yield Pair("optionlist.disabled", "select: disabled option", "$foreground 70%", _layers("$surface"), _D, sel)
    yield Pair("checkbox.glyph", "checkbox: box glyph", "$on-dialog", _DLG, _G, "nova_widgets/flat_widgets.py:Checkbox")
    tabs = "textual/widgets/_tabs.py:60-140; nova_widgets/theme/textual_widgets.tcss:Tab"
    yield Pair("tab.inactive", "tab: inactive label", "$on-dialog 75%", _DLG, _D, tabs)
    yield Pair("tab.active", "tab: active label", "$on-dialog", _DLG, _T, tabs)
    yield Pair("tab.disabled", "tab: disabled label", "$on-dialog 70%", _DLG, _D, tabs)
    yield Pair("tab.focus-active", "tab: active label, tab bar focused", "$block-cursor-foreground", cursor, _T, tabs)


def _all() -> Iterator[Pair]:
    for group in (_pane, _menus, _buttons, _inputs, _dialogs, _bars, _editor, _terminal, _extra, _textual):
        yield from group()


_SEMANTIC_IDS = frozenset({
    "dialog.error.title", "dialog.response.title", "jobs.row.failed.error", "toast.title.error", "toast.edge.error",
    "popup.message.error",
})  # fmt: skip
_MARK_IDS = frozenset({"pane.row.selected", "editor.hex.mark"})


def _reclassify(pair: Pair) -> Pair | None:
    """Assign the ACT14 pair kinds; ``None`` drops the pair.

    Kinds follow what Nova dark @732fa39 draws (thresholds in ``nova_widgets.theme.contrast.model``):

    - ``LABEL``: ``$on-*`` / ``$block-cursor*`` text (not ``$on-dialog``), ``pane.title.*``, compare colours.
    - ``MARK``: ``pane.row.selected``, ``editor.hex.mark``.
    - ``FAINT``: ``menu.shortcut``, hidden rows on the cursor fill, the editor line-number gutter (``editor.gutter``,
      ``editor.gutter.cursor-line``) and the editor marker tokens (``editor.token.marker.*``): decorations the original draws faint.
    - ``SEMANTIC``: the six error-status ids in ``_SEMANTIC_IDS``.
    - ``INACTIVE``: scrollbar thumbs, ``menu.disabled``.
    - ``FIELD``: every ``tag="boundary"`` edge.
    - dropped: ``compare.*.cursor-focused`` (the original draws the item colour there unreadably).
    """
    if ".compare." in pair.id and pair.id.endswith(".cursor-focused"):
        return None  # item colour on the focused cursor fill: the original draws it at 1.03 to 2.28
    if pair.tag == "boundary":
        return replace(pair, kind=_FIELD)
    if pair.id in ("pane.scrollbar.thumb", "pane.scrollbar.hover", "menu.disabled"):
        return replace(pair, kind=_INACTIVE)
    if pair.id in _MARK_IDS:
        return replace(pair, kind=_MARK)
    if pair.id in _SEMANTIC_IDS:
        return replace(pair, kind=_SEMANTIC)
    if pair.id in ("editor.gutter", "editor.gutter.cursor-line") or pair.id.startswith("editor.token.marker."):
        return replace(pair, kind=_FAINT)
    if pair.kind is _D and (pair.id == "menu.shortcut" or pair.id.endswith(("hidden.cursor-focused", "hidden.cursor-blurred"))):
        return replace(pair, kind=_FAINT)
    if pair.kind is _T and (pair.id.startswith("pane.title.") or ".compare." in pair.id or (pair.fg.startswith(("$on-", "$block-cursor")) and pair.fg != "$on-dialog")):
        return replace(pair, kind=_LABEL)
    return pair


PAIRS: tuple[Pair, ...] = tuple(replace(fixed, covers=COVERS.get(fixed.id, fixed.covers)) for fixed in (_reclassify(pair) for pair in _all()) if fixed is not None)
"""Every declared pair; ``covers`` lists the CSS rule-id patterns each pair accounts for (Task 3)."""
