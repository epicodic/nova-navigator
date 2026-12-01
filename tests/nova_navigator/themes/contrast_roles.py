"""Role-valid palette colours per theme key for the palette themes (DEC-45).

DEC-40 rule 3 accepts a finding only when the colours are the best the scheme's published palette allows *for that role*.
This table names, per theme key, the published colours that are valid for the key's role:
- Nord: the colour group the Nord guide assigns (Polar Night grounds, Snow Storm text, Frost accents, Aurora per semantic).
- Solarized: the content tones for text, the accent named for the semantic, any accent for decorative roles.
- MC classic: the colours the mc 4.8.30 default skin (``skins/default.ini``), ``filehighlight.ini`` and the syntax files use
  for that element, as the terminal's Konsole Breeze palette draws them (DEC-58).
- Breeze Dark and Breeze Classic: the colours of ``BreezeDark.colors`` and ``BreezeClassic.colors`` (KDE, kde-style-breeze 6.8.2)
  and of Konsole's ``Breeze.colorscheme``, by the role each key plays in the scheme.
- Oxygen: the colours of ``Oxygen.colors`` (KDE, kde-style-oxygen 6.8.2) and of Konsole's ``BlackOnWhite.colorscheme``, by the role
  each key plays in the scheme.
- Oxygen Dark: the colours of ``OxygenDark.colors`` (KDE, kde-style-oxygen 6.8.2) and of Konsole's ``Breeze.colorscheme``, by the role
  each key plays in the scheme.
A key that is absent has no alternative (grounds fixed by the scheme, ANSI colours fixed by the published terminal palette).
A finding may be accepted only when no candidate of one of its keys clears it without creating another finding.
"""

from __future__ import annotations

from typing import NamedTuple


class Role(NamedTuple):
    """A published palette colour and where the scheme uses it."""

    hex: str
    source: str


Candidates = dict[str, tuple[Role, ...]]

_SKIN = "mc skins/default.ini"
_SYN = "mc syntax"


def _roles(*entries: tuple[str, str]) -> tuple[Role, ...]:
    return tuple(Role(hex_value, source) for hex_value, source in entries)


def _spread(table: Candidates, keys: list[str], roles: tuple[Role, ...]) -> None:
    for key in keys:
        table[key] = roles


_UI_ACCENT_KEYS = ["ui.primary", "ui.secondary", "ui.accent"]
_TOKENS = ["keyword", "keyword-flow", "number", "constant", "function", "class", "type", "builtin-type", "tag", "property", "operator", "link", "heading"]
_FILETYPES = ["video", "image", "python", "archive", "pdf", "deb", "audio", "cpp", "executable"]


def _nord() -> Candidates:
    snow = _roles(("#D8DEE9", "nord4"), ("#E5E9F0", "nord5"), ("#ECEFF4", "nord6"))
    frost = _roles(("#8FBCBB", "nord7"), ("#88C0D0", "nord8"), ("#81A1C1", "nord9"), ("#5E81AC", "nord10"))
    aurora = _roles(("#D08770", "nord12"), ("#EBCB8B", "nord13"), ("#A3BE8C", "nord14"), ("#B48EAD", "nord15"))
    table: Candidates = {
        "ui.foreground": snow,
        "ui.error": _roles(("#BF616A", "nord11")),
        "ui.warning": _roles(("#EBCB8B", "nord13"), ("#D08770", "nord12")),
        "ui.success": _roles(("#A3BE8C", "nord14")),
        "ui.on-fill": _roles(("#2E3440", "nord0"), ("#ECEFF4", "nord6")),
        "ui.border-blurred": frost + snow,
        "filetype.broken-symlink": _roles(("#BF616A", "nord11")),
        "syntax.comment": _roles(("#616E88", "nord3 bright"), ("#81A1C1", "nord9")),
        "syntax.marker": frost,
    }
    _spread(table, _UI_ACCENT_KEYS, frost)
    _spread(table, [f"filetype.{name}" for name in _FILETYPES], frost + aurora + snow)
    _spread(table, [f"syntax.{name}" for name in _TOKENS], frost + aurora + snow)
    _spread(table, ["syntax.string"], _roles(("#A3BE8C", "nord14")))
    return table


