"""HTTP contract tests, enabled only when the dependencies are installed."""

import importlib.util
import unittest

HAS_HTTP = all(importlib.util.find_spec(name) is not None for name in ("fastapi", "httpx"))


@unittest.skipUnless(HAS_HTTP, "FastAPI/httpx not installed")
class ApiTests(unittest.TestCase):
    def test_liveness_and_private_validation_errors(self):
        from unittest.mock import patch

        from fastapi.testclient import TestClient

        from knowledge_platform.main import app

        with patch.dict("os.environ", {"ENABLE_ROUTER": "0"}), TestClient(app) as client:
            self.assertEqual(client.get("/health/live").json(), {"status": "ok"})
            page = client.get("/")
            self.assertEqual(page.status_code, 200)
            self.assertIn("frame-ancestors 'none'", page.headers["content-security-policy"])
            self.assertEqual(client.get("/static/app.js").status_code, 200)
            response = client.post("/api/login", json={"username": "x", "password": "private", "role": "engineer"})
            self.assertEqual(response.status_code, 422)
            self.assertNotIn("private", response.text)
            response = client.post("/api/query", content="x" * 8193)
            self.assertEqual(response.status_code, 413)

    def test_exception_content_not_logged_or_returned(self):
        from unittest.mock import patch

        from fastapi.testclient import TestClient

        from knowledge_platform.main import app

        class FailingWorkflow:
            async def ainvoke(self, *args, **kwargs):
                raise RuntimeError("PRIVATE_SECRET_SENTINEL")

        with patch.dict("os.environ", {"ENABLE_ROUTER": "0"}), TestClient(app) as client:
            app.state.workflow = FailingWorkflow()
            with self.assertLogs("knowledge_platform", level="ERROR") as captured:
                response = client.post("/api/query", json={"query": "PRIVATE_QUERY_SENTINEL"})
            self.assertEqual(response.status_code, 500)
            combined = response.text + str(captured.output)
            self.assertNotIn("PRIVATE_SECRET_SENTINEL", combined)
            self.assertNotIn("PRIVATE_QUERY_SENTINEL", combined)
