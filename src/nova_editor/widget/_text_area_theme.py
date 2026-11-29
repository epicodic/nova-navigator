from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import TYPE_CHECKING

from rich.style import Style
from textual.color import Color
from textual.widgets.text_area import TextAreaTheme as TextualTextAreaTheme

if TYPE_CHECKING:
    from nova_editor.widget._text_area import NovaTextArea


@dataclass
class TextAreaTheme:
    """A theme for the `TextArea` widget.

    Allows theming the general widget (gutter, selections, cursor, and so on) and
    mapping of tree-sitter tokens to Rich styles.

    For example, consider the following snippet from the `markdown.scm` highlight
    query file. We've assigned the `heading_content` token type to the name `heading`.

    ```
    (heading_content) @heading
    ```

    Now, we can map this `heading` name to a Rich style, and it will be styled as
    such in the `TextArea`, assuming a parser which returns a `heading_content`
    node is used (as will be the case when language="markdown").

    ```
    TextAreaTheme('my_theme', syntax_styles={'heading': Style(color='cyan', bold=True)})
    ```

    We can register this theme with our `TextArea` using the  [`NovaTextArea.register_theme`][textual.widgets._text_area.NovaTextArea.register_theme] method,
    and headings in our markdown files will be styled bold cyan.
    """

    name: str
    """The name of the theme."""

    base_style: Style | None = None
    """The background style of the text area. If `None` the parent style will be used."""

    gutter_style: Style | None = None
    """The style of the gutter. If `None`, a legible Style will be generated."""

    cursor_style: Style | None = None
    """The style of the cursor. If `None`, a legible Style will be generated."""

    cursor_line_style: Style | None = None
    """The style to apply to the line the cursor is on."""

    cursor_line_gutter_style: Style | None = None
    """The style to apply to the gutter of the line the cursor is on. If `None`, a legible Style will be
    generated."""

    bracket_matching_style: Style | None = None
    """The style to apply to matching brackets. If `None`, a legible Style will be generated."""

    selection_style: Style | None = None
    """The style of the selection. If `None` a default selection Style will be generated."""

    syntax_styles: dict[str, Style] = field(default_factory=dict)
    """The mapping of tree-sitter names from the `highlight_query` to Rich styles."""

    _theme_configured_attributes: set[str] = field(init=False, default_factory=set)
    """Records which attributes were set via the theme object (as opposed to CSS components)."""

    def __post_init__(self) -> None:
        theme_fields = fields(self)
        for field_info in theme_fields:
            if getattr(self, field_info.name) is not None:
                self._theme_configured_attributes.add(field_info.name)

    def apply_css(self, text_area: NovaTextArea) -> None:
        """Apply CSS rules from a TextArea to be used for fallback styling.

        If any attributes in the theme aren't supplied, they'll be filled with the appropriate
        base CSS (e.g. color, background, etc.) and component CSS (e.g. text-area--cursor) from
        the supplied TextArea.

        Args:
            text_area: The TextArea instance to retrieve fallback styling from.
        """
        self.base_style = text_area.rich_style or Style()
        get_style = text_area.get_component_rich_style

        if self.base_style.color is None:
            foreground = text_area.app.get_css_variables()["foreground"]
            self.base_style = Style(color=foreground, bgcolor=self.base_style.bgcolor)

        app_theme = text_area.app.current_theme

        if self.base_style.bgcolor is None:
            self.base_style = Style(color=self.base_style.color, bgcolor=app_theme.surface)

        configured = self._theme_configured_attributes.__contains__

        assert self.base_style is not None
        assert self.base_style.color is not None
        assert self.base_style.bgcolor is not None

        if not configured("gutter_style"):
            gutter_style = get_style("text-area--gutter")
            if gutter_style:
                self.gutter_style = gutter_style
            else:
                self.gutter_style = self.base_style.copy()

        background_color = Color.from_rich_color(self.base_style.bgcolor)
        if not configured("cursor_style"):
            # If the theme doesn't contain a cursor style, fallback to component styles.
            cursor_style = get_style("text-area--cursor")
            if cursor_style:
                self.cursor_style = cursor_style
            else:
                # There's no component style either, fallback to a default.
                self.cursor_style = Style.from_color(
                    color=background_color.rich_color,
                    bgcolor=background_color.inverse.rich_color,
                )

        # Apply fallbacks for the styles of the active line and active line gutter.
        if not configured("cursor_line_style"):
            self.cursor_line_style = get_style("text-area--cursor-line")

        if not configured("cursor_line_gutter_style"):
            self.cursor_line_gutter_style = get_style("text-area--cursor-gutter")

        if not configured("bracket_matching_style"):
            matching_bracket_style = get_style("text-area--matching-bracket")
            if matching_bracket_style:
                self.bracket_matching_style = matching_bracket_style
            else:
                bracket_matching_background = background_color.blend(background_color.inverse, factor=0.05)
                self.bracket_matching_style = Style(bgcolor=bracket_matching_background.rich_color)

        if not configured("selection_style"):
            selection_style = get_style("text-area--selection")
            if selection_style:
                self.selection_style = selection_style
            else:
                selection_background_color = background_color.blend(app_theme.primary, factor=0.5)
                self.selection_style = Style.from_color(bgcolor=selection_background_color.rich_color)

    @classmethod
    def get_builtin_theme(cls, theme_name: str) -> TextAreaTheme | None:
        """Get a built-in `TextAreaTheme` by name.

        Only `"css"` is built in: it follows the app theme (or plain text without a Nova theme).

        Args:
            theme_name: The name of the theme.

        Returns:
            The `TextAreaTheme` corresponding to the name or `None` if the theme isn't
                found.
        """
        return _BUILTIN_THEMES.get(theme_name)

    def get_highlight(self, name: str) -> Style | None:
        """Return the Rich style corresponding to the name defined in the tree-sitter
        highlight query for the current theme.

        Args:
            name: The name of the highlight.

        Returns:
            The `Style` to use for this highlight, or `None` if no style.
        """
        return self.syntax_styles.get(name)

    @classmethod
    def builtin_themes(cls) -> list[TextAreaTheme]:
        """Get a list of all builtin TextAreaThemes (only `"css"`).

        Returns:
            A list of all builtin TextAreaThemes.
        """
        return list(_BUILTIN_THEMES.values())

    @classmethod
    def from_textual(cls, stock: TextualTextAreaTheme) -> TextAreaTheme:
        """Convert Textual's stock `TextAreaTheme` field-wise (the editor ships its own copy of the class).

        Args:
            stock: The stock theme, for example from `nova_widgets.theme.text_area_theme_from_variables`.

        Returns:
            The vendored theme with the same field values; `syntax_styles` is copied.
        """
        values = {f.name: getattr(stock, f.name) for f in fields(stock) if f.init}
        values["syntax_styles"] = dict(values["syntax_styles"])
        return cls(**values)


_CSS_THEME = TextAreaTheme(name="css")

_BUILTIN_THEMES = {"css": _CSS_THEME}
