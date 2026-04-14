"""
pdf_report.py — Генератор PDF-отчёта сравнения документов.
Использует reportlab. Встроенные шрифты DejaVu (поддержка кириллицы).
"""

import os
from datetime import datetime
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether, PageBreak
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# ── Шрифты с кириллицей ───────────────────────────────────────
_FONT_DIR = "/usr/share/fonts/truetype/dejavu"
_FONTS_REGISTERED = False

def _register_fonts():
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return ("DejaVu", "DejaVu-Bold", "DejaVuMono")
    # На Windows ищем шрифты в системных папках
    candidates = [
        _FONT_DIR,
        r"C:\Windows\Fonts",
        str(Path.home() / "fonts"),
    ]
    font_dir = None
    for d in candidates:
        if os.path.isdir(d) and os.path.exists(os.path.join(d, "DejaVuSans.ttf")):
            font_dir = d
            break

    if font_dir:
        pdfmetrics.registerFont(TTFont("DejaVu",      os.path.join(font_dir, "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", os.path.join(font_dir, "DejaVuSans-Bold.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVuMono",  os.path.join(font_dir, "DejaVuSansMono.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVuMono-Bold", os.path.join(font_dir, "DejaVuSansMono-Bold.ttf")))
        _FONTS_REGISTERED = True
        return ("DejaVu", "DejaVu-Bold", "DejaVuMono")

    # Запасной вариант — Helvetica (без кириллицы, но хоть что-то)
    return ("Helvetica", "Helvetica-Bold", "Courier")

# ── Цвета ─────────────────────────────────────────────────────
C_BLUE       = colors.HexColor("#2563eb")
C_BLUE_DARK  = colors.HexColor("#1e40af")
C_BLUE_LIGHT = colors.HexColor("#dbeafe")
C_GREEN      = colors.HexColor("#16a34a")
C_GREEN_BG   = colors.HexColor("#f0fdf4")
C_GREEN_BDR  = colors.HexColor("#bbf7d0")
C_RED        = colors.HexColor("#dc2626")
C_RED_BG     = colors.HexColor("#fef2f2")
C_RED_BDR    = colors.HexColor("#fecaca")
C_ORANGE     = colors.HexColor("#d97706")
C_ORANGE_BG  = colors.HexColor("#fffbeb")
C_GRAY       = colors.HexColor("#6b7280")
C_GRAY_LIGHT = colors.HexColor("#f3f4f6")
C_GRAY_BDR   = colors.HexColor("#e5e7eb")
C_WHITE      = colors.white
C_BLACK      = colors.HexColor("#111827")


def _styles(fn, fb, fm):
    """Возвращает словарь стилей."""
    return {
        "h1": ParagraphStyle("h1", fontName=fb, fontSize=18,
                             textColor=C_WHITE, leading=22, spaceAfter=0),
        "h2": ParagraphStyle("h2", fontName=fb, fontSize=13,
                             textColor=C_BLUE_DARK, leading=17, spaceAfter=4),
        "h3": ParagraphStyle("h3", fontName=fb, fontSize=10,
                             textColor=C_BLACK, leading=14, spaceAfter=2),
        "body": ParagraphStyle("body", fontName=fn, fontSize=9,
                               textColor=C_BLACK, leading=13, spaceAfter=2),
        "small": ParagraphStyle("small", fontName=fn, fontSize=8,
                                textColor=C_GRAY, leading=11),
        "mono": ParagraphStyle("mono", fontName=fm, fontSize=8,
                               textColor=C_BLACK, leading=11),
        "mono_del": ParagraphStyle("mono_del", fontName=fm, fontSize=8,
                                   textColor=C_RED, leading=11),
        "mono_add": ParagraphStyle("mono_add", fontName=fm, fontSize=8,
                                   textColor=C_GREEN, leading=11),
        "mono_ctx": ParagraphStyle("mono_ctx", fontName=fm, fontSize=8,
                                   textColor=C_GRAY, leading=11),
        "badge_add": ParagraphStyle("badge_add", fontName=fb, fontSize=8,
                                    textColor=C_GREEN, leading=10),
        "badge_del": ParagraphStyle("badge_del", fontName=fb, fontSize=8,
                                    textColor=C_RED, leading=10),
        "badge_mod": ParagraphStyle("badge_mod", fontName=fb, fontSize=8,
                                    textColor=C_ORANGE, leading=10),
        "center": ParagraphStyle("center", fontName=fn, fontSize=9,
                                  alignment=TA_CENTER, textColor=C_GRAY, leading=12),
    }


def _stat_table(pairs, styles):
    """Итоговые счётчики в виде таблицы."""
    grand_add  = sum(d.total_additions  for _, _, d in pairs)
    grand_del  = sum(d.total_deletions  for _, _, d in pairs)
    grand_chng = sum(d.total_changes    for _, _, d in pairs)

    fn, fb, _ = _fn_fb_fm()

    def cell(num, label, color):
        return [
            Paragraph(f'<font color="{color.hexval()}" size="18"><b>{num}</b></font>',
                      ParagraphStyle("n", fontName=fb, fontSize=18,
                                     alignment=TA_CENTER, leading=22)),
            Paragraph(label, ParagraphStyle("l", fontName=fn, fontSize=8,
                                            textColor=C_GRAY, alignment=TA_CENTER)),
        ]

    data = [[
        cell(str(len(pairs)),  "пар документов",  C_BLUE),
        cell(str(grand_chng),  "изменений всего", C_ORANGE),
        cell(f"+{grand_add}",  "строк добавлено", C_GREEN),
        cell(f"−{grand_del}",  "строк удалено",   C_RED),
    ]]

    col_w = (A4[0] - 40*mm) / 4
    t = Table(data, colWidths=[col_w]*4, rowHeights=[None])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), C_WHITE),
        ("BOX",        (0,0), (-1,-1), 0.5, C_GRAY_BDR),
        ("INNERGRID",  (0,0), (-1,-1), 0.5, C_GRAY_BDR),
        ("VALIGN",     (0,0), (-1,-1), "MIDDLE"),
        ("ALIGN",      (0,0), (-1,-1), "CENTER"),
        ("TOPPADDING", (0,0), (-1,-1), 8),
        ("BOTTOMPADDING", (0,0), (-1,-1), 8),
        ("ROUNDEDCORNERS", [4]),
    ]))
    return t


