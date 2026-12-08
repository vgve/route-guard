import asyncio
import unittest

from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from knowledge_platform.faults import DemoFaultHandler
from knowledge_platform.telemetry import Telemetry
from knowledge_platform.tickets import TransientSourceError


class TelemetryTests(unittest.TestCase):
    def test_no_query_or_exception_content_in_span(self):
        telemetry = Telemetry()
        exporter = InMemorySpanExporter()
        telemetry.provider.add_span_processor(SimpleSpanProcessor(exporter))

        def fail(state):
            raise RuntimeError("PRIVATE_EXCEPTION_SENTINEL")

        with self.assertRaises(RuntimeError), telemetry.span("query"):
            telemetry.wrap("classify", fail)({"query": "PRIVATE_QUERY_SENTINEL"})
        spans = exporter.get_finished_spans()
        self.assertEqual(len(spans), 2)
        serialized = str([(span.name, span.attributes, span.events) for span in spans])
        self.assertNotIn("PRIVATE", serialized)
        telemetry.close()

    def test_demo_fault_budget(self):
        class Delegate:
            async def execute(self, query, principal):
                return {"status": "ok"}

        async def run():
            handler = DemoFaultHandler(Delegate(), 1)
            with self.assertRaises(TransientSourceError):
                await handler.execute("query", None)
            self.assertEqual(await handler.execute("query", None), {"status": "ok"})
        asyncio.run(run())