def _solarized(dark: bool) -> Candidates:
    content = (
        _roles(("#839496", "base0"), ("#93A1A1", "base1"), ("#EEE8D5", "base2"), ("#FDF6E3", "base3"))
        if dark
        else _roles(("#657B83", "base00"), ("#586E75", "base01"), ("#073642", "base02"), ("#002B36", "base03"))
    )
    accents = _roles(
        ("#B58900", "yellow"), ("#CB4B16", "orange"), ("#DC322F", "red"), ("#D33682", "magenta"),
        ("#6C71C4", "violet"), ("#268BD2", "blue"), ("#2AA198", "cyan"), ("#859900", "green"),
    )  # fmt: skip
    table: Candidates = {
        "ui.foreground": content,
        "ui.error": _roles(("#DC322F", "red")),
        "ui.warning": _roles(("#B58900", "yellow"), ("#CB4B16", "orange")),
        "ui.success": _roles(("#859900", "green")),
        "ui.on-fill": _roles(("#FDF6E3", "base3"), ("#EEE8D5", "base2"), ("#002B36", "base03"), ("#073642", "base02")),
        "filetype.broken-symlink": _roles(("#DC322F", "red")),
        "syntax.comment": _roles(("#586E75", "base01"), ("#657B83", "base00")) if dark else _roles(("#93A1A1", "base1"), ("#839496", "base0")),
        "syntax.string": _roles(("#2AA198", "cyan")),
        "syntax.marker": content,
    }
    _spread(table, _UI_ACCENT_KEYS, accents)
    _spread(table, [f"filetype.{name}" for name in (*_FILETYPES, "default", "text", "model")], accents)
    _spread(table, [f"syntax.{name}" for name in _TOKENS], accents)
    return table


def _mc() -> Candidates:
    lightgray = ("#FCFCFC", f"lightgray, {_SKIN}:28")
    yellow = ("#FDBC4B", f"yellow, {_SKIN}:39,78")
    blue = ("#1D99F3", f"blue, {_SKIN}:47,49")
    black = ("#232627", f"black, {_SKIN}:45")
    cyan = ("#1ABC9C", f"cyan, {_SKIN}:29,76")
    table: Candidates = {
        "ui.foreground": _roles(lightgray, ("#FFFFFF", f"white, {_SKIN}:59"), black),
        "ui.primary": _roles(cyan, blue, black),
        "ui.secondary": _roles(lightgray, black),
        "ui.accent": _roles(yellow, blue, black),
        "ui.warning": _roles(yellow, ("#F67400", f"brown, {_SKIN}:69")),
        "ui.error": _roles(("#C0392B", f"brightred, {_SKIN}:63"), ("#ED1515", f"red, {_SKIN}:126")),
        "ui.success": _roles(("#1CDC9A", f"brightgreen, {_SKIN}:60"), ("#11D116", f"green, {_SKIN}:71")),
        "ui.on-fill": _roles(black, ("#FFFFFF", f"white, {_SKIN}:76")),
        "ui.border-blurred": _roles(lightgray, black),
        "ui.dialog-border": _roles(black, blue),
        "ui.dialog-title": _roles(blue, black),
        "ui.dialog-edge": _roles(black, blue),
        "ui.dialog-primary": _roles(blue, black),
        "ui.dialog-warning": _roles(("#F67400", f"brown, {_SKIN}:69"), yellow),
        "ui.dialog-error": _roles(("#ED1515", f"red, {_SKIN}:126"), ("#C0392B", f"brightred, {_SKIN}:63")),
        "ui.dialog-success": _roles(("#11D116", f"green, {_SKIN}:71"), ("#1CDC9A", f"brightgreen, {_SKIN}:60")),
        "filetype.default": _roles(lightgray),
        "filetype.model": _roles(lightgray),
        "filetype.text": _roles(("#F67400", f"brown, {_SKIN}:69")),
        "filetype.pdf": _roles(("#F67400", f"brown, {_SKIN}:69")),
        "filetype.video": _roles(("#11D116", f"green, {_SKIN}:71")),
        "filetype.audio": _roles(("#11D116", f"green, {_SKIN}:71")),
        "filetype.image": _roles(("#16A085", f"brightcyan, {_SKIN}:72")),
        "filetype.python": _roles(("#1ABC9C", f"cyan, {_SKIN}:70")),
        "filetype.cpp": _roles(("#1ABC9C", f"cyan, {_SKIN}:70")),
        "filetype.archive": _roles(("#8E44AD", f"brightmagenta, {_SKIN}:68")),
        "filetype.deb": _roles(("#8E44AD", f"brightmagenta, {_SKIN}:68")),
        "filetype.executable": _roles(("#1CDC9A", f"brightgreen, {_SKIN}:60")),
        "filetype.broken-symlink": _roles(("#C0392B", f"brightred, {_SKIN}:63")),
        "syntax.comment": _roles(
            ("#F67400", f"brown, {_SYN}/python.syntax:245"),
            ("#11D116", f"green, {_SYN}/b.syntax:376"),
            ("#1CDC9A", f"brightgreen, {_SYN}/pascal.syntax:129"),
            ("#7F8C8D", f"gray, {_SYN}/kotlin.syntax:151"),
        ),
        "syntax.string": _roles(("#11D116", f"green, {_SYN}/python.syntax:251"), ("#1CDC9A", f"brightgreen, {_SYN}/toml.syntax:22")),
        "syntax.marker": _roles(("#3DAEE9", f"brightblue, {_SKIN}:106")),
    }
    tokens = _roles(yellow, ("#16A085", f"brightcyan, {_SYN}/c.syntax"), cyan, ("#FFFFFF", f"white, {_SYN}/python.syntax"), lightgray)
    _spread(table, [f"syntax.{name}" for name in _TOKENS], tokens)
    return table


