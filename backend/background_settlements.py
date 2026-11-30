"""Drain committed gameplay work before closing its database, log or launcher lock."""
import asyncio


class BackgroundSettlements:
    def __init__(self, handler):
        self.loop = asyncio.get_running_loop()
        self.handler = handler
        self.tasks = set()
        self.accepting = True

    def submit(self, event):
        # Frida delivers events from a different thread. Keep task-set mutations
        # on the asyncio loop, including completion and shutdown.
        self.loop.call_soon_threadsafe(self._schedule, event)

    def _schedule(self, event):
        if not self.accepting:
            return
        task = self.loop.create_task(self.handler(event))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def drain(self):
        self.accepting = False
        if self.tasks:
            # Cancelling to_thread does not stop the underlying SQL write.
            # Wait for actual completion before releasing the per-save lock.
            await asyncio.gather(*tuple(self.tasks), return_exceptions=True)
