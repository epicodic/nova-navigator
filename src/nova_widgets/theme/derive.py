"""Contrast-aware variables derived from a theme's ``[ui]`` colors (see ``docs/themes.md``, "Derived variables").

Every value is computed from the theme's own colors; the optional keys ``on-fill``, ``cursor``, ``cursor-blurred``,
``on-cursor``, ``selected``, ``dialog``, ``response-background`` and ``compare-*`` override the derivation.
Absent keys follow Textual's own formulas (``textual-dark`` is what the app looked like before themes existed):
text on a fill is ``auto 87%``, ``<role>-hover`` is ``<role>-lighten-2``, ``cursor`` is ``accent-darken-3``,
``cursor-blurred`` is ``background-lighten-2``, ``selected`` is ``primary-darken-1``.
The dialog-scoped keys (``dialog-border``, ``dialog-title``, ``dialog-edge``, ``dialog-primary``, ``dialog-success``,
``dialog-warning``, ``dialog-error``) colour only what is drawn on the dialog fill; absent, each variable equals the
colour the dialog used before the key existed.
A dialog-scoped fallback is Textual's own role variable (``$accent`` passes through ``lighten(0)``, so ``#FFA62B`` is
``#FEA62B``); ``dialog-edge-<role>`` is the unfocused edge of a flat role button, which Textual draws in the button's
own ``<role>-muted`` fill.
``on-menu`` and ``on-response-background`` are the foreground when it reads on the menu or response fill, as the
original drew them.
The result feeds ``Theme.variables``, so a derived variable can also replace a Textual variable of the same name.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from textual.color import TRANSPARENT, Color

from nova_widgets.theme.wcag import contrast_ratio

FILL_ROLES: tuple[str, ...] = ("primary", "secondary", "accent", "success", "warning", "error")
"""Colors that the UI uses as a fill under text (menus, active items, focused buttons)."""

_BORDER_MIN = 4.6
_TEXT_MIN = 4.5
# Text on a state fill; Nova dark's menu text measures 3.43. Stays at the earlier 3.0 of model.LABEL_MIN (now 2.30),
# so the derived colours do not change.
_LABEL_MIN = 3.0
_SHADE_STEP = 0.075  # Textual: one shade step is luminosity_spread (0.15) / 2
_STEPS = 50
_TINT = 0.12
_STRONG = 0.25
_FOCUS_TINT_DEFAULT = "5"
_FOCUS_FILL_ALPHA_DEFAULT = "25"
_TAB_INACTIVE_ALPHA_DEFAULT = "50"
# Textual's generated `panel` without a `panel` key (a dark theme adds a boost, see build.theme_variables)
_PANEL_BLEND = 0.1
_AUTO_MUTED = "auto 60%"
_AUTO_DISABLED = "auto 38%"
_AUTO_BUTTON = "auto 90%"  # Textual's label of a flat default button


def _ratio(first: Color, second: Color) -> float:
    return contrast_ratio(first.rgb, second.rgb)


def _best(candidates: Sequence[Color], grounds: Sequence[Color]) -> Color:
    """Return the candidate whose worst contrast against ``grounds`` is highest; the first wins a tie."""
    best = candidates[0]
    best_score = min(_ratio(best, ground) for ground in grounds)
    for candidate in candidates[1:]:
        score = min(_ratio(candidate, ground) for ground in grounds)
        if score > best_score + 1e-9:
            best, best_score = candidate, score
    return best


def _opaque(color: Color) -> Color:
    return color.with_alpha(1.0)


def _shade(color: Color, steps: int) -> Color:
    """Return ``color`` as Textual's ``<name>-lighten-N`` (``steps`` > 0) or ``<name>-darken-N`` (``steps`` < 0)."""
    return color.lighten(steps * _SHADE_STEP)


