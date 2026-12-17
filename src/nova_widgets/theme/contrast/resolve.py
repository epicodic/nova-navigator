"""Resolve a theme to the colours the running app sees."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from textual.color import Color

from nova_widgets.theme.build import build_textual_theme, variable_defaults
from nova_widgets.theme.contrast.model import Layer
from nova_widgets.theme.derive import FILL_ROLES
from nova_widgets.theme.model import ResolvedTheme
from nova_widgets.theme.schema import UI_REQUIRED_KEYS

_AUTO = re.compile(r"^auto\s+(?P<pct>\d+(?:\.\d+)?)%$")
_TOKEN = re.compile(r"^(?P<base>\$[A-Za-z0-9_-]+|#[0-9A-Fa-f]{3,8}|auto)(?:\s+(?P<pct>\d+(?:\.\d+)?)%)?$")
_VARIABLE = re.compile(r"\$([A-Za-z0-9_-]+)")
_COLORS = ("primary", "secondary", "accent", "warning", "error", "success")
_SHADE = re.compile(r"^(?P<base>.+)-(?:lighten|darken)-[1-3]$")
_MAX_DEPTH = 8
_FIXED: dict[str, tuple[str, ...]] = {
    "text": (),
    "text-muted": (),
    "text-disabled": (),
    "foreground-muted": ("ui.foreground",),
    "foreground-disabled": ("ui.foreground",),
    "border": ("ui.primary",),
    "scrollbar": ("ui.background", "ui.primary"),
    "scrollbar-hover": ("ui.background", "ui.primary"),
    "scrollbar-active": ("ui.primary",),
    "scrollbar-background": ("ui.background",),
    "footer-description-foreground": ("ui.foreground",),
    "input-cursor-background": ("ui.foreground",),
    "input-cursor-foreground": ("ui.background",),
}


def resolve_variables(theme: ResolvedTheme) -> dict[str, str]:
    """Return the CSS variables the app sees for a theme: Nova defaults, Textual-derived, then the theme's own."""
    textual_theme = build_textual_theme(theme)
    return {**variable_defaults(), **textual_theme.to_color_system().generate(), **textual_theme.variables}


def expression_variables(expr: str) -> tuple[str, ...]:
    """Return the variable names (without ``$``) referenced by a colour expression."""
    return tuple(_VARIABLE.findall(expr))


def _value_color(raw: str, variables: Mapping[str, str], depth: int) -> Color:
    if depth > _MAX_DEPTH:
        message = f"variable chain too deep at {raw!r}"
        raise ValueError(message)
    text = raw.strip()
    auto = _AUTO.match(text)
    if auto:
        return Color.automatic(float(auto["pct"]))
    if text.startswith("$"):
        value = variables[text[1:]].strip()
        if _TOKEN.match(value) and value.endswith("%"):
            return _expression_color(value, variables, depth + 1)  # a variable that is itself an expression: `#E0E0E0 5%`
        return _value_color(value, variables, depth + 1)
    return Color.parse(text)


def _parse_expression(expr: str, variables: Mapping[str, str]) -> Color:
    return _expression_color(expr, variables, 0)


def _expression_color(expr: str, variables: Mapping[str, str], depth: int) -> Color:
    match = _TOKEN.match(expr.strip())
    if match is None:
        message = f"unsupported colour expression {expr!r}"
        raise ValueError(message)
    base = match["base"]
    color = Color.automatic(100.0) if base == "auto" else _value_color(base, variables, depth)
    if match["pct"] is not None:
        color = color.multiply_alpha(float(match["pct"]) / 100)
    return color


def evaluate(expr: str, backdrop: Color, variables: Mapping[str, str]) -> Color:
    """Evaluate a colour expression over an opaque backdrop the way Textual does (auto text, alpha)."""
    color = _parse_expression(expr, variables)
    if color.auto:
        color = backdrop.get_contrast_text(color.a)
    return Color(*(backdrop + color).rgb)


def effective_background(layers: Sequence[Layer], variables: Mapping[str, str]) -> Color:
    """Composite background layers over ``$background`` (``tint`` layers use ``Color.tint``)."""
    background = Color.parse(variables["background"])
    result = Color(*background.rgb)
    for layer in layers:
        color = _parse_expression(layer.expr, variables)
        if color.auto:
            message = f"auto colour cannot be a background layer: {layer.expr!r}"
            raise ValueError(message)
        result = result.tint(color) if layer.tint else result + color
        result = Color(*result.rgb)
    return result


def _optional(theme: ResolvedTheme, key: str, fallback: tuple[str, ...]) -> tuple[str, ...]:
    return (f"ui.{key}",) if key in theme.ui else fallback


