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
    from neo4j import AsyncGraphDatabase

    from knowledge_platform.corpus import DOCUMENTS, EQUIPMENT, PUBLIC
    from knowledge_platform.ingest_pdf import index_pdfs

    await index_pdfs()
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
