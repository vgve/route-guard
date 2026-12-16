"""Opt-in real encoder, PDF index and local Ollama integration."""

import os
import unittest
from unittest.mock import patch


@unittest.skipUnless(os.getenv("RUN_LIVE_GENERATION") == "1", "Requires local pinned Ollama model")
class LiveGenerationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient

        from knowledge_platform.main import app

        cls.environment = patch.dict(os.environ, {
            "ENABLE_GENERATION": "1", "ENABLE_ROUTER": "1", "ALL_SOURCES": "1",
            "ROUTING_THRESHOLD": "0.87", "ROUTING_MARGIN": "0.035",
        })
        cls.environment.__enter__()
        cls.client = TestClient(app)
        cls.client.__enter__()
        response = cls.client.post("/api/login", json={
            "username": "operator", "password": os.environ["OPERATOR_PASSWORD"],
        })
        assert response.status_code == 200
        cls.headers = {"Authorization": "Bearer " + response.json()["access_token"]}

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.environment.__exit__(None, None, None)

    def test_real_pdf_answer_and_sql_without_generation(self):
        response = self.client.post("/api/query", headers=self.headers, json={
            "query": "Как очистить фильтр?",
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["generation"]["status"], "ok")
        self.assertTrue(data["generation"]["text"])
        self.assertEqual(data["generation"]["citations"][0]["file"], "DOC-001.pdf")
        self.assertEqual(data["generation"]["citations"][0]["page"], 1)
        self.assertNotIn("ENGINEER_ONLY_SENTINEL", response.text)
        response = self.client.post("/api/query", headers=self.headers, json={
            "query": "Какой статус заявки ТО-104?",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertNotIn("generation", response.json())

    def test_unavailable_model_keeps_real_pdf_results(self):
        # Deliberately mismatch expected digest; real Ollama tags, no mocked HTTP.
        with patch("knowledge_platform.generation.MODEL_DIGEST", "unavailable-digest"):
            response = self.client.post("/api/query", headers=self.headers, json={
                "query": "Как очистить фильтр?",
            })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["items"][0]["source"]["file"], "DOC-001.pdf")
        self.assertEqual(data["generation"]["status"], "unavailable")
