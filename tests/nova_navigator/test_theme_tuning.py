"""Tuning guards for the shipped Nova themes (story 008 ACT9)."""

from __future__ import annotations

import tomllib
from typing import Any

from nova_widgets.theme.loader import shipped_themes_dir


def _load(name: str) -> dict[str, Any]:
    return tomllib.loads(shipped_themes_dir().joinpath(f"{name}.toml").read_text(encoding="utf-8"))


def _rgb(value: str) -> tuple[int, int, int]:
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def _luminance(value: str) -> float:
    def channel(v: int) -> float:
        s = v / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = _rgb(value)
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_nova_light_accent_is_the_warm_nl2_colour_and_readable() -> None:
    ui = _load("nova-light")["ui"]
    # DEC-95 NL2: the accent is the warm #9A5B00, deliberately in the warning family, so the
    # earlier rule "accent distinct from warning" (violet accent) no longer applies.
    assert ui["accent"].upper() == "#9A5B00"
    assert _contrast(ui["accent"], ui["background"]) >= 4.5
    assert _contrast(ui["warning"], ui["background"]) >= 4.5


def test_nova_light_terminal_palette_is_not_the_dark_one() -> None:
    light, dark = _load("nova-light")["terminal"], _load("nova-dark")["terminal"]
    shared = {key for key, value in light.items() if dark.get(key, "").lower() == value.lower()}
    assert shared <= {"black"}, f"nova-light shares terminal values with nova-dark: {sorted(shared)}"


def test_nova_light_terminal_colors_are_readable_on_its_background() -> None:
    terminal = _load("nova-light")["terminal"]
    background = terminal["background"]
    for key, value in terminal.items():
        if key == "background":
            continue
        assert _contrast(value, background) >= 3.0, f"{key} {value} on {background}"
