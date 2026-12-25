"""Nova dark SVG hashes.

The SHA-256 of each Nova dark view rendered at the fixed root ``/tmp/nova-theme-identity`` on the merge ``b176d08``
(the look of ``732fa39``). They change only by an explicit decision of the story owner; a failing identity test is a
stop, never a reason to regenerate them.

``menu-input`` was re-pinned once, when the focused dialog field was restored to the base look: the earlier value had
been taken with the bright inner frame of a focused dialog field, which ``732fa39`` does not draw (it draws Textual's
``tall`` border). Only the three rows of the focused input differ; the other cells are unchanged.

``main``, ``menu``, ``menu-highlight``, ``menu-input`` and ``terminal`` were re-pinned when the story owner accepted
(2026-12-24) the look with ``F1 Help`` and ``F3 View`` in the footer and ``Help`` in the gear menu; at 120 columns
``Ctrl+B Bookmarks`` no longer fits. Only the footer row and the rows of the gear menu differ.
"""

NOVA_DARK_SVG_SHA256: dict[str, str] = {
    "dialog": "e1435cf7bf671361f3db668d929a6c89474ac1b952ac19a82273b518805caca4",
    "editor": "82fecbe9757f9a60f072ede697eee385407af6d2c6543273e583a81ed30282cd",
    "main": "96bd82ab6f8cc16a3ceff10e16df9ea71359f5f4f37537aac1b613a129df0b77",
    "menu-highlight": "c61cf29c53a9944ebe60c09942f05c573292f0005ebf3a42828afe336a94a008",
    "menu-input": "7b7bb951ba86867dd81ec1f323b72dd424f8865f40bb7b5feca8101bd7342177",
    "menu": "e0f3989bd480b795df50abe827a7e4a97a40d4ccfc4946dac5d3a3274b853397",
    "terminal": "14008b4a84ed1d372956539c408d821a34fe67ea40b56c35db4180b78136720e",
}
