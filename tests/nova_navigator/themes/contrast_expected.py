"""The contrast findings of the shipped themes, keyed theme name -> pair id.

Every entry is an exception the owner's rule accepts (DEC-40, DEC-45): the colours are the best the scheme's published palette allows for
that role (DEC-36), or the row is a hidden file drawn dim (DEC-40 rule 1). The data may only shrink, never grow.
"""

from __future__ import annotations

from typing import NamedTuple


class Expected(NamedTuple):
    """Status (always ``accepted``) and reason of one expected finding."""

    status: str
    reason: str


EXPECTED: dict[str, dict[str, Expected]] = {
    "mc-classic": {
        "button.default.focus.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.23 < 3.00, #00AAAA on #AAAAAA: role ui.primary; best role-valid ratio 1.23; the key is shared with other pairs: ui.primary=#0000AA (blue, mc "
                "skins/default.ini:47,49) passes this pair but creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill; ui.primary=#000000 "
                "(black, mc skins/default.ini:45) passes this pair but creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill (DEC-36, DEC-40 "
                "rule 3)"
            ),
        ),
        "button.default.hover.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.22 < 3.00, #22AAAA on #AAAAAA: role ui.primary, ui.foreground, ui.on-fill; best role-valid ratio 1.77; the colour is the derived hover shade "
                "of the role colour (DEC-41 ruling 1); the key is shared with other pairs: ui.primary=#0000AA (blue, mc skins/default.ini:47,49) passes this pair but "
                "creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill; ui.primary=#000000 (black, mc skins/default.ini:45) passes this pair "
                "but creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "button.default.normal.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.00 < 3.00, #AAAAAA on #AAAAAA: role ui.border-blurred; best role-valid ratio 1.00; the key is shared with other pairs: "
                "ui.border-blurred=#000000 (black, mc skins/default.ini:45) passes this pair but creates 6 other findings, e.g. editor.border, pane.border.blurred "
                "(DEC-36, DEC-40 rule 3)"
            ),
        ),
        "button.error.focus.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.36 < 3.00, #FE5555 on #AAAAAA: role ui.error; best role-valid ratio 1.36; the key is shared with other pairs: ui.error=#AA0000 (red, mc "
                "skins/default.ini:126) passes this pair but creates 7 other findings, e.g. button.error.focus, button.error.hover (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "button.error.hover.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.34 < 3.00, #EE6666 on #AAAAAA: role ui.error, ui.foreground, ui.on-fill; best role-valid ratio 1.97; the colour is the derived hover shade "
                "of the role colour (DEC-41 ruling 1); the key is shared with other pairs: ui.error=#AA0000 (red, mc skins/default.ini:126) passes this pair but "
                "creates 7 other findings, e.g. button.error.focus, button.error.hover (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "button.error.normal.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.00 < 3.00, #AAAAAA on #AAAAAA: role ui.border-blurred; best role-valid ratio 1.00; the key is shared with other pairs: "
                "ui.border-blurred=#000000 (black, mc skins/default.ini:45) passes this pair but creates 6 other findings, e.g. editor.border, pane.border.blurred "
                "(DEC-36, DEC-40 rule 3)"
            ),
        ),
        "button.primary.focus.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.23 < 3.00, #00AAAA on #AAAAAA: role ui.primary; best role-valid ratio 1.23; the key is shared with other pairs: ui.primary=#0000AA (blue, mc "
                "skins/default.ini:47,49) passes this pair but creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill; ui.primary=#000000 "
                "(black, mc skins/default.ini:45) passes this pair but creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill (DEC-36, DEC-40 "
                "rule 3)"
            ),
        ),
        "button.primary.hover.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.22 < 3.00, #22AAAA on #AAAAAA: role ui.primary, ui.foreground, ui.on-fill; best role-valid ratio 1.77; the colour is the derived hover shade "
                "of the role colour (DEC-41 ruling 1); the key is shared with other pairs: ui.primary=#0000AA (blue, mc skins/default.ini:47,49) passes this pair but "
                "creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill; ui.primary=#000000 (black, mc skins/default.ini:45) passes this pair "
                "but creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "button.primary.normal.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.00 < 3.00, #AAAAAA on #AAAAAA: role ui.border-blurred; best role-valid ratio 1.00; the key is shared with other pairs: "
                "ui.border-blurred=#000000 (black, mc skins/default.ini:45) passes this pair but creates 6 other findings, e.g. editor.border, pane.border.blurred "
                "(DEC-36, DEC-40 rule 3)"
            ),
        ),
        "button.success.focus.edge": Expected("accepted", "GRAPHIC 1.75 < 3.00, #55FF55 on #AAAAAA: role ui.success; best role-valid ratio 1.75 (DEC-36, DEC-40 rule 3)"),
        "button.success.hover.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.54 < 3.00, #66EE66 on #AAAAAA: role ui.success, ui.foreground, ui.on-fill; best role-valid ratio 1.80; the colour is the derived hover shade "
                "of the role colour (DEC-41 ruling 1) (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "button.success.normal.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.00 < 3.00, #AAAAAA on #AAAAAA: role ui.border-blurred; best role-valid ratio 1.00; the key is shared with other pairs: "
                "ui.border-blurred=#000000 (black, mc skins/default.ini:45) passes this pair but creates 6 other findings, e.g. editor.border, pane.border.blurred "
                "(DEC-36, DEC-40 rule 3)"
            ),
        ),
        "button.warning.focus.edge": Expected("accepted", "GRAPHIC 2.17 < 3.00, #FEFF55 on #AAAAAA: role ui.warning; best role-valid ratio 2.26 (DEC-36, DEC-40 rule 3)"),
        "button.warning.hover.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.88 < 3.00, #EEEE66 on #AAAAAA: role ui.warning, ui.foreground, ui.on-fill; best role-valid ratio 2.19; the colour is the derived hover shade "
                "of the role colour (DEC-41 ruling 1) (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "button.warning.normal.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.00 < 3.00, #AAAAAA on #AAAAAA: role ui.border-blurred; best role-valid ratio 1.00; the key is shared with other pairs: "
                "ui.border-blurred=#000000 (black, mc skins/default.ini:45) passes this pair but creates 6 other findings, e.g. editor.border, pane.border.blurred "
                "(DEC-36, DEC-40 rule 3)"
            ),
        ),
        "checkbox.focus.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.23 < 3.00, #00AAAA on #AAAAAA: role ui.primary; best role-valid ratio 1.23; the key is shared with other pairs: ui.primary=#0000AA (blue, mc "
                "skins/default.ini:47,49) passes this pair but creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill; ui.primary=#000000 "
                "(black, mc skins/default.ini:45) passes this pair but creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill (DEC-36, DEC-40 "
                "rule 3)"
            ),
        ),
        "checkbox.glyph": Expected(
            "accepted",
            (
                "GRAPHIC 1.00 < 3.00, #AAAAAA on #AAAAAA: role ui.foreground; best role-valid ratio 2.32; the key is shared with other pairs: ui.foreground=#000000 "
                "(black, mc skins/default.ini:45) passes this pair but creates 100 other findings, e.g. button.default.disabled, button.default.normal (DEC-36, DEC-40 "
                "rule 3)"
            ),
        ),
        "dialog.border": Expected(
            "accepted",
            (
                "GRAPHIC 2.17 < 3.00, #FEFF55 on #AAAAAA: role ui.accent; best role-valid ratio 2.17; the key is shared with other pairs: ui.accent=#0000AA (blue, mc "
                "skins/default.ini:47,49) passes this pair but creates 5 other findings, e.g. pane.border.focused, pane.row.compare.right-only.blurred; "
                "ui.accent=#000000 (black, mc skins/default.ini:45) passes this pair but creates 5 other findings, e.g. pane.border.focused, "
                "pane.row.compare.right-only.blurred (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "dialog.error.border": Expected(
            "accepted",
            (
                "GRAPHIC 1.36 < 3.00, #FE5555 on #AAAAAA: role ui.error; best role-valid ratio 1.36; the key is shared with other pairs: ui.error=#AA0000 (red, mc "
                "skins/default.ini:126) passes this pair but creates 7 other findings, e.g. button.error.focus, button.error.hover (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "dialog.error.title": Expected("accepted", "TEXT 1.36 < 4.50, #FE5555 on #AAAAAA: role ui.error; best role-valid ratio 3.36 (DEC-36, DEC-40 rule 3)"),
        "dialog.response.border": Expected(
            "accepted",
            (
                "GRAPHIC 1.36 < 3.00, #FE5555 on #AAAAAA: role ui.error; best role-valid ratio 1.36; the key is shared with other pairs: ui.error=#AA0000 (red, mc "
                "skins/default.ini:126) passes this pair but creates 7 other findings, e.g. button.error.focus, button.error.hover (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "dialog.response.title": Expected("accepted", "TEXT 1.36 < 4.50, #FE5555 on #AAAAAA: role ui.error; best role-valid ratio 3.36 (DEC-36, DEC-40 rule 3)"),
        "dialog.success.border": Expected("accepted", "GRAPHIC 1.75 < 3.00, #55FF55 on #AAAAAA: role ui.success; best role-valid ratio 1.75 (DEC-36, DEC-40 rule 3)"),
        "dialog.success.title": Expected("accepted", "TEXT 1.75 < 4.50, #55FF55 on #AAAAAA: role ui.success; best role-valid ratio 1.75 (DEC-36, DEC-40 rule 3)"),
        "dialog.title": Expected(
            "accepted",
            (
                "TEXT 2.17 < 4.50, #FEFF55 on #AAAAAA: role ui.accent; best role-valid ratio 2.17; the key is shared with other pairs: ui.accent=#0000AA (blue, mc "
                "skins/default.ini:47,49) passes this pair but creates 5 other findings, e.g. pane.border.focused, pane.row.compare.right-only.blurred; "
                "ui.accent=#000000 (black, mc skins/default.ini:45) passes this pair but creates 5 other findings, e.g. pane.border.focused, "
                "pane.row.compare.right-only.blurred (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "dialog.warning.border": Expected("accepted", "GRAPHIC 2.17 < 3.00, #FEFF55 on #AAAAAA: role ui.warning; best role-valid ratio 2.26 (DEC-36, DEC-40 rule 3)"),
        "dialog.warning.title": Expected("accepted", "TEXT 2.17 < 4.50, #FEFF55 on #AAAAAA: role ui.warning; best role-valid ratio 2.26 (DEC-36, DEC-40 rule 3)"),
        "editor.token.marker.base": Expected("accepted", "TEXT 2.61 < 4.50, #5555FF on #0000AA: role syntax.marker; best role-valid ratio 2.61 (DEC-36, DEC-40 rule 3)"),
        "editor.token.marker.cursor-line": Expected("accepted", "TEXT 2.61 < 4.50, #5555FF on #0000AA: role syntax.marker; best role-valid ratio 2.61 (DEC-36, DEC-40 rule 3)"),
        "input.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.00 < 3.00, #AAAAAA on #AAAAAA: role ui.border-blurred; best role-valid ratio 1.00; the key is shared with other pairs: "
                "ui.border-blurred=#000000 (black, mc skins/default.ini:45) passes this pair but creates 6 other findings, e.g. editor.border, pane.border.blurred "
                "(DEC-36, DEC-40 rule 3)"
            ),
        ),
        "input.focus.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.23 < 3.00, #00AAAA on #AAAAAA: role ui.primary; best role-valid ratio 1.23; the key is shared with other pairs: ui.primary=#0000AA (blue, mc "
                "skins/default.ini:47,49) passes this pair but creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill; ui.primary=#000000 "
                "(black, mc skins/default.ini:45) passes this pair but creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill (DEC-36, DEC-40 "
                "rule 3)"
            ),
        ),
        "input.invalid.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.36 < 3.00, #FE5555 on #AAAAAA: role ui.error; best role-valid ratio 1.36; the key is shared with other pairs: ui.error=#AA0000 (red, mc "
                "skins/default.ini:126) passes this pair but creates 7 other findings, e.g. button.error.focus, button.error.hover (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "input.invalid.focus.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.36 < 3.00, #FE5555 on #AAAAAA: role ui.error; best role-valid ratio 1.36; the key is shared with other pairs: ui.error=#AA0000 (red, mc "
                "skins/default.ini:126) passes this pair but creates 7 other findings, e.g. button.error.focus, button.error.hover (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "listing.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.00 < 3.00, #AAAAAA on #AAAAAA: role ui.border-blurred; best role-valid ratio 1.00; the key is shared with other pairs: "
                "ui.border-blurred=#000000 (black, mc skins/default.ini:45) passes this pair but creates 6 other findings, e.g. editor.border, pane.border.blurred "
                "(DEC-36, DEC-40 rule 3)"
            ),
        ),
        "pane.row.archive.hidden.blurred": Expected("accepted", "DIM 2.73 < 3.00, #A838E2 on #0000AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.archive.hidden.focused": Expected("accepted", "DIM 2.73 < 3.00, #A939E2 on #0303AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.audio.blurred": Expected("accepted", "TEXT 4.27 < 4.50, #00AA00 on #0000AA: role filetype.audio; best role-valid ratio 4.27 (DEC-36, DEC-40 rule 3)"),
        "pane.row.audio.focused": Expected("accepted", ("TEXT 4.22 < 4.50, #00AA00 on #0303AA: role filetype.audio, ui.foreground; best role-valid ratio 4.35 (DEC-36, DEC-40 rule 3)")),
        "pane.row.audio.hidden.blurred": Expected("accepted", "DIM 2.13 < 3.00, #007039 on #0000AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.audio.hidden.focused": Expected("accepted", "DIM 2.14 < 3.00, #017139 on #0303AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.broken-symlink.blurred": Expected("accepted", ("TEXT 4.22 < 4.50, #FF5555 on #0000AA: role filetype.broken-symlink; best role-valid ratio 4.22 (DEC-36, DEC-40 rule 3)")),
        "pane.row.broken-symlink.focused": Expected(
            "accepted", ("TEXT 4.18 < 4.50, #FF5555 on #0303AA: role filetype.broken-symlink, ui.foreground; best role-valid ratio 4.30 (DEC-36, DEC-40 rule 3)")
        ),
        "pane.row.broken-symlink.hidden.blurred": Expected("accepted", "DIM 2.19 < 3.00, #A83871 on #0000AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.broken-symlink.hidden.focused": Expected("accepted", "DIM 2.19 < 3.00, #A93971 on #0303AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.compare.different.blurred": Expected("accepted", "TEXT 4.20 < 4.50, #FE5555 on #0000AA: role ui.error; best role-valid ratio 4.20 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.different.cursor-focused": Expected("accepted", "TEXT 1.10 < 4.50, #FE5555 on #00AAAA: role ui.error; best role-valid ratio 2.72 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.different.focused": Expected("accepted", ("TEXT 4.15 < 4.50, #FE5555 on #0303AA: role ui.error, ui.foreground; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)")),
        "pane.row.compare.left-only.cursor-focused": Expected("accepted", "TEXT 2.68 < 4.50, #FEFF55 on #00AAAA: role ui.warning; best role-valid ratio 2.68 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.right-only.cursor-focused": Expected(
            "accepted",
            (
                "TEXT 2.68 < 4.50, #FEFF55 on #00AAAA: role ui.accent; best role-valid ratio 2.68; the key is shared with other pairs: ui.accent=#0000AA (blue, mc "
                "skins/default.ini:47,49) passes this pair but creates 5 other findings, e.g. pane.border.focused, pane.row.compare.right-only.blurred; "
                "ui.accent=#000000 (black, mc skins/default.ini:45) passes this pair but creates 5 other findings, e.g. pane.border.focused, "
                "pane.row.compare.right-only.blurred (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "pane.row.cpp.hidden.blurred": Expected("accepted", "DIM 2.46 < 3.00, #0070AA on #0000AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.cpp.hidden.focused": Expected("accepted", "DIM 2.46 < 3.00, #0171AA on #0303AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.deb.hidden.blurred": Expected("accepted", "DIM 2.73 < 3.00, #A838E2 on #0000AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.deb.hidden.focused": Expected("accepted", "DIM 2.73 < 3.00, #A939E2 on #0303AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.default.hidden.blurred": Expected("accepted", "DIM 2.90 < 3.00, #7070AA on #0000AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.default.hidden.focused": Expected("accepted", "DIM 2.90 < 3.00, #7171AA on #0303AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.model.hidden.blurred": Expected("accepted", "DIM 2.90 < 3.00, #7070AA on #0000AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.model.hidden.focused": Expected("accepted", "DIM 2.90 < 3.00, #7171AA on #0303AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.pdf.blurred": Expected("accepted", "TEXT 2.53 < 4.50, #AA5500 on #0000AA: role filetype.pdf; best role-valid ratio 2.53 (DEC-36, DEC-40 rule 3)"),
        "pane.row.pdf.focused": Expected("accepted", ("TEXT 2.50 < 4.50, #AA5500 on #0303AA: role filetype.pdf, ui.foreground; best role-valid ratio 2.58 (DEC-36, DEC-40 rule 3)")),
        "pane.row.pdf.hidden.blurred": Expected("accepted", "DIM 1.46 < 3.00, #703839 on #0000AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.pdf.hidden.focused": Expected("accepted", "DIM 1.46 < 3.00, #713939 on #0303AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.python.hidden.blurred": Expected("accepted", "DIM 2.46 < 3.00, #0070AA on #0000AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.python.hidden.focused": Expected("accepted", "DIM 2.46 < 3.00, #0171AA on #0303AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.text.blurred": Expected("accepted", "TEXT 2.53 < 4.50, #AA5500 on #0000AA: role filetype.text; best role-valid ratio 2.53 (DEC-36, DEC-40 rule 3)"),
        "pane.row.text.focused": Expected("accepted", ("TEXT 2.50 < 4.50, #AA5500 on #0303AA: role filetype.text, ui.foreground; best role-valid ratio 2.58 (DEC-36, DEC-40 rule 3)")),
        "pane.row.text.hidden.blurred": Expected("accepted", "DIM 1.46 < 3.00, #703839 on #0000AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.text.hidden.focused": Expected("accepted", "DIM 1.46 < 3.00, #713939 on #0303AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.video.blurred": Expected("accepted", "TEXT 4.27 < 4.50, #00AA00 on #0000AA: role filetype.video; best role-valid ratio 4.27 (DEC-36, DEC-40 rule 3)"),
        "pane.row.video.focused": Expected("accepted", ("TEXT 4.22 < 4.50, #00AA00 on #0303AA: role filetype.video, ui.foreground; best role-valid ratio 4.35 (DEC-36, DEC-40 rule 3)")),
        "pane.row.video.hidden.blurred": Expected("accepted", "DIM 2.13 < 3.00, #007039 on #0000AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.video.hidden.focused": Expected("accepted", "DIM 2.14 < 3.00, #017139 on #0303AA: hidden row drawn dim, kept by DEC-40 rule 1"),
        "select.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.00 < 3.00, #AAAAAA on #AAAAAA: role ui.border-blurred; best role-valid ratio 1.00; the key is shared with other pairs: "
                "ui.border-blurred=#000000 (black, mc skins/default.ini:45) passes this pair but creates 6 other findings, e.g. editor.border, pane.border.blurred "
                "(DEC-36, DEC-40 rule 3)"
            ),
        ),
        "select.focus.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.23 < 3.00, #00AAAA on #AAAAAA: role ui.primary; best role-valid ratio 1.23; the key is shared with other pairs: ui.primary=#0000AA (blue, mc "
                "skins/default.ini:47,49) passes this pair but creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill; ui.primary=#000000 "
                "(black, mc skins/default.ini:45) passes this pair but creates 4 other findings, e.g. editor.border.focus, jobs.row.running.bar-fill (DEC-36, DEC-40 "
                "rule 3)"
            ),
        ),
        "select.overlay.edge": Expected(
            "accepted",
            (
                "GRAPHIC 1.00 < 3.00, #AAAAAA on #AAAAAA: role ui.border-blurred; best role-valid ratio 1.00; the key is shared with other pairs: "
                "ui.border-blurred=#000000 (black, mc skins/default.ini:45) passes this pair but creates 6 other findings, e.g. editor.border, pane.border.blurred "
                "(DEC-36, DEC-40 rule 3)"
            ),
        ),
        "terminal.ansi.blue": Expected("accepted", "GRAPHIC 1.58 < 3.00, #0000AA on #000000: ANSI colour fixed by the scheme's published terminal palette (DEC-36)"),
        "terminal.ansi.red": Expected("accepted", "GRAPHIC 2.70 < 3.00, #AA0000 on #000000: ANSI colour fixed by the scheme's published terminal palette (DEC-36)"),
    },
    "nord": {
        "button.error.focus": Expected("accepted", ("TEXT 3.03 < 4.50, #2E3440 on #BE616A: role ui.error, ui.foreground; best role-valid ratio 3.56 (DEC-36, DEC-40 rule 3)")),
        "button.error.hover": Expected("accepted", ("TEXT 3.84 < 4.50, #2E3440 on #C47A83: role ui.error, ui.foreground; best role-valid ratio 4.43 (DEC-36, DEC-40 rule 3)")),
        "dialog.error.title": Expected("accepted", "TEXT 3.03 < 4.50, #BE616A on #2E3440: role ui.error; best role-valid ratio 3.03 (DEC-36, DEC-40 rule 3)"),
        "dialog.response.title": Expected("accepted", "TEXT 3.03 < 4.50, #BE616A on #2E3440: role ui.error; best role-valid ratio 3.03 (DEC-36, DEC-40 rule 3)"),
        "jobs.row.failed.error": Expected("accepted", "TEXT 2.37 < 4.50, #BE616A on #414353: role ui.error; best role-valid ratio 2.37 (DEC-36, DEC-40 rule 3)"),
        "pane.row.broken-symlink.blurred": Expected("accepted", ("TEXT 3.05 < 4.50, #BF616A on #2E3440: role filetype.broken-symlink; best role-valid ratio 3.05 (DEC-36, DEC-40 rule 3)")),
        "pane.row.broken-symlink.focused": Expected(
            "accepted", ("TEXT 2.91 < 4.50, #BF616A on #313743: role filetype.broken-symlink, ui.foreground; best role-valid ratio 2.91 (DEC-36, DEC-40 rule 3)")
        ),
        "pane.row.broken-symlink.hidden.blurred": Expected("accepted", "DIM 2.05 < 3.00, #8D515B on #2E3440: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.broken-symlink.hidden.focused": Expected("accepted", "DIM 1.99 < 3.00, #8E525C on #313743: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.compare.different.blurred": Expected("accepted", "TEXT 3.03 < 4.50, #BE616A on #2E3440: role ui.error; best role-valid ratio 3.03 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.different.cursor-blurred": Expected("accepted", "TEXT 2.73 < 4.50, #BE616A on #343B49: role ui.error; best role-valid ratio 2.73 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.different.cursor-focused": Expected("accepted", "TEXT 2.44 < 4.50, #BE616A on #3B4252: role ui.error; best role-valid ratio 2.44 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.different.focused": Expected("accepted", ("TEXT 2.90 < 4.50, #BE616A on #313743: role ui.error, ui.foreground; best role-valid ratio 2.90 (DEC-36, DEC-40 rule 3)")),
        "popup.message.error": Expected("accepted", "TEXT 2.44 < 4.50, #BE616A on #3B4252: role ui.error; best role-valid ratio 2.44 (DEC-36, DEC-40 rule 3)"),
        "toast.edge.error": Expected("accepted", "GRAPHIC 2.44 < 3.00, #BE616A on #3B4252: role ui.error; best role-valid ratio 2.44 (DEC-36, DEC-40 rule 3)"),
        "toast.title.error": Expected("accepted", "TEXT 2.44 < 4.50, #BE616A on #3B4252: role ui.error; best role-valid ratio 2.44 (DEC-36, DEC-40 rule 3)"),
    },
    "solarized-dark": {
        "button.error.focus": Expected("accepted", ("TEXT 4.31 < 4.50, #FDF6E3 on #DB322F: role ui.error, ui.foreground, ui.on-fill; best role-valid ratio 4.31 (DEC-36, DEC-40 rule 3)")),
        "button.error.hover.edge": Expected(
            "accepted",
            (
                "GRAPHIC 2.36 < 3.00, #B03030 on #002B36: role ui.error, ui.foreground, ui.on-fill; best role-valid ratio 2.36; the colour is the derived hover shade "
                "of the role colour (DEC-41 ruling 1); the key is shared with other pairs: ui.on-fill=#002B36 (base03) passes this pair but creates 29 other findings, "
                "e.g. bookmarks.edit, button.error.hover; ui.on-fill=#073642 (base02) passes this pair but creates 29 other findings, e.g. bookmarks.edit, "
                "button.error.hover (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "dialog.error.title": Expected("accepted", "TEXT 3.22 < 4.50, #DB322F on #002B36: role ui.error; best role-valid ratio 3.22 (DEC-36, DEC-40 rule 3)"),
        "dialog.response.title": Expected("accepted", "TEXT 3.22 < 4.50, #DB322F on #002B36: role ui.error; best role-valid ratio 3.22 (DEC-36, DEC-40 rule 3)"),
        "editor.token.builtin-type.cursor-line": Expected("accepted", ("TEXT 4.05 < 4.50, #B58900 on #073642: role syntax.builtin-type; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)")),
        "editor.token.class.cursor-line": Expected("accepted", "TEXT 4.05 < 4.50, #B58900 on #073642: role syntax.class; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)"),
        "editor.token.comment.cursor-line": Expected("accepted", "DIM 2.91 < 3.00, #657B83 on #073642: role syntax.comment; best role-valid ratio 2.91 (DEC-36, DEC-40 rule 3)"),
        "editor.token.constant.cursor-line": Expected("accepted", "TEXT 4.11 < 4.50, #2AA198 on #073642: role syntax.constant; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)"),
        "editor.token.function.cursor-line": Expected("accepted", "TEXT 4.11 < 4.50, #2AA198 on #073642: role syntax.function; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)"),
        "editor.token.heading.cursor-line": Expected("accepted", "TEXT 4.05 < 4.50, #B58900 on #073642: role syntax.heading; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)"),
        "editor.token.keyword-flow.cursor-line": Expected("accepted", ("TEXT 4.05 < 4.50, #B58900 on #073642: role syntax.keyword-flow; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)")),
        "editor.token.keyword.cursor-line": Expected("accepted", "TEXT 4.05 < 4.50, #859900 on #073642: role syntax.keyword; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)"),
        "editor.token.link.cursor-line": Expected("accepted", "TEXT 4.11 < 4.50, #2AA198 on #073642: role syntax.link; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)"),
        "editor.token.number.cursor-line": Expected("accepted", "TEXT 4.11 < 4.50, #2AA198 on #073642: role syntax.number; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)"),
        "editor.token.property.cursor-line": Expected("accepted", "TEXT 4.11 < 4.50, #2AA198 on #073642: role syntax.property; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)"),
        "editor.token.string.cursor-line": Expected("accepted", "TEXT 4.11 < 4.50, #2AA198 on #073642: role syntax.string; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)"),
        "editor.token.tag.cursor-line": Expected("accepted", "TEXT 4.05 < 4.50, #859900 on #073642: role syntax.tag; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)"),
        "editor.token.type.cursor-line": Expected("accepted", "TEXT 4.05 < 4.50, #B58900 on #073642: role syntax.type; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)"),
        "jobs.row.completed.skipped": Expected("accepted", ("TEXT 4.40 < 4.50, #B48900 on #063033: role ui.warning, ui.success; best role-valid ratio 4.40 (DEC-36, DEC-40 rule 3)")),
        "jobs.row.failed.error": Expected("accepted", "TEXT 3.19 < 4.50, #DB322F on #0A2B35: role ui.error; best role-valid ratio 3.19 (DEC-36, DEC-40 rule 3)"),
        "pane.row.archive.hidden.blurred": Expected("accepted", "DIM 2.72 < 3.00, #776912 on #002B36: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.archive.hidden.focused": Expected("accepted", "DIM 2.66 < 3.00, #786913 on #022D38: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.audio.hidden.blurred": Expected("accepted", "DIM 2.76 < 3.00, #577312 on #002B36: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.audio.hidden.focused": Expected("accepted", "DIM 2.73 < 3.00, #587413 on #022D38: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.broken-symlink.blurred": Expected("accepted", ("TEXT 3.24 < 4.50, #DC322F on #002B36: role filetype.broken-symlink; best role-valid ratio 3.24 (DEC-36, DEC-40 rule 3)")),
        "pane.row.broken-symlink.focused": Expected(
            "accepted", ("TEXT 3.16 < 4.50, #DC322F on #022D38: role filetype.broken-symlink, ui.foreground; best role-valid ratio 3.16 (DEC-36, DEC-40 rule 3)")
        ),
        "pane.row.broken-symlink.hidden.blurred": Expected("accepted", "DIM 1.89 < 3.00, #912F31 on #002B36: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.broken-symlink.hidden.focused": Expected("accepted", "DIM 1.86 < 3.00, #913032 on #022D38: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.compare.different.blurred": Expected("accepted", "TEXT 3.22 < 4.50, #DB322F on #002B36: role ui.error; best role-valid ratio 3.22 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.different.cursor-blurred": Expected("accepted", "TEXT 3.02 < 4.50, #DB322F on #03303C: role ui.error; best role-valid ratio 3.02 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.different.cursor-focused": Expected("accepted", "TEXT 2.79 < 4.50, #DB322F on #073642: role ui.error; best role-valid ratio 2.79 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.different.focused": Expected("accepted", ("TEXT 3.14 < 4.50, #DB322F on #022D38: role ui.error, ui.foreground; best role-valid ratio 3.14 (DEC-36, DEC-40 rule 3)")),
        "pane.row.compare.left-only.cursor-blurred": Expected("accepted", "TEXT 4.36 < 4.50, #B48900 on #03303C: role ui.warning; best role-valid ratio 4.36 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.left-only.cursor-focused": Expected("accepted", "TEXT 4.03 < 4.50, #B48900 on #073642: role ui.warning; best role-valid ratio 4.03 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.right-only.cursor-blurred": Expected("accepted", "TEXT 4.36 < 4.50, #B48900 on #03303C: role ui.accent; best role-valid ratio 4.45 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.right-only.cursor-focused": Expected("accepted", "TEXT 4.03 < 4.50, #B48900 on #073642: role ui.accent; best role-valid ratio 4.11 (DEC-36, DEC-40 rule 3)"),
        "pane.row.cpp.hidden.blurred": Expected("accepted", "DIM 2.85 < 3.00, #1B7876 on #002B36: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.cpp.hidden.focused": Expected("accepted", "DIM 2.82 < 3.00, #1C7977 on #022D38: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.deb.hidden.blurred": Expected("accepted", "DIM 2.72 < 3.00, #776912 on #002B36: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.deb.hidden.focused": Expected("accepted", "DIM 2.66 < 3.00, #786913 on #022D38: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.default.hidden.blurred": Expected("accepted", "DIM 2.83 < 3.00, #567075 on #002B36: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.default.hidden.focused": Expected("accepted", "DIM 2.77 < 3.00, #577076 on #022D38: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.executable.hidden.blurred": Expected("accepted", "DIM 2.76 < 3.00, #577312 on #002B36: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.executable.hidden.focused": Expected("accepted", "DIM 2.73 < 3.00, #587413 on #022D38: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.pdf.hidden.blurred": Expected("accepted", "DIM 2.72 < 3.00, #776912 on #002B36: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.pdf.hidden.focused": Expected("accepted", "DIM 2.66 < 3.00, #786913 on #022D38: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.python.hidden.blurred": Expected("accepted", "DIM 2.85 < 3.00, #1B7876 on #002B36: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.python.hidden.focused": Expected("accepted", "DIM 2.82 < 3.00, #1C7977 on #022D38: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.text.hidden.blurred": Expected("accepted", "DIM 2.83 < 3.00, #567075 on #002B36: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.text.hidden.focused": Expected("accepted", "DIM 2.77 < 3.00, #577076 on #022D38: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.video.hidden.blurred": Expected("accepted", "DIM 2.76 < 3.00, #577312 on #002B36: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.video.hidden.focused": Expected("accepted", "DIM 2.73 < 3.00, #587413 on #022D38: hidden row drawn dim, kept by DEC-40 rule 1"),
        "popup.message.error": Expected("accepted", "TEXT 3.22 < 4.50, #DB322F on #002B36: role ui.error; best role-valid ratio 3.22 (DEC-36, DEC-40 rule 3)"),
        "terminal.ansi.bright-green": Expected("accepted", "GRAPHIC 2.78 < 3.00, #586E75 on #002B36: ANSI colour fixed by the scheme's published terminal palette (DEC-36)"),
        "toast.title.error": Expected("accepted", "TEXT 3.22 < 4.50, #DB322F on #002B36: role ui.error; best role-valid ratio 3.22 (DEC-36, DEC-40 rule 3)"),
    },
    "solarized-light": {
        "button.error.focus": Expected("accepted", ("TEXT 4.31 < 4.50, #FDF6E3 on #DB322F: role ui.error, ui.foreground, ui.on-fill; best role-valid ratio 4.31 (DEC-36, DEC-40 rule 3)")),
        "button.success.focus.edge": Expected("accepted", "GRAPHIC 2.97 < 3.00, #849900 on #FDF6E3: role ui.success; best role-valid ratio 2.97 (DEC-36, DEC-40 rule 3)"),
        "button.success.hover.edge": Expected(
            "accepted",
            (
                "GRAPHIC 2.34 < 3.00, #9DAB2D on #FDF6E3: role ui.success, ui.foreground, ui.on-fill; best role-valid ratio 2.34; the colour is the derived hover shade "
                "of the role colour (DEC-41 ruling 1) (DEC-36, DEC-40 rule 3)"
            ),
        ),
        "button.warning.focus": Expected(
            "accepted",
            (
                "TEXT 4.29 < 4.50, #FDF6E3 on #CA4B16: role ui.warning, ui.foreground, ui.on-fill; best role-valid ratio 4.29; the key is shared with other pairs: "
                "ui.warning=#B58900 (yellow) passes this pair but creates 4 other findings, e.g. button.warning.focus.edge, button.warning.hover.edge (DEC-36, DEC-40 "
                "rule 3)"
            ),
        ),
        "dialog.error.title": Expected("accepted", "TEXT 4.31 < 4.50, #DB322F on #FDF6E3: role ui.error; best role-valid ratio 4.31 (DEC-36, DEC-40 rule 3)"),
        "dialog.response.title": Expected("accepted", "TEXT 4.31 < 4.50, #DB322F on #FDF6E3: role ui.error; best role-valid ratio 4.31 (DEC-36, DEC-40 rule 3)"),
        "dialog.success.border": Expected("accepted", "GRAPHIC 2.97 < 3.00, #849900 on #FDF6E3: role ui.success; best role-valid ratio 2.97 (DEC-36, DEC-40 rule 3)"),
        "dialog.success.title": Expected("accepted", "TEXT 2.97 < 4.50, #849900 on #FDF6E3: role ui.success; best role-valid ratio 2.97 (DEC-36, DEC-40 rule 3)"),
        "dialog.warning.title": Expected("accepted", "TEXT 4.29 < 4.50, #CA4B16 on #FDF6E3: role ui.warning; best role-valid ratio 4.29 (DEC-36, DEC-40 rule 3)"),
        "editor.token.builtin-type.base": Expected("accepted", ("TEXT 2.97 < 4.50, #B58900 on #FDF6E3: role syntax.builtin-type; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)")),
        "editor.token.builtin-type.cursor-line": Expected("accepted", ("TEXT 2.61 < 4.50, #B58900 on #EEE8D5: role syntax.builtin-type; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)")),
        "editor.token.class.base": Expected("accepted", "TEXT 2.97 < 4.50, #B58900 on #FDF6E3: role syntax.class; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "editor.token.class.cursor-line": Expected("accepted", "TEXT 2.61 < 4.50, #B58900 on #EEE8D5: role syntax.class; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)"),
        "editor.token.constant.base": Expected("accepted", "TEXT 2.92 < 4.50, #2AA198 on #FDF6E3: role syntax.constant; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "editor.token.constant.cursor-line": Expected("accepted", "TEXT 2.57 < 4.50, #2AA198 on #EEE8D5: role syntax.constant; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)"),
        "editor.token.function.base": Expected("accepted", "TEXT 3.41 < 4.50, #268BD2 on #FDF6E3: role syntax.function; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "editor.token.function.cursor-line": Expected("accepted", "TEXT 3.00 < 4.50, #268BD2 on #EEE8D5: role syntax.function; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)"),
        "editor.token.heading.base": Expected("accepted", "TEXT 4.27 < 4.50, #CB4B16 on #FDF6E3: role syntax.heading; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "editor.token.heading.cursor-line": Expected("accepted", "TEXT 3.76 < 4.50, #CB4B16 on #EEE8D5: role syntax.heading; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)"),
        "editor.token.keyword-flow.base": Expected("accepted", ("TEXT 2.97 < 4.50, #859900 on #FDF6E3: role syntax.keyword-flow; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)")),
        "editor.token.keyword-flow.cursor-line": Expected("accepted", ("TEXT 2.61 < 4.50, #859900 on #EEE8D5: role syntax.keyword-flow; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)")),
        "editor.token.keyword.base": Expected("accepted", "TEXT 2.97 < 4.50, #859900 on #FDF6E3: role syntax.keyword; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "editor.token.keyword.cursor-line": Expected("accepted", "TEXT 2.61 < 4.50, #859900 on #EEE8D5: role syntax.keyword; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)"),
        "editor.token.link.base": Expected("accepted", "TEXT 4.05 < 4.50, #6C71C4 on #FDF6E3: role syntax.link; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "editor.token.link.cursor-line": Expected("accepted", "TEXT 3.57 < 4.50, #6C71C4 on #EEE8D5: role syntax.link; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)"),
        "editor.token.number.base": Expected("accepted", "TEXT 2.92 < 4.50, #2AA198 on #FDF6E3: role syntax.number; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "editor.token.number.cursor-line": Expected("accepted", "TEXT 2.57 < 4.50, #2AA198 on #EEE8D5: role syntax.number; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)"),
        "editor.token.operator.base": Expected("accepted", "TEXT 2.97 < 4.50, #859900 on #FDF6E3: role syntax.operator; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "editor.token.operator.cursor-line": Expected("accepted", "TEXT 2.61 < 4.50, #859900 on #EEE8D5: role syntax.operator; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)"),
        "editor.token.property.base": Expected("accepted", "TEXT 3.41 < 4.50, #268BD2 on #FDF6E3: role syntax.property; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "editor.token.property.cursor-line": Expected("accepted", "TEXT 3.00 < 4.50, #268BD2 on #EEE8D5: role syntax.property; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)"),
        "editor.token.string.base": Expected("accepted", "TEXT 2.92 < 4.50, #2AA198 on #FDF6E3: role syntax.string; best role-valid ratio 2.92 (DEC-36, DEC-40 rule 3)"),
        "editor.token.string.cursor-line": Expected("accepted", "TEXT 2.57 < 4.50, #2AA198 on #EEE8D5: role syntax.string; best role-valid ratio 2.57 (DEC-36, DEC-40 rule 3)"),
        "editor.token.tag.base": Expected("accepted", "TEXT 3.41 < 4.50, #268BD2 on #FDF6E3: role syntax.tag; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "editor.token.tag.cursor-line": Expected("accepted", "TEXT 3.00 < 4.50, #268BD2 on #EEE8D5: role syntax.tag; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)"),
        "editor.token.type.base": Expected("accepted", "TEXT 2.97 < 4.50, #B58900 on #FDF6E3: role syntax.type; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "editor.token.type.cursor-line": Expected("accepted", "TEXT 2.61 < 4.50, #B58900 on #EEE8D5: role syntax.type; best role-valid ratio 3.77 (DEC-36, DEC-40 rule 3)"),
        "hintbar.chord": Expected("accepted", "TEXT 4.29 < 4.50, #CA4B16 on #FDF6E3: role ui.warning; best role-valid ratio 4.29 (DEC-36, DEC-40 rule 3)"),
        "jobs.row.completed.bar-complete": Expected("accepted", "GRAPHIC 2.82 < 3.00, #849900 on #F6F1D7: role ui.success; best role-valid ratio 2.82 (DEC-36, DEC-40 rule 3)"),
        "jobs.row.completed.skipped": Expected("accepted", ("TEXT 4.08 < 4.50, #CA4B16 on #F6F1D7: role ui.warning, ui.success; best role-valid ratio 4.08 (DEC-36, DEC-40 rule 3)")),
        "jobs.row.failed.error": Expected("accepted", "TEXT 4.01 < 4.50, #DB322F on #FBECDA: role ui.error; best role-valid ratio 4.01 (DEC-36, DEC-40 rule 3)"),
        "pane.border.sync": Expected("accepted", "GRAPHIC 2.97 < 3.00, #849900 on #FDF6E3: role ui.success; best role-valid ratio 2.97 (DEC-36, DEC-40 rule 3)"),
        "pane.row.archive.blurred": Expected("accepted", ("TEXT 4.27 < 4.50, #CB4B16 on #FDF6E3: role filetype.archive; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)")),
        "pane.row.archive.focused": Expected("accepted", ("TEXT 4.11 < 4.50, #CB4B16 on #F8F2DF: role filetype.archive, ui.foreground; best role-valid ratio 4.15 (DEC-36, DEC-40 rule 3)")),
        "pane.row.archive.hidden.blurred": Expected("accepted", "DIM 2.57 < 3.00, #DC855B on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.archive.hidden.focused": Expected("accepted", "DIM 2.54 < 3.00, #DA835A on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.audio.blurred": Expected("accepted", "TEXT 2.92 < 4.50, #2AA198 on #FDF6E3: role filetype.audio; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "pane.row.audio.focused": Expected("accepted", ("TEXT 2.82 < 4.50, #2AA198 on #F8F2DF: role filetype.audio, ui.foreground; best role-valid ratio 4.13 (DEC-36, DEC-40 rule 3)")),
        "pane.row.audio.hidden.blurred": Expected("accepted", "DIM 2.02 < 3.00, #71BDB1 on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.audio.hidden.focused": Expected("accepted", "DIM 1.97 < 3.00, #70BCB0 on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.broken-symlink.blurred": Expected("accepted", ("TEXT 4.28 < 4.50, #DC322F on #FDF6E3: role filetype.broken-symlink; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)")),
        "pane.row.broken-symlink.focused": Expected(
            "accepted", ("TEXT 4.13 < 4.50, #DC322F on #F8F2DF: role filetype.broken-symlink, ui.foreground; best role-valid ratio 4.17 (DEC-36, DEC-40 rule 3)")
        ),
        "pane.row.broken-symlink.hidden.blurred": Expected("accepted", "DIM 2.73 < 3.00, #E7746C on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.broken-symlink.hidden.focused": Expected("accepted", "DIM 2.68 < 3.00, #E5736A on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.compare.different.blurred": Expected("accepted", "TEXT 4.31 < 4.50, #DB322F on #FDF6E3: role ui.error; best role-valid ratio 4.31 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.different.cursor-blurred": Expected("accepted", "TEXT 4.04 < 4.50, #DB322F on #F5EFDC: role ui.error; best role-valid ratio 4.04 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.different.cursor-focused": Expected("accepted", "TEXT 3.80 < 4.50, #DB322F on #EEE8D5: role ui.error; best role-valid ratio 3.80 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.different.focused": Expected("accepted", ("TEXT 4.15 < 4.50, #DB322F on #F8F2DF: role ui.error, ui.foreground; best role-valid ratio 4.19 (DEC-36, DEC-40 rule 3)")),
        "pane.row.compare.left-only.blurred": Expected("accepted", "TEXT 4.29 < 4.50, #CA4B16 on #FDF6E3: role ui.warning; best role-valid ratio 4.29 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.left-only.cursor-blurred": Expected("accepted", "TEXT 4.03 < 4.50, #CA4B16 on #F5EFDC: role ui.warning; best role-valid ratio 4.03 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.left-only.cursor-focused": Expected("accepted", "TEXT 3.78 < 4.50, #CA4B16 on #EEE8D5: role ui.warning; best role-valid ratio 3.78 (DEC-36, DEC-40 rule 3)"),
        "pane.row.compare.left-only.focused": Expected("accepted", ("TEXT 4.14 < 4.50, #CA4B16 on #F8F2DF: role ui.warning, ui.foreground; best role-valid ratio 4.18 (DEC-36, DEC-40 rule 3)")),
        "pane.row.compare.right-only.cursor-focused": Expected("accepted", "TEXT 4.39 < 4.50, #586E75 on #EEE8D5: role ui.accent; best role-valid ratio 4.39 (DEC-36, DEC-40 rule 3)"),
        "pane.row.cpp.blurred": Expected("accepted", "TEXT 3.41 < 4.50, #268BD2 on #FDF6E3: role filetype.cpp; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "pane.row.cpp.focused": Expected("accepted", ("TEXT 3.28 < 4.50, #268BD2 on #F8F2DF: role filetype.cpp, ui.foreground; best role-valid ratio 4.13 (DEC-36, DEC-40 rule 3)")),
        "pane.row.cpp.hidden.blurred": Expected("accepted", "DIM 2.21 < 3.00, #6FAFD7 on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.cpp.hidden.focused": Expected("accepted", "DIM 2.16 < 3.00, #6DAED6 on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.deb.blurred": Expected("accepted", "TEXT 2.97 < 4.50, #B58900 on #FDF6E3: role filetype.deb; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "pane.row.deb.focused": Expected("accepted", ("TEXT 2.86 < 4.50, #B58900 on #F8F2DF: role filetype.deb, ui.foreground; best role-valid ratio 4.13 (DEC-36, DEC-40 rule 3)")),
        "pane.row.deb.hidden.blurred": Expected("accepted", "DIM 1.99 < 3.00, #CDAE4D on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.deb.hidden.focused": Expected("accepted", "DIM 1.96 < 3.00, #CBAC4B on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.default.hidden.blurred": Expected("accepted", "DIM 2.62 < 3.00, #909C9A on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.default.hidden.focused": Expected("accepted", "DIM 2.59 < 3.00, #8E9A99 on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.executable.blurred": Expected("accepted", ("TEXT 2.97 < 4.50, #859900 on #FDF6E3: role filetype.executable; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)")),
        "pane.row.executable.focused": Expected("accepted", ("TEXT 2.86 < 4.50, #859900 on #F8F2DF: role filetype.executable, ui.foreground; best role-valid ratio 4.13 (DEC-36, DEC-40 rule 3)")),
        "pane.row.executable.hidden.blurred": Expected("accepted", "DIM 1.99 < 3.00, #ADB84D on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.executable.hidden.focused": Expected("accepted", "DIM 1.94 < 3.00, #ACB74B on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.image.blurred": Expected("accepted", "TEXT 4.05 < 4.50, #6C71C4 on #FDF6E3: role filetype.image; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "pane.row.image.focused": Expected("accepted", ("TEXT 3.91 < 4.50, #6C71C4 on #F8F2DF: role filetype.image, ui.foreground; best role-valid ratio 4.13 (DEC-36, DEC-40 rule 3)")),
        "pane.row.image.hidden.blurred": Expected("accepted", "DIM 2.36 < 3.00, #9D9ECE on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.image.hidden.focused": Expected("accepted", "DIM 2.33 < 3.00, #9B9CCD on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.model.blurred": Expected("accepted", ("TEXT 4.05 < 4.50, #6C71C4 on #FDF6E3: role colours fixed by the scheme (grounds); best role-valid ratio 4.05 (DEC-36, DEC-40 rule 3)")),
        "pane.row.model.focused": Expected("accepted", "TEXT 3.91 < 4.50, #6C71C4 on #F8F2DF: role ui.foreground; best role-valid ratio 3.94 (DEC-36, DEC-40 rule 3)"),
        "pane.row.model.hidden.blurred": Expected("accepted", "DIM 2.36 < 3.00, #9D9ECE on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.model.hidden.focused": Expected("accepted", "DIM 2.33 < 3.00, #9B9CCD on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.pdf.blurred": Expected("accepted", "TEXT 4.28 < 4.50, #DC322F on #FDF6E3: role filetype.pdf; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "pane.row.pdf.focused": Expected("accepted", ("TEXT 4.13 < 4.50, #DC322F on #F8F2DF: role filetype.pdf, ui.foreground; best role-valid ratio 4.17 (DEC-36, DEC-40 rule 3)")),
        "pane.row.pdf.hidden.blurred": Expected("accepted", "DIM 2.73 < 3.00, #E7746C on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.pdf.hidden.focused": Expected("accepted", "DIM 2.68 < 3.00, #E5736A on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.python.blurred": Expected("accepted", "TEXT 2.97 < 4.50, #859900 on #FDF6E3: role filetype.python; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "pane.row.python.focused": Expected("accepted", ("TEXT 2.86 < 4.50, #859900 on #F8F2DF: role filetype.python, ui.foreground; best role-valid ratio 4.13 (DEC-36, DEC-40 rule 3)")),
        "pane.row.python.hidden.blurred": Expected("accepted", "DIM 1.99 < 3.00, #ADB84D on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.python.hidden.focused": Expected("accepted", "DIM 1.94 < 3.00, #ACB74B on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.text.hidden.blurred": Expected("accepted", "DIM 2.62 < 3.00, #909C9A on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.text.hidden.focused": Expected("accepted", "DIM 2.59 < 3.00, #8E9A99 on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.video.blurred": Expected("accepted", "TEXT 4.21 < 4.50, #D33682 on #FDF6E3: role filetype.video; best role-valid ratio 4.28 (DEC-36, DEC-40 rule 3)"),
        "pane.row.video.focused": Expected("accepted", ("TEXT 4.06 < 4.50, #D33682 on #F8F2DF: role filetype.video, ui.foreground; best role-valid ratio 4.13 (DEC-36, DEC-40 rule 3)")),
        "pane.row.video.hidden.blurred": Expected("accepted", "DIM 2.64 < 3.00, #E177A2 on #FDF6E3: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.row.video.hidden.focused": Expected("accepted", "DIM 2.60 < 3.00, #DF75A1 on #F8F2DF: hidden row drawn dim, kept by DEC-40 rule 1"),
        "pane.title.sync": Expected("accepted", "TEXT 2.97 < 4.50, #849900 on #FDF6E3: role ui.success; best role-valid ratio 2.97 (DEC-36, DEC-40 rule 3)"),
        "pane.title.sync-focused": Expected("accepted", ("TEXT 4.03 < 4.50, #658010 on #F8F2DF: role ui.success, ui.foreground; best role-valid ratio 4.16 (DEC-36, DEC-40 rule 3)")),
        "popup.message.error": Expected("accepted", "TEXT 4.31 < 4.50, #DB322F on #FDF6E3: role ui.error; best role-valid ratio 4.31 (DEC-36, DEC-40 rule 3)"),
        "terminal.ansi.bright-green": Expected("accepted", "GRAPHIC 2.47 < 3.00, #93A1A1 on #FDF6E3: ANSI colour fixed by the scheme's published terminal palette (DEC-36)"),
        "terminal.ansi.bright-yellow": Expected("accepted", "GRAPHIC 2.93 < 3.00, #839496 on #FDF6E3: ANSI colour fixed by the scheme's published terminal palette (DEC-36)"),
        "terminal.ansi.cyan": Expected("accepted", "GRAPHIC 2.92 < 3.00, #2AA198 on #FDF6E3: ANSI colour fixed by the scheme's published terminal palette (DEC-36)"),
        "terminal.ansi.green": Expected("accepted", "GRAPHIC 2.97 < 3.00, #859900 on #FDF6E3: ANSI colour fixed by the scheme's published terminal palette (DEC-36)"),
        "terminal.ansi.yellow": Expected("accepted", "GRAPHIC 2.97 < 3.00, #B58900 on #FDF6E3: ANSI colour fixed by the scheme's published terminal palette (DEC-36)"),
        "toast.edge.information": Expected("accepted", "GRAPHIC 2.97 < 3.00, #849900 on #FDF6E3: role ui.success; best role-valid ratio 2.97 (DEC-36, DEC-40 rule 3)"),
        "toast.title.error": Expected("accepted", "TEXT 4.31 < 4.50, #DB322F on #FDF6E3: role ui.error; best role-valid ratio 4.31 (DEC-36, DEC-40 rule 3)"),
        "toast.title.information": Expected("accepted", "TEXT 2.97 < 4.50, #849900 on #FDF6E3: role ui.success; best role-valid ratio 2.97 (DEC-36, DEC-40 rule 3)"),
        "toast.title.warning": Expected("accepted", "TEXT 4.29 < 4.50, #CA4B16 on #FDF6E3: role ui.warning; best role-valid ratio 4.29 (DEC-36, DEC-40 rule 3)"),
    },
}