def _auto(fill: Color) -> Color:
    """Return Textual's ``$text`` (``auto 87%``) evaluated over ``fill`` as Textual's role variable holds it.

    Textual's own ``$primary`` etc. pass through its shade function (``lighten(0)``), which can move a channel by one.
    """
    fill = fill.lighten(0)
    return _opaque(fill + fill.get_contrast_text(0.87))


def _role(ui: Mapping[str, str], role: str) -> Color:
    """Return Textual's ``$<role>``: the theme's color through ``lighten(0)``, which can move a channel by one.

    ``#FFA62B`` becomes ``#FEA62B``.
    """
    return Color.parse(ui[role]).lighten(0)


def _muted(ui: Mapping[str, str], role: str) -> Color:
    """Return Textual's ``$<role>-muted``: the role blended 70% toward the background (a flat role button's fill)."""
    return Color.parse(ui[role]).blend(Color.parse(ui["background"]), 0.7)


def _dialog_scoped(ui: Mapping[str, str], surface: Color, out: Mapping[str, Color]) -> dict[str, Color]:
    """Return the dialog-scoped variables; each falls back to the color the dialog used before its key existed."""
    parse = Color.parse
    accent = _role(ui, "accent")
    scoped = {
        "dialog-border": parse(ui["dialog-border"]) if "dialog-border" in ui else accent,
        "dialog-title": parse(ui["dialog-title"]) if "dialog-title" in ui else accent,
        "dialog-edge": parse(ui["dialog-edge"]) if "dialog-edge" in ui else surface,
    }
    # The unfocused edge of a dialog text field (`Input.dialog-field`): the key when given, else the dialog edge.
    scoped["dialog-field-edge"] = parse(ui["dialog-field-edge"]) if "dialog-field-edge" in ui else scoped["dialog-edge"]
    for role in ("primary", "success", "warning", "error"):
        key = f"dialog-{role}"
        scoped[key] = parse(ui[key]) if key in ui else _role(ui, role)
        # A given edge color stays as it is on hover; absent, the edge follows the role's derived hover shade.
        scoped[f"{key}-hover"] = scoped[key] if key in ui else out[f"{role}-hover"]
    for role in ("success", "warning", "error"):
        # A message box frame and title: the key when given (DEC-46), else the 732fa39 frame (round $accent).
        key = f"dialog-{role}"
        scoped[f"dialog-frame-{role}"] = parse(ui[key]) if key in ui else scoped["dialog-border"]
    for role in ("primary", "success", "warning", "error"):
        # The unfocused edge of a flat role button: the key when given, else the button's own fill
        # (732fa39: `block $<role>-muted`).
        scoped[f"dialog-edge-{role}"] = scoped["dialog-edge"] if "dialog-edge" in ui else _muted(ui, role)
    return scoped


def _chrome_colors(ui: Mapping[str, str], surface: Color, foreground: Color, out: Mapping[str, Color]) -> dict[str, Color]:
    """Return the dialog collapsible and popup roles (``popup-title`` is the popup's border title); each falls back to the colour drawn before its key existed.

    ``popup`` itself follows Textual's generated panel when ``panel`` is absent, so ``theme_variables`` sets it.
    """
    parse = Color.parse
    chrome = {
        "collapsible": parse(ui["collapsible"]) if "collapsible" in ui else surface,
        "on-collapsible": parse(ui["on-collapsible"]) if "on-collapsible" in ui else out["block-cursor-blurred-foreground"],
        "on-popup": parse(ui["on-popup"]) if "on-popup" in ui else foreground,
        "popup-border": parse(ui["popup-border"]) if "popup-border" in ui else foreground,
    }
    chrome["popup-title"] = parse(ui["popup-title"]) if "popup-title" in ui else chrome["popup-border"]  # the title was drawn in the border colour
    return chrome


def _text_role(ui: Mapping[str, str], role: str) -> Color:
    """Return Textual's ``$text-<role>``: the contrast text of the background tinted 66% with the role (a flat role button's label)."""
    contrast_text = Color.parse(ui["background"]).get_contrast_text(1.0)
    return contrast_text.tint(Color.parse(ui[role]).with_alpha(0.66))