_BD = "BreezeDark.colors"
_BC = "BreezeClassic.colors"
_OX = "Oxygen.colors"
_KB = "Konsole BlackOnWhite.colorscheme"
_KS = "Konsole Breeze.colorscheme"
_OD = "OxygenDark.colors"


def _breeze() -> Candidates:
    error = _roles(
        ("#DA4453", f"{_BD} [Colors:View] ForegroundNegative"),
        ("#ED1515", f"{_KS} [Color1]"),
        ("#C0392B", f"{_KS} [Color1Intense]"),
        ("#B03745", f"{_BD} [Colors:Selection] ForegroundNegative"),
        ("#783228", f"{_KS} [Color1Faint]"),
    )
    warning = _roles(
        ("#F67400", f"{_BD} [Colors:View] ForegroundNeutral"),
        ("#C65C00", f"{_BD} [Colors:Selection] ForegroundNeutral"),
        ("#FDBC4B", f"{_KS} [Color3Intense]"),
        ("#B65619", f"{_KS} [Color3Faint]"),
    )
    success = _roles(
        ("#27AE60", f"{_BD} [Colors:View] ForegroundPositive"),
        ("#11D116", f"{_KS} [Color2]"),
        ("#1CDC9A", f"{_KS} [Color2Intense]"),
        ("#176839", f"{_BD} [Colors:Selection] ForegroundPositive"),
        ("#17A262", f"{_KS} [Color2Faint]"),
    )
    blue = _roles(
        ("#3DAEE9", f"{_BD} [Colors:View] DecorationFocus"),
        ("#1D99F3", f"{_BD} [Colors:View] ForegroundLink"),
        ("#1B668F", f"{_KS} [Color4Faint]"),
    )
    accent = _roles(
        ("#FDBC4B", f"{_BD} [Colors:Selection] ForegroundLink"),
        ("#F67400", f"{_BD} [Colors:View] ForegroundNeutral"),
        ("#9B59B6", f"{_BD} [Colors:View] ForegroundVisited"),
        ("#8E44AD", f"{_KS} [Color5Intense]"),
    )
    teal = _roles(
        ("#1ABC9C", f"{_KS} [Color6]"),
        ("#16A085", f"{_KS} [Color6Intense]"),
        ("#1CDC9A", f"{_KS} [Color2Intense]"),
        ("#186C60", f"{_KS} [Color6Faint]"),
    )
    text = _roles(
        ("#FCFCFC", f"{_BD} [Colors:View] ForegroundNormal"),
        ("#EFF0F1", f"{_KS} [ForegroundFaint]"),
        ("#FFFFFF", f"{_KS} [Color7Intense]"),
        ("#A1A9B1", f"{_BD} [Colors:View] ForegroundInactive"),
        ("#706F6E", f"{_BD} [ColorEffects:Inactive] Color"),
    )
    table: Candidates = {
        "ui.foreground": text,
        "ui.error": error,
        "ui.warning": warning,
        "ui.success": success,
        "ui.primary": blue,
        "ui.secondary": blue,
        "ui.accent": accent,
        "filetype.broken-symlink": error,
        "filetype.pdf": warning,
        "filetype.deb": warning,
        "filetype.python": success,
        "filetype.executable": success,
        "filetype.audio": blue,
        "filetype.cpp": blue,
        "filetype.archive": accent,
        "filetype.video": teal,
        "filetype.image": teal,
        "filetype.default": text,
        "filetype.text": text,
        "filetype.model": text,
        "syntax.foreground": text,
        "syntax.operator": text,
        "syntax.comment": text,
        "syntax.marker": text,
        "syntax.number": warning,
        "syntax.string": success,
        "syntax.constant": accent,
        "syntax.class": teal,
        "syntax.type": teal,
        "syntax.builtin-type": teal,
    }
    _spread(
        table,
        [
            "syntax.keyword",
            "syntax.keyword-flow",
            "syntax.tag",
            "syntax.heading",
            "syntax.function",
            "syntax.property",
            "syntax.link",
        ],
        blue,
    )
    return table


