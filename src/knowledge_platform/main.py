"""Loopback API. Full runtime is opt-in until dependencies/model are prepared."""

import asyncio
import json
import logging
import os
import secrets
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Literal

import anyio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from knowledge_platform.security import IdentityService
from knowledge_platform.streaming import event_sink
from knowledge_platform.telemetry import Telemetry

logger = logging.getLogger("knowledge_platform")


@asynccontextmanager
async def lifespan(app):
    app.state.workflow = None
    app.state.identity = None
    app.state.login_attempts = []
    app.state.query_lock = asyncio.Lock()
    app.state.telemetry = Telemetry(export=os.getenv("ENABLE_TELEMETRY") == "1")
    app.state.demo_mode = os.getenv("DEMO_MODE") == "1"
    app.state.generation_enabled = os.getenv("ENABLE_GENERATION") == "1"
    handlers_to_close = []
    if os.getenv("ENABLE_ROUTER") == "1":
        # LangGraph must never inherit optional cloud tracing from the shell.
        os.environ["LANGSMITH_TRACING"] = "false"
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        from knowledge_platform.routing import EmbeddingRouter
        from knowledge_platform.tickets import TicketHandler
        from knowledge_platform.workflow import build_workflow

        identity = IdentityService({
            "operator": os.environ["OPERATOR_PASSWORD"],
            "engineer": os.environ["ENGINEER_PASSWORD"],
        })
        router = EmbeddingRouter(
            os.environ["MODEL_PATH"],
            float(os.environ["ROUTING_THRESHOLD"]),
            float(os.environ["ROUTING_MARGIN"]),
        )
        app.state.identity = identity
        handlers = {"ticket_status": TicketHandler(os.environ["DATABASE_URL"])}
        if os.getenv("ALL_SOURCES") == "1":
            from knowledge_platform.retrieval import InstructionHandler, RegulationsHandler

            vector = InstructionHandler(router, "http://127.0.0.1:6333", os.environ["QDRANT_API_KEY"])
            graph = RegulationsHandler("bolt://127.0.0.1:7687", os.environ["NEO4J_PASSWORD"])
            handlers.update(instruction_search=vector, equipment_regulations=graph)
            handlers_to_close.extend([vector, graph])
        fault_count = int(os.getenv("DEMO_FAIL_COUNT", "0"))
        if fault_count:
            if not app.state.demo_mode:
                raise ValueError("fault_injection_requires_demo_mode")
            from knowledge_platform.faults import DemoFaultHandler

            route = os.getenv("DEMO_FAIL_ROUTE", "ticket_status")
            if route not in handlers:
                raise ValueError("invalid_demo_route")
            handlers[route] = DemoFaultHandler(handlers[route], fault_count)
        generator = None
        if app.state.generation_enabled:
            from knowledge_platform.generation import LocalAnswerGenerator

            generator = LocalAnswerGenerator()
            handlers_to_close.append(generator)
        app.state.workflow = build_workflow(
            identity, router, handlers, app.state.telemetry, generator=generator,
        )
    try:
        yield
    finally:
        for handler in handlers_to_close:
            await handler.close()
        app.state.telemetry.close()


app = FastAPI(title="Secure Semantic Router", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver", "host.lima.internal"]
)