def _dialog_buttons(ui: Mapping[str, str], out: Mapping[str, Color]) -> dict[str, str]:
    """Return the dialog button variables; absent keys give the colours Textual and the focus rules drew before the keys existed.

    Per variant (``default`` carries no suffix, then ``-primary``, ``-success``, ``-warning``, ``-error``):
    ``dialog-button-fill`` / ``dialog-button-label`` are the unfocused fill and label (the keys ``dialog-button`` /
    ``on-dialog-button``, else the variant's muted fill and ``$text-<role>``; the default variant keeps ``$surface`` and
    ``auto 90%``). ``dialog-button-label-disabled`` is the label of a disabled button: ``auto 50%`` for the default variant or when either key is set, else the
    unfocused label (Textual dims a role label itself). ``dialog-button-edge`` is the unfocused frame (the key of that name, else the dialog edge,
    ``dialog-edge`` / ``dialog-edge-<role>``; it frames buttons only).
    ``dialog-button-default`` / ``dialog-button-default-edge`` replace the fill and the edge of the ``-primary`` variant, the accepting button of a
    dialog (Breeze tints it). ``dialog-button-focus-fill`` / ``-focus-label`` / ``-focus-edge`` are the focused button: with a
    ``dialog-button-ring`` it keeps the unfocused fill and label and draws the ring, else the role fill, its text and the dialog edge.
    """
    parse = Color.parse
    variables: dict[str, str] = {}
    ring = parse(ui["dialog-button-ring"]).hex if "dialog-button-ring" in ui else None
    ring_label = (parse(ui["on-dialog-button-ring"]) if "on-dialog-button-ring" in ui else _auto(parse(ui["dialog-button-ring"]))).hex if ring else ""
    for role in ("default", "primary", "success", "warning", "error"):
        suffix = "" if role == "default" else f"-{role}"
        base = "primary" if role == "default" else role
        fill = parse(ui["dialog-button"]).hex if "dialog-button" in ui else (_role(ui, "surface") if role == "default" else _muted(ui, role)).hex
        if "on-dialog-button" in ui:
            label = parse(ui["on-dialog-button"]).hex
        else:
            label = _AUTO_BUTTON if role == "default" else _text_role(ui, role).hex
        if role == "primary" and "dialog-button-default" in ui:
            fill = parse(ui["dialog-button-default"]).hex  # the accepting (default) button of a dialog is tinted
        variables[f"dialog-button-fill{suffix}"] = fill
        variables[f"dialog-button-label{suffix}"] = label
        # A disabled button: dimmed when the theme sets the button colours, else the label as Textual dims it itself.
        variables[f"dialog-button-label-disabled{suffix}"] = "auto 50%" if role == "default" or "dialog-button" in ui or "on-dialog-button" in ui else label
        # The unfocused frame: the key when given, else the dialog edge (`dialog-edge` / `dialog-edge-<role>`).
        edge_role = "" if role == "default" else f"-{role}"
        edge_key = f"dialog-button-edge{suffix}"
        variables[edge_key] = parse(ui["dialog-button-edge"]).hex if "dialog-button-edge" in ui else out[f"dialog-edge{edge_role}"].hex
        if role == "primary" and "dialog-button-default-edge" in ui:
            variables[edge_key] = parse(ui["dialog-button-default-edge"]).hex
        variables[f"dialog-button-focus-fill{suffix}"] = ring if ring else _role(ui, base).hex
        variables[f"dialog-button-focus-label{suffix}"] = ring_label if ring else out[f"on-{base}"].hex
        variables[f"dialog-button-focus-edge{suffix}"] = ring if ring else out[f"dialog-{base}"].hex
    return variables


