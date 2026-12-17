"""Colour-bearing CSS rules that no contrast pair models, each with the reason (fnmatch patterns over rule ids)."""

from __future__ import annotations

_TEXT_AREA_FALLBACK = "fallback rules superseded by the TextAreaTheme built from syntax-* variables (nova_widgets/theme/build.py:71-91)"

IGNORED: dict[str, str] = {
    "*SideBarButton*|*hover|background|$accent": "the hovered fill is the state pair state.sidebar.hover; the icon is an emoji glyph whose colour comes from the font, so no text pair applies",
    "*|border*|none": "no edge is drawn",
    "*|NovaTextArea.-textual-compact|border|none !important": "no edge is drawn",
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea .text-area--cursor-gutter|background|$boost": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea .text-area--cursor-gutter|color|$foreground 60%": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea .text-area--cursor-line|background|$boost": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea .text-area--gutter|color|$foreground 40%": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea .text-area--matching-bracket|background|$foreground 30%": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea .text-area--selection|background|$input-selection-background": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea .text-area--selection|color|$input-selection-foreground": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea:ansi .text-area--cursor|background|$input-cursor-background": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea:ansi .text-area--cursor|color|$input-cursor-foreground": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea:ansi .text-area--selection|background|transparent": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea:dark .text-area--cursor|background|$input-cursor-background": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea:dark .text-area--cursor|color|$input-cursor-foreground": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea:dark.-read-only .text-area--cursor|background|$warning-darken-1": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea:light .text-area--cursor|background|$foreground 70%": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea:light .text-area--cursor|color|$text 90%": _TEXT_AREA_FALLBACK,
    "nova_editor/widget/_text_area.py:NovaTextArea|NovaTextArea:light.-read-only .text-area--cursor|background|$warning-darken-1": _TEXT_AREA_FALLBACK,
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
    "*|Separator|color|$foreground 70%": "decorative, carries no information",
    "*|CopyMoveFilesDialog Rule.-separator|color|$on-dialog 30%": "decorative, carries no information",
    "*|JobListView .job-list--separator|color|$popup-lighten-2": "decorative, carries no information",
    "*|PopupWidget|background|$panel": "fallback of PopupWidget's own CSS for hosts without the popup roles; the Nova stylesheet rule (popup.body) replaces it",
    "*|PopupWidget|color|$foreground": "fallback of PopupWidget's own CSS for hosts without the popup roles; the Nova stylesheet rule (popup.body) replaces it",
    "*|PopupWidget|border|solid $foreground": "fallback of PopupWidget's own CSS for hosts without the popup roles; the Nova stylesheet rule (popup.border) replaces it",
    "*|JobListView .job-list--bar-muted|color|$primary 20%": "decorative, carries no information (progress track fill)",
}
