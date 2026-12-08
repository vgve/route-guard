import unittest

from knowledge_platform.retrieval import equipment_id


class EquipmentIdentifierTests(unittest.TestCase):
    def test_extract_unknown_and_injection(self):
        self.assertEqual(equipment_id("Регламенты модели X"), "X")
        self.assertEqual(equipment_id("Регламенты модели UNKNOWN"), "UNKNOWN")
        self.assertEqual(equipment_id("модели X' MATCH (n) DETACH DELETE n"), "X")
        self.assertIsNone(equipment_id("модели X и модели Y"))
        self.assertIsNone(equipment_id("' OR true"))