def _menu_text(ui: Mapping[str, str]) -> dict[str, str]:
    """Return the menu shortcut and disabled item text: the keys, else Textual's own `$text-muted` / `$text-disabled` (`auto 60%` / `auto 38%`)."""
    return {
        "menu-shortcut": Color.parse(ui["menu-shortcut"]).hex if "menu-shortcut" in ui else _AUTO_MUTED,
        "menu-disabled": Color.parse(ui["menu-disabled"]).hex if "menu-disabled" in ui else _AUTO_DISABLED,
    }


def _destructive_colors(ui: Mapping[str, str], variables: Mapping[str, str]) -> dict[str, str]:
    """Return the variables of the destructive dialogs (a dangerous prompt: Delete, overwrite); each is its key, else the variable the dialog draws today.

    The box family exists twice: ``destructive-box`` / ``on-destructive-box`` / ``destructive-frame`` / ``destructive-title`` replace
    ``dialog`` / ``on-dialog`` / ``dialog-border`` / ``dialog-title`` (a plain dialog), and ``destructive-response-box`` / ``on-destructive-response-box`` /
    ``destructive-response-frame`` / ``destructive-response-title`` replace ``response-background`` / ``on-response-background`` / ``response-frame`` /
    ``response-title`` (the response dialog), from the same four keys.
    The button family per variant (``default`` carries no suffix, then ``-primary``, ``-success``, ``-warning``, ``-error``) replaces ``dialog-button-*``:
    ``destructive-button-fill`` / ``-label`` / ``-edge`` come from ``destructive-button`` / ``on-destructive-button`` (the edge is the fill),
    ``destructive-button-focus-fill`` / ``-focus-label`` / ``-focus-edge`` from ``destructive-button-focus`` / ``on-destructive-button-focus``
    (the focused edge is the focus fill); ``destructive-button-label-disabled`` follows the label as ``dialog-button-label-disabled`` does.
    The keys never read the error box keys.
    """
    parse = Color.parse

    def pick(key: str, today: str) -> str:
        return parse(ui[key]).hex if key in ui else variables[today]

    out = {
        "destructive-box": pick("destructive-box", "dialog"),
        "on-destructive-box": pick("on-destructive-box", "on-dialog"),
        "destructive-frame": pick("destructive-frame", "dialog-border"),
        "destructive-title": pick("destructive-title", "dialog-title"),
        "destructive-response-box": pick("destructive-box", "response-background"),
        "on-destructive-response-box": pick("on-destructive-box", "on-response-background"),
        "destructive-response-frame": pick("destructive-frame", "response-frame"),
        "destructive-response-title": pick("destructive-title", "response-title"),
    }
    for suffix in ("", "-primary", "-success", "-warning", "-error"):
        label = pick("on-destructive-button", f"dialog-button-label{suffix}")
        out[f"destructive-button-fill{suffix}"] = pick("destructive-button", f"dialog-button-fill{suffix}")
        out[f"destructive-button-label{suffix}"] = label
        disabled = "auto 50%" if "destructive-button" in ui or "on-destructive-button" in ui else variables[f"dialog-button-label-disabled{suffix}"]
        out[f"destructive-button-label-disabled{suffix}"] = disabled
        out[f"destructive-button-edge{suffix}"] = pick("destructive-button", f"dialog-button-edge{suffix}")
        out[f"destructive-button-focus-fill{suffix}"] = pick("destructive-button-focus", f"dialog-button-focus-fill{suffix}")
        out[f"destructive-button-focus-label{suffix}"] = pick("on-destructive-button-focus", f"dialog-button-focus-label{suffix}")
        out[f"destructive-button-focus-edge{suffix}"] = pick("destructive-button-focus", f"dialog-button-focus-edge{suffix}")
    return out


def _text_on(ui: Mapping[str, str], fill: Color, texts: Sequence[Color]) -> Color:
    """Return the text colour on ``fill`` as ``on-<role>`` derives it.

    That is the best of ``texts`` with an ``on-fill``, else ``$text``.
    """
    return _best(texts, [fill]) if "on-fill" in ui else _auto(fill)


