"""PDF bytes, provenance and manifest validation (no model or DB required)."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from reportlab.pdfgen.canvas import Canvas

from knowledge_platform.ingest_pdf import load_chunks


class PdfTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.pdf = self.root / "manual.pdf"
        canvas = Canvas(str(self.pdf))
        canvas.drawString(40, 750, "Unique PDF-only maintenance procedure.")
        canvas.showPage()
        canvas.drawString(40, 750, "Second page: replace the cartridge.")
        canvas.save()
        self.row = {
            "id": "DOC-123", "file": "manual.pdf", "title": "Maintenance",
            "version": "2", "allowed_roles": ["engineer"],
            "pdf_sha256": hashlib.sha256(self.pdf.read_bytes()).hexdigest(),
        }
        self.manifest = self.root / "manifest.json"

    def load(self):
        self.manifest.write_text(json.dumps({"schema_version": 1, "documents": [self.row]}))
        return load_chunks(self.manifest)

    def test_reads_actual_pdf_pages_without_corpus(self):
        with patch("knowledge_platform.corpus.DOCUMENTS", []):
            chunks = self.load()
        self.assertEqual(len(chunks), 2)
        self.assertIn("Unique PDF-only", chunks[0]["text"])
        self.assertIn("replace the cartridge", chunks[1]["text"])
        self.assertEqual([chunk["page"] for chunk in chunks], [1, 2])
        self.assertEqual(chunks[0]["allowed_roles"], ["engineer"])
        self.assertEqual(chunks, self.load())
        self.assertNotEqual(chunks[0]["chunk_id"], chunks[1]["chunk_id"])

    def test_rejects_changed_bytes(self):
        self.pdf.write_bytes(self.pdf.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "hash_mismatch"):
            self.load()

    def test_rejects_path_traversal_and_unknown_acl(self):
        for field, value in [("file", "../manual.pdf"), ("allowed_roles", []),
                             ("allowed_roles", ["admin"])]:
            with self.subTest(field=field, value=value):
                old = self.row[field]
                self.row[field] = value
                with self.assertRaises(ValueError):
                    self.load()
                self.row[field] = old

    def test_rejects_image_only_page(self):
        canvas = Canvas(str(self.pdf))
        canvas.rect(40, 40, 100, 100)
        canvas.showPage()
        canvas.save()
        self.row["pdf_sha256"] = hashlib.sha256(self.pdf.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "text_missing"):
            self.load()

    def test_long_page_chunking_is_bounded_and_complete(self):
        text = " ".join(f"word{i}" for i in range(400))
        canvas = Canvas(str(self.pdf))
        canvas.drawString(40, 750, text)
        canvas.save()
        self.row["pdf_sha256"] = hashlib.sha256(self.pdf.read_bytes()).hexdigest()
        chunks = self.load()
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk["text"]) <= 600 for chunk in chunks))
        restored = chunks[0]["text"] + "".join(chunk["text"][80:] for chunk in chunks[1:])
        self.assertEqual(restored, text)
