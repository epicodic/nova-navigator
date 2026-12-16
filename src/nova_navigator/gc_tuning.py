"""Cyclic garbage-collector configuration applied once at application start-up."""

import gc


def configure_gc() -> None:
    """Freeze the start-up object graph so gen-2 collections stay short.

    Gen-2 collections scan every tracked object; with the start-up heap (~100k objects) each
    pass took 15-20 ms and caused the terminal's event-loop lag tail. Collecting first keeps
    start-up garbage out of the permanent generation. Tuned on Python 3.12.13; re-check the
    lag tail (gen-2 pause length) after a Python upgrade.
    """
    gc.collect()
    gc.freeze()