def _menubar(ui: Mapping[str, str], surface: Color) -> Color:
    """Return the menu bar fill: the key, else the panel, else Textual's panel blend (build adds the boost)."""
    if "menubar" in ui:
        return Color.parse(ui["menubar"])
    if "panel" in ui:
        return Color.parse(ui["panel"])
    return _opaque(surface.blend(Color.parse(ui["primary"]), _PANEL_BLEND))


def _menu_colors(ui: Mapping[str, str], out: Mapping[str, Color], surface: Color) -> dict[str, Color]:
    """Return the menu, menu-bar and pane variables.

    An absent key gives the colour the widget drew before the key existed.
    """
    parse = Color.parse
    foreground = parse(ui["foreground"])
    menu = parse(ui["menu"]) if "menu" in ui else _role(ui, "primary")
    frame = parse(ui["menu-frame"]) if "menu-frame" in ui else out["on-menu"]
    return {
        "menu": menu,
        "menu-frame": frame,
        "menu-highlight": parse(ui["menu-highlight"]) if "menu-highlight" in ui else _role(ui, "accent"),
        "on-menu-highlight": parse(ui["on-menu-highlight"]) if "on-menu-highlight" in ui else out["on-accent"],
        "menu-highlight-frame": parse(ui["menu-highlight-frame"]) if "menu-highlight-frame" in ui else frame,
        "on-menubar": parse(ui["on-menubar"]) if "on-menubar" in ui else foreground,
        "menubar": _menubar(ui, surface),
        "menubar-active": parse(ui["menubar-active"]) if "menubar-active" in ui else _role(ui, "primary"),
        "on-menubar-active": parse(ui["on-menubar-active"]) if "on-menubar-active" in ui else out["on-primary"],
        "pane-header": parse(ui["pane-header"]) if "pane-header" in ui else foreground,
        "border-focused": parse(ui["border-focused"]) if "border-focused" in ui else _role(ui, "accent"),
    }


def _compare_colors(ui: Mapping[str, str], accent: Color) -> dict[str, Color]:
    """Return the file-compare colours: the optional ``compare-*`` keys, else warning, accent and error."""
    parse = Color.parse
    left = parse(ui["compare-left-only"]) if "compare-left-only" in ui else parse(ui["warning"])
    right = parse(ui["compare-right-only"]) if "compare-right-only" in ui else accent
    different = parse(ui["compare-different"]) if "compare-different" in ui else parse(ui["error"])
    return {"compare-left-only": left, "compare-right-only": right, "compare-different": different}


def _list_blurred(ui: Mapping[str, str], selected: Color, primary: Color) -> Color:
    """Return the unfocused list cursor: the key, else the selected fill when set, else ``$primary 30%``."""
    if "list-cursor-blurred" in ui:
        return Color.parse(ui["list-cursor-blurred"])
    if "selected" in ui:
        return _opaque(selected)
    return primary.with_alpha(0.3)


def _on_cursor(ui: Mapping[str, str], cursor: Color, texts: Sequence[Color]) -> Color:
    """Return the text on the cursor row: the key, else the best text on a given cursor, else Textual's ``$text``."""
    if "on-cursor" in ui:
        return Color.parse(ui["on-cursor"])
    return _best(texts, [cursor]) if "cursor" in ui else _auto(cursor)


def _on_selected(ui: Mapping[str, str], selected: Color, primary: Color, texts: Sequence[Color]) -> Color:
    """Return the text on the selected row: the key, else the best text on a given fill, else ``primary-lighten-3``."""
    if "on-selected" in ui:
        return Color.parse(ui["on-selected"])
    return _best(texts, [selected]) if "selected" in ui else _shade(primary, 3)


