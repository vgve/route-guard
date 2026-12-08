"""Embedding routing: scores are cosine similarities, never probabilities."""

import math
from dataclasses import dataclass

from knowledge_platform.security import ROUTES

MODEL_ID = "intfloat/multilingual-e5-small"
MODEL_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
EXAMPLES = {
    "ticket_status": (
        "Какой статус заявки ТО-104?",
        "Завершён ли ремонт по заявке ТО-105?",
        "Покажи карточку обращения ТО-106",
    ),
    "instruction_search": (
        "Как очистить фильтр?",
        "Найди инструкцию по замене уплотнителя",
        "Как выполнить очистку оборудования?",
    ),
    "equipment_regulations": (
        "Какие регламенты относятся к модели X?",
        "Покажи связанные с оборудованием Y документы",
        "Какие нормативные документы действуют для модели Z?",
    ),
}


@dataclass(frozen=True)
class Decision:
    outcome: str
    route: str | None = None
    candidates: tuple[str, ...] = ()


def decide(scores: dict[str, float], threshold: float, margin: float) -> Decision:
    if set(scores) != set(ROUTES) or not all(math.isfinite(s) for s in scores.values()):
        raise ValueError("invalid_scores")
    if not -1 <= threshold <= 1 or not 0 < margin <= 2:
        raise ValueError("invalid_thresholds")
    ranked = sorted(scores, key=lambda route: (-scores[route], route))
    first, second = ranked[:2]
    if scores[first] < threshold:
        return Decision("unsupported")
    if scores[first] - scores[second] < margin:
        return Decision("clarify", candidates=tuple(ranked[:2]))
    return Decision("selected", route=first)


class EmbeddingRouter:
    def __init__(self, model_path: str, threshold: float, margin: float):
        import hashlib
        import json
        from pathlib import Path

        from sentence_transformers import SentenceTransformer

        # A local directory is mandatory: never fall back to a Hub download.
        if not Path(model_path).is_dir():
            raise ValueError("local_model_required")
        manifest = json.loads((Path(model_path) / "manifest.json").read_text())
        if manifest["model_id"] != MODEL_ID or manifest["revision"] != MODEL_REVISION:
            raise ValueError("model_revision_mismatch")
        for filename, digest in manifest["sha256"].items():
            path = Path(model_path) / filename
            if not path.resolve().is_relative_to(Path(model_path).resolve()):
                raise ValueError("invalid_model_manifest")
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError("model_checksum_mismatch")
        decide(dict.fromkeys(ROUTES, 0.0), threshold, margin)
        self.model = SentenceTransformer(
            model_path, device="cpu", local_files_only=True, trust_remote_code=False
        )
        self.model.max_seq_length = 512
        self.threshold, self.margin = threshold, margin
        self.references = {
            route: self.model.encode(
                ["query: " + text for text in texts], normalize_embeddings=True
            )
            for route, texts in EXAMPLES.items()
        }

    def scores(self, query: str) -> dict[str, float]:
        vector = self.model.encode("query: " + query, normalize_embeddings=True)
        return {
            route: float((references @ vector).max())
            for route, references in self.references.items()
        }

    def classify(self, query: str) -> Decision:
        return decide(self.scores(query), self.threshold, self.margin)