_FONT_NAMES = ("Helvetica", "Helvetica-Bold", "Courier")  # fallback

def _fn_fb_fm():
    """Регистрирует шрифты и возвращает (normal, bold, mono)."""
    result = _register_fonts()
    return result if result else _FONT_NAMES


def _similarity_bar_table(similarity: float, fn, fb):
    """Полоска схожести в виде мини-таблицы."""
    pct = int(similarity * 100)
    color = C_GREEN if pct > 80 else C_ORANGE if pct > 50 else C_RED
    filled = int(similarity * 40)
    empty  = 40 - filled

    bar_data = [[
        Paragraph(f'<font name="{fb}">Схожесть:</font>', 
                  ParagraphStyle("s", fontName=fn, fontSize=8, textColor=C_GRAY, leading=10)),
        # Заполненная часть
        "",
        # Пустая часть
        "",
        Paragraph(f'<font color="{color.hexval()}"><b>{pct}%</b></font>',
                  ParagraphStyle("p", fontName=fb, fontSize=9, textColor=color,
                                 alignment=TA_RIGHT, leading=11)),
    ]]
    bar_t = Table(bar_data,
                  colWidths=[22*mm, filled*0.6*mm if filled else 0.1,
                              empty*0.6*mm if empty else 0.1, 15*mm],
                  rowHeights=[8])
    bar_t.setStyle(TableStyle([
        ("BACKGROUND", (1,0), (1,0), color),
        ("BACKGROUND", (2,0), (2,0), C_GRAY_BDR),
        ("VALIGN",     (0,0), (-1,-1), "MIDDLE"),
        ("LEFTPADDING",  (0,0), (-1,-1), 2),
        ("RIGHTPADDING", (0,0), (-1,-1), 2),
        ("TOPPADDING",   (0,0), (-1,-1), 0),
        ("BOTTOMPADDING",(0,0), (-1,-1), 0),
    ]))
    return bar_t


