"""Request-local progress sink; never put callbacks or drafts in workflow state."""

from collections.abc import Awaitable, Callable
from contextvars import ContextVar

event_sink: ContextVar[Callable[[str, dict], Awaitable[None]] | None] = ContextVar(
    "event_sink", default=None,
)


async def emit(event: str, data: dict):
    sink = event_sink.get()
    if sink is not None:
        await sink(event, data)
