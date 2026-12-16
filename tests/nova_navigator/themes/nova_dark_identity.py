"""Nova dark SVG hashes (DEC-58, DEC-65 R5).

The SHA-256 of each Nova dark view rendered at the fixed root ``/tmp/nova-theme-identity`` on ACT14's
merge ``b176d08`` (the look of ``732fa39``). They change only by a Story Lead decision; a failing identity test
is a stop, never a reason to regenerate them.
"""

NOVA_DARK_SVG_SHA256: dict[str, str] = {
    "dialog": "e1435cf7bf671361f3db668d929a6c89474ac1b952ac19a82273b518805caca4",
    "editor": "82fecbe9757f9a60f072ede697eee385407af6d2c6543273e583a81ed30282cd",
    "main": "716033890667f671729b41d95b123c99a5c520b5456f7295cdda4342e9ed4cbd",
    "menu-highlight": "de545f79eb9b9a8b20af930986021671aefe8ff68cb844a0db5c431af059b74e",
    "menu-input": "a414e9cfb79e6835569902b6a31ba65329f0a86c2e0bd4fdfe958d2eb2579d17",
    "menu": "977f61dcb8e0132e86d599af0ba4050a042bdd5e3f69bbf63e06d702a79c6048",
    "terminal": "b130339b379a9fdbd08d31f9cdbae12a2698e2da443a5b5669a05a41bdf691c2",
}
