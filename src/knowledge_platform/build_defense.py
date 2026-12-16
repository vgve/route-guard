"""Build an editable defense deck from the supplied OTUS PPTX (stdlib OOXML)."""

import argparse
import copy
import hashlib
import json
import posixpath
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
NS = {"a": A, "p": P, "r": R}
for prefix, uri in NS.items():
    ET.register_namespace(prefix, uri)

SLIDES = [
    ("RouteGuard", "Защищённый семантический маршрутизатор\nзапросов обслуживания оборудования",
     ["OTUS • ИИ-архитектор", "Локальный MVP • PDF-поиск • опциональная Ollama"], "title"),
    ("Цель и задачи проекта", "Найти нужные данные и сохранить границы доступа",
     ["Три намерения — три источника", "Ответ с проверяемым источником",
      "Роли operator / engineer", "Уточнение вместо случайного выбора",
      "Локальная работа и воспроизводимые проверки"], "list"),
    ("Архитектура: технологии и роли", "Модульный backend; отдельный локальный inference",
     ["PostgreSQL\nСтатус заявки", "Qdrant\nПоиск в PDF", "Neo4j\nСвязи регламентов"], "architecture"),
    ("LangGraph: нелинейный процесс", "Уточнение, авторизация и ограниченный повтор",
     ["Неоднозначность → clarification", "Выбор пользователя → повторная ACL",
      "Временный сбой → максимум 2 попытки", "Источник недоступен → явная ошибка",
      "Успешный PDF → optional generation"], "workflow"),
    ("Поиск действительно читает PDF", "12 файлов → 12 чанков в текущем учебном корпусе",
     ["pypdf: извлечение по страницам", "Чанки: 600 символов, overlap 80",
      "multilingual-e5-small → Qdrant", "Manifest задаёт ID и права",
      "Ответ: файл, страница, SHA-256"], "list"),
    ("Безопасность — на стороне сервера", "Классификатор и LLM не принимают решений о доступе",
     ["Непрозрачная сессия; роли на сервере", "Route ACL + data ACL",
      "Фильтр до top-k; проверка выдачи", "Параметризованные SQL / Cypher",
      "Уточнение: owner-bound, TTL, single-use"], "list"),
    ("Ollama: необязательный этап ответа", "Qwen3 1.7B • Q4_K_M • pinned digest • Metal",
     ["Только лучшая разрешённая выдержка", "Без инструментов и доступа к БД",
      "JSON-ответ и ссылка от сервера", "Одна попытка; deadline 30 секунд",
      "Сбой модели → исходные выдержки"], "list"),
    ("Что получилось: рабочий MVP", "Настоящие источники, UI и наблюдаемость",
     ["3 маршрута\nSQL / vector / graph", "52 теста PASS\nвключая real Ollama", "10 сцен видео\nреальный browser flow"], "cards"),
    ("Результаты оценки маршрутизации", "30 test-запросов; параметры выбраны на validation",
     ["0.741\nMacro-F1 маршрутов", "92.31%\nSelective accuracy", "43.33%\nAuto-routing coverage"], "quality"),
    ("Производительность и профиль стенда", "Baseline без генерации • M4 Pro / 24 GiB",
     ["C=1: SQL 38.28 / vector 13.01 / graph 46.12 useful RPS",
      "C=2: 95–97% busy / HTTP 429",
      "Один query одновременно; state в RAM",
      "Offline v1: только Python socket guard",
      "Следующий этап: quality / load / offline для Ollama"], "performance"),
    ("Результат и дорожная карта", "Локальный MVP: от запроса до ответа с источником",
     ["Три маршрута и воспроизводимый workflow",
      "Проверка доступа до передачи контекста",
      "Далее: новый holdout и grounding evaluation",
      "Затем: bounded queue и durable state",
      "Видео и отчёты фиксируют границы доказанного"], "list"),
    ("Спасибо за внимание!", "Вопросы и рекомендации",
     ["github.com/vgve/route-guard", "docs/adr • docs/reports • docs/runbooks",
      "Видео: 6:40, без звуковой дорожки", "Текст выступления — отдельный файл"], "closing"),
]


def xml(element):
    return ET.tostring(element, encoding="utf-8", xml_declaration=True)


def sub(parent, ns, tag, **attributes):
    return ET.SubElement(parent, f"{{{ns}}}{tag}", {k: str(v) for k, v in attributes.items()})


