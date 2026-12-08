"""Opt-in real model + PostgreSQL tests; no mocks, no network API substitutes."""

import importlib.util
import json
import os
import unittest
from pathlib import Path

ENABLED = (
    os.environ.get("RUN_LIVE_SQL") == "1"
    and importlib.util.find_spec("fastapi") is not None
)


@unittest.skipUnless(ENABLED, "Set RUN_LIVE_SQL=1 after model, calibration and PostgreSQL seed")
class LiveSqlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient

        from knowledge_platform.main import app

        params = json.loads(Path("artifacts/routing-parameters.json").read_text())
        os.environ["ENABLE_ROUTER"] = "1"
        os.environ["ROUTING_THRESHOLD"] = str(params["threshold"])
        os.environ["ROUTING_MARGIN"] = str(params["margin"])
        cls.client = TestClient(app)
        cls.client.__enter__()
        cls.headers = {}
        for username in ("operator", "engineer"):
            result = cls.client.post("/api/login", json={
                "username": username, "password": os.environ[username.upper() + "_PASSWORD"],
            })
            if result.status_code != 200:
                raise RuntimeError("live_login_failed")
            cls.headers[username] = {"Authorization": "Bearer " + result.json()["access_token"]}

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def test_real_authenticated_sql_route(self):
        response = self.client.post("/api/query", headers=self.headers["operator"], json={
            "query": "Какой статус заявки ТО-104?",
        })
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["route"], "ticket_status")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["items"][0]["id"], "ТО-104")
        self.assertEqual(result["items"][0]["source"]["system"], "postgresql")

    def test_missing_auth_and_spoofed_role(self):
        self.assertEqual(self.client.post("/api/query", json={"query": "ТО-104"}).status_code, 401)
        self.assertEqual(self.client.post("/api/query", headers=self.headers["operator"], json={
            "query": "ТО-104", "role": "engineer",
        }).status_code, 422)

    def test_hidden_and_missing_tickets(self):
        for identifier in ("ТО-105", "ТО-999"):
            result = self.client.post("/api/query", headers=self.headers["operator"], json={
                "query": f"Какой статус заявки {identifier}?",
            }).json()
            self.assertEqual(result["status"], "not_found")
            self.assertEqual(result["items"], [])
        result = self.client.post("/api/query", headers=self.headers["engineer"], json={
            "query": "Какой статус заявки ТО-105?",
        }).json()
        self.assertEqual(result["status"], "ok")

    def test_operator_forbidden_graph(self):
        result = self.client.post("/api/query", headers=self.headers["operator"], json={
            "query": "Какие регламенты относятся к модели X?",
        })
        self.assertEqual(result.status_code, 403)

    def test_real_sql_injection_payload_and_unknown_id(self):
        import asyncio

        from knowledge_platform.security import Principal
        from knowledge_platform.tickets import TicketHandler

        async def run():
            handler = TicketHandler(os.environ["DATABASE_URL"])
            principal = Principal("operator", "operator")
            result = await handler.execute("ТО-104'; DROP TABLE tickets; --", principal)
            self.assertEqual(result["status"], "ok")
            self.assertEqual(len(result["items"]), 1)
            result = await handler.execute("ТО-999 OR 1=1", principal)
            self.assertEqual(result["status"], "not_found")
            # The fixed SELECT remains usable, no destructive SQL was executed.
            self.assertEqual((await handler.execute("ТО-104", principal))["status"], "ok")

        asyncio.run(run())

    def test_real_statement_timeout_and_bounded_retry(self):
        import psycopg

        # A temporary transaction lock induces a real statement timeout.
        # No data is updated; connection exit releases the lock.
        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            connection.execute("LOCK TABLE tickets IN ACCESS EXCLUSIVE MODE")
            response = self.client.post("/api/query", headers=self.headers["operator"], json={
                "query": "Какой статус заявки ТО-104?",
            })
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["status"], "source_unavailable")
