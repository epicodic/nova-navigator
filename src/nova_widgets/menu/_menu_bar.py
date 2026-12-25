from textual import events, work
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.events import Enter, MouseDown
from textual.widget import Widget
from textual.widgets import Static

from nova_widgets.action import Action, ActionCollection

from ._menu import Menu


class MenuBarItem(Static):
    DEFAULT_CSS = """
    MenuBarItem {
        text-wrap: nowrap;
        text-overflow: ellipsis;
        content-align: center middle;
        width: auto;

        &:hover {
            background: $panel-lighten-2;
            color: $text;
        }

        &.-active {
            background: $menubar-active;
            color: $on-menubar-active;
        }
    }
    """

    class MouseOver(events.Event):
        item: "MenuBarItem"

        def __init__(self, item: "MenuBarItem") -> None:
            self.item = item
            super().__init__()

    class Selected(events.Event):
        item: "MenuBarItem"

        def __init__(self, item: "MenuBarItem") -> None:
            self.item = item
            super().__init__()

    _menu_bar: "MenuBar"
    _menu: Menu

    def __init__(
        self,
        menu_bar: "MenuBar",
        menu: Menu,
    ):
        self._menu_bar = menu_bar
        self._menu = menu
        super().__init__(content=f" {menu.text} ")

    @property
    def menu(self) -> Menu:
        return self._menu

    def _on_enter(self, event: Enter) -> None:
        self.post_message(self.MouseOver(self))

    async def _on_mouse_down(self, event: MouseDown) -> None:
        event.stop()
        event.prevent_default()
        self.post_message(self.Selected(self))


class MenuBar(Widget, ActionCollection):
    DEFAULT_CSS = """
    MenuBar {
        dock: top;
        width: 100%;
        background: $menubar;
        color: $on-menubar;
        height: 1;
    }
    """

    DEFAULT_CLASSES = ""

    _menus: list[Menu]
    _items: list[MenuBarItem]
    _menu_opened: Menu | None
    _right_widgets: list[Widget]

    def __init__(
        self,
    ) -> None:
        Widget.__init__(self)
        ActionCollection.__init__(self)
        self._menus = []
        self._menu_opened = None
        self._focus_before_menu: Widget | None = None
        self._right_widgets = []

    @property
    def actions(self) -> list[Menu]:
        """Return the list of menus.

        Override to provide proper type hints for MenuBar-specific usage.
        Each Menu is also an Action, but this property returns them as Menu objects.
        """
        return [m for m in self._actions if isinstance(m, Menu)]  # type: list[Menu]

    @property
    def focus_before_menu(self) -> Widget | None:
        """The widget that had the focus when the current menu was opened from the closed bar."""
        return self._focus_before_menu

    def add_menu(self, title: str, *items: Action, name: str | None = None) -> Menu:
        menu = Menu(title, *items, name=name)
        self._menus.append(menu)
        self._add_action(menu)
        return menu

    def add_right_widget(self, widget: Widget) -> None:
        """Append *widget* to the right side of the menu bar.

        Must be called before the widget is mounted (before compose runs).
        """
        if self.is_mounted:
            raise RuntimeError("add_right_widget() must be called before the widget is mounted")
        self._right_widgets.append(widget)

    def compose(self) -> ComposeResult:
        self._items = [MenuBarItem(self, menu) for menu in self._menus]
        left = Horizontal(*self._items)
        left.styles.width = "1fr"
        right = Horizontal(*self._right_widgets)
        right.styles.width = "auto"
        outer = Horizontal(left, right)
        yield outer

    def _on_menu_bar_item_mouse_over(self, event: MenuBarItem.MouseOver) -> None:
        if self._menu_opened:
            self._invoke_menu(event.item)

    def _on_menu_bar_item_selected(self, event: MenuBarItem.Selected) -> None:
        if not self._menu_opened:
            self._focus_before_menu = self.screen.focused
            self._invoke_menu(event.item)
        else:
            self._menu_opened.dismiss()

    def _on_menu_dismissed(self, event: Menu.Dismissed) -> None:
        if self._menu_opened == event.menu:
            self._menu_opened = None
            self._highlight_item(None)

    def _on_menu_triggered(self, event: Menu.Triggered) -> None:
        self._menu_opened = None
        self._highlight_item(None)

    def _on_menu_navigate_left(self, event: Menu.NavigateLeft) -> None:
        self._navigate(event.menu, -1)

    def _on_menu_navigate_right(self, event: Menu.NavigateRight) -> None:
        self._navigate(event.menu, 1)

    def _navigate(self, current_menu: Menu, direction: int) -> None:
        if not self._items:
            return
        try:
            current_index = next(i for i, item in enumerate(self._items) if item.menu is current_menu)
        except StopIteration:
            return
        next_index = (current_index + direction) % len(self._items)
        current_menu.dismiss()
        self._invoke_menu(self._items[next_index])

    def _highlight_item(self, item: MenuBarItem | None) -> None:
        for it in self._items:
            it.remove_class("-active")
        if item:
            item.add_class("-active")

    @work
    async def _invoke_menu(self, item: MenuBarItem) -> None:
        self._highlight_item(item)
        item.menu.show(item.region.bottom_left, self)
        self._menu_opened = item.menu
