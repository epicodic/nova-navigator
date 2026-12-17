"""Key sets and the syntax token map of the theme format (public contract)."""

UI_REQUIRED_KEYS: tuple[str, ...] = ("primary", "secondary", "accent", "warning", "error", "success", "foreground", "background", "surface")
UI_OPTIONAL_KEYS: tuple[str, ...] = (
    "panel",
    "border-blurred",
    "on-fill",
    "cursor",
    "cursor-blurred",
    "on-cursor",
    "selected",
    "dialog",
    "dialog-border",
    "dialog-title",
    "dialog-edge",
    "dialog-field-edge",
    "dialog-primary",
    "dialog-success",
    "dialog-warning",
    "dialog-error",
    "dialog-button",
    "on-dialog-button",
    "dialog-button-edge",
    "dialog-button-ring",
    "compare-left-only",
    "compare-right-only",
    "compare-different",
    "response-background",
    "border-focused",
    "pane-header",
    "on-selected",
    "menu",
    "on-menu",
    "menu-frame",
    "menu-shortcut",
    "menu-disabled",
    "menu-highlight",
    "on-menu-highlight",
    "menu-highlight-frame",
    "on-menubar",
    "menubar",
    "menubar-active",
    "on-menubar-active",
    "input",
    "on-input",
    "field-selection",
    "on-field-selection",
    "footer-key",
    "on-footer-key",
    "hintbar-label",
    "hintbar-key",
    "on-hintbar-key",
    "list-cursor-blurred",
    "focus-ring",
    "pane-focus-tint",
    "error-box",
    "on-error-box",
    "dialog-error-frame",
    "on-dialog-button-ring",
    "focus-fill-alpha",
    "collapsible",
    "on-collapsible",
    "popup",
    "on-popup",
    "popup-border",
    "on-dialog",
    "popup-title",
    "error-box-title",
    "response-frame",
    "dialog-button-default",
    "dialog-button-default-edge",
    "dialog-tab",
    "dialog-tab-inactive",
    "dialog-tab-inactive-alpha",
    "icon-hover",
    "destructive-box",
    "on-destructive-box",
    "destructive-frame",
    "destructive-title",
    "destructive-button",
    "on-destructive-button",
    "destructive-button-focus",
    "on-destructive-button-focus",
)
UI_PERCENT_KEYS: tuple[str, ...] = ("pane-focus-tint", "focus-fill-alpha", "dialog-tab-inactive-alpha")  # optional [ui] keys that hold a percentage 0..100, not a color

FILETYPE_KEYS: tuple[str, ...] = (
    "default", "video", "image", "python", "archive", "pdf", "deb", "audio", "cpp", "text", "model", "executable", "broken-symlink",
)  # fmt: skip

_ANSI_NAMES = ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")
TERMINAL_KEYS: tuple[str, ...] = (
    "foreground",
    "background",
    *_ANSI_NAMES,
    *(f"bright-{name}" for name in _ANSI_NAMES),
)

SYNTAX_CHROME_KEYS: tuple[str, ...] = (
    "foreground", "background", "gutter-foreground", "cursor-foreground", "cursor-background",
    "cursor-line-background", "selection-background", "bracket-match-background",
)  # fmt: skip

# group key -> ((tree-sitter token, extra style flags), ...); flags: "" or any of "bold", "italic", "underline" joined by space.
SYNTAX_TOKENS: dict[str, tuple[tuple[str, str], ...]] = {
    "comment": (("comment", ""),),
    "string": (("string", ""), ("string.documentation", ""), ("inline_code", ""), ("info_string", "bold italic")),
    "keyword": (("keyword", ""), ("toml.datetime", "italic")),
    "keyword-flow": (
        ("keyword.function", ""), ("keyword.return", ""), ("keyword.operator", ""), ("conditional", ""), ("repeat", ""), ("exception", ""), ("include", ""),
    ),
    "number": (("number", ""), ("float", "")),
    "constant": (("boolean", ""), ("constant.builtin", ""), ("json.null", "")),
    "function": (("function", ""), ("function.call", "")),
    "class": (("class", ""), ("type.class", ""), ("method", ""), ("method.call", ""), ("constructor", "")),
    "type": (("type", ""),),
    "builtin-type": (("type.builtin", ""),),
    "tag": (("tag", ""),),
    "property": (("yaml.field", "bold"), ("json.label", "bold"), ("toml.type", ""), ("css.property", ""), ("link.label", "")),
    "operator": (("operator", ""), ("punctuation.bracket", ""), ("punctuation.delimiter", ""), ("punctuation.special", "")),
    "link": (("link.uri", "underline"),),
    "heading": (("heading", "bold"),),
    "marker": (("heading.marker", ""), ("list.marker", "")),
}  # fmt: skip

# tokens that carry a text style only (no color), by token name -> flag
FIXED_TOKEN_STYLES: dict[str, str] = {"bold": "bold", "italic": "italic", "strikethrough": "strike"}

SYNTAX_KEYS: tuple[str, ...] = (*SYNTAX_CHROME_KEYS, *SYNTAX_TOKENS)

SECTION_KEYS: dict[str, tuple[str, ...]] = {
    "ui": (*UI_REQUIRED_KEYS, *UI_OPTIONAL_KEYS),
    "filetype": FILETYPE_KEYS,
    "terminal": TERMINAL_KEYS,
    "syntax": SYNTAX_KEYS,
}
REQUIRED_KEYS: dict[str, tuple[str, ...]] = {
    "ui": UI_REQUIRED_KEYS,
    "filetype": FILETYPE_KEYS,
    "terminal": TERMINAL_KEYS,
    "syntax": SYNTAX_KEYS,
}