def _hunk_table(hunk, styles):
    """Таблица «Было / Стало» для одного блока изменений."""
    def make_cell_lines(lines, prefix, style):
        if not lines:
            return [Paragraph("— пусто —",
                              ParagraphStyle("e", fontName=styles["small"].fontName,
                                             fontSize=8, textColor=C_GRAY,
                                             fontStyle="italic", leading=10))]
        result = []
        for l in lines:
            # Экранируем XML-символы для Paragraph
            safe = l.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            result.append(Paragraph(f"{prefix} {safe}", style))
        return result

    ctx_lines = [
        Paragraph(("  " + l).replace("&","&amp;").replace("<","&lt;").replace(">","&gt;"),
                  styles["mono_ctx"])
        for l in hunk.context_before
    ]
    ctx_after_lines = [
        Paragraph(("  " + l).replace("&","&amp;").replace("<","&lt;").replace(">","&gt;"),
                  styles["mono_ctx"])
        for l in hunk.context_after
    ]

    old_cell = ctx_lines + make_cell_lines(hunk.old_lines, "−", styles["mono_del"]) + ctx_after_lines
    new_cell = ctx_lines + make_cell_lines(hunk.new_lines, "+", styles["mono_add"]) + ctx_after_lines

    col_w = (A4[0] - 40*mm - 4*mm) / 2
    data = [
        # Заголовок
        [Paragraph("✕  Было", ParagraphStyle("hd", fontName=styles["h3"].fontName,
                                               fontSize=8, textColor=C_RED, leading=10)),
         Paragraph("✓  Стало", ParagraphStyle("hd", fontName=styles["h3"].fontName,
                                               fontSize=8, textColor=C_GREEN, leading=10))],
        # Содержимое
        [old_cell, new_cell],
    ]

    t = Table(data, colWidths=[col_w, col_w], repeatRows=1)
    t.setStyle(TableStyle([
        # Заголовок
        ("BACKGROUND",    (0,0), (0,0), C_RED_BG),
        ("BACKGROUND",    (1,0), (1,0), C_GREEN_BG),
        ("TEXTCOLOR",     (0,0), (0,0), C_RED),
        ("TEXTCOLOR",     (1,0), (1,0), C_GREEN),
        ("FONTNAME",      (0,0), (-1,0), styles["h3"].fontName),
        ("FONTSIZE",      (0,0), (-1,0), 8),
        ("TOPPADDING",    (0,0), (-1,0), 4),
        ("BOTTOMPADDING", (0,0), (-1,0), 4),
        # Содержимое
        ("BACKGROUND",    (0,1), (0,1), C_RED_BG),
        ("BACKGROUND",    (1,1), (1,1), C_GREEN_BG),
        ("VALIGN",        (0,0), (-1,-1), "TOP"),
        ("TOPPADDING",    (0,1), (-1,1), 4),
        ("BOTTOMPADDING", (0,1), (-1,1), 4),
        ("LEFTPADDING",   (0,0), (-1,-1), 5),
        ("RIGHTPADDING",  (0,0), (-1,-1), 5),
        # Границы
        ("BOX",           (0,0), (-1,-1), 0.5, C_GRAY_BDR),
        ("LINEABOVE",     (0,1), (-1,1), 0.5, C_GRAY_BDR),
        ("LINEAFTER",     (0,0), (0,-1), 0.5, C_GRAY_BDR),
    ]))
    return t


