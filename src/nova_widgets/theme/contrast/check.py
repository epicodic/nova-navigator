"""Evaluate a pair table against a theme."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from textual.color import Color, ColorParseError

from nova_widgets.theme.contrast.model import BG_TONE_MAX, DIM_BLEND, Finding, Pair, ThemeReport, threshold_for
from nova_widgets.theme.contrast.resolve import (
    effective_background,
    evaluate,
    expression_variables,
    resolve_variables,
    theme_keys,
)
from nova_widgets.theme.contrast.state import StatePair, check_states
from nova_widgets.theme.contrast.wcag import contrast_ratio
from nova_widgets.theme.model import ResolvedTheme


def pair_colors(pair: Pair, variables: Mapping[str, str]) -> tuple[Color, Color]:
    """Return the final (foreground, background) colours of a pair."""
    background = effective_background(pair.bg, variables)
    foreground = evaluate(pair.fg, background, variables)
    if pair.dim:
        foreground = Color(*background.blend(foreground, DIM_BLEND).rgb)
    return foreground, background


def _keys_for(pair: Pair, theme: ResolvedTheme) -> tuple[str, ...]:
    names = [*expression_variables(pair.fg)]
    for layer in pair.bg:
        names.extend(expression_variables(layer.expr))
    keys: list[str] = []
    for name in names:
        for key in theme_keys(name, theme):
            if key not in keys:
                keys.append(key)
    return tuple(keys)


def check_theme(theme: ResolvedTheme, pairs: Iterable[Pair], state_pairs: Iterable[StatePair] = ()) -> ThemeReport:
    """Check every pair and state pair; pairs that cannot be evaluated are reported in ``errors``, never raised."""
    variables = resolve_variables(theme)
    skip = "dark" if theme.dark else "light"
    findings: list[Finding] = []
    errors: list[str] = []
    checked = 0
    for pair in pairs:
        if pair.skip_when == skip:
            continue
        try:
            foreground, background = pair_colors(pair, variables)
            keys = _keys_for(pair, theme)
        except (KeyError, ValueError, ColorParseError) as error:
            checked += 1
            errors.append(f"{pair.id}: {error!r}")
            continue
        ratio = contrast_ratio(foreground.rgb, background.rgb)
        if pair.bg_tone and ratio < BG_TONE_MAX:
            continue
        checked += 1
        threshold = threshold_for(pair.kind)
        if ratio < threshold:
            findings.append(
                Finding(
                    theme=theme.name,
                    pair_id=pair.id,
                    element=pair.element,
                    kind=pair.kind,
                    threshold=threshold,
                    ratio=ratio,
                    fg_hex=foreground.hex,
                    bg_hex=background.hex,
                    fg_expr=pair.fg,
                    bg_exprs=tuple(layer.expr for layer in pair.bg),
                    keys=keys,
                    source=pair.source,
                ),
            )
    state_findings, state_errors = check_states(theme, state_pairs)
    return ThemeReport(
        theme=theme.name,
        checked=checked,
        findings=tuple(findings),
        errors=(*errors, *state_errors),
        state_findings=tuple(state_findings),
    )