def _generated_panel(theme: ResolvedTheme) -> tuple[str, ...]:
    """Keys behind the panel Textual generates when the theme sets none.

    A dark theme adds a boost from the background.
    """
    return ("ui.surface", "ui.primary", "ui.background") if theme.dark else ("ui.surface", "ui.primary")


_DIALOG_BUTTON = re.compile(r"dialog-button-(?P<focus>focus-)?(?P<part>fill|label-disabled|label|edge)(?:-(?P<role>primary|success|warning|error))?")


def _dialog_button_keys(name: str, theme: ResolvedTheme) -> tuple[str, ...]:
    """Theme keys behind a ``dialog-button-[focus-]<fill|label|edge>[-<role>]`` variable."""
    match = _DIALOG_BUTTON.fullmatch(name)
    if match is None:
        raise KeyError(name)
    role, part, focused = match["role"], match["part"], match["focus"] is not None
    base = role or "primary"
    if role == "primary" and not focused and part in ("fill", "edge") and f"dialog-button-default{'-edge' if part == 'edge' else ''}" in theme.ui:
        # the accepting button of a dialog: the default-button keys replace the fill and the edge of the `-primary` variant
        return (f"ui.dialog-button-default{'-edge' if part == 'edge' else ''}",)
    if part == "edge" and not focused:
        # the unfocused frame: the key, else the dialog edge (a button's own fill when `dialog-edge` is absent)
        return _optional(theme, "dialog-button-edge", _derived_keys(f"dialog-edge-{role}" if role else "dialog-edge", theme) or ())
    fill = _optional(theme, "dialog-button", (f"ui.{role}", "ui.background") if role else ("ui.surface",))
    label = _optional(theme, "on-dialog-button", ("ui.foreground", *fill) if not role else ("ui.background", f"ui.{role}"))
    if focused and "dialog-button-ring" in theme.ui:
        # the ring colour is the fill and the edge; the label is `on-dialog-button-ring`, else the automatic text on the ring
        if part == "label":
            return _optional(theme, "on-dialog-button-ring", ("ui.dialog-button-ring",))
        return ("ui.dialog-button-ring",)
    if focused and part == "edge":
        return _optional(theme, f"dialog-{base}", (f"ui.{base}",))
    if focused:
        # the role fill and its text (`on-<role>`)
        return (_derived_keys(f"on-{base}", theme) or ()) if part == "label" else (f"ui.{base}",)
    return fill if part == "fill" else label


_DESTRUCTIVE_BUTTON = re.compile(r"destructive-button-(?P<focus>focus-)?(?P<part>fill|label-disabled|label|edge)(?P<role>-primary|-success|-warning|-error)?")


def _destructive_button_keys(name: str, theme: ResolvedTheme) -> tuple[str, ...]:
    """Theme keys behind a ``destructive-button-[focus-]<fill|label|edge>[-<role>]`` variable.

    A set key replaces the dialog button variable of the same role, an absent key leaves it.
    """
    match = _DESTRUCTIVE_BUTTON.fullmatch(name)
    if match is None:
        raise KeyError(name)
    focused, part = match["focus"] is not None, match["part"]
    key = ("on-" if part.startswith("label") else "") + ("destructive-button-focus" if focused else "destructive-button")
    return _optional(theme, key, _dialog_button_keys(f"dialog-button-{name.removeprefix('destructive-button-')}", theme))


