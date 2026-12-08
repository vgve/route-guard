"""Per-process, opt-in demo fault injection. There is no HTTP control endpoint."""

from knowledge_platform.tickets import TransientSourceError


class DemoFaultHandler:
    def __init__(self, delegate, failures: int):
        if failures not in (1, 2):
            raise ValueError("demo_failures_must_be_one_or_two")
        self.delegate = delegate
        self.remaining = failures

    async def execute(self, query, principal):
        if self.remaining:
            self.remaining -= 1
            raise TransientSourceError()
        return await self.delegate.execute(query, principal)
