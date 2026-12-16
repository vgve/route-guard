"""Read-only adapters with pre-filtered ACL and public output allowlists."""

import asyncio
import re

import httpx
from neo4j import AsyncGraphDatabase, Query
from neo4j.exceptions import Neo4jError, ServiceUnavailable, SessionExpired

from knowledge_platform.security import Principal, visible
from knowledge_platform.tickets import PermanentSourceError, TransientSourceError

COLLECTION = "instructions_pdf_v1"
GRAPH_QUERY = """
MATCH (e:Equipment {id: $equipment_id})-[:HAS_REGULATION]->(d:Document)
WHERE $role IN e.allowed_roles AND $role IN d.allowed_roles
RETURN e.id AS equipment_id, e.allowed_roles AS equipment_roles,
       d.id AS id, d.title AS title, d.version AS version,
       d.allowed_roles AS allowed_roles
ORDER BY d.id
LIMIT $limit
"""


def equipment_id(query: str) -> str | None:
    # Accept a bounded identifier even if unknown: unknown -> not_found.
    matches = set(re.findall(
        r"(?:модел[ьи]|оборудовани[ея])\s+([A-Za-z][A-Za-z0-9_-]{0,15})(?!\w)",
        query, flags=re.IGNORECASE,
    ))
    return next(iter(matches)).upper() if len(matches) == 1 else None


class InstructionHandler:
    def __init__(self, encoder, url: str, api_key: str):
        self.encoder = encoder
        self.client = httpx.AsyncClient(
            base_url=url, headers={"api-key": api_key}, timeout=2, trust_env=False
        )

    async def close(self):
        await self.client.aclose()

    async def execute(self, query: str, principal: Principal) -> dict:
        vector = await asyncio.to_thread(
            self.encoder.model.encode, "query: " + query, normalize_embeddings=True
        )
        try:
            response = await self.client.post(f"/collections/{COLLECTION}/points/search", json={
                "vector": vector.tolist(), "limit": 5, "with_payload": True,
                "filter": {"must": [
                    {"key": "allowed_roles", "match": {"value": principal.role}},
                ]},
            })
            if response.status_code in {429, 502, 503, 504}:
                raise TransientSourceError()
            response.raise_for_status()
            items = []
            for hit in response.json()["result"]:
                payload = hit.get("payload") or {}
                if not visible(principal, payload.get("allowed_roles")):
                    continue
                items.append({
                    "id": payload["id"], "title": payload["title"], "text": payload["text"],
                    "score": hit["score"],
                    "source": {
                        "system": "qdrant", "id": payload["id"], "version": payload["version"],
                        "format": "pdf", "file": payload["file"], "page": payload["page"],
                        "sha256": payload["pdf_sha256"], "chunk_id": payload["chunk_id"],
                    },
                })
            return {"status": "ok" if items else "not_found", "items": items}
        except (httpx.TimeoutException, httpx.NetworkError):
            raise TransientSourceError() from None
        except (httpx.HTTPStatusError, KeyError, ValueError):
            raise PermanentSourceError() from None


class RegulationsHandler:
    def __init__(self, uri: str, password: str):
        self.driver = AsyncGraphDatabase.driver(
            uri, auth=("neo4j", password), connection_timeout=2,
            connection_acquisition_timeout=2, max_transaction_retry_time=0,
            max_connection_pool_size=2, telemetry_disabled=True,
        )

    async def close(self):
        await self.driver.close()

    async def execute(self, query: str, principal: Principal) -> dict:
        identifier = equipment_id(query)
        if identifier is None:
            return {"status": "invalid_input", "items": [], "message": "Укажите одну модель, например X."}
        try:
            async with self.driver.session(database="neo4j", default_access_mode="READ") as session:
                result = await session.run(
                    Query(GRAPH_QUERY, timeout=2),
                    equipment_id=identifier, role=principal.role, limit=5,
                )
                items = []
                async for record in result:
                    row = dict(record)
                    if not visible(principal, row.get("equipment_roles")) or not visible(
                        principal, row.get("allowed_roles")
                    ):
                        continue
                    items.append({
                        "id": row["id"], "title": row["title"],
                        "path": [
                            {"type": "Equipment", "id": row["equipment_id"]},
                            {"type": "HAS_REGULATION"},
                            {"type": "Document", "id": row["id"]},
                        ],
                        "source": {"system": "neo4j", "id": row["id"], "version": row["version"]},
                    })
                return {"status": "ok" if items else "not_found", "items": items}
        except (ServiceUnavailable, SessionExpired):
            raise TransientSourceError() from None
        except Neo4jError as exc:
            if exc.is_retryable():
                raise TransientSourceError() from None
            raise PermanentSourceError() from None
