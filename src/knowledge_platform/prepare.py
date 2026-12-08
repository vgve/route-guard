"""Explicit preparation CLI; never invoked by application startup."""

import argparse
import hashlib
import json
import os
import secrets
from pathlib import Path

from knowledge_platform.routing import MODEL_ID, MODEL_REVISION


def local_config():
    password = secrets.token_urlsafe(24)
    content = (
        "POSTGRES_DB=knowledge_platform\nPOSTGRES_USER=knowledge_platform\n"
        f"POSTGRES_PASSWORD={password}\nNEO4J_PASSWORD={secrets.token_urlsafe(24)}\n"
        f"DATABASE_URL=postgresql://knowledge_platform:{password}@127.0.0.1:5432/knowledge_platform\n"
        f"OPERATOR_PASSWORD={secrets.token_urlsafe(24)}\nENGINEER_PASSWORD={secrets.token_urlsafe(24)}\n"
        "ENABLE_ROUTER=0\nMODEL_PATH=models/multilingual-e5-small\n"
        "HF_HUB_OFFLINE=1\nTRANSFORMERS_OFFLINE=1\nHF_HUB_DISABLE_TELEMETRY=1\n"
    )
    descriptor = os.open(".env", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        stream.write(content)
    print("Created local .env (mode 0600); secrets not printed.")


def model():
    from huggingface_hub import snapshot_download

    directory = Path("models/multilingual-e5-small")
    snapshot_download(
        MODEL_ID, revision=MODEL_REVISION, local_dir=directory,
        allow_patterns=[
            "*.json", "*.safetensors", "sentencepiece.bpe.model", "1_Pooling/*.json", "README.md",
        ],
        ignore_patterns=["onnx/*", "openvino/*"],
    )
    files = {
        str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in directory.rglob("*")
        if path.is_file() and ".cache" not in path.parts and path.name != "manifest.json"
    }
    (directory / "manifest.json").write_text(json.dumps({
        "model_id": MODEL_ID, "revision": MODEL_REVISION, "sha256": files,
    }, indent=2))
    print(f"Prepared model snapshot with {len(files)} hashed files.")


def services():
    """Run with uv --env-file .env; preserve existing values."""
    updates = {}
    for key in ("QDRANT_API_KEY", "GRAFANA_PASSWORD", "METRICS_TOKEN"):
        if key not in os.environ:
            updates[key] = secrets.token_urlsafe(32)
        elif not os.environ[key]:
            raise ValueError(f"{key}_must_not_be_empty")
    with Path(".env").open("a") as stream:
        for key, value in updates.items():
            stream.write(f"{key}={value}\n")
    directory = Path("data/secrets")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / "metrics-token"
    if not path.exists():
        path.write_text(updates.get("METRICS_TOKEN") or os.environ["METRICS_TOKEN"])
        # Container prometheus UID can read the mounted file. Parent is 0700 on host.
        path.chmod(0o644)
    print("Service secrets prepared; values not printed.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["config", "model", "services"])
    args = parser.parse_args()
    {"config": local_config, "model": model, "services": services}[args.action]()


if __name__ == "__main__":
    main()
