"""Dialog for choosing a color theme with live preview."""

from collections.abc import Callable, Sequence

from textual.app import ComposeResult
from textual.widgets import Label, ListItem, ListView

from .dialog import DefaultButton, Dialog


class ThemePicker(Dialog):
    """List of theme names; moving the cursor previews the highlighted theme.

    The picker never applies, saves or restores anything itself. The caller supplies ``on_preview`` and decides
    from the result of ``run()`` (``Response.OK`` means keep ``selected_name``; anything else means cancel).
    """

    DEFAULT_CSS = """
    ThemePicker {
        align: center middle;

        #dialog_box { width: 40; height: auto; }
        ListView { height: auto; max-height: 14; border: inner $border-blurred; }
    }
    """

    def __init__(
        self,
        names: Sequence[str],
        current: str,
        on_preview: Callable[[str], None],
        id: str | None = None,
    ) -> None:
        """Create the picker.

        Args:
            names: Theme names in display order (must not be empty).
            current: Name highlighted initially; the first name is used if it is not in ``names``.
            on_preview: Called with a name each time the highlight moves to a different theme.
            id: Optional widget id.
        """
        super().__init__(title="Select Theme", id=id, buttons=[DefaultButton.OK, DefaultButton.CANCEL])
        self._names = list(names)
        self._on_preview = on_preview
        self._initial_index = self._names.index(current) if current in self._names else 0
        self._selected = self._names[self._initial_index]
        self._last_previewed = self._selected

    @property
    def selected_name(self) -> str:
        """The currently highlighted theme name."""
        return self._selected

    def compose_content(self) -> ComposeResult:
        yield ListView(
            *[ListItem(Label(name)) for name in self._names],
            initial_index=self._initial_index,
            id="theme_list",
        )

    def on_mount(self) -> None:
        self.query_one(ListView).focus()

    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        event.stop()
        index = event.list_view.index
        if index is None:
            return
        name = self._names[index]
        self._selected = name
        if name != self._last_previewed:
            self._last_previewed = name
            self._on_preview(name)

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        # Enter on a ListView is consumed by the ListView binding, so confirm here (as FileDialog does).
        event.stop()
        self.action_accept_dialog()
