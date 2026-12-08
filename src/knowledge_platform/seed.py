"""Idempotent synthetic ticket seed; explicit CLI invocation only."""

import asyncio
import os

DDL = """
CREATE TABLE IF NOT EXISTS tickets (
    id text PRIMARY KEY,
    status text NOT NULL CHECK (status IN ('open', 'in_progress', 'closed')),
    equipment_id text NOT NULL,
    allowed_roles text[] NOT NULL
)
"""
ROWS = [
    ("ТО-104", "in_progress", "X", ["operator", "engineer"]),
    ("ТО-105", "open", "Y", ["engineer"]),
    ("ТО-106", "closed", "Z", ["operator", "engineer"]),
]


async def main():
    import psycopg

    async with await psycopg.AsyncConnection.connect(os.environ["DATABASE_URL"]) as connection:
        await connection.execute(DDL)
        async with connection.cursor() as cursor:
            await cursor.executemany(
                "INSERT INTO tickets (id,status,equipment_id,allowed_roles) "
                "VALUES (%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING",
                ROWS,
            )
    if os.getenv("ALL_SOURCES") == "1":
        await seed_documents()


async def seed_documents():
    import httpx
    from neo4j import AsyncGraphDatabase

    from knowledge_platform.corpus import DOCUMENTS, EQUIPMENT, PUBLIC
    from knowledge_platform.retrieval import COLLECTION
    from knowledge_platform.routing import EmbeddingRouter

    encoder = EmbeddingRouter(os.environ["MODEL_PATH"], .87, .035)
    vectors = encoder.model.encode(
        ["passage: " + doc["title"] + ". " + doc["text"] for doc in DOCUMENTS],
        normalize_embeddings=True,
    )
    async with httpx.AsyncClient(
        base_url="http://127.0.0.1:6333", headers={"api-key": os.environ["QDRANT_API_KEY"]},
        timeout=10, trust_env=False,
    ) as client:
        response = await client.get(f"/collections/{COLLECTION}")
        if response.status_code == 404:
            response = await client.put(f"/collections/{COLLECTION}", json={
                "vectors": {"size": 384, "distance": "Cosine"},
            })
        response.raise_for_status()
        existing = await client.post(f"/collections/{COLLECTION}/points", json={
            "ids": list(range(1, len(DOCUMENTS) + 1)), "with_payload": True,
        })
        existing.raise_for_status()
        by_id = {p["id"]: p["payload"] for p in existing.json()["result"]}
        points = []
        for index, (doc, vector) in enumerate(zip(DOCUMENTS, vectors, strict=True), 1):
            payload = {**doc, "version": "1"}
            if index in by_id:
                if by_id[index] != payload:
                    raise ValueError("existing_seed_payload_differs_no_overwrite")
                continue
            points.append({"id": index, "vector": vector.tolist(), "payload": payload})
        if points:
            response = await client.put(
                f"/collections/{COLLECTION}/points?wait=true", json={"points": points}
            )
            response.raise_for_status()
    async with AsyncGraphDatabase.driver(
        "bolt://127.0.0.1:7687", auth=("neo4j", os.environ["NEO4J_PASSWORD"]),
        telemetry_disabled=True,
    ) as driver, driver.session(database="neo4j") as session:
        await session.run("CREATE CONSTRAINT equipment_id IF NOT EXISTS FOR (e:Equipment) REQUIRE e.id IS UNIQUE")
        await session.run("CREATE CONSTRAINT document_id IF NOT EXISTS FOR (d:Document) REQUIRE d.id IS UNIQUE")
        for identifier in EQUIPMENT:
            await session.run(
                "MERGE (e:Equipment {id: $id}) ON CREATE SET e.allowed_roles=$roles",
                id=identifier, roles=PUBLIC,
            )
        for doc in DOCUMENTS:
            await session.run(
                "MATCH (e:Equipment {id:$model}) "
                "MERGE (d:Document {id:$id}) "
                "ON CREATE SET d.title=$title, d.version='1', d.allowed_roles=$roles "
                "MERGE (e)-[:HAS_REGULATION]->(d)",
                model=doc["model"], id=doc["id"], title=doc["title"], roles=doc["allowed_roles"],
            )
    print("Seed ready: 3 tickets, 12 instruction chunks, 3 equipment models, 12 explicit graph edges.")


if __name__ == "__main__":
    asyncio.run(main())
