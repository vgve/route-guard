"""Local generator protocol and workflow boundaries; explicit HTTP doubles."""

import asyncio
import json
import unittest
from unittest.mock import patch

import httpx

from knowledge_platform.generation import MODEL, MODEL_DIGEST, LocalAnswerGenerator
from knowledge_platform.routing import Decision
from knowledge_platform.security import IdentityService
from knowledge_platform.workflow import build_workflow

ITEM = {
    "id": "DOC-001", "title": "Очистка", "text": "Отключите питание.",
    "source": {"system": "qdrant", "file": "DOC-001.pdf", "page": 1, "id": "DOC-001"},
}


def completion(answer=None, **extra):
    return {
        "done": True, "done_reason": "stop",
        "message": {"content": json.dumps(answer or {
            "answer": "Отключите питание.", "citations": ["S1"],
        })}, **extra,
    }


class GeneratorTests(unittest.IsolatedAsyncioTestCase):
    async def make_generator(self, handler):
        async def transport(request):
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={
                    "models": [{"name": MODEL, "digest": MODEL_DIGEST}],
                })
            response = handler(request)
            return await response if asyncio.iscoroutine(response) else response

        generator = LocalAnswerGenerator()
        await generator.client.aclose()
        generator.client = httpx.AsyncClient(
            base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(transport),
        )
        self.addAsyncCleanup(generator.close)
        return generator

    async def test_only_allowlisted_best_excerpt_and_server_citations(self):
        requests = []

        def handler(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200, json=completion())

        generator = await self.make_generator(handler)
        result = await generator.generate("Как очистить?", [
            {**ITEM, "internal_token": "do-not-send"},
            {**ITEM, "text": "second-excerpt-not-sent"},
        ])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["citations"], [{"label": "S1", **ITEM["source"]}])
        request = requests[0]
        self.assertFalse(request["think"])
        self.assertFalse(request["stream"])
        self.assertNotIn("tools", request)
        self.assertNotIn("do-not-send", str(request))
        self.assertNotIn("second-excerpt-not-sent", str(request))

    async def test_malformed_invented_citations_and_truncated_answers_fall_back(self):
        for data in [
            [], {"done": False}, completion(done_reason="length"),
            completion({"answer": "Invented", "citations": ["DOC-999"]}),
            completion({"answer": "x" * 1601, "citations": ["S1"]}),
            completion({"answer": "<think>hidden</think>", "citations": ["S1"]}),
            completion(message={"content": "not-json"}),
            completion(message={"content": "{}", "tool_calls": [{"name": "execute"}]}),
        ]:
            with self.subTest(data=data):
                generator = await self.make_generator(lambda _, data=data: httpx.Response(200, json=data))
                result = await generator.generate("query", [ITEM])
                self.assertEqual(result["status"], "unavailable")
                self.assertNotIn("text", result)

    async def test_insufficient_evidence(self):
        generator = await self.make_generator(lambda _: httpx.Response(200, json=completion({
            "answer": "", "citations": [],
        })))
        self.assertEqual(
            (await generator.generate("query", [ITEM]))["status"], "insufficient_context"
        )

    async def test_http_failure_and_oversized_body_fall_back(self):
        for response in [
            httpx.Response(503), httpx.Response(404), httpx.Response(200, content=b"x" * 40_000),
        ]:
            generator = await self.make_generator(lambda _, response=response: response)
            self.assertEqual((await generator.generate("query", [ITEM]))["status"], "unavailable")

    async def test_timeout_preserves_controlled_fallback(self):
        async def handler(_):
            await asyncio.sleep(.1)
            return httpx.Response(200, json=completion())

        generator = await self.make_generator(handler)
        with patch("knowledge_platform.generation.GENERATION_TIMEOUT", .01):
            self.assertEqual((await generator.generate("query", [ITEM]))["status"], "unavailable")

    async def test_digest_mismatch_never_sends_prompt(self):
        calls = []

        def handler(request):
            calls.append(request.url.path)
            return httpx.Response(200, json={"models": [{"name": MODEL, "digest": "changed"}]})

        generator = LocalAnswerGenerator()
        await generator.client.aclose()
        generator.client = httpx.AsyncClient(
            base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler),
        )
        self.addAsyncCleanup(generator.close)
        self.assertEqual((await generator.generate("query", [ITEM]))["status"], "unavailable")
        self.assertEqual(calls, ["/api/tags"])


class GenerationWorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def test_generation_only_after_authorized_successful_pdf_retrieval(self):
        class Router:
            def classify(self, query):
                return Decision("selected", route)

        class Handler:
            async def execute(self, query, principal):
                return {"status": status, "items": [ITEM] if status == "ok" else []}

        class Generator:
            calls = 0

            async def generate(self, query, items):
                self.calls += 1
                return {"status": "unavailable"}

        identity = IdentityService({
            "operator": "test-password-123", "engineer": "engineer-password-123",
        })
        token = identity.login("operator", "test-password-123")
        for route, status, authenticated, enabled, expected_calls in [
            ("instruction_search", "ok", True, True, 1),
            ("instruction_search", "not_found", True, True, 0),
            ("instruction_search", "controlled_error", True, True, 0),
            ("instruction_search", "ok", False, True, 0),
            ("instruction_search", "ok", True, False, 0),
            ("ticket_status", "ok", True, True, 0),
            ("equipment_regulations", "ok", True, True, 0),
        ]:
            with self.subTest(route=route, status=status, authenticated=authenticated, enabled=enabled):
                generator = Generator()
                graph = build_workflow(
                    identity, Router(), {route: Handler()},
                    generator=generator if enabled else None,
                )
                state = await graph.ainvoke({"token": token if authenticated else "", "query": "test"})
                self.assertEqual(generator.calls, expected_calls)
                if expected_calls:
                    self.assertEqual(state["result"]["status"], "ok")
                    self.assertEqual(state["result"]["items"], [ITEM])
                    self.assertEqual(state["result"]["generation"]["status"], "unavailable")