def shape(tree, identifier, x, y, w, h, text="", size=18, color="202033", fill=None, bold=False):
    sp = sub(tree, P, "sp")
    nv = sub(sp, P, "nvSpPr")
    sub(nv, P, "cNvPr", id=identifier, name=f"Content {identifier}")
    sub(nv, P, "cNvSpPr", txBox="1")
    sub(nv, P, "nvPr")
    props = sub(sp, P, "spPr")
    transform = sub(props, A, "xfrm")
    sub(transform, A, "off", x=round(x * 914400), y=round(y * 914400))
    sub(transform, A, "ext", cx=round(w * 914400), cy=round(h * 914400))
    sub(sub(props, A, "prstGeom", prst="rect"), A, "avLst")
    if fill:
        sub(sub(props, A, "solidFill"), A, "srgbClr", val=fill)
    else:
        sub(props, A, "noFill")
    sub(sub(props, A, "ln"), A, "noFill")
    body = sub(sp, P, "txBody")
    sub(body, A, "bodyPr", wrap="square", lIns="0", rIns="0", tIns="0", bIns="0")
    sub(body, A, "lstStyle")
    for line in text.split("\n"):
        paragraph = sub(body, A, "p")
        props = sub(paragraph, A, "pPr")
        sub(sub(props, A, "lnSpc"), A, "spcPct", val="115000")
        sub(props, A, "buNone")
        run = sub(paragraph, A, "r")
        run_props = sub(run, A, "rPr", lang="ru-RU", sz=size * 100, b="1" if bold else "0")
        sub(sub(run_props, A, "solidFill"), A, "srgbClr", val=color)
        sub(run_props, A, "latin", typeface="Arial")
        sub(run, A, "t").text = line
    return sp


def relationships(rows):
    root = ET.Element(f"{{{PKG}}}Relationships")
    for identifier, kind, target in rows:
        ET.SubElement(root, f"{{{PKG}}}Relationship", {
            "Id": identifier, "Type": R + "/" + kind, "Target": target,
        })
    return xml(root)


