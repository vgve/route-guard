"""Loopback HTTP benchmark; errors and refusals never counted as useful throughput."""

import argparse
import asyncio
import json
import math
import os
import platform
import time
from collections import Counter
from pathlib import Path

import httpx

QUERIES = {
    "ticket_status": "Какой статус заявки ТО-104?",
    "instruction_search": "Как очистить фильтр?",
    "equipment_regulations": "Какие регламенты относятся к модели X?",
}


def percentile(values, fraction):
    return sorted(values)[max(0, math.ceil(len(values) * fraction) - 1)] if values else None


async def measure(client, headers, route, concurrency, duration):
    latencies, successful, outcomes = [], [], Counter()
    started = time.perf_counter()
    deadline = started + duration

    async def worker():
        while time.perf_counter() < deadline:
            begin = time.perf_counter()
            try:
                response = await client.post("/api/query", headers=headers, json={"query": QUERIES[route]})
                data = response.json()
                outcome = data.get("status", "invalid_response")
                good = response.status_code == 200 and outcome == "ok" and data.get("route") == route
            except (httpx.HTTPError, ValueError):
                outcome, good = "transport_error", False
            elapsed = time.perf_counter() - begin
            latencies.append(elapsed)
            outcomes[outcome] += 1
            if good:
                successful.append(elapsed)

    await asyncio.gather(*(worker() for _ in range(concurrency)))
    elapsed = time.perf_counter() - started
    return {
        "route": route, "concurrency": concurrency, "target_duration_seconds": duration,
        "wall_seconds": elapsed, "requests": len(latencies), "successful": len(successful),
        "completed_rps": len(latencies) / elapsed, "successful_rps": len(successful) / elapsed,
        "error_rate": 1 - len(successful) / len(latencies) if latencies else None,
        "all_p50_seconds": percentile(latencies, .5), "all_p95_seconds": percentile(latencies, .95),
        "success_p50_seconds": percentile(successful, .5), "success_p95_seconds": percentile(successful, .95),
        "outcomes": dict(outcomes),
    }


async def run(args):
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=20, trust_env=False) as client:
        response = await client.post("/api/login", json={
            "username": "engineer", "password": os.environ["ENGINEER_PASSWORD"],
        })
        response.raise_for_status()
        headers = {"Authorization": "Bearer " + response.json()["access_token"]}
        results = []
        try:
            for route in QUERIES:
                for _ in range(10):
                    warmup = await client.post("/api/query", headers=headers, json={"query": QUERIES[route]})
                    if warmup.status_code != 200 or warmup.json().get("status") != "ok":
                        raise RuntimeError(f"warmup_failed_{route}")
                for concurrency in args.concurrency:
                    result = await measure(client, headers, route, concurrency, args.duration)
                    results.append(result)
                    print(json.dumps(result), flush=True)
        finally:
            await client.post("/api/logout", headers=headers)
    report = {
        "platform": platform.platform(), "architecture": platform.machine(),
        "seed_size": {"tickets": 3, "instructions": 12, "models": 3, "graph_edges": 12},
        "warmup_per_route": 10, "repetitions": 1,
        "workload": "fixed synthetic queries; routing quality measured separately",
        "results": results,
    }
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=int, default=30)
    parser.add_argument("--concurrency", type=int, nargs="+", default=[1, 2])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.duration <= 300 or any(not 1 <= c <= 8 for c in args.concurrency):
        parser.error("duration 1..300, concurrency 1..8")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
