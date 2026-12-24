"""Nova dark SVG hashes.

The SHA-256 of each Nova dark view rendered at the fixed root ``/tmp/nova-theme-identity`` on the merge ``b176d08``
(the look of ``732fa39``). They change only by an explicit decision of the story owner; a failing identity test is a
stop, never a reason to regenerate them.

``menu-input`` was re-pinned once, when the focused dialog field was restored to the base look: the earlier value had
been taken with the bright inner frame of a focused dialog field, which ``732fa39`` does not draw (it draws Textual's
``tall`` border). Only the three rows of the focused input differ; the other cells are unchanged.
"""

NOVA_DARK_SVG_SHA256: dict[str, str] = {
    "dialog": "e1435cf7bf671361f3db668d929a6c89474ac1b952ac19a82273b518805caca4",
    "editor": "82fecbe9757f9a60f072ede697eee385407af6d2c6543273e583a81ed30282cd",
    "main": "716033890667f671729b41d95b123c99a5c520b5456f7295cdda4342e9ed4cbd",
    "menu-highlight": "de545f79eb9b9a8b20af930986021671aefe8ff68cb844a0db5c431af059b74e",
    "menu-input": "b70e0ba0d11bbbd8156eaa2ef7d714e6ac0081353fc47b45bfd0b50f2ab2b2b8",
    "menu": "977f61dcb8e0132e86d599af0ba4050a042bdd5e3f69bbf63e06d702a79c6048",
    "terminal": "b130339b379a9fdbd08d31f9cdbae12a2698e2da443a5b5669a05a41bdf691c2",
}