class BodyLimit:
    """Bound streamed bodies too; Content-Length alone is insufficient."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        chunks, size = [], 0
        try:
            async with asyncio.timeout(5):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    size += len(message.get("body", b""))
                    if size > 8192:
                        return await JSONResponse({"status": "input_too_large"}, 413)(scope, receive, send)
                    chunks.append(message.get("body", b""))
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            return await JSONResponse({"status": "request_timeout"}, 408)(scope, receive, send)
        delivered = False

        async def bounded_receive():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": b"".join(chunks), "more_body": False}

        await self.app(scope, bounded_receive, send)


app.add_middleware(BodyLimit)
web = Path(__file__).parent / "web"
app.mount("/static", StaticFiles(directory=web), name="static")


@app.middleware("http")
async def response_headers(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    return response


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(web / "index.html")


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(default="", max_length=500)
    clarification_id: str | None = Field(default=None, max_length=128)
    selected_route: Literal["ticket_status", "instruction_search", "equipment_regulations"] | None = None


def bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    return header[7:] if header.startswith("Bearer ") and len(header) <= 256 else ""


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    # FastAPI's default includes offending input; do not reflect passwords/query.
    return JSONResponse({"status": "invalid_input"}, status_code=422)


@app.get("/health/live")
def liveness():
    return {"status": "ok"}


@app.get("/api/info")
async def info(request: Request):
    return {
        "demo_mode": request.app.state.demo_mode,
        "generation_enabled": request.app.state.generation_enabled,
    }


@app.get("/metrics", include_in_schema=False)
async def metrics(request: Request):
    expected = os.getenv("METRICS_TOKEN", "")
    supplied = bearer(request)
    if not expected or not secrets.compare_digest(supplied.encode(), expected.encode()):
        return JSONResponse({"status": "unauthenticated"}, 401)
    return Response(
        request.app.state.telemetry.render(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


@app.post("/api/login")
async def login(body: Login, request: Request):
    identity = request.app.state.identity
    if identity is None:
        return JSONResponse({"status": "not_configured"}, 503)
    now = time.monotonic()
    attempts = [t for t in request.app.state.login_attempts if t > now - 60]
    request.app.state.login_attempts = attempts
    if len(attempts) >= 10:
        return JSONResponse({"status": "rate_limited"}, 429)
    attempts.append(now)
    try:
        return {"access_token": identity.login(body.username, body.password), "expires_in": 1800}
    except ValueError as exc:
        status = 503 if str(exc) == "capacity_exceeded" else 401
        return JSONResponse({"status": "login_failed"}, status)


@app.post("/api/logout")
async def logout(request: Request):
    try:
        if request.app.state.identity:
            request.app.state.identity.logout(bearer(request))
    except ValueError:
        pass
    return {"status": "ok"}


@app.post("/api/query")
async def query(body: Query, request: Request):
    if any(part.strip() == "text/event-stream"
           for part in request.headers.get("accept", "").split(",")):
        return StreamingResponse(
            query_events(body, request), media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )
    response = await query_result(body, request)
    status = {
        "unauthenticated": 401, "forbidden": 403, "invalid_input": 422,
        "source_unavailable": 503, "not_implemented": 501, "busy": 429,
        "controlled_error": 500, "not_configured": 503,
    }.get(response["status"], 200)
    return JSONResponse(response, status)


async def query_events(body: Query, request: Request):
    queue = asyncio.Queue(maxsize=16)

    async def send(event, data):
        await queue.put((event, data))

    async def produce():
        context = event_sink.set(send)
        try:
            result = await query_result(body, request)
            await send("done", result)
        except Exception:  # noqa: BLE001 - never expose dependency exception content
            logger.error("query_stream_failed")
            await send("error", {"status": "controlled_error"})
        finally:
            event_sink.reset(context)

    task = asyncio.create_task(produce())
    try:
        yield ": connected\n\n"
        while True:
            try:
                event, data = await asyncio.wait_for(queue.get(), timeout=5)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            yield f"event: {event}\ndata: {json.dumps(data, ensure_ascii=True)}\n\n"
            if event in {"done", "error"}:
                break
    finally:
        task.cancel()
        # Starlette cancels the response task on disconnect; still await cleanup.
        with anyio.CancelScope(shield=True), suppress(asyncio.CancelledError):
            await task


async def query_result(body: Query, request: Request):
    telemetry = request.app.state.telemetry
    started = time.perf_counter()
    with telemetry.span("query"):
        response = await execute_query(body, request)
        response["trace_id"] = telemetry.trace_id()
        if request.app.state.demo_mode:
            response["demo_mode"] = True
        telemetry.finish(response, time.perf_counter() - started)
    return response


async def execute_query(body: Query, request: Request):
    workflow = request.app.state.workflow
    if workflow is None:
        return {"status": "not_configured"}
    # One CPU inference at a time; don't accumulate an unbounded waiting queue.
    lock = request.app.state.query_lock
    if lock.locked():
        return {"status": "busy"}
    async with lock:
        try:
            async with asyncio.timeout(45 if request.app.state.generation_enabled else 15):
                state = await workflow.ainvoke(
                    {**body.model_dump(), "token": bearer(request)},
                    config={"recursion_limit": 20},
                )
            result = state["result"]
        except Exception:  # noqa: BLE001 - public boundary must not expose dependency exception content
            logger.error("workflow_failed")  # Never log exception bodies or state.
            return {"status": "controlled_error"}
    return result
