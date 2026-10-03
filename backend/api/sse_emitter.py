import asyncio
import json
from typing import AsyncGenerator, Optional


class SSEEmitter:
    """Helper wrapping asyncio.Queue for Server-Sent Events (SSE)."""

    def __init__(self, loop: Optional[asyncio.AbstractEventLoop] = None) -> None:
        try:
            self.loop = loop or asyncio.get_running_loop()
        except RuntimeError:
            self.loop = None
        self.queue: asyncio.Queue = asyncio.Queue()
        self.history: list[dict] = []
        self.is_complete: bool = False

    def emit(self, event: dict) -> None:
        """Put event on queue and history synchronously from pipeline thread."""
        self.history.append(event)
        if event.get("event") in ("complete", "error"):
            self.is_complete = True
        if self.loop and self.loop.is_running():
            self.loop.call_soon_threadsafe(self.queue.put_nowait, event)
        else:
            self.queue.put_nowait(event)

    async def stream(self) -> AsyncGenerator[str, None]:
        """Async generator yielding SSE formatted strings."""
        if self.is_complete:
            for event in self.history:
                yield f"data: {json.dumps(event)}\n\n"
            return
        while True:
            event = await self.queue.get()
            yield f"data: {json.dumps(event)}\n\n"
            if event.get("event") in ("complete", "error"):
                break