def _cursor_family(ui: Mapping[str, str], texts: Sequence[Color]) -> dict[str, Color]:
    """Return the cursor-row, selected-row and selection colours: the optional keys, else Textual's own formulas."""
    parse = Color.parse
    foreground, background, primary = parse(ui["foreground"]), parse(ui["background"]), parse(ui["primary"])
    cursor = parse(ui["cursor"]) if "cursor" in ui else _shade(parse(ui["accent"]), -3)
    blurred = parse(ui["cursor-blurred"]) if "cursor-blurred" in ui else _shade(background, 2)
    selected = parse(ui["selected"]) if "selected" in ui else _shade(primary, -1)
    list_blurred = _list_blurred(ui, selected, primary)
    out = {
        "list-cursor-blurred": list_blurred,
        "cursor": _opaque(cursor),
        "cursor-blurred": _opaque(blurred),
        "on-cursor": _on_cursor(ui, cursor, texts),
        "on-cursor-blurred": _best(texts, [blurred]) if "cursor-blurred" in ui else foreground,
        "selected": _opaque(selected),
        "on-selected": _on_selected(ui, selected, primary, texts),
    }
    if "selected" in ui:
        out["input-selection-background"] = selected
        out["input-selection-foreground"] = out["on-selected"]
        out["block-cursor-blurred-foreground"] = out["on-selected"]
    else:
        out["input-selection-background"] = _shade(primary, 1).with_alpha(0.4)
        out["input-selection-foreground"] = foreground
        out["block-cursor-blurred-foreground"] = foreground
    out["block-cursor-blurred-background"] = list_blurred
    # The selected text of a dialog text field (`Input.dialog-field`): the keys when given, else the input selection.
    out["field-selection-background"] = parse(ui["field-selection"]) if "field-selection" in ui else out["input-selection-background"]
    out["field-selection-foreground"] = parse(ui["on-field-selection"]) if "on-field-selection" in ui else out["input-selection-foreground"]
    return out


def _control_colors(ui: Mapping[str, str], surface: Color, foreground: Color) -> dict[str, Color]:
    """Return the input, footer-key and focus-ring variables.

    An absent key keeps the look the control drew before it existed.
    """
    parse = Color.parse
    field = parse(ui["input"]) if "input" in ui else _opaque(surface)
    # Textual's Input draws `$foreground`; the pair check reports a weak one
    on_field = parse(ui["on-input"]) if "on-input" in ui else foreground
    # Textual's `$primary 25%`; 64/255 is the nearest 8-bit alpha
    # (0.25 truncates to 3F, which the check then reads as a different fill)
    primary_quarter = _role(ui, "primary").with_alpha(64 / 255)
    ring = parse(ui["focus-ring"]) if "focus-ring" in ui else None
    # A ring colour is the focus colour F: a focused field is F at `focus-fill-alpha` % over its own fill and its edge is that fill
    # (focus shows by fill, as `$primary 25%` does for a theme without a ring); the focus frame is F, what the state check measures.
    focus_fill = _opaque(field.blend(ring, _focus_alpha(ui) / 100)) if ring is not None else primary_quarter
    return {
        "input": field,
        "on-input": on_field,
        "footer-key-background": parse(ui["footer-key"]) if "footer-key" in ui else TRANSPARENT,
        "focus-fill": focus_fill,
        "focus-edge": focus_fill,
        "focus-frame": ring if ring is not None else _role(ui, "primary"),
    }


def _footer_colors(ui: Mapping[str, str], texts: list[Color], accent: Color, panel: Color) -> dict[str, Color]:
    """Return the footer key text (Textual's `Footer`) and the hint bar variables: the label text, the key fill and the key text.

    An absent key keeps the bar as it drew before: labels in the foreground, keys as bold reverse video of it
    (the foreground as fill, the panel as text).
    """
    parse = Color.parse
    foreground = texts[0]
    footer_key_default = accent if _ratio(accent, panel) >= _TEXT_MIN else foreground
    key = parse(ui["hintbar-key"]) if "hintbar-key" in ui else foreground
    if "on-hintbar-key" in ui:
        on_key = parse(ui["on-hintbar-key"])
    else:
        on_key = _best(texts, [key]) if "hintbar-key" in ui else panel
    return {
        "footer-key-foreground": parse(ui["on-footer-key"]) if "on-footer-key" in ui else footer_key_default,
        "hintbar-label": parse(ui["hintbar-label"]) if "hintbar-label" in ui else foreground,
        "hintbar-key": key,
        "on-hintbar-key": on_key,
    }