def build(template: Path, output: Path):
    with zipfile.ZipFile(template) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    source = ET.fromstring(parts["ppt/slides/slide1.xml"])
    source_tree = source.find("p:cSld/p:spTree", NS)
    pictures = [copy.deepcopy(node) for node in source_tree if node.tag == f"{{{P}}}pic"]
    presentation = ET.Element(f"{{{P}}}presentation")
    masters = sub(presentation, P, "sldMasterIdLst")
    master = sub(masters, P, "sldMasterId", id="2147483648")
    master.set(f"{{{R}}}id", "rId1")
    slides = sub(presentation, P, "sldIdLst")
    rels = [("rId1", "slideMaster", "slideMasters/slideMaster1.xml")]
    content_types = ET.fromstring(parts["[Content_Types].xml"])
    # Old slide/notes parts are removed by relationship reachability below.
    for item in list(content_types):
        if item.attrib.get("PartName", "").startswith(("/ppt/slides/", "/ppt/notesSlides/")):
            content_types.remove(item)
    outline = ["# Презентация RouteGuard\n"]
    for index, (title, subtitle, lines, kind) in enumerate(SLIDES, 1):
        slide = copy.deepcopy(source)
        tree = slide.find("p:cSld/p:spTree", NS)
        for node in list(tree)[2:]:
            tree.remove(node)
        # Keep the actual supplied template's gradient / logo / decorative arrow on the cover.
        if kind == "title":
            for picture in pictures:
                tree.append(copy.deepcopy(picture))
            shape(tree, 500, .65, 1.15, 8.3, .7, title, 38, "FFFFFF", bold=True)
            shape(tree, 501, .65, 2.05, 7.5, 1.3, subtitle, 23, "FFFFFF")
            shape(tree, 502, .65, 4.25, 7.2, .9, "\n".join(lines), 15, "FFFFFF")
        else:
            shape(tree, 500, 0, 0, 10, 5.625, fill="F7F7FB")
            shape(tree, 501, 0, 0, 10, 1.05, fill="4A25B8")
            shape(tree, 502, .5, .25, 8.9, .55, title, 27, "FFFFFF", bold=True)
            shape(tree, 503, .5, 1.25, 9, .65, subtitle, 17, "554C72")
            shape(tree, 504, .5, 5.25, 8, .22, "OTUS • ИИ-архитектор   |   RouteGuard   |   Учебные синтетические данные", 9, "6B6580")
            shape(tree, 505, 9.1, 5.2, .5, .3, f"{index:02}", 12, "4A25B8")
            if kind in {"architecture", "cards", "quality"}:
                top = 2.8 if kind == "architecture" else 2.25
                if kind == "architecture":
                    shape(tree, 510, .5, 2, 9, .5, "UI → FastAPI / ACL → multilingual-e5 → LangGraph", 20, "4A25B8", bold=True)
                for column, line in enumerate(lines):
                    x = .5 + column * 3.05
                    shape(tree, 520 + column * 2, x, top, 2.85, 1.4, fill="E9E2FA")
                    shape(tree, 521 + column * 2, x + .15, top + .25, 2.55, 1.0, line, 18, "36206A", bold=True)
                foot = {
                    "architecture": "PDF + ACL → optional Ollama     |     OTel → Jaeger / Prometheus / Grafana",
                    "cards": "Реальные retry trace, отказ Ollama и восстановление; исходные PDF сохранены.",
                    "quality": "Selective routing: ответ или уточнение. Similarity — мера сходства.",
                }[kind]
                shape(tree, 540, .5, 4.55, 9, .6, foot, 15, "554C72")
            else:
                for row, line in enumerate(lines):
                    size = 17 if kind in {"performance", "workflow"} else 18
                    shape(tree, 550 + row * 2, .5, 2.05 + row * .58, .12, .32, fill="7040D0")
                    shape(tree, 551 + row * 2, .85, 2.02 + row * .58, 8.7, .5, line, size)
        for child in list(slide):
            if child.tag in {f"{{{P}}}timing", f"{{{P}}}transition", f"{{{P}}}extLst"}:
                slide.remove(child)
        name = f"ppt/slides/slide{index}.xml"
        parts[name] = xml(slide)
        parts[f"ppt/slides/_rels/slide{index}.xml.rels"] = relationships([
            ("rId1", "slideLayout", "../slideLayouts/slideLayout2.xml"),
            ("rId3", "image", "../media/image6.png"),
            ("rId4", "image", "../media/image8.png"),
            ("rId5", "image", "../media/image32.png"),
        ])
        slide_id = sub(slides, P, "sldId", id=255 + index)
        slide_id.set(f"{{{R}}}id", f"rId{index + 1}")
        rels.append((f"rId{index + 1}", "slide", f"slides/slide{index}.xml"))
        ET.SubElement(content_types, f"{{{CT}}}Override", {
            "PartName": "/" + name,
            "ContentType": "application/vnd.openxmlformats-officedocument.presentationml.slide+xml",
        })
        outline.append(f"## {index}. {title}\n\n{subtitle}\n\n" + "\n".join(f"- {s.replace(chr(10), ': ')}" for s in lines) + "\n")
    sub(presentation, P, "sldSz", cx="9144000", cy="5143500")
    sub(presentation, P, "notesSz", cx="6858000", cy="9144000")
    parts["ppt/presentation.xml"] = xml(presentation)
    parts["ppt/_rels/presentation.xml.rels"] = relationships(rels)
    parts["_rels/.rels"] = relationships([("rId1", "officeDocument", "ppt/presentation.xml")])
    # Retain only reachable package parts; no unused student examples/notes/metadata.
    reachable = set()

    def visit(name):
        if name in reachable:
            return
        if name not in parts:
            raise ValueError("missing_template_relationship_target")
        reachable.add(name)
        parent, base = posixpath.split(name)
        relation = posixpath.join(parent, "_rels", base + ".rels")
        if relation in parts:
            reachable.add(relation)
            for rel in ET.fromstring(parts[relation]):
                if rel.attrib.get("TargetMode") != "External":
                    visit(posixpath.normpath(posixpath.join(parent, rel.attrib["Target"])))

    visit("ppt/presentation.xml")
    reachable.add("_rels/.rels")
    for entry in list(content_types):
        if entry.tag.endswith("Override") and entry.attrib["PartName"].lstrip("/") not in reachable:
            content_types.remove(entry)
    parts["[Content_Types].xml"] = xml(content_types)
    reachable.add("[Content_Types].xml")
    output.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(output / "routeguard-defense.pptx", "x", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(reachable):
            archive.writestr(name, parts[name])
    (output / "slides.md").write_text("\n".join(outline))
    (output / "presentation-build.json").write_text(json.dumps({
        "template_sha256": hashlib.sha256(template.read_bytes()).hexdigest(),
        "slides": len(SLIDES), "builder": "stdlib OOXML; original template media/master/layout",
        "font": "Arial (installed; no font download)",
    }, indent=2) + "\n")
    print(f"Built {len(SLIDES)} editable slides: {output / 'routeguard-defense.pptx'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    build(arguments.template, arguments.output)
