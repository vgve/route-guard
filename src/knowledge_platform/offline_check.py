"""Verify real source access while denying external Python socket operations.

This is process-level evidence, not host/VM firewall or native-library proof.
"""

import ipaddress
import json
import os
import socket
from contextlib import suppress
from pathlib import Path
from unittest.mock import patch


def main():
    attempts = [0]
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    original_getaddrinfo = socket.getaddrinfo
    original_sendto = socket.socket.sendto

    def check(host):
        if isinstance(host, bytes):
            host = host.decode("ascii")
        allowed = host == "localhost"
        with suppress(ValueError):
            allowed = allowed or ipaddress.ip_address(host).is_loopback
        if not allowed:
            attempts[0] += 1
            raise OSError("external_network_blocked")

    def connect(sock, address):
        if isinstance(address, tuple):
            check(address[0])
        return original_connect(sock, address)

    def connect_ex(sock, address):
        if isinstance(address, tuple):
            check(address[0])
        return original_connect_ex(sock, address)

    def getaddrinfo(host, *args, **kwargs):
        check(host)
        return original_getaddrinfo(host, *args, **kwargs)

    def sendto(sock, data, *args):
        address = args[-1]
        if isinstance(address, tuple):
            check(address[0])
        return original_sendto(sock, data, *args)

    report = {
        "method": "deny external Python connect/connect_ex/getaddrinfo/sendto; actual loopback sources",
        "limitations": "No host/VM firewall isolation; native C libraries and container egress not covered",
    }
    with (
        patch.object(socket.socket, "connect", connect),
        patch.object(socket.socket, "connect_ex", connect_ex),
        patch.object(socket, "getaddrinfo", getaddrinfo),
        patch.object(socket.socket, "sendto", sendto),
        patch.dict(os.environ, {
            "ENABLE_ROUTER": "1", "ALL_SOURCES": "1", "ENABLE_TELEMETRY": "1",
            "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1", "LANGSMITH_TRACING": "false",
            "LANGCHAIN_TRACING_V2": "false",
            "ROUTING_THRESHOLD": "0.87", "ROUTING_MARGIN": "0.035",
        }),
    ):
        try:
            socket.getaddrinfo("example.org", 443)
        except OSError:
            report["guard_selftest"] = attempts[0] == 1
        attempts[0] = 0
        from fastapi.testclient import TestClient

        from knowledge_platform.benchmark import QUERIES
        from knowledge_platform.main import app

        with TestClient(app) as client:
            result = client.post("/api/login", json={
                "username": "engineer", "password": os.environ["ENGINEER_PASSWORD"],
            })
            assert result.status_code == 200
            headers = {"Authorization": "Bearer " + result.json()["access_token"]}
            report["routes"] = {}
            for route, query in QUERIES.items():
                result = client.post("/api/query", headers=headers, json={"query": query})
                assert result.status_code == 200 and result.json()["status"] == "ok", route
                assert result.json()["route"] == route
                report["routes"][route] = "PASS"
            clarification = client.post("/api/query", headers=headers, json={
                "query": "Нужны статус заявки ТО-104 и инструкция по очистке фильтра",
            }).json()
            assert clarification["status"] == "clarify"
            resumed = client.post("/api/query", headers=headers, json={
                "clarification_id": clarification["clarification_id"], "selected_route": "ticket_status",
            })
            assert resumed.json()["status"] == "ok"
            report["clarification"] = "PASS"
            app.state.telemetry.provider.force_flush(timeout_millis=5000)
    report["external_attempts_during_runtime"] = attempts[0]
    assert attempts[0] == 0
    path = Path("artifacts/offline-v1.json")
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x") as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