def _breeze_classic() -> Candidates:
    error = _roles(
        ("#B03745", f"{_BC} [Colors:Selection] ForegroundNegative"),
        ("#DA4453", f"{_BC} [Colors:View] ForegroundNegative"),
        ("#E74C3C", f"{_BC} [Colors:Complementary] ForegroundNegative"),
        ("#ED1515", f"{_KS} [Color1]"),
        ("#C0392B", f"{_KS} [Color1Intense]"),
        ("#783228", f"{_KS} [Color1Faint]"),
    )
    warning = _roles(
        ("#C65C00", f"{_BC} [Colors:Button] ForegroundNeutral"),
        ("#F67400", f"{_BC} [Colors:View] ForegroundNeutral; {_KS} [Color3]"),
        ("#FDBC4B", f"{_KS} [Color3Intense]"),
        ("#B65619", f"{_KS} [Color3Faint]"),
    )
    success = _roles(
        ("#176839", f"{_BC} [Colors:Selection] ForegroundPositive"),
        ("#27AE60", f"{_BC} [Colors:View] ForegroundPositive"),
        ("#2ECC71", f"{_BC} [Colors:Complementary] ForegroundPositive"),
        ("#11D116", f"{_KS} [Color2]"),
        ("#1CDC9A", f"{_KS} [Color2Intense]"),
        ("#17A262", f"{_KS} [Color2Faint]"),
    )
    blue = _roles(
        ("#2980B9", f"{_BC} [Colors:View] ForegroundLink"),
        ("#3DAEE9", f"{_BC} [Colors:View] DecorationFocus"),
        ("#1D99F3", f"{_BC} [Colors:Selection] BackgroundAlternate; {_KS} [Color4]"),
        ("#1E92FF", f"{_BC} [Colors:Complementary] DecorationFocus"),
        ("#3DAEE6", f"{_BC} [Colors:Complementary] ForegroundLink"),
        ("#1B668F", f"{_KS} [Color4Faint]"),
    )
    teal = _roles(
        ("#1ABC9C", f"{_KS} [Color6]"),
        ("#16A085", f"{_KS} [Color6Intense]"),
        ("#186C60", f"{_KS} [Color6Faint]"),
    )
    text = _roles(
        ("#232627", f"{_BC} [Colors:View] ForegroundNormal"),
        ("#FCFCFC", f"{_BC} [Colors:View] BackgroundNormal"),
        ("#EFF0F1", f"{_BC} [Colors:View] BackgroundAlternate"),
        ("#4D4D4D", f"{_BC} [Colors:Tooltip] BackgroundAlternate"),
        ("#7F8C8D", f"{_BC} [Colors:View] ForegroundInactive"),
        ("#706F6E", f"{_BC} [ColorEffects:Inactive] Color"),
        ("#63686D", f"{_KS} [Color7Faint]"),
    )
    table: Candidates = {
        "ui.foreground": text,
        "ui.error": error,
        "ui.warning": warning,
        "ui.success": success,
        "ui.primary": blue,
        "ui.secondary": blue,
        "filetype.broken-symlink": error,
        "filetype.pdf": warning,
        "filetype.deb": warning,
        "filetype.archive": warning,
        "filetype.python": success,
        "filetype.executable": success,
        "filetype.video": success,
        "filetype.audio": blue,
        "filetype.cpp": blue,
        "filetype.image": teal,
        "filetype.default": text,
        "filetype.text": text,
        "filetype.model": text,
        "syntax.foreground": text,
        "syntax.operator": text,
        "syntax.comment": text,
        "syntax.marker": text,
        "syntax.number": warning,
        "syntax.constant": warning,
        "syntax.string": success,
        "syntax.class": success,
        "syntax.type": success,
        "syntax.builtin-type": success,
    }
    _spread(
        table,
        [
            "syntax.keyword",
            "syntax.keyword-flow",
            "syntax.tag",
            "syntax.heading",
            "syntax.function",
            "syntax.property",
            "syntax.link",
        ],
        blue,
    )
    return table


