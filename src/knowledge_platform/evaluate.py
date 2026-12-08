"""Small reproducible evaluation CLI; calibration cannot read the test split."""

import argparse
import hashlib
import json
from pathlib import Path

from knowledge_platform.routing import (
    EXAMPLES,
    MODEL_ID,
    MODEL_REVISION,
    EmbeddingRouter,
    decide,
)
from knowledge_platform.security import ROUTES

LABELS = (*ROUTES, "clarify", "unsupported")


def metrics(expected: list[str], predicted: list[str]) -> dict:
    if not expected or len(expected) != len(predicted):
        raise ValueError("invalid_evaluation")
    matrix = {true: dict.fromkeys(LABELS, 0) for true in LABELS}
    for true, prediction in zip(expected, predicted, strict=True):
        matrix[true][prediction] += 1
    f1 = {}
    for label in LABELS:
        tp = matrix[label][label]
        fp = sum(matrix[other][label] for other in LABELS if other != label)
        fn = sum(matrix[label][other] for other in LABELS if other != label)
        f1[label] = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0
    selected = sum(p in ROUTES for p in predicted)
    correct = sum(t == p and p in ROUTES for t, p in zip(expected, predicted, strict=True))
    oos = expected.count("unsupported")
    return {
        "n": len(expected), "macro_f1_routes": sum(f1[r] for r in ROUTES) / 3,
        "macro_f1_five_outcomes": sum(f1.values()) / 5,
        "coverage": selected / len(expected),
        "selective_accuracy": correct / selected if selected else None,
        "clarification_rate": predicted.count("clarify") / len(expected),
        "oos_rejection_recall": matrix["unsupported"]["unsupported"] / oos if oos else None,
        "oos_false_route_rate": sum(matrix["unsupported"][r] for r in ROUTES) / oos if oos else None,
        "confusion_matrix": matrix,
    }


def predict(scores, threshold, margin):
    results = [decide(row, threshold, margin) for row in scores]
    return [result.route or result.outcome for result in results]


def load_split(path):
    raw = path.read_bytes()
    rows = [json.loads(line) for line in raw.decode().splitlines() if line.strip()]
    labels = ["clarify" if row["label"] == "ambiguous" else row["label"] for row in rows]
    if any(label not in LABELS for label in labels):
        raise ValueError("invalid_labels")
    return rows, labels, hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["calibrate", "test"])
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--parameters", type=Path, default=Path("artifacts/routing-parameters.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    split = "validation" if args.mode == "calibrate" else "test"
    rows, labels, digest = load_split(Path("datasets") / f"{split}.jsonl")
    # These constructor values are not used in score extraction.
    router = EmbeddingRouter(args.model_path, .8, .03)
    scores = [router.scores(row["query"]) for row in rows]
    examples_hash = hashlib.sha256(json.dumps(EXAMPLES, sort_keys=True).encode()).hexdigest()
    if args.mode == "calibrate":
        best = None
        # Deterministic tie break: first (lowest threshold, lowest margin).
        for threshold in (n / 100 for n in range(65, 96)):
            for margin in (n / 1000 for n in range(5, 101, 5)):
                report = metrics(labels, predict(scores, threshold, margin))
                if best is None or report["macro_f1_five_outcomes"] > best[0]:
                    best = (report["macro_f1_five_outcomes"], threshold, margin)
        parameters = {
            "threshold": best[1], "margin": best[2], "validation_sha256": digest,
            "model_id": MODEL_ID, "revision": MODEL_REVISION, "examples_sha256": examples_hash,
        }
        args.parameters.parent.mkdir(parents=True, exist_ok=True)
        # Do not silently overwrite an earlier calibration after observing test.
        with args.parameters.open("x") as stream:
            json.dump(parameters, stream, indent=2)
    else:
        parameters = json.loads(args.parameters.read_text())
        if parameters["revision"] != MODEL_REVISION or parameters["examples_sha256"] != examples_hash:
            raise ValueError("calibration_mismatch")
    predictions = predict(scores, parameters["threshold"], parameters["margin"])
    output = {
        "split": split, "sha256": digest, "parameters": parameters,
        "metrics": metrics(labels, predictions),
        "predictions": [{"index": i, "expected": label, "predicted": prediction}
                        for i, (label, prediction) in enumerate(zip(labels, predictions, strict=True))],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as stream:
        json.dump(output, stream, indent=2, ensure_ascii=False)
    print(json.dumps(output["metrics"], indent=2))


if __name__ == "__main__":
    main()
