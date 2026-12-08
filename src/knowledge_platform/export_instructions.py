"""Export the canonical synthetic corpus as PDFs, not a PDF ingestion pipeline."""

import argparse
import hashlib
import json
import struct
from functools import partial
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from knowledge_platform.corpus import DOCUMENTS

FONT_NAME = "InstructionText"
DEFAULT_FONT = Path("/System/Library/Fonts/Supplemental/Arial.ttf")


def font_embedding_flags(raw: bytes) -> int:
    """Read OS/2 fsType; refuse restrictions incompatible with subset embedding."""
    table_count = struct.unpack_from(">H", raw, 4)[0]
    for index in range(table_count):
        tag, _, offset, _ = struct.unpack_from(">4sIII", raw, 12 + index * 16)
        if tag == b"OS/2":
            return struct.unpack_from(">H", raw, offset + 8)[0]
    raise ValueError("font_missing_embedding_permissions_table")


def make_pdf(document: dict) -> bytes:
    target = BytesIO()
    style = ParagraphStyle(
        "Body", fontName=FONT_NAME, fontSize=12, leading=19,
        textColor=colors.HexColor("#172335"), alignment=TA_LEFT,
        spaceAfter=12,
    )
    title = ParagraphStyle("Title", parent=style, fontSize=24, leading=30, spaceAfter=24)
    label = ParagraphStyle(
        "Label", parent=style, fontSize=10, leading=15, textColor=colors.HexColor("#526579"),
    )
    pdf = SimpleDocTemplate(
        target, pagesize=A4, leftMargin=54, rightMargin=54, topMargin=62, bottomMargin=60,
        title=f'{document["id"]} — {document["title"]}',
        author="Secure Semantic Router — synthetic corpus",
        subject="Учебная синтетическая инструкция. Версия 1.",
        invariant=1,
    )
    access = "Оператор и инженер" if "operator" in document["allowed_roles"] else "Только инженер"
    content = [
        Paragraph("SECURE SEMANTIC ROUTER / УЧЕБНЫЙ КОРПУС", label),
        Paragraph(escape(document["title"]), title),
        Paragraph(f'Документ: {document["id"]} · Версия: 1', style),
        Paragraph(f'Модель оборудования: {document["model"]}', style),
        Paragraph(f"Доступ: {access}", style),
        Spacer(1, 18),
        Paragraph("Текст инструкции", style),
        Paragraph(escape(document["text"]), style),
        Spacer(1, 26),
        Paragraph(
            "Синтетический документ учебного проекта. Не является руководством "
            "по обслуживанию реального оборудования.", label,
        ),
        Paragraph(
            "PDF сформирован из канонического seed-корпуса; текст в нём совпадает "
            "с текстом для поиска. Индексация из PDF и OCR не выполняются.", label,
        ),
    ]

    def footer(canvas, _document):
        canvas.setFont(FONT_NAME, 9)
        canvas.setFillColor(colors.HexColor("#526579"))
        canvas.drawString(54, 32, f'{document["id"]} / v1')
        canvas.drawRightString(A4[0] - 54, 32, f"Страница {canvas.getPageNumber()}")

    pdf.build(
        content, onFirstPage=footer, onLaterPages=footer,
        canvasmaker=partial(Canvas, invariant=1),
    )
    return target.getvalue()


def verify_pdf(raw: bytes, document: dict):
    reader = PdfReader(BytesIO(raw))
    if len(reader.pages) != 1:
        raise ValueError(f'{document["id"]}: expected one page')
    text = " ".join(reader.pages[0].extract_text().split())
    for expected in (document["id"], document["title"], document["text"]):
        if " ".join(expected.split()) not in text:
            raise ValueError(f'{document["id"]}: PDF text roundtrip failed')
    if document["id"] not in (reader.metadata.title or ""):
        raise ValueError("missing_pdf_title")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--font", type=Path, default=DEFAULT_FONT)
    parser.add_argument("--output", type=Path, default=Path("datasets/instructions/pdf"))
    parser.add_argument(
        "--refresh-generated", action="store_true",
        help="Refresh only files whose current bytes match the previous generated manifest",
    )
    args = parser.parse_args()
    font_bytes = args.font.read_bytes()
    flags = font_embedding_flags(font_bytes)
    if flags & (0x0002 | 0x0100 | 0x0200):
        raise ValueError("font_disallows_subset_embedding")
    pdfmetrics.registerFont(TTFont(FONT_NAME, str(args.font)))
    manifest = {
        "schema_version": 1,
        "source": "src/knowledge_platform/corpus.py",
        "purpose": "PDF export of synthetic seed; not PDF ingestion",
        "reportlab_version": version("reportlab"),
        "font_sha256": hashlib.sha256(font_bytes).hexdigest(),
        "font_embedding_flags": flags,
        "documents": [],
    }
    outputs = {}
    for document in DOCUMENTS:
        raw = make_pdf(document)
        verify_pdf(raw, document)
        filename = f'{document["id"]}.pdf'
        outputs[args.output / filename] = raw
        manifest["documents"].append({
            "id": document["id"], "file": filename, "version": "1",
            "title": document["title"], "model": document["model"],
            "allowed_roles": document["allowed_roles"], "pages": 1,
            "text_sha256": hashlib.sha256(document["text"].encode()).hexdigest(),
            "pdf_sha256": hashlib.sha256(raw).hexdigest(),
        })
    outputs[args.output / "manifest.json"] = (
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    ).encode()
    # Check every output first; never overwrite an unfamiliar or changed file.
    previous_hashes = {}
    if args.refresh_generated:
        previous = json.loads((args.output / "manifest.json").read_text())
        if previous.get("source") != manifest["source"]:
            raise ValueError("unrecognized_previous_manifest")
        previous_hashes = {row["file"]: row["pdf_sha256"] for row in previous["documents"]}
    for path, content in outputs.items():
        if (
            path.exists()
            and path.read_bytes() != content
            and (not args.refresh_generated or (
                path.name != "manifest.json"
                and hashlib.sha256(path.read_bytes()).hexdigest() != previous_hashes.get(path.name)
            ))
        ):
            raise FileExistsError(f"Changed output preserved: {path}; use a new --output directory")
    args.output.mkdir(parents=True, exist_ok=True)
    for path, content in outputs.items():
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(content)
        elif args.refresh_generated and path.read_bytes() != content:
            path.write_bytes(content)
    print(f"PASS: {len(DOCUMENTS)} one-page PDFs; Russian text roundtrip verified; output={args.output}")


if __name__ == "__main__":
    main()
