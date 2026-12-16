"""Explicit local PDF ingestion; trusted manifest owns identity and ACL."""

import argparse
import asyncio
import hashlib
import json
import os
import re
import uuid
from io import BytesIO
from pathlib import Path

import httpx

from knowledge_platform.retrieval import COLLECTION

DEFAULT_MANIFEST = Path("datasets/instructions/pdf/manifest.json")


def load_chunks(manifest_path: Path) -> list[dict]:
    from pypdf import PdfReader

    manifest = json.loads(manifest_path.read_text())
    documents = manifest["documents"]
    if manifest["schema_version"] != 1 or not 1 <= len(documents) <= 100:
        raise ValueError("invalid_pdf_manifest")
    chunks, identifiers = [], set()
    root = manifest_path.resolve().parent
    for doc in documents:
        identifier, filename = doc["id"], doc["file"]
        roles = doc["allowed_roles"]
        if (
            not isinstance(identifier, str) or not re.fullmatch(r"DOC-\d{3}", identifier)
            or identifier in identifiers
            or not isinstance(filename, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]+\.pdf", filename)
            or not isinstance(roles, list) or not roles
            or any(role not in {"operator", "engineer"} for role in roles)
            or not isinstance(doc["title"], str) or not 1 <= len(doc["title"]) <= 200
            or not isinstance(doc["version"], str) or not 1 <= len(doc["version"]) <= 32
        ):
            raise ValueError("invalid_pdf_metadata")
        identifiers.add(identifier)
        path = root / filename
        if path.is_symlink() or path.resolve().parent != root:
            raise ValueError("invalid_pdf_path")
        if not 1 <= path.stat().st_size <= 10_000_000:
            raise ValueError("pdf_size_limit")
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != doc["pdf_sha256"]:
            raise ValueError("pdf_hash_mismatch")
        reader = PdfReader(BytesIO(raw), strict=True)
        if reader.is_encrypted or not 1 <= len(reader.pages) <= 100:
            raise ValueError("unsupported_pdf")
        for page_number, page in enumerate(reader.pages, 1):
            text = " ".join((page.extract_text() or "").split())
            # Existing exported fixtures have a labelled body and a fixed disclaimer.
            # Other text PDFs use the complete page; never read body text from corpus.py.
            if "Текст инструкции " in text:
                text = text.split("Текст инструкции ", 1)[1]
                text = text.split("Синтетический документ учебного проекта.", 1)[0].strip()
            if not text or len(text) > 100_000:
                raise ValueError("pdf_text_missing_or_too_large")
            for offset in range(0, len(text), 520):
                chunk_id = str(uuid.uuid5(
                    uuid.NAMESPACE_URL, f"pdf:{identifier}:{digest}:{page_number}:{offset}"
                ))
                chunks.append({
                    "id": identifier, "title": doc["title"], "version": doc["version"],
                    "allowed_roles": roles, "text": text[offset:offset + 600],
                    "file": filename, "page": page_number, "pdf_sha256": digest,
                    "chunk_id": chunk_id,
                })
                if offset + 600 >= len(text):
                    break
        if len(chunks) > 2000:
            raise ValueError("pdf_chunk_limit")
    return chunks


async def index_pdfs(manifest_path: Path = DEFAULT_MANIFEST):
    # Validate the entire input before creating a collection or loading the encoder.
    chunks = load_chunks(manifest_path)
    async with httpx.AsyncClient(
        base_url="http://127.0.0.1:6333",
        headers={"api-key": os.environ["QDRANT_API_KEY"]}, timeout=30, trust_env=False,
    ) as client:
        response = await client.get(f"/collections/{COLLECTION}")
        if response.status_code == 404:
            response = await client.put(f"/collections/{COLLECTION}", json={
                "vectors": {"size": 384, "distance": "Cosine"},
            })
        response.raise_for_status()
        existing, offset = {}, None
        while True:
            response = await client.post(f"/collections/{COLLECTION}/points/scroll", json={
                "limit": 256, "with_payload": True, "with_vector": False,
                **({"offset": offset} if offset is not None else {}),
            })
            response.raise_for_status()
            result = response.json()["result"]
            existing.update({point["id"]: point["payload"] for point in result["points"]})
            if len(existing) > 2000:
                raise ValueError("existing_pdf_index_too_large")
            offset = result.get("next_page_offset")
            if offset is None:
                break
        expected = {chunk["chunk_id"]: chunk for chunk in chunks}
        if any(key not in expected or value != expected[key] for key, value in existing.items()):
            raise ValueError("existing_pdf_index_differs_no_overwrite")
        missing = [chunk for chunk in chunks if chunk["chunk_id"] not in existing]
        if missing:
            from knowledge_platform.routing import EmbeddingRouter

            encoder = EmbeddingRouter(os.environ["MODEL_PATH"], .87, .035)
            for start in range(0, len(missing), 32):
                batch = missing[start:start + 32]
                vectors = encoder.model.encode(
                    ["passage: " + chunk["title"] + ". " + chunk["text"] for chunk in batch],
                    normalize_embeddings=True,
                )
                response = await client.put(f"/collections/{COLLECTION}/points?wait=true", json={
                    "points": [
                        {"id": chunk["chunk_id"], "payload": chunk, "vector": vector.tolist()}
                        for chunk, vector in zip(batch, vectors, strict=True)
                    ],
                })
                response.raise_for_status()
    print(f"PDF index ready: {len(chunks)} chunks; {len(missing)} inserted.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args()
    try:
        asyncio.run(index_pdfs(args.manifest))
    except Exception:  # noqa: BLE001 — CLI boundary must not print private PDF/parser data.
        # Parser/HTTP errors can contain private text or connection information.
        raise SystemExit("PDF ingestion failed; check trusted manifest, files and local services.") from None


if __name__ == "__main__":
    main()