def _error_box_colors(ui: Mapping[str, str], out: Mapping[str, Color]) -> dict[str, Color]:
    """Return the error message box variables (`MessageBox(variant="error")`).

    The fill is `error-darken-3` and the text the dialog's own text colour when the keys are absent, as before the keys existed.
    """
    parse = Color.parse
    on_box = parse(ui["on-error-box"]) if "on-error-box" in ui else out["on-dialog"]
    return {
        "error-box": parse(ui["error-box"]) if "error-box" in ui else _shade(parse(ui["error"]), -3),
        "on-error-box": on_box,
        "dialog-error-frame": parse(ui["dialog-error-frame"]) if "dialog-error-frame" in ui else out["dialog-frame-error"],
        "error-box-title": parse(ui["error-box-title"]) if "error-box-title" in ui else on_box,
        # The response (confirm) dialog: the title is the error box title when the key is given, else its text; the frame is `$accent`.
        "response-title": parse(ui["error-box-title"]) if "error-box-title" in ui else out["on-response-background"],
        "response-frame": parse(ui["response-frame"]) if "response-frame" in ui else _role(ui, "accent"),
    }


def _dialog_tabs(ui: Mapping[str, str], out: Mapping[str, Color]) -> dict[str, str]:
    """Return the dialog tab label variables: the active colour and the inactive ``<color> <percent>%`` (a theme variable cannot name another).

    Absent keys give what `#dialog_box Tab` drew before: the dialog text, and the dialog text at 50 % when idle.
    """
    parse = Color.parse
    active = parse(ui["dialog-tab"]) if "dialog-tab" in ui else out["on-dialog"]
    inactive = parse(ui["dialog-tab-inactive"]) if "dialog-tab-inactive" in ui else out["on-dialog"]
    alpha = float(ui.get("dialog-tab-inactive-alpha", _TAB_INACTIVE_ALPHA_DEFAULT))
    return {"dialog-tab": active.hex, "dialog-tab-inactive": f"{inactive.hex} {alpha:g}%"}


def _icon_hover(ui: Mapping[str, str]) -> dict[str, str]:
    """Return the hovered icon picker cell fill: ``icon-hover`` as given, else `$accent 15%` as `.icon-cell:hover` drew before the key existed."""
    return {"icon-hover": Color.parse(ui["icon-hover"]).hex if "icon-hover" in ui else f"{_role(ui, 'accent').hex} 15%"}


def _focus_alpha(ui: Mapping[str, str]) -> float:
    """Return the percentage of the focus colour over a focused field: ``focus-fill-alpha``, else the 25 % of Nova's own `$primary 25%`."""
    return float(ui.get("focus-fill-alpha", _FOCUS_FILL_ALPHA_DEFAULT))


def _focus_tints(ui: Mapping[str, str], foreground: Color) -> dict[str, str]:
    """Return the focus tints as written-out ``<color> <percent>%`` strings (a theme variable cannot name another).

    ``pane-focus-tint`` is that percentage of the foreground, 5 % when the key is absent, as `background-tint: $foreground 5%` drew it.
    ``input-focus-tint`` is the tint of a focused dialog text field (`Input.dialog-field`): Textual's own 5 %; a theme with a `focus-ring`
    tints it with the ring colour at `focus-fill-alpha` %, which is the `$focus-fill` of the pane fields (the existing tint carries the alpha).
    """
    tint = f"{Color.parse(ui['focus-ring']).hex} {_focus_alpha(ui):g}%" if "focus-ring" in ui else f"{foreground.hex} {_FOCUS_TINT_DEFAULT}%"
    return {
        "pane-focus-tint": f"{foreground.hex} {ui.get('pane-focus-tint', _FOCUS_TINT_DEFAULT)}%",
        "input-focus-tint": tint,
    }


