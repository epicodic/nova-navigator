"""The per-theme destructive values of the ACT19 design (amendment DEC-106, table A3, rulings DEC-107).

``None`` means the key is absent in the theme TOML (the Nova themes and the frame of a theme without its own value).
Fill, frame, title and text are ``[ui]`` keys; the four button values are the theme's own dialog button colours
(mc: the ``[error]`` button colours of default.ini).
"""

from __future__ import annotations

from typing import NamedTuple


class Destructive(NamedTuple):
    box: str
    frame: str | None
    title: str
    text: str
    button: str | None
    on_button: str | None
    focus: str | None
    on_focus: str | None


EXPECTED: dict[str, Destructive] = {
    # mc: fill/frame/text `[error] _default_ white;red`, title `errdtitle`; buttons `_default_` white on red (plain text on the box), `errdfocus black;lightgray`
    "mc-classic": Destructive("#ED1515", "#FFFFFF", "#FDBC4B", "#FFFFFF", "#ED1515", "#FFFFFF", "#FCFCFC", "#232627"),
    "nord": Destructive("#BF616A", "#BF616A", "#2E3440", "#2E3440", "#434C5E", "#D8DEE9", "#88C0D0", "#2E3440"),
    "solarized-dark": Destructive("#571B26", "#A92049", "#FFEAEA", "#FFEAEA", "#196E6C", "#FFFFFF", "#2AA198", "#FFFFFF"),
    "nova-dark": Destructive("#8B0000", None, "#E0E0E0", "#E0E0E0", None, None, None, None),
    "nova-light": Destructive("#7B001A", None, "#EDDDE1", "#EDDDE1", None, None, None, None),
    "breeze-dark": Destructive("#DA4453", "#FCFCFC", "#FCFCFC", "#FCFCFC", "#292C30", "#FCFCFC", "#2F5367", "#FCFCFC"),
    "breeze-classic": Destructive("#DA4453", "#232627", "#232627", "#232627", "#EFF0F1", "#232627", "#BADCEF", "#232627"),
    "oxygen": Destructive("#BF0303", "#FFFFFF", "#FFFFFF", "#FFFFFF", "#DFDCD9", "#221F1E", "#3AA7DD", "#FFFFFF"),
    "oxygen-dark": Destructive("#BF0303", "#FFE8DF", "#FFE8DF", "#FFE8DF", "#393532", "#FFEAE1", "#F0D5C2", "#262423"),
    "solarized-light": Destructive("#DC322F", "#FFFFFF", "#FFFFFF", "#FFFFFF", "#AC9D57", "#FFFFFF", "#B58900", "#FFFFFF"),
}

NOVA_THEMES = ("nova-dark", "nova-light")
