from nova_widgets.theme import schema


def test_key_counts() -> None:
    assert len(schema.UI_REQUIRED_KEYS) == 9
    base = ("panel", "border-blurred", "on-fill", "cursor", "cursor-blurred", "on-cursor", "selected", "dialog")
    scoped = ("dialog-border", "dialog-title", "dialog-edge", "dialog-field-edge", "dialog-primary", "dialog-success", "dialog-warning", "dialog-error")
    button = ("dialog-button", "on-dialog-button", "dialog-button-edge", "dialog-button-ring")
    compare = ("compare-left-only", "compare-right-only", "compare-different")
    menu = (
        "border-focused", "pane-header", "on-selected", "menu", "on-menu", "menu-frame", "menu-shortcut", "menu-disabled",
        "menu-highlight", "on-menu-highlight", "menu-highlight-frame", "on-menubar", "menubar", "menubar-active", "on-menubar-active",
    )  # fmt: skip
    control = (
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
    )
    act18_fix = (  # DEC-99 R2/R3
        "popup-title",
        "error-box-title",
        "response-frame",
        "dialog-button-default",
        "dialog-button-default-edge",
        "dialog-tab",
        "dialog-tab-inactive",
        "dialog-tab-inactive-alpha",
    )
    assert (*base, *scoped, *button, *compare, "response-background", *menu, *control, *act18_fix) == schema.UI_OPTIONAL_KEYS
    assert len(schema.UI_OPTIONAL_KEYS) == 70
    assert len(schema.FILETYPE_KEYS) == 13
    assert len(schema.TERMINAL_KEYS) == 18
    assert len(schema.SYNTAX_KEYS) == 24


def test_filetype_keys_contain_contract_names() -> None:
    for key in ("default", "video", "image", "python", "archive", "pdf", "deb", "audio", "cpp", "text", "model", "executable", "broken-symlink"):
        assert key in schema.FILETYPE_KEYS


def test_syntax_tokens_cover_exactly_the_group_keys() -> None:
    groups = set(schema.SYNTAX_KEYS) - set(schema.SYNTAX_CHROME_KEYS)
    assert set(schema.SYNTAX_TOKENS) == groups


def test_every_vscode_dark_token_is_mapped() -> None:
    tokens = {token for entries in schema.SYNTAX_TOKENS.values() for token, _ in entries}
    fixed = set(schema.FIXED_TOKEN_STYLES)
    expected = {
        "string", "string.documentation", "comment", "heading.marker", "keyword", "operator", "conditional", "keyword.function", "keyword.return",
        "keyword.operator", "repeat", "exception", "include", "number", "float", "class", "type", "type.class", "type.builtin", "function",
        "function.call", "method", "method.call", "constructor", "boolean", "constant.builtin", "json.null", "tag", "yaml.field", "json.label",
        "toml.type", "toml.datetime", "css.property", "heading", "bold", "italic", "strikethrough", "link.uri", "link.label", "list.marker",
        "inline_code", "info_string", "punctuation.bracket", "punctuation.delimiter", "punctuation.special",
    }  # fmt: skip
    assert tokens | fixed == expected
    assert not tokens & fixed


def test_required_keys_by_section() -> None:
    assert set(schema.SECTION_KEYS) == {"ui", "filetype", "terminal", "syntax"}
    assert schema.REQUIRED_KEYS["ui"] == schema.UI_REQUIRED_KEYS
    assert schema.SECTION_KEYS["ui"] == (*schema.UI_REQUIRED_KEYS, *schema.UI_OPTIONAL_KEYS)