def _derived_keys(name: str, theme: ResolvedTheme) -> tuple[str, ...] | None:
    """Theme keys behind a variable computed by ``nova_widgets.theme.derive``; ``None`` when ``name`` is not one."""
    texts = ("ui.foreground", "ui.background", *(("ui.on-fill",) if "on-fill" in theme.ui else ()))
    role = name.removeprefix("on-").removesuffix("-hover")
    if role in FILL_ROLES and name.endswith("-hover"):
        return (f"ui.{role}",)
    if role in FILL_ROLES and name.startswith("on-"):
        return (f"ui.{role}", *texts) if "on-fill" in theme.ui else (f"ui.{role}",)
    dialog = _optional(theme, "dialog", ("ui.background",))
    cursor = _optional(theme, "cursor", ("ui.accent",))
    selected = _optional(theme, "selected", ("ui.primary",))
    blurred = _optional(theme, "cursor-blurred", ("ui.background",))
    tint = name.removesuffix("-tint")
    if tint in ("primary", "secondary", "success", "warning", "error") and name.endswith("-tint"):
        return (f"ui.{tint}", "ui.background")
    if name == "success-strong":
        return ("ui.success", "ui.foreground")
    border = _optional(theme, "border-blurred", ("ui.surface", "ui.background", "ui.error", "ui.foreground"))
    if name.startswith("dialog-frame-"):
        role = name.removeprefix("dialog-frame-")
        if f"dialog-{role}" in theme.ui:
            return (f"ui.dialog-{role}",)
        return _optional(theme, "dialog-border", ("ui.accent",))
    if name == "dialog-field-edge":
        return _optional(theme, name, _derived_keys("dialog-edge", theme) or ())
    if name.startswith("dialog-button-"):
        return _dialog_button_keys(name, theme)
    if name.startswith("destructive-button-"):
        return _destructive_button_keys(name, theme)
    if name.startswith("dialog-edge-"):
        return _optional(theme, "dialog-edge", (f"ui.{name.removeprefix('dialog-edge-')}", "ui.background"))
    if name.startswith("dialog-") and name != "dialog-":
        role = name.removeprefix("dialog-").removesuffix("-hover")
        if role in ("border", "title"):
            return _optional(theme, name, ("ui.accent",))
        if role == "edge":
            return _optional(theme, name, border)
        if role in ("primary", "success", "warning", "error"):
            if f"dialog-{role}" in theme.ui:
                return (f"ui.dialog-{role}",)
            return (f"ui.{role}",)
    menu_fill = _optional(theme, "menu", ("ui.primary",))
    on_menu = _optional(theme, "on-menu", ("ui.foreground", *menu_fill, *(("ui.on-fill",) if "on-fill" in theme.ui else ())))
    menu_frame = _optional(theme, "menu-frame", on_menu)
    menu_highlight = _optional(theme, "menu-highlight", ("ui.accent",))
    menubar_active = _optional(theme, "menubar-active", ("ui.primary",))
    on_dialog = _optional(theme, "on-dialog", (*dialog, *texts) if "dialog" in theme.ui else ("ui.foreground",))
    field = _optional(theme, "input", ("ui.surface",))
    ring = _optional(theme, "focus-ring", ("ui.primary",))
    selection_text = (*selected, *texts) if "selected" in theme.ui else ("ui.foreground",)
    table = {
        "input": field,
        "on-input": _optional(theme, "on-input", ("ui.foreground", *field)),
        "field-selection-background": _optional(theme, "field-selection", selected),
        "field-selection-foreground": _optional(theme, "on-field-selection", selection_text),
        "footer-key-background": _optional(theme, "footer-key", ("ui.background",)),
        "hintbar-label": _optional(theme, "hintbar-label", ("ui.foreground",)),
        "hintbar-key": _optional(theme, "hintbar-key", ("ui.foreground",)),
        "on-hintbar-key": _optional(theme, "on-hintbar-key", (*texts, "ui.hintbar-key") if "hintbar-key" in theme.ui else _optional(theme, "panel", _generated_panel(theme))),
        "list-cursor-blurred": _optional(theme, "list-cursor-blurred", selected),
        "focus-fill": (*field, *ring, *_optional(theme, "focus-fill-alpha", ())) if "focus-ring" in theme.ui else ("ui.primary",),
        "focus-edge": (*field, *ring, *_optional(theme, "focus-fill-alpha", ())) if "focus-ring" in theme.ui else ring,
        "focus-frame": ring,
        "menu": menu_fill,
        "on-menu": on_menu,
        "menu-frame": menu_frame,
        "menu-highlight": menu_highlight,
        "on-menu-highlight": _optional(theme, "on-menu-highlight", (*menu_highlight, *texts) if "on-fill" in theme.ui else menu_highlight),
        "menu-highlight-frame": _optional(theme, "menu-highlight-frame", menu_frame),
        "menu-shortcut": _optional(theme, "menu-shortcut", ()),
        "menu-disabled": _optional(theme, "menu-disabled", ()),
        "on-menubar": _optional(theme, "on-menubar", ("ui.foreground",)),
        "menubar": _optional(theme, "menubar", ("ui.panel",) if "panel" in theme.ui else _generated_panel(theme)),
        "menubar-active": menubar_active,
        "on-menubar-active": _optional(theme, "on-menubar-active", (*menubar_active, *texts) if "on-fill" in theme.ui else menubar_active),
        "pane-header": _optional(theme, "pane-header", ("ui.foreground",)),
        "input-focus-tint": ("ui.foreground", *_optional(theme, "focus-ring", ()), *_optional(theme, "focus-fill-alpha", ())),
        "pane-focus-tint": ("ui.foreground", *_optional(theme, "pane-focus-tint", ())),
        "border-focused": _optional(theme, "border-focused", ("ui.accent",)),
        "compare-left-only": _optional(theme, "compare-left-only", ("ui.warning",)),
        "compare-right-only": _optional(theme, "compare-right-only", ("ui.accent",)),
        "compare-different": _optional(theme, "compare-different", ("ui.error",)),
        "response-background": _optional(theme, "response-background", ("ui.error",)),
        "on-response-background": (*_optional(theme, "response-background", ("ui.error",)), *texts),
        "error-box": _optional(theme, "error-box", ("ui.error",)),
        "on-error-box": _optional(theme, "on-error-box", (*dialog, *texts) if "dialog" in theme.ui else ("ui.foreground",)),
        "dialog-error-frame": _optional(theme, "dialog-error-frame", _derived_keys("dialog-frame-error", theme) or ()),
        "cursor": cursor,
        "cursor-blurred": blurred,
        "on-cursor": _optional(theme, "on-cursor", (*cursor, *texts) if "cursor" in theme.ui else cursor),
        "on-cursor-blurred": (*blurred, *texts) if "cursor-blurred" in theme.ui else ("ui.foreground",),
        "selected": selected,
        "on-selected": _optional(theme, "on-selected", (*selected, *texts) if "selected" in theme.ui else selected),
        "input-selection-background": selected,
        "input-selection-foreground": selection_text,
        "block-cursor-foreground": ("ui.primary", *texts) if "on-fill" in theme.ui else ("ui.primary",),
        "block-cursor-background": ("ui.primary",),
        "block-cursor-blurred-background": _optional(theme, "list-cursor-blurred", selected),
        "block-cursor-blurred-foreground": (*selected, *texts) if "selected" in theme.ui else ("ui.foreground",),
        "block-hover-background": ("ui.background", "ui.foreground"),
        "border-blurred": border,
        "footer-key-foreground": _optional(theme, "on-footer-key", ("ui.accent", "ui.foreground", *_optional(theme, "panel", ("ui.surface",)))),
        "dialog": dialog,
        "on-dialog": on_dialog,
        "collapsible": _optional(theme, "collapsible", ("ui.surface",)),
        "on-collapsible": _optional(theme, "on-collapsible", (*selected, *texts) if "selected" in theme.ui else ("ui.foreground",)),
        "popup": _optional(theme, "popup", ("ui.panel",) if "panel" in theme.ui else _generated_panel(theme)),
        "on-popup": _optional(theme, "on-popup", ("ui.foreground",)),
        "popup-border": _optional(theme, "popup-border", ("ui.foreground",)),
        "popup-title": _optional(theme, "popup-title", _optional(theme, "popup-border", ("ui.foreground",))),
        "error-box-title": _optional(theme, "error-box-title", _optional(theme, "on-error-box", (*dialog, *texts) if "dialog" in theme.ui else ("ui.foreground",))),
        "response-title": _optional(theme, "error-box-title", (*_optional(theme, "response-background", ("ui.error",)), *texts)),
        "response-frame": _optional(theme, "response-frame", ("ui.accent",)),
        "icon-hover": _optional(theme, "icon-hover", ("ui.accent",)),
        "dialog-tab": _optional(theme, "dialog-tab", on_dialog),
        "dialog-tab-inactive": (*_optional(theme, "dialog-tab-inactive", on_dialog), *_optional(theme, "dialog-tab-inactive-alpha", ())),
    }
    table.update(
        {
            "destructive-box": _optional(theme, "destructive-box", dialog),
            "on-destructive-box": _optional(theme, "on-destructive-box", on_dialog),
            "destructive-frame": _optional(theme, "destructive-frame", _optional(theme, "dialog-border", ("ui.accent",))),
            "destructive-title": _optional(theme, "destructive-title", _optional(theme, "dialog-title", ("ui.accent",))),
            "destructive-response-box": _optional(theme, "destructive-box", table["response-background"]),
            "on-destructive-response-box": _optional(theme, "on-destructive-box", table["on-response-background"]),
            "destructive-response-frame": _optional(theme, "destructive-frame", table["response-frame"]),
            "destructive-response-title": _optional(theme, "destructive-title", table["response-title"]),
        }
    )
    return table.get(name)


def theme_keys(variable: str, theme: ResolvedTheme) -> tuple[str, ...]:
    """Return the theme keys (``section.key``) a CSS variable derives from; ``KeyError`` when unmapped."""
    name = variable.removeprefix("$")
    prefixes = (("ft-", "filetype"), ("term-", "terminal"), ("syntax-", "syntax"))
    for prefix, section in prefixes:
        if name.startswith(prefix):
            return (f"{section}.{name[len(prefix) :]}",)
    if name in UI_REQUIRED_KEYS:
        return (f"ui.{name}",)
    if name in ("panel", "footer-background"):
        return ("ui.panel",) if "panel" in theme.ui else ("ui.surface", "ui.primary")
    derived = _derived_keys(name, theme)
    if derived is not None:
        return derived
    if name in _FIXED:
        return _FIXED[name]
    if name.startswith("text-") and name[5:] in _COLORS:
        return (f"ui.{name[5:]}", "ui.background")
    if name.endswith("-muted") and name[:-6] in _COLORS:
        return (f"ui.{name[:-6]}", "ui.background")
    shade = _SHADE.match(name)
    if shade:
        return theme_keys(shade["base"], theme)
    raise KeyError(name)