def _oxygen() -> Candidates:
    error = _roles(
        ("#BF0303", f"{_OX} [Colors:View] ForegroundNegative"),
        ("#9C0E0E", f"{_OX} [Colors:Selection] ForegroundNegative"),
    )
    warning = _roles(
        ("#B08000", f"{_OX} [Colors:View] ForegroundNeutral"),
        ("#FFDD00", f"{_OX} [Colors:Selection] ForegroundNeutral"),
        ("#B26818", f"{_KB} [Color3]"),
        ("#FFFF54", f"{_KB} [Color3Intense]"),
        ("#E0E08E", f"{_KB} [Color3Faint]"),
    )
    success = _roles(
        ("#006E28", f"{_OX} [Colors:View] ForegroundPositive"),
        ("#80FF80", f"{_OX} [Colors:Selection] ForegroundPositive"),
        ("#18B218", f"{_KB} [Color2]"),
        ("#54FF54", f"{_KB} [Color2Intense]"),
        ("#8EE08E", f"{_KB} [Color2Faint]"),
    )
    blue = _roles(
        ("#0057AE", f"{_OX} [Colors:View] ForegroundLink"),
        ("#00316E", f"{_OX} [Colors:Selection] ForegroundLink"),
        ("#3AA7DD", f"{_OX} [Colors:View] DecorationFocus"),
        ("#58ACFF", f"{_OX} [Colors:Complementary] ForegroundLink"),
        ("#3E8ACC", f"{_OX} [Colors:Selection] BackgroundAlternate"),
        ("#43ACE8", f"{_OX} [Colors:Selection] BackgroundNormal"),
        ("#C4E0FF", f"{_OX} [Colors:Complementary] BackgroundAlternate"),
        ("#1818B2", f"{_KB} [Color4]"),
        ("#5454FF", f"{_KB} [Color4Intense]"),
        ("#8E8EE0", f"{_KB} [Color4Faint]"),
    )
    purple = _roles(
        ("#924C9D", f"{_OX} [Colors:View] ForegroundActive"),
        ("#6C2477", f"{_OX} [Colors:Selection] ForegroundActive"),
        ("#644A9B", f"{_OX} [Colors:View] ForegroundVisited"),
        ("#452886", f"{_OX} [Colors:Selection] ForegroundVisited"),
        ("#966FE8", f"{_OX} [Colors:Complementary] ForegroundVisited"),
        ("#FF80E0", f"{_OX} [Colors:Complementary] ForegroundActive"),
        ("#B218B2", f"{_KB} [Color5]"),
    )
    text = _roles(
        ("#1F1C1B", f"{_OX} [Colors:View] ForegroundNormal"),
        ("#221F1E", f"{_OX} [Colors:Window] ForegroundNormal"),
        ("#4B4743", f"{_OX} [WM] inactiveForeground"),
        ("#898887", f"{_OX} [Colors:View] ForegroundInactive"),
        ("#706F6E", f"{_OX} [ColorEffects:Inactive] Color"),
        ("#E7FDFF", f"{_OX} [Colors:Complementary] ForegroundNormal"),
        ("#FFFFFF", f"{_OX} [Colors:View] BackgroundNormal"),
        ("#000000", f"{_KB} [Color0]"),
        ("#B2B2B2", f"{_KB} [Color7]"),
        ("#686868", f"{_KB} [Color0Intense]"),
    )
    green = _roles(
        ("#18B218", f"{_KB} [Color2]"),
        ("#54FF54", f"{_KB} [Color2Intense]"),
        ("#8EE08E", f"{_KB} [Color2Faint]"),
    )
    cyan = _roles(
        ("#18B2B2", f"{_KB} [Color6]"),
        ("#54FFFF", f"{_KB} [Color6Intense]"),
        ("#8EE0E0", f"{_KB} [Color6Faint]"),
    )
    bright_yellow = _roles(
        ("#FFFF54", f"{_KB} [Color3Intense]"),
        ("#B26818", f"{_KB} [Color3]"),
    )
    bright_magenta = _roles(
        ("#FF54FF", f"{_KB} [Color5Intense]"),
        ("#B218B2", f"{_KB} [Color5]"),
    )
    table: Candidates = {
        "ui.foreground": text,
        "ui.error": error,
        "ui.warning": warning,
        "ui.success": success,
        "ui.primary": blue,
        "ui.secondary": blue,
        "ui.accent": purple,
        "filetype.broken-symlink": error,
        "filetype.pdf": blue,
        "filetype.deb": purple,
        "filetype.archive": purple,
        "filetype.python": success,
        "filetype.executable": success,
        "filetype.video": purple,
        "filetype.audio": blue,
        "filetype.cpp": blue,
        "filetype.image": purple,
        "filetype.default": text,
        "filetype.text": text,
        "filetype.model": text,
        "syntax.foreground": text,
        "syntax.operator": text,
        "syntax.comment": text,
        "syntax.marker": text,
        "syntax.number": purple,
        "syntax.constant": purple,
        "syntax.string": success,
        "syntax.class": purple,
        "syntax.type": purple,
        "syntax.builtin-type": purple,
        "terminal.green": green,
        "terminal.bright-green": green,
        "terminal.cyan": cyan,
        "terminal.bright-cyan": cyan,
        "terminal.bright-yellow": bright_yellow,
        "terminal.bright-magenta": bright_magenta,
        # the Konsole BlackOnWhite.colorscheme values of the oxygen terminal keys (DEC-58), pinned here so the check never reads them from the theme
        "terminal.black": _roles(("#000000", f"{_KB} [Color0]")),
        "terminal.red": _roles(("#B21818", f"{_KB} [Color1]")),
        "terminal.yellow": _roles(("#B26818", f"{_KB} [Color3]")),
        "terminal.blue": _roles(("#1818B2", f"{_KB} [Color4]")),
        "terminal.magenta": _roles(("#B218B2", f"{_KB} [Color5]")),
        "terminal.white": _roles(("#B2B2B2", f"{_KB} [Color7]")),
        "terminal.bright-black": _roles(("#686868", f"{_KB} [Color0Intense]")),
        "terminal.bright-red": _roles(("#FF5454", f"{_KB} [Color1Intense]")),
        "terminal.bright-blue": _roles(("#5454FF", f"{_KB} [Color4Intense]")),
        "terminal.bright-white": _roles(("#FFFFFF", f"{_KB} [Color7Intense]")),
        "terminal.foreground": _roles(("#000000", f"{_KB} [Foreground]")),
        "terminal.background": _roles(("#FFFFFF", f"{_KB} [Background]")),
    }
    _spread(
        table,
        [
            "syntax.keyword",
            "syntax.keyword-flow",
            "syntax.tag",
            "syntax.heading",
            "syntax.function",
            "syntax.property",
            "syntax.link",
        ],
        blue,
    )
    return table


