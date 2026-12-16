"""Opt-in integrations against real Qdrant/Neo4j/model and application graph."""

import asyncio
import os
import unittest
from unittest.mock import patch


@unittest.skipUnless(os.getenv("RUN_LIVE_FULL") == "1", "Set RUN_LIVE_FULL=1 after all-source seed")
class LiveSourcesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient

        from knowledge_platform.main import app

        cls.environment = patch.dict(os.environ, {
            "ENABLE_ROUTER": "1", "ALL_SOURCES": "1",
            "ROUTING_THRESHOLD": "0.87", "ROUTING_MARGIN": "0.035",
        })
        cls.environment.__enter__()
        cls.client = TestClient(app)
        cls.client.__enter__()
        cls.headers = {}
        for username in ("operator", "engineer"):
            result = cls.client.post("/api/login", json={
                "username": username, "password": os.environ[username.upper() + "_PASSWORD"],
            })
            assert result.status_code == 200
            cls.headers[username] = {"Authorization": "Bearer " + result.json()["access_token"]}

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.environment.__exit__(None, None, None)

    def test_vector_route_and_source(self):
        response = self.client.post("/api/query", headers=self.headers["operator"], json={
            "query": "Как очистить фильтр?",
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["route"], "instruction_search")
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["items"][0]["id"], "DOC-001")
        self.assertTrue(all(item["source"]["system"] == "qdrant" for item in data["items"]))
        self.assertTrue(all(item["source"]["format"] == "pdf" for item in data["items"]))
        self.assertEqual(data["items"][0]["source"]["file"], "DOC-001.pdf")
        self.assertEqual(data["items"][0]["source"]["page"], 1)
        self.assertNotEqual(data["trace_id"], "0" * 32)

    def test_graph_route_real_paths(self):
        response = self.client.post("/api/query", headers=self.headers["engineer"], json={
            "query": "Какие регламенты относятся к модели X?",
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["route"], "equipment_regulations")
        self.assertEqual(len(data["items"]), 4)
        for item in data["items"]:
            self.assertEqual(item["path"], [
                {"type": "Equipment", "id": "X"}, {"type": "HAS_REGULATION"},
                {"type": "Document", "id": item["id"]},
            ])

    def test_graph_acl_unknown_model_and_injection(self):
        from knowledge_platform.retrieval import RegulationsHandler
        from knowledge_platform.security import Principal

        async def run():
            handler = RegulationsHandler("bolt://127.0.0.1:7687", os.environ["NEO4J_PASSWORD"])
            try:
                operator = Principal("operator", "operator")
                result = await handler.execute("модели X' MATCH (n) RETURN n", operator)
                self.assertEqual(len(result["items"]), 3)
                self.assertNotIn("DOC-004", str(result))
                self.assertNotIn("Закрытая настройка", str(result))
                result = await handler.execute("модели UNKNOWN", operator)
                self.assertEqual(result["status"], "not_found")
                result = await handler.execute("модели X", Principal("unknown", "unknown"))
                self.assertEqual(result["items"], [])
            finally:
                await handler.close()
        asyncio.run(run())

    def test_vector_acl_filters_before_retrieval(self):
        import httpx

        from knowledge_platform.ingest_pdf import DEFAULT_MANIFEST, load_chunks
        from knowledge_platform.retrieval import COLLECTION

        async def run():
            async with httpx.AsyncClient(
                base_url="http://127.0.0.1:6333",
                headers={"api-key": os.environ["QDRANT_API_KEY"]}, trust_env=False,
            ) as client:
                # The exact private document vector ranks itself first absent ACL.
                private_id = next(
                    chunk["chunk_id"] for chunk in load_chunks(DEFAULT_MANIFEST)
                    if chunk["id"] == "DOC-004"
                )
                private = await client.post(f"/collections/{COLLECTION}/points", json={
                    "ids": [private_id], "with_vector": True,
                })
                private.raise_for_status()
                vector = private.json()["result"][0]["vector"]
                result = await client.post(f"/collections/{COLLECTION}/points/search", json={
                    "vector": vector, "limit": 5, "with_payload": True,
                    "filter": {"must": [{"key": "allowed_roles", "match": {"value": "operator"}}]},
                })
                result.raise_for_status()
                self.assertNotIn("ENGINEER_ONLY_SENTINEL", result.text)
                self.assertNotIn("DOC-004", result.text)
                self.assertEqual(len(result.json()["result"]), 5)
        asyncio.run(run())

    def test_clarification_through_real_model_and_http(self):
        response = self.client.post("/api/query", headers=self.headers["operator"], json={
            "query": "Нужны статус заявки ТО-104 и инструкция по очистке фильтра",
        })
        result = response.json()
        self.assertEqual(result["status"], "clarify")
        self.assertIn("ticket_status", result["candidates"])
        resumed = self.client.post("/api/query", headers=self.headers["operator"], json={
            "clarification_id": result["clarification_id"], "selected_route": "ticket_status",
        })
        self.assertEqual(resumed.json()["items"][0]["id"], "ТО-104")

    def test_metrics_requires_distinct_service_credential(self):
        self.assertEqual(self.client.get("/metrics").status_code, 401)
        self.assertEqual(self.client.get("/metrics", headers=self.headers["engineer"]).status_code, 401)
        response = self.client.get("/metrics", headers={
            "Authorization": "Bearer " + os.environ["METRICS_TOKEN"],
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("router_request_seconds", response.text)
