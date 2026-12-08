"""Bounded real readiness checks without printing credentials or driver errors."""

import asyncio
import os
import time

import httpx
import psycopg
from neo4j import AsyncGraphDatabase, Query


async def check():
    pending = []
    try:
        async with await psycopg.AsyncConnection.connect(
            os.environ["DATABASE_URL"], connect_timeout=2, options="-c statement_timeout=2000",
        ) as connection:
            await connection.execute("SELECT 1")
    except psycopg.Error:
        pending.append("postgres")
    try:
        async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
            response = await client.get(
                "http://127.0.0.1:6333/collections", headers={"api-key": os.environ["QDRANT_API_KEY"]}
            )
            response.raise_for_status()
    except httpx.HTTPError:
        pending.append("qdrant")
    try:
        async with AsyncGraphDatabase.driver(
            "bolt://127.0.0.1:7687", auth=("neo4j", os.environ["NEO4J_PASSWORD"]),
            connection_timeout=2, connection_acquisition_timeout=2,
            max_transaction_retry_time=0, telemetry_disabled=True,
        ) as driver, driver.session(database="neo4j") as session:
            result = await session.run(Query("RETURN 1 AS ready", timeout=2))
            await result.consume()
    except Exception:  # noqa: BLE001 - readiness must not expose driver credentials in errors
        pending.append("neo4j")
    return pending


async def main():
    deadline = time.monotonic() + 60
    async with asyncio.timeout(65):
        while time.monotonic() < deadline:
            pending = await check()
            if not pending:
                print("READY: postgres, qdrant, neo4j")
                return
            print("Waiting for: " + ", ".join(pending), flush=True)
            await asyncio.sleep(1)
    raise SystemExit("Sources not ready within deadline")


if __name__ == "__main__":
    asyncio.run(main())
