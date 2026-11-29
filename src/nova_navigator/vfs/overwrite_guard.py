"""Guards that keep an existing destination entry when a write or replacement fails."""


class RestoreError(OSError):
    """Raised when a failed replacement could not put the old entry back.

    The message names the place where the old entry still is.
    """
