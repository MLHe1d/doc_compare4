"""Парсер .docx (zipfile + xml.etree)"""
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

def read_docx(path: Path) -> dict:
    sections = {}
    current_heading = "__document__"
    paragraphs = []

    with zipfile.ZipFile(path) as z:
        with z.open("word/document.xml") as f:
            tree = ET.parse(f)

    body = tree.getroot().find(f".//{NS}body")
    if body is None:
        return {"__document__": ""}

    for para in body.findall(f".//{NS}p"):
        # Определяем стиль
        pPr = para.find(f".//{NS}pPr")
        style = ""
        if pPr is not None:
            pStyle = pPr.find(f"{NS}pStyle")
            if pStyle is not None:
                style = pStyle.get(f"{NS}val", "")

        # Текст абзаца
        runs = para.findall(f".//{NS}t")
        text = "".join(r.text or "" for r in runs).strip()

        # Заголовки -> новая секция
        if style and ("Heading" in style or "heading" in style or
                      style.startswith("1") or style.startswith("2")):
            if paragraphs:
                sections[current_heading] = "\n".join(paragraphs)
            current_heading = text or f"Раздел {len(sections)+1}"
            paragraphs = []
        elif text:
            paragraphs.append(text)

    if paragraphs:
        sections[current_heading] = "\n".join(paragraphs)

    return sections if sections else {"__document__": ""}
