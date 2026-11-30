"""State-distinguishability pairs (ACT14 spike): each state fill against the fill it sits on or replaces.

``source`` is file:line of the CSS that draws the state in this tree.
"""

from __future__ import annotations

from nova_widgets.theme.contrast import Layer
from nova_widgets.theme.contrast.state import StatePair, Tier

_A = Tier.ACTIVE
_W = Tier.WEAK
_SURFACE = (Layer("$surface"),)
_FOCUSED_ROW = (Layer("$surface"), Layer("$foreground 2%", tint=True))


def _l(*exprs: str) -> tuple[Layer, ...]:
    return tuple(Layer(expr) for expr in exprs)


STATE_PAIRS: tuple[StatePair, ...] = (
    StatePair("state.menu.highlight", "open menu: highlighted item vs menu body", _l("$accent"), _l("$primary"), _A, "nova_widgets/menu/_menu.py:52-57"),
    StatePair("state.menubar.active", "menu bar: active item vs bar", _l("$primary"), _l("$panel"), _A, "nova_widgets/menu/_menu_bar.py:26-29"),
    StatePair("state.menubar.hover", "menu bar: hovered item vs bar", _l("$secondary"), _l("$panel"), _W, "nova_widgets/menu/_menu_bar.py:21-24"),
    StatePair("state.pane.cursor-focused", "pane: cursor row, focused, vs row", _l("$cursor"), _FOCUSED_ROW, _A, "nova_navigator/nn.tcss:22-30"),
    StatePair("state.pane.cursor-blurred", "pane: cursor row, blurred, vs row", _l("$cursor-blurred"), _SURFACE, _W, "nova_navigator/nn.tcss:32-35"),
    StatePair("state.pane.selected", "pane: selected row vs row", _l("$selected"), _SURFACE, _A, "nova_navigator/nn.tcss:49-53"),
    StatePair("state.sidebar.hover", "side bar: hovered item vs bar", _l("$accent"), _SURFACE, _A, "nova_navigator/widgets/side_bar.py:7-17"),
    StatePair(
        "state.list.cursor",
        "list/option list: cursor vs row",
        _l("$block-cursor-background"),
        _SURFACE,
        _A,
        "textual/widgets/_list_view.py:53-56 (focused -highlight); _option_list.py:157-159",
    ),
    StatePair("state.list.cursor-blurred", "list: cursor, blurred, vs row", _SURFACE + _l("$block-cursor-blurred-background"), _SURFACE, _W, "textual/widgets/_list_view.py:44-47 (-highlight)"),
    StatePair("state.list.hover", "list: hovered row vs row", _SURFACE + _l("$block-hover-background"), _SURFACE, _W, "textual/widgets/_list_view.py:40-41 (-hovered)"),
    StatePair("state.tree.cursor", "tree: cursor vs row", _l("$block-cursor-background"), _l("$panel"), _A, "textual/widgets/_tree.py:608-612"),
    StatePair("state.datatable.cursor", "table: cursor vs row", _l("$block-cursor-background"), _SURFACE, _A, "textual/widgets/_data_table.py:338-342"),
    StatePair("state.datatable.header-cursor", "table: header cursor vs header", _l("$accent"), _l("$panel"), _A, "nova_widgets/data_table.py:40-42"),
    StatePair("state.collapsible.focus", "collapsible: focused title vs title", _l("$block-cursor-background"), _SURFACE, _A, "textual/widgets/_collapsible.py:35-37"),
    StatePair(
        "state.tab.active",
        "tab: focused active tab vs bar",
        _l("$block-cursor-background"),
        _l("$dialog"),
        _A,
        "textual/widgets/_tabs.py:37-41 (focused -active; shipped text colour at textual_widgets.tcss:17)",
    ),
    StatePair("state.input.focus", "input: focused vs blurred", _SURFACE + _l("$primary 25%"), _SURFACE, _A, "nova_widgets/flat_widgets.py:Input:focus", "$primary"),
    StatePair("state.select.focus", "select: focused vs blurred", _SURFACE + _l("$primary 25%"), _SURFACE, _A, "nova_widgets/flat_widgets.py:Select:focus", "$primary"),
    StatePair("state.checkbox.focus", "checkbox: focused vs blurred", _l("$primary 25%"), _l("$dialog"), _A, "nova_widgets/flat_widgets.py:Checkbox:focus", "$primary"),
    StatePair("state.icon.hover", "icon picker: hovered cell vs dialog", _l("$accent 15%"), _l("$dialog"), _W, "nova_navigator/dialogs/icon_picker_dialog.py:68-70"),
    *(
        StatePair(f"state.button.{name}.focus", f"button {name}: focused vs normal", _l(f"${role}"), normal, _A, "nova_widgets/flat_widgets.py:Button:focus", f"${role}")
        for name, role, normal in (
            ("default", "primary", _SURFACE), ("primary", "primary", _l("$primary-tint")), ("success", "success", _l("$success-tint")),
            ("warning", "warning", _l("$warning-tint")), ("error", "error", _l("$error-tint")),
        )
    ),
    *(
        StatePair(f"state.button.{name}.hover", f"button {name}: hovered vs normal", _l(f"${role}-lighten-2"), normal, _A, "nova_widgets/flat_widgets.py:Button:hover", f"${role}-lighten-2")
        for name, role, normal in (
            ("default", "primary", _SURFACE), ("primary", "primary", _l("$primary-tint")), ("success", "success", _l("$success-tint")),
            ("warning", "warning", _l("$warning-tint")), ("error", "error", _l("$error-tint")),
        )
    ),
)  # fmt: skip
