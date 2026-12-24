"""A queue that tells a test when its consumer has finished everything that was put into it."""

from __future__ import annotations

import asyncio
from typing import override

from tests.terminal.test_terminal_has_input import _wait_until


class IdleQueue[T](asyncio.Queue[T]):
    """An ``asyncio.Queue`` with one consumer, such as ``Terminal.recv``."""

    def __init__(self) -> None:
        super().__init__()
        self._waiting = False

    @property
    def idle(self) -> bool:
        """Whether the queue is empty and the consumer is back waiting for the next item."""
        return self._waiting and self.empty()

    @override
    async def get(self) -> T:
        self._waiting = True
        try:
            return await super().get()
        finally:
            self._waiting = False


async def wait_idle(*queues: IdleQueue[list[object]]) -> None:
    """Wait until all *queues* are idle; the time limit only ends a test that hangs."""
    await asyncio.sleep(0)  # runs the tasks that are ready, which may schedule a put
    while True:
        await _wait_until(lambda: all(queue.idle for queue in queues), "the queued messages", seconds=60)
        await asyncio.sleep(0)  # runs the pending ``call_soon_threadsafe`` puts
        if all(queue.idle for queue in queues):
            return