def _section_block(sd, styles, fn, fb, fm):
    """Блок одной секции (добавлена/удалена/изменена)."""
    elements = []

    status_map = {
        "added":    (C_GREEN_BG,  C_GREEN,  C_GREEN_BDR, "✚  Добавлена"),
        "removed":  (C_RED_BG,    C_RED,    C_RED_BDR,   "✕  Удалена"),
        "modified": (C_ORANGE_BG, C_ORANGE, C_GRAY_BDR,  "✎  Изменена"),
    }
    bg, fg, bdr, label = status_map.get(
        sd.status, (C_GRAY_LIGHT, C_GRAY, C_GRAY_BDR, "✔  Без изменений"))

    # Заголовок секции
    sec_name = sd.section.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
    header_data = [[
        Paragraph(f'<font name="{fb}">{sec_name}</font>',
                  ParagraphStyle("sh", fontName=fb, fontSize=10,
                                 textColor=C_BLACK, leading=13)),
        Paragraph(label,
                  ParagraphStyle("sl", fontName=fb, fontSize=8,
                                 textColor=fg, alignment=TA_RIGHT, leading=10)),
    ]]
    avail_w = A4[0] - 40*mm
    header_t = Table(header_data, colWidths=[avail_w * 0.7, avail_w * 0.3])
    header_t.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (-1,-1), bg),
        ("TOPPADDING",    (0,0), (-1,-1), 6),
        ("BOTTOMPADDING", (0,0), (-1,-1), 6),
        ("LEFTPADDING",   (0,0), (0,-1), 8),
        ("RIGHTPADDING",  (-1,0), (-1,-1), 8),
        ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
        ("LINEBELOW",     (0,0), (-1,-1), 0.5, bdr),
        ("BOX",           (0,0), (-1,-1), 0.5, bdr),
    ]))
    elements.append(header_t)

    # Тело секции
    body_elements = []

    if sd.status in ("added", "removed"):
        text = sd.new_text if sd.status == "added" else sd.old_text
        preview = text[:600]
        safe = preview.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
        color = C_GREEN if sd.status == "added" else C_RED
        body_elements.append(
            Paragraph(safe,
                      ParagraphStyle("prev", fontName=fm, fontSize=8,
                                     textColor=color, leading=11, leftIndent=8))
        )
        if len(text) > 600:
            body_elements.append(
                Paragraph(f"… ещё {len(text)-600} символов",
                          ParagraphStyle("more", fontName=fn, fontSize=7,
                                         textColor=C_GRAY, leading=10, leftIndent=8))
            )

    elif sd.status == "modified":
        body_elements.append(_similarity_bar_table(sd.similarity, fn, fb))
        body_elements.append(Spacer(1, 3))
        for i, hunk in enumerate(sd.hunks, 1):
            body_elements.append(
                Paragraph(f"Изменение {i}:",
                          ParagraphStyle("hi", fontName=fn, fontSize=8,
                                         textColor=C_GRAY, leading=10))
            )
            body_elements.append(Spacer(1, 2))
            body_elements.append(_hunk_table(hunk, styles))
            body_elements.append(Spacer(1, 4))

    if body_elements:
        # Оборачиваем в таблицу с фоном и отступами
        inner = Table([[body_elements]], colWidths=[avail_w])
        inner.setStyle(TableStyle([
            ("BACKGROUND",    (0,0), (-1,-1), C_WHITE),
            ("LEFTPADDING",   (0,0), (-1,-1), 8),
            ("RIGHTPADDING",  (0,0), (-1,-1), 8),
            ("TOPPADDING",    (0,0), (-1,-1), 6),
            ("BOTTOMPADDING", (0,0), (-1,-1), 6),
            ("BOX",           (0,0), (-1,-1), 0.5, bdr),
            ("LINEABOVE",     (0,0), (-1,0), 0, C_WHITE),  # убираем верхнюю (уже есть у header)
        ]))
        elements.append(inner)

    elements.append(Spacer(1, 6))
    return elements


