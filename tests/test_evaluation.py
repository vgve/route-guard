import unittest
from pathlib import Path

from knowledge_platform.evaluate import load_split, metrics
from knowledge_platform.routing import EXAMPLES


class EvaluationTests(unittest.TestCase):
    def test_abstention_counts_as_false_negative(self):
        result = metrics(
            ["ticket_status", "instruction_search", "equipment_regulations", "unsupported"],
            ["clarify", "instruction_search", "equipment_regulations", "ticket_status"],
        )
        self.assertAlmostEqual(result["macro_f1_routes"], 2 / 3)
        self.assertAlmostEqual(result["selective_accuracy"], 2 / 3)
        self.assertEqual(result["oos_false_route_rate"], 1)

    def test_no_selected_queries(self):
        result = metrics(["ticket_status"], ["unsupported"])
        self.assertIsNone(result["selective_accuracy"])
        self.assertEqual(result["macro_f1_routes"], 0)

    def test_split_disjointness(self):
        validation, _, _ = load_split(Path("datasets/validation.jsonl"))
        test, _, _ = load_split(Path("datasets/test.jsonl"))
        references = {text.casefold() for texts in EXAMPLES.values() for text in texts}
        v = {row["query"].casefold() for row in validation}
        t = {row["query"].casefold() for row in test}
        self.assertEqual(len(v), len(validation))
        self.assertEqual(len(t), len(test))
        self.assertFalse(v & t or references & (v | t))
