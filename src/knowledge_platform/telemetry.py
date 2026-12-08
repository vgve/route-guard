"""Local-only, allowlisted observability. No automatic HTTP/DB instrumentation."""

import inspect
import time
from functools import wraps

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest

from knowledge_platform.security import ROUTES


class Telemetry:
    def __init__(self, export: bool = False):
        self.provider = TracerProvider(
            resource=Resource({"service.name": "secure-router"}), sampler=ALWAYS_ON
        )
        if export:
            import requests
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            session = requests.Session()
            session.trust_env = False
            self.provider.add_span_processor(BatchSpanProcessor(
                OTLPSpanExporter(
                    endpoint="http://127.0.0.1:4318/v1/traces", timeout=2,
                    headers={"x-project": "secure-router"}, session=session,
                )
            ))
        self.tracer = self.provider.get_tracer("knowledge_platform")
        self.registry = CollectorRegistry()
        self.requests = Counter("router_requests", "Completed queries", ["route", "outcome"], registry=self.registry)
        self.latency = Histogram(
            "router_request_seconds", "Query duration", ["route"],
            buckets=(.025, .05, .1, .25, .5, 1, 2, 4, 8, 16), registry=self.registry,
        )
        self.nodes = Histogram(
            "router_node_seconds", "Workflow stage duration", ["node"],
            buckets=(.005, .01, .025, .05, .1, .25, .5, 1, 2, 4), registry=self.registry,
        )
        self.retries = Counter("router_retries", "Retry transitions", ["route"], registry=self.registry)
        self.handlers = Histogram(
            "router_handler_seconds", "Handler attempt duration", ["route"],
            buckets=(.005, .01, .025, .05, .1, .25, .5, 1, 2, 4), registry=self.registry,
        )

    def close(self):
        self.provider.shutdown()

    def render(self) -> bytes:
        return generate_latest(self.registry)

    def span(self, name):
        # Exception messages may contain raw input, credentials or source content.
        return self.tracer.start_as_current_span(
            name, record_exception=False, set_status_on_exception=False
        )

    @staticmethod
    def trace_id():
        return f"{trace.get_current_span().get_span_context().trace_id:032x}"

    def finish(self, result, duration):
        route = result.get("route")
        route = route if route in ROUTES else "none"
        outcome = result["status"]
        self.requests.labels(route, outcome).inc()
        self.latency.labels(route).observe(duration)
        trace.get_current_span().set_attribute("route", route)
        trace.get_current_span().set_attribute("outcome", outcome)

    def wrap(self, name, function):
        def annotate(state, result):
            span = trace.get_current_span()
            span.set_attribute("outcome", result.get("outcome", name))
            if name == "execute_handler":
                span.set_attribute("attempt", result["attempts"])
                span.set_attribute("route", state["route"])
            if name == "bounded_retry":
                self.retries.labels(state["route"]).inc()

        if inspect.iscoroutinefunction(function):
            @wraps(function)
            async def asynchronous(state):
                started = time.perf_counter()
                try:
                    with self.span(name):
                        result = await function(state)
                        annotate(state, result)
                        return result
                finally:
                    elapsed = time.perf_counter() - started
                    self.nodes.labels(name).observe(elapsed)
                    if name == "execute_handler":
                        self.handlers.labels(state["route"]).observe(elapsed)
            return asynchronous

        @wraps(function)
        def synchronous(state):
            started = time.perf_counter()
            try:
                with self.span(name):
                    result = function(state)
                    annotate(state, result)
                    return result
            finally:
                self.nodes.labels(name).observe(time.perf_counter() - started)
        return synchronous