def generate_pdf_report(results: list, output_path: str) -> str:
    """
    Генерирует PDF-отчёт и сохраняет в output_path.
    results: [(old_name, new_name, DocumentDiff), ...]
    Возвращает путь к файлу.
    """
    fn, fb, fm = _register_fonts()
    styles = _styles(fn, fb, fm)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    # ── Настройка страницы ────────────────────────────────────
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=20*mm, rightMargin=20*mm,
        topMargin=20*mm, bottomMargin=20*mm,
        title="Отчёт сравнения документов",
        author="DocCompare",
    )

    story = []

    # ── Шапка ─────────────────────────────────────────────────
    avail_w = A4[0] - 40*mm
    header_data = [[
        [
            Paragraph("📄  Отчёт сравнения документов", styles["h1"]),
            Spacer(1, 4),
            Paragraph(f'<font color="#bfdbfe" size="9">'
                      f'Дата: {now}  ·  Пар сравнено: {len(results)}</font>',
                      ParagraphStyle("sub", fontName=fn, fontSize=9,
                                     textColor=colors.HexColor("#bfdbfe"), leading=12)),
        ]
    ]]
    header_t = Table(header_data, colWidths=[avail_w])
    header_t.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (-1,-1), C_BLUE),
        ("TOPPADDING",    (0,0), (-1,-1), 14),
        ("BOTTOMPADDING", (0,0), (-1,-1), 14),
        ("LEFTPADDING",   (0,0), (-1,-1), 16),
        ("RIGHTPADDING",  (0,0), (-1,-1), 16),
        ("ROUNDEDCORNERS", [6]),
    ]))
    story.append(header_t)
    story.append(Spacer(1, 8))

    # ── Итоговые счётчики ─────────────────────────────────────
    story.append(_stat_table(results, styles))
    story.append(Spacer(1, 12))

    # ── Пары ──────────────────────────────────────────────────
    for idx, (old_name, new_name, diff) in enumerate(results, 1):
        pair_elements = []

        # Заголовок пары
        old_safe = old_name.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
        new_safe = new_name.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
        pair_header = Table([[
            Paragraph(f'<font color="white" size="9"><b>Пара {idx}</b></font>',
                      ParagraphStyle("pn", fontName=fb, fontSize=9,
                                     textColor=C_WHITE, leading=12)),
            Paragraph(f'<font color="white" size="10"><b>{old_safe}</b>'
                      f'</font>'
                      f'<font color="#93c5fd" size="10">  ↔  </font>'
                      f'<font color="white" size="10"><b>{new_safe}</b></font>',
                      ParagraphStyle("pt", fontName=fb, fontSize=10,
                                     textColor=C_WHITE, leading=13)),
            Paragraph(
                "Без изменений" if diff.total_changes == 0 else f"{diff.total_changes} изм.",
                ParagraphStyle("pc", fontName=fb, fontSize=8,
                               textColor=C_WHITE if diff.total_changes == 0 else colors.HexColor("#fde68a"),
                               alignment=TA_RIGHT, leading=10)),
        ]], colWidths=[20*mm, avail_w - 44*mm, 24*mm])
        pair_header.setStyle(TableStyle([
            ("BACKGROUND",    (0,0), (-1,-1), C_BLUE_DARK),
            ("TOPPADDING",    (0,0), (-1,-1), 8),
            ("BOTTOMPADDING", (0,0), (-1,-1), 8),
            ("LEFTPADDING",   (0,0), (0,0), 10),
            ("LEFTPADDING",   (1,0), (1,0), 6),
            ("RIGHTPADDING",  (-1,0), (-1,0), 10),
            ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
            ("LINEAFTER",     (0,0), (0,-1), 0.5, colors.HexColor("#3b82f6")),
        ]))
        pair_elements.append(pair_header)

        if diff.total_changes == 0:
            no_chng = Table([[
                Paragraph("✅  Документы идентичны — изменений не обнаружено",
                          ParagraphStyle("nc", fontName=fn, fontSize=9,
                                         textColor=C_GREEN, alignment=TA_CENTER, leading=12))
            ]], colWidths=[avail_w])
            no_chng.setStyle(TableStyle([
                ("BACKGROUND",    (0,0), (-1,-1), C_GREEN_BG),
                ("TOPPADDING",    (0,0), (-1,-1), 12),
                ("BOTTOMPADDING", (0,0), (-1,-1), 12),
                ("BOX",           (0,0), (-1,-1), 0.5, C_GREEN_BDR),
            ]))
            pair_elements.append(no_chng)
        else:
            for sd in diff.added_sections + diff.removed_sections + diff.modified_sections:
                pair_elements.extend(_section_block(sd, styles, fn, fb, fm))

        story.append(KeepTogether(pair_elements[:3]))  # Заголовок + первые блоки вместе
        story.extend(pair_elements[3:])
        story.append(Spacer(1, 14))

    # ── Подвал последней страницы ─────────────────────────────
    story.append(HRFlowable(width="100%", thickness=0.5, color=C_GRAY_BDR))
    story.append(Spacer(1, 4))
    story.append(Paragraph(f"Сформировано DocCompare · {now}",
                           styles["center"]))

    doc.build(story)
    return output_path


