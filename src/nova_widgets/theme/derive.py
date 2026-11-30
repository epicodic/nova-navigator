"""Contrast-aware variables derived from a theme's ``[ui]`` colors (see ``docs/themes.md``, "Derived variables").

Every value is computed from the theme's own colors; the optional keys ``on-fill``, ``cursor``, ``cursor-blurred``,
``selected`` and ``dialog`` override the derivation.
The dialog-scoped keys (``dialog-border``, ``dialog-title``, ``dialog-edge``, ``dialog-primary``, ``dialog-success``,
``dialog-warning``, ``dialog-error``) colour only what is drawn on the dialog fill; absent, each variable equals the
colour the dialog used before the key existed.
The result feeds ``Theme.variables``, so a derived variable can also replace a Textual variable of the same name.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from textual.color import TRANSPARENT, Color

from nova_widgets.theme.wcag import contrast_ratio

FILL_ROLES: tuple[str, ...] = ("primary", "secondary", "accent", "success", "warning", "error")
"""Colors that the UI uses as a fill under text (menus, active items, focused buttons)."""

_HOVER_SHIFT = 0.2
_HOVER_STEP = 0.01
_BORDER_MIN = 4.6
_TEXT_MIN = 4.5
_GRAPHIC_MIN = 3.0
_CURSOR_MIX = 0.30
_BLURRED_MIX = 0.5
_SELECTED_MIX = 0.35
_STEPS = 50
_TINT = 0.12
_STRONG = 0.25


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


def _hover(fill: Color, away: Color, grounds: Sequence[Color]) -> Color:
    """Return the fill moved toward ``away``, shortening the move until it keeps its contrast on every ground.

    A hover shade may not fall below the lesser of the fill's own contrast and the graphic threshold on any ground, so the
    edge of a hovered control stays as visible as the base colour when that colour passes. The move never goes below 0.
    """
    steps = round(_HOVER_SHIFT / _HOVER_STEP)
    for step in range(steps, -1, -1):
        candidate = _opaque(fill.blend(away, step * _HOVER_STEP))
        if all(_ratio(candidate, ground) >= min(_ratio(fill, ground), _GRAPHIC_MIN) for ground in grounds):
            return candidate
    return _opaque(fill)


def _dialog_scoped(ui: Mapping[str, str], accent: Color, border: Color, out: Mapping[str, Color]) -> dict[str, Color]:
    """Return the dialog-scoped variables; each falls back to the color the dialog used before its key existed."""
    parse = Color.parse
    scoped = {
        "dialog-border": parse(ui["dialog-border"]) if "dialog-border" in ui else accent,
        "dialog-title": parse(ui["dialog-title"]) if "dialog-title" in ui else accent,
        "dialog-edge": parse(ui["dialog-edge"]) if "dialog-edge" in ui else border,
    }
    for role in ("primary", "success", "warning", "error"):
        key = f"dialog-{role}"
        scoped[key] = parse(ui[key]) if key in ui else parse(ui[role])
        # A given edge color stays as it is on hover; absent, the edge follows the role's derived hover shade.
        scoped[f"{key}-hover"] = scoped[key] if key in ui else out[f"{role}-hover"]
    return scoped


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
        text = _best(texts, [fill])
        out[f"on-{role}"] = text
        # Hover moves the fill away from its text: toward whichever of foreground/background is farther from the text.
        away = _best([foreground, background], [text])
        out[f"{role}-hover"] = _hover(fill, away, (surface, background))

    cursor = parse(ui["cursor"]) if "cursor" in ui else _opaque(surface.blend(parse(ui["accent"]), _CURSOR_MIX))
    cursor_blurred = parse(ui["cursor-blurred"]) if "cursor-blurred" in ui else _opaque(surface.blend(cursor, _BLURRED_MIX))
    selected = parse(ui["selected"]) if "selected" in ui else _opaque(surface.blend(parse(ui["primary"]), _SELECTED_MIX))
    out["cursor"] = cursor
    out["cursor-blurred"] = cursor_blurred
    out["on-cursor"] = _best(texts, [cursor])
    out["on-cursor-blurred"] = _best(texts, [cursor_blurred])
    out["selected"] = selected
    out["on-selected"] = _best(texts, [selected])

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
    out["scrollbar-background"] = background
    out["scrollbar"] = border
    out["scrollbar-hover"] = _opaque(border.blend(foreground, 0.4))

    panel = parse(ui["panel"]) if "panel" in ui else surface
    accent = parse(ui["accent"])
    out["footer-key-foreground"] = accent if _ratio(accent, panel) >= _TEXT_MIN else foreground

    dialog = parse(ui["dialog"]) if "dialog" in ui else TRANSPARENT
    out["dialog"] = dialog
    out["on-dialog"] = _best(texts, [dialog]) if "dialog" in ui else foreground

    out.update(_dialog_scoped(ui, accent, border, out))

    out["input-selection-background"] = selected
    out["input-selection-foreground"] = out["on-selected"]
    out["block-cursor-foreground"] = out["on-primary"]
    out["block-cursor-blurred-background"] = selected
    out["block-cursor-blurred-foreground"] = out["on-selected"]
    return {name: color.hex for name, color in out.items()}
