"""Streaming transport, draft validation, and cancellation regression tests."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from knowledge_platform.generation import MODEL, MODEL_DIGEST, LocalAnswerGenerator, answer_prefix
from knowledge_platform.main import app, query_events
from knowledge_platform.streaming import emit, event_sink
from knowledge_platform.telemetry import Telemetry

ITEM = {
    "title": "Очистка", "text": "Отключите питание.",
    "source": {"file": "manual.pdf", "page": 1},
}


def run(coro):
    return asyncio.run(coro)


def test_answer_prefix_escapes_and_field_order():
    for value in ['Текст "цитата"\nновая строка', '😀 и текст', 'slash \\ ok']:
        raw = json.dumps({"citations": ["S1"], "answer": value}, ensure_ascii=True)
        previous = ""
        for end in range(len(raw) + 1):
            prefix = answer_prefix(raw[:end])
            assert prefix.startswith(previous)
            assert value.startswith(prefix)
            previous = prefix
        assert previous == value
    assert answer_prefix('{"other":{"answer":"secret"},"answer":"ok') == "ok"


class Chunks(httpx.AsyncByteStream):
    def __init__(self, chunks):
        self.chunks = chunks
        self.closed = False

    async def __aiter__(self):
        for chunk in self.chunks:
            yield chunk
            await asyncio.sleep(0)

    async def aclose(self):
        self.closed = True


def packet(text="", **extra):
    return (json.dumps({"message": {"content": text}, "done": False, **extra}) + "\n").encode()


async def generate(chunks):
    stream = Chunks(chunks)
    events = []

    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": MODEL, "digest": MODEL_DIGEST}]})
        assert json.loads(request.content)["stream"] is True
        return httpx.Response(200, stream=stream)

    generator = LocalAnswerGenerator()
    await generator.close()
    generator.client = httpx.AsyncClient(base_url="http://localhost", transport=httpx.MockTransport(handler))

    async def sink(event, data):
        events.append((event, data))
        assert not stream.closed  # Deltas arrive before the full response completes.

    token = event_sink.set(sink)
    try:
        result = await generator.generate("query", [ITEM])
    finally:
        event_sink.reset(token)
        await generator.close()
    assert stream.closed
    return result, events


def test_fragmented_ndjson_stream_and_validated_completion():
    raw = packet('{"answer":"Отключите ') + packet('питание.","citations":["S1"]}')
    raw += packet(done=True, done_reason="stop")
    result, events = run(generate([raw[i:i+7] for i in range(0, len(raw), 7)]))
    assert result["status"] == "ok"
    assert "".join(data["text"] for _, data in events) == result["text"]
    assert len(events) == 2
    assert result["citations"] == [{"label": "S1", **ITEM["source"]}]


@pytest.mark.parametrize("ending", [
    packet('","citations":["invented"]}', done=True, done_reason="stop"),
    packet('","citations":["S1"]}', done=True, done_reason="length"),
    b'not-json\n', b'', b'x' * 262145,
    packet(message={"tool_calls": [{"name": "bad"}]}),
])
def test_failed_stream_never_commits_draft(ending):
    result, events = run(generate([packet('{"answer":"Draft'), ending]))
    assert events == [("delta", {"text": "Draft"})]
    assert result["status"] == "unavailable"
    assert "text" not in result


def test_sse_contract_and_json_compatibility():
    class Workflow:
        async def ainvoke(self, *args, **kwargs):
            await emit("sources", {"status": "ok", "items": [ITEM]})
            await emit("delta", {"text": "draft\ntext"})
            return {"result": {"status": "ok", "items": [ITEM], "generation": {"status": "unavailable"}}}

    with patch.dict("os.environ", {"ENABLE_ROUTER": "0"}), TestClient(app) as client:
        app.state.workflow = Workflow()
        response = client.post("/api/query", json={"query": "test"}, headers={"Accept": "text/event-stream"})
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["x-accel-buffering"] == "no"
        frames = [f for f in response.text.split("\n\n") if f.startswith("event:")]
        assert [f.splitlines()[0] for f in frames] == ['event: sources', 'event: delta', 'event: done']
        result = json.loads(frames[-1].split("data: ")[1])
        assert result["generation"]["status"] == "unavailable"
        assert result["items"] == [ITEM]
        assert result["trace_id"] != "0" * 32
        legacy = client.post("/api/query", json={"query": "test"})
        assert legacy.status_code == 200
        assert legacy.json()["items"] == [ITEM]
        app.state.workflow = None
        assert client.post("/api/query", json={"query": "test"}).status_code == 503
        response = client.post("/api/query", json={"query": "test"}, headers={"Accept": "text/event-stream"})
        assert '"status": "not_configured"' in response.text


def test_disconnect_cancels_workflow_and_releases_lock():
    async def scenario():
        started, stopped = asyncio.Event(), asyncio.Event()

        class Workflow:
            async def ainvoke(self, *args, **kwargs):
                try:
                    started.set()
                    await asyncio.Event().wait()
                finally:
                    stopped.set()

        telemetry = Telemetry()
        state = SimpleNamespace(workflow=Workflow(), query_lock=asyncio.Lock(),
                                telemetry=telemetry, generation_enabled=True, demo_mode=False)
        request = SimpleNamespace(app=SimpleNamespace(state=state), headers={})
        events = query_events(SimpleNamespace(model_dump=lambda: {}), request)
        try:
            assert await anext(events) == ": connected\n\n"
            await asyncio.wait_for(started.wait(), 1)
            assert state.query_lock.locked()
            await events.aclose()
            assert stopped.is_set()
            assert not state.query_lock.locked()
            assert event_sink.get() is None
        finally:
            telemetry.close()
    run(scenario())
