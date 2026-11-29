"""Colour-bearing CSS rules that no contrast pair models, each with the reason (fnmatch patterns over rule ids)."""

from __future__ import annotations

IGNORED: dict[str, str] = {
    "*|border*|none": "no edge is drawn",
    "*|NovaTextArea.-textual-compact|border|none !important": "no edge is drawn",
    "nn.tcss|QuitScreen|*": "dead selector, removed in ACT11",
    "nn.tcss|#dialog*": "dead selector, removed in ACT11",
    "nn.tcss|DirectoryBrowser:focus .cursor|color|$block-cursor-foreground": "always overridden by the row's file-type colour (directory_browser.py:950,1051-1052)",
    "nova_editor/widget/_text_area.py:NovaTextArea|*text-area--*|*": "fallback rules superseded by the TextAreaTheme built from syntax-* variables (nova_widgets/theme/build.py:71-91)",
    "*|NovaTextArea|background|$surface": "fallback superseded by the TextAreaTheme built from syntax-* variables (nova_widgets/theme/build.py:71-91)",
    "*|NovaTextArea|color|$foreground": "fallback superseded by the TextAreaTheme built from syntax-* variables (nova_widgets/theme/build.py:71-91)",
    "nova_widgets/menu/_menu.py:MenuScreen|*|background|$background 0%": "transparent scrim, no content on it",
    "*|Checkbox|background|transparent": "transparent, the parent background shows through",
    "*|Checkbox|border|inner transparent": "transparent, no edge is drawn",
    "*|EditBookmarksDialog .form_label|border|inner transparent": "transparent, no edge is drawn",
    "*|EditRemotesDialog .form_label-main|border|inner transparent": "transparent, no edge is drawn",
    "*|EditRemotesDialog .form_label|border|inner transparent": "transparent, no edge is drawn",
    "*|BookmarksDialog Tree|background|transparent": "transparent, the dialog background shows through",
    "*|HexView:ansi .hex-view--selection|background|transparent": "transparent, the hex view background shows through",
    "*|Separator|color|$text-disabled": "decorative, carries no information",
    "*|CopyMoveFilesDialog Rule.-separator|color|$foreground 30%": "decorative, carries no information",
    "*|JobListView .job-list--separator|color|$panel-lighten-2": "decorative, carries no information",
    "*|JobListView .job-list--bar-muted|color|$primary 20%": "decorative, carries no information (progress track fill)",
}
