"""The one place where the application guesses a MIME type from a file name."""

from __future__ import annotations

import mimetypes

# The guess follows the MIME database of the host. Newer databases (Ubuntu 26.04) register these scripts as
# ``application/...``, older ones as ``text/...``. They are text files, and the ``text/.*`` rules of the filetype
# config, also in config files written earlier, must keep matching them.
_TEXT_SCRIPT_TYPES = {
    "application/x-csh": "text/x-csh",
    "application/x-sh": "text/x-sh",
    "application/x-tcl": "text/x-tcl",
}


def guess_mimetype(name: str) -> str | None:
    """Return the MIME type guessed from *name* (a file name or path), or ``None`` if unknown."""
    mimetype = mimetypes.guess_type(name)[0]
    if mimetype is None:
        return None
    return _TEXT_SCRIPT_TYPES.get(mimetype, mimetype)