def _oxygen_dark() -> Candidates:
    error = _roles(
        ("#BF0303", f"{_OD} [Colors:View] ForegroundNegative"),
        ("#9C0E0E", f"{_OD} [Colors:Selection] ForegroundNegative"),
        ("#ED1515", f"{_KS} [Color1]"),
        ("#C0392B", f"{_KS} [Color1Intense]"),
        ("#783228", f"{_KS} [Color1Faint]"),
    )
    warning = _roles(
        ("#FFDD00", f"{_OD} [Colors:Selection] ForegroundNeutral"),
        ("#B08000", f"{_OD} [Colors:View] ForegroundNeutral"),
        ("#F67400", f"{_KS} [Color3]"),
        ("#FDBC4B", f"{_KS} [Color3Intense]"),
        ("#B65619", f"{_KS} [Color3Faint]"),
    )
    success = _roles(
        ("#80FF80", f"{_OD} [Colors:Selection] ForegroundPositive"),
        ("#006E28", f"{_OD} [Colors:View] ForegroundPositive"),
        ("#11D116", f"{_KS} [Color2]"),
        ("#1CDC9A", f"{_KS} [Color2Intense]"),
        ("#17A262", f"{_KS} [Color2Faint]"),
    )
    blue = _roles(
        ("#58ACFF", f"{_OD} [Colors:Complementary] ForegroundLink"),
        ("#3AA7DD", f"{_OD} [Colors:Complementary] DecorationFocus"),
        ("#6ED6FF", f"{_OD} [Colors:Complementary] DecorationHover"),
        ("#3E8ACC", f"{_OD} [Colors:Selection] BackgroundAlternate"),
        ("#0057AE", f"{_OD} [Colors:View] ForegroundLink"),
        ("#00316E", f"{_OD} [Colors:Selection] ForegroundLink"),
        ("#1D99F3", f"{_KS} [Color4]"),
        ("#3DAEE9", f"{_KS} [Color4Intense]"),
        ("#1B668F", f"{_KS} [Color4Faint]"),
    )
    orange = _roles(
        ("#F79F52", f"{_OD} [Colors:Selection] BackgroundNormal"),
    )
    violet = _roles(
        ("#FF80E0", f"{_OD} [Colors:Complementary] ForegroundActive"),
        ("#966FE8", f"{_OD} [Colors:Complementary] ForegroundVisited"),
        ("#924C9D", f"{_OD} [Colors:View] ForegroundActive"),
        ("#9B59B6", f"{_KS} [Color5]"),
    )
    text = _roles(
        ("#FFE6DE", f"{_OD} [Colors:View] ForegroundNormal"),
        ("#FFE8DF", f"{_OD} [Colors:Window] ForegroundNormal"),
        ("#FFEAE1", f"{_OD} [Colors:Button] ForegroundNormal"),
        ("#FFF2E4", f"{_OD} [Colors:Tooltip] ForegroundNormal"),
        ("#E7FDFF", f"{_OD} [Colors:Complementary] ForegroundNormal"),
        ("#DACEC3", f"{_OD} [WM] inactiveForeground"),
        ("#898887", f"{_OD} [Colors:View] ForegroundInactive"),
        ("#FCFCFC", f"{_KS} [Foreground]"),
    )
    table: Candidates = {
        "ui.foreground": text,
        "ui.error": error,
        "ui.warning": warning,
        "ui.success": success,
        "ui.primary": blue + orange,
        "ui.secondary": blue,
        "ui.accent": violet,
        "filetype.broken-symlink": error,
        "filetype.pdf": orange,
        "filetype.deb": orange,
        "filetype.archive": warning,
        "filetype.python": success,
        "filetype.executable": success,
        "filetype.video": violet,
        "filetype.image": blue,
        "filetype.audio": blue,
        "filetype.cpp": blue,
        "filetype.default": text,
        "filetype.text": text,
        "filetype.model": text,
        "syntax.foreground": text,
        "syntax.operator": text,
        "syntax.comment": text,
        "syntax.marker": text,
        "syntax.number": warning,
        "syntax.constant": warning,
        "syntax.string": success,
        "syntax.class": violet,
        "syntax.type": blue,
        "syntax.builtin-type": blue,
    }
    _spread(table, ["syntax.keyword", "syntax.keyword-flow", "syntax.tag", "syntax.heading"], orange)
    _spread(table, ["syntax.function", "syntax.property", "syntax.link"], blue)
    return table


ROLE_CANDIDATES: dict[str, Candidates] = {
    "nord": _nord(),
    "solarized-dark": _solarized(dark=True),
    "solarized-light": _solarized(dark=False),
    "mc-classic": _mc(),
    "breeze-dark": _breeze(),
    "breeze-classic": _breeze_classic(),
    "oxygen": _oxygen(),
    "oxygen-dark": _oxygen_dark(),
}
