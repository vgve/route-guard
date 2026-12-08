"""Real Jaeger/Prometheus/Grafana evidence, including explicit demo faults."""

import json
import os
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from knowledge_platform.main import app


def main():
    report = {"demo_faults": []}
    for failures, expected in ((1, "ok"), (2, "source_unavailable")):
        with patch.dict(os.environ, {
            "ENABLE_ROUTER": "1", "ALL_SOURCES": "1", "ENABLE_TELEMETRY": "1",
            "ROUTING_THRESHOLD": "0.87", "ROUTING_MARGIN": "0.035",
            "DEMO_MODE": "1", "DEMO_FAIL_COUNT": str(failures), "DEMO_FAIL_ROUTE": "ticket_status",
        }), TestClient(app) as client:
            login = client.post("/api/login", json={
                "username": "operator", "password": os.environ["OPERATOR_PASSWORD"],
            })
            assert login.status_code == 200
            response = client.post("/api/query", headers={
                "Authorization": "Bearer " + login.json()["access_token"],
            }, json={"query": "Какой статус заявки ТО-104?"})
            result = response.json()
            assert result["status"] == expected
            assert result["demo_mode"] is True
            app.state.telemetry.provider.force_flush(timeout_millis=5000)
            trace = httpx.get(
                f"http://127.0.0.1:16686/api/traces/{result['trace_id']}", trust_env=False
            )
            trace.raise_for_status()
            payload = trace.json()
            spans = payload["data"][0]["spans"]
            names = [span["operationName"] for span in spans]
            assert names.count("execute_handler") == 2, names
            assert names.count("bounded_retry") == 1, names
            serialized = json.dumps(payload, ensure_ascii=False)
            assert "Какой статус" not in serialized
            for variable in ("OPERATOR_PASSWORD", "ENGINEER_PASSWORD", "QDRANT_API_KEY"):
                assert os.environ[variable] not in serialized
            report["demo_faults"].append({
                "injected_failures": failures, "outcome": expected,
                "trace_id": result["trace_id"], "nodes": sorted(names),
                "sensitive_content_found": False,
            })
    with httpx.Client(timeout=5, trust_env=False) as client:
        targets = client.get("http://127.0.0.1:9090/api/v1/targets").json()["data"]["activeTargets"]
        report["prometheus_target_up"] = any(
            target["labels"]["job"] == "secure-router" and target["health"] == "up" for target in targets
        )
        assert report["prometheus_target_up"]
        query = client.get("http://127.0.0.1:9090/api/v1/query", params={
            "query": "sum(router_requests_total)",
        }).json()
        report["prometheus_has_request_metrics"] = bool(query["data"]["result"])
        assert report["prometheus_has_request_metrics"]
        dashboard = client.get("http://127.0.0.1:3000/api/dashboards/uid/secure-router", auth=(
            "admin", os.environ["GRAFANA_PASSWORD"],
        ))
        dashboard.raise_for_status()
        report["grafana_dashboard"] = dashboard.json()["dashboard"]["title"]
    path = Path("artifacts/observability-v1.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
