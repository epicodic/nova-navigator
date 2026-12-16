"""State-distinguishability pairs: each state fill against the fill it sits on or replaces.

``source`` is file:line of the CSS that draws the state in this tree.
"""

from __future__ import annotations

from nova_navigator.themes.fills import FOCUSED_ROW, SURFACE, TREE_FOCUSED_ROW
from nova_widgets.theme.contrast import Layer
from nova_widgets.theme.contrast.state import StatePair, Tier

_A = Tier.ACTIVE
_W = Tier.WEAK


def _l(*exprs: str) -> tuple[Layer, ...]:
    return tuple(Layer(expr) for expr in exprs)


# (name, derived-variable suffix, role) for the flat dialog buttons; ``default`` has no suffix.
_BUTTON_VARIANTS = (("default", "", "primary"), ("primary", "-primary", "primary"), ("success", "-success", "success"), ("warning", "-warning", "warning"), ("error", "-error", "error"))


STATE_PAIRS: tuple[StatePair, ...] = (
    StatePair(
        "state.menu.highlight",
        "open menu: highlighted item vs menu body",
        _l("$menu-highlight"),
        _l("$menu"),
        _A,
        "nova_widgets/menu/_menu.py:52 (background $primary), 55-58 (.highlight)",
    ),
    StatePair(
        "state.menubar.active",
        "menu bar: active item vs bar",
        _l("$menubar-active"),
        _l("$menubar"),
        _A,
        "nova_widgets/menu/_menu_bar.py:26-29",
    ),
    StatePair(
        "state.menubar.hover",
        "menu bar: hovered item vs bar",
        _l("$panel-lighten-2"),
        _l("$panel"),
        _W,
        "nova_widgets/menu/_menu_bar.py:21-24 (hover), 77 (bar)",
    ),
    StatePair(
        "state.pane.cursor-focused",
        "pane: cursor row, focused, vs row",
        _l("$cursor"),
        FOCUSED_ROW,
        _A,
        "nova_navigator/nn.tcss:22-30",
    ),
    StatePair(
        "state.pane.cursor-blurred",
        "pane: cursor row, blurred, vs row",
        _l("$cursor-blurred"),
        SURFACE,
        _W,
        "nova_navigator/nn.tcss:32-35",
    ),
    StatePair(
        "state.pane.selected",
        "pane: selected row vs row",
        _l("$selected"),
        SURFACE,
        _A,
        "nova_navigator/nn.tcss:49-52",
    ),
    StatePair(
        "state.sidebar.hover",
        "side bar: hovered item vs bar",
        _l("$accent"),
        _l("$background-lighten-2"),
        _A,
        "nova_navigator/widgets/side_bar.py:13-14 (hover), 34 (bar)",
    ),
    StatePair(
        "state.list.cursor",
        "list/option list: cursor vs row",
        _l("$block-cursor-background"),
        SURFACE,
        _A,
        "textual/widgets/_list_view.py:53-57 (focused -highlight); _option_list.py:157-161",
    ),
    StatePair(
        "state.list.cursor-blurred",
        "list: cursor, blurred, vs row",
        SURFACE + _l("$list-cursor-blurred"),
        SURFACE,
        _W,
        "textual/widgets/_list_view.py:44-48 (-highlight)",
    ),
    StatePair(
        "state.list.hover",
        "list: hovered row vs row",
        SURFACE + _l("$block-hover-background"),
        SURFACE,
        _W,
        "textual/widgets/_list_view.py:40-42 (-hovered)",
    ),
    StatePair(
        "state.tree.cursor",
        "tree: cursor vs row",
        _l("$block-cursor-background"),
        TREE_FOCUSED_ROW,
        _A,
        "textual/widgets/_tree.py:585-586 (background $surface), 608-609 (&:focus tint), 610-613 (cursor)",
    ),
    StatePair("state.datatable.cursor", "table: cursor vs row", _l("$block-cursor-background"), SURFACE, _A, "textual/widgets/_data_table.py:337-343"),
    StatePair("state.datatable.header-cursor", "table: header cursor vs header", _l("$accent-darken-1"), _l("$panel"), _A, "textual/widgets/_data_table.py:395-398"),
    StatePair("state.collapsible.focus", "collapsible: focused title vs title", _l("$block-cursor-background"), SURFACE, _A, "textual/widgets/_collapsible.py:36-40 (focus)"),
    StatePair(
        "state.tab.active",
        "tab: focused active tab vs bar",
        _l("$block-cursor-background"),
        _l("$dialog"),
        _A,
        "textual/widgets/_tabs.py:220-228 (Tabs:focus .-active)",
    ),
    StatePair("state.input.focus", "input: focused vs blurred", SURFACE + _l("$focus-fill"), SURFACE, _A, "nova_widgets/flat_widgets.py:Input:focus", "$focus-frame"),
    StatePair("state.select.focus", "select: focused vs blurred", SURFACE + _l("$focus-fill"), SURFACE, _A, "nova_widgets/flat_widgets.py:Select:focus", "$focus-frame"),
    StatePair("state.checkbox.focus", "checkbox: focused vs blurred", _l("$primary 25%"), _l("$dialog"), _A, "nova_widgets/flat_widgets.py:Checkbox:focus", "$primary"),
    StatePair("state.icon.hover", "icon picker: hovered cell vs dialog", _l("$accent 15%"), _l("$dialog"), _W, "nova_navigator/dialogs/icon_picker_dialog.py:68-70"),
    *(
        StatePair(
            f"state.button.{name}.focus",
            f"button {name}: focused vs normal",
            _l(f"$dialog-button-focus-fill{sfx}"),
            _l(f"$dialog-button-fill{sfx}"),
            _A,
            "nova_widgets/flat_widgets.py:Button:focus; nova_widgets/theme/textual_widgets.tcss:#dialog_box",
            f"$dialog-button-focus-edge{sfx}",
        )
        for name, sfx, role in _BUTTON_VARIANTS
    ),
    *(
        StatePair(
            f"state.button.{name}.hover",
            f"button {name}: hovered vs normal",
            _l(f"${role}-lighten-2"),
            _l(f"$dialog-button-fill{sfx}"),
            _A,
            "nova_widgets/flat_widgets.py:Button:hover",
            f"${role}-lighten-2",
        )
        for name, sfx, role in _BUTTON_VARIANTS
    ),
)  # fmt: skip