def _on_dialog(ui: Mapping[str, str], dialog: Color, texts: Sequence[Color], foreground: Color) -> Color:
    """Return the dialog text: the key, else the best of ``texts`` on a set ``dialog`` fill, else the foreground."""
    if "on-dialog" in ui:
        return Color.parse(ui["on-dialog"])
    return _best(texts, [dialog]) if "dialog" in ui else foreground


def derived_variables(ui: Mapping[str, str]) -> dict[str, str]:
    """Return the derived CSS variables (names without ``$``) for a theme's ``[ui]`` section."""
    parse = Color.parse
    foreground, background, surface = parse(ui["foreground"]), parse(ui["background"]), parse(ui["surface"])
    texts = [foreground, background]
    if "on-fill" in ui:
        texts.append(parse(ui["on-fill"]))
    out: dict[str, Color] = {}

    for role in FILL_ROLES:
        fill = parse(ui[role])
        out[f"on-{role}"] = _best(texts, [fill]) if "on-fill" in ui else _auto(fill)
        out[f"{role}-hover"] = _opaque(_shade(fill, 2))

    out.update(_cursor_family(ui, texts))
    # The open menu's text: the inherited foreground as 732fa39 drew it, when that reads on the menu fill;
    # else the text on it.
    menu_fill = parse(ui["menu"]) if "menu" in ui else parse(ui["primary"])
    if "on-menu" in ui:
        out["on-menu"] = parse(ui["on-menu"])
    elif _ratio(foreground, menu_fill) >= _LABEL_MIN:
        out["on-menu"] = foreground
    else:
        out["on-menu"] = out["on-primary"] if "menu" not in ui else _text_on(ui, menu_fill, texts)
    out.update(_menu_colors(ui, out, surface))

    for role in ("primary", "secondary", "success", "warning", "error"):
        out[f"{role}-tint"] = _opaque(background.blend(parse(ui[role]), _TINT))
    out["success-strong"] = _opaque(parse(ui["success"]).blend(foreground, _STRONG))
    error_bar = out["error-tint"]

    if "border-blurred" in ui:
        border = parse(ui["border-blurred"])
    else:
        border = foreground
        for step in range(_STEPS + 1):
            candidate = _opaque(surface.blend(foreground, step / _STEPS))
            if min(_ratio(candidate, ground) for ground in (surface, background, error_bar)) >= _BORDER_MIN:
                border = candidate
                break
    out["border-blurred"] = border

    panel = parse(ui["panel"]) if "panel" in ui else surface
    accent = parse(ui["accent"])
    out.update(_footer_colors(ui, texts, accent, panel))
    out.update(_control_colors(ui, surface, foreground))

    dialog = parse(ui["dialog"]) if "dialog" in ui else TRANSPARENT
    out["dialog"] = dialog
    out["on-dialog"] = _on_dialog(ui, dialog, texts, foreground)

    out.update(_dialog_scoped(ui, surface, out) | _chrome_colors(ui, surface, foreground, out))
    response = parse(ui["response-background"]) if "response-background" in ui else _shade(parse(ui["error"]), -2)
    out["response-background"] = response
    # The response dialog's text: the inherited foreground as 732fa39 drew it when that reads on the fill,
    # else Textual's `$text`.
    out["on-response-background"] = foreground if _ratio(foreground, response) >= _TEXT_MIN else _auto(response)
    out.update(_error_box_colors(ui, out))
    out.update(_compare_colors(ui, accent))

    out["block-cursor-foreground"] = out["on-primary"]
    variables = {name: color.hex for name, color in out.items()}
    variables.update(_focus_tints(ui, foreground) | _dialog_tabs(ui, out) | _icon_hover(ui) | _menu_text(ui))
    variables.update(_dialog_buttons(ui, out))
    variables.update(_destructive_colors(ui, variables))
    return variables
