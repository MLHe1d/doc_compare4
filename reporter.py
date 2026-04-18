"""
Генератор отчётов о различиях документов.
Только стандартная библиотека Python.

Изменения v2:
- Единый визуальный стиль для HTML-отчёта и email (inline-таблицы,
  те же цвета, та же структура шапки/счётчиков).
- xlsx-секции рендерятся как HTML-таблица с границами, подсветкой
  изменённых строк и маркером изменённых ячеек — вместо monospace pre.
- Функция _is_xlsx_section() определяет, содержит ли текст
  табуляции (признак xlsx-данных), и выбирает нужный рендерер.
"""

from datetime import datetime
from comparator import DocumentDiff, SectionDiff, DiffHunk


# ──────────────────────────────────────────────────────────────
# Общие утилиты
# ──────────────────────────────────────────────────────────────

def _esc(s: str) -> str:
    return (s.replace("&", "&amp;")
             .replace("<", "&lt;")
             .replace(">", "&gt;")
             .replace('"', "&quot;"))


def _is_xlsx_content(text: str) -> bool:
    """Текст является табличными данными из xlsx если содержит табы."""
    if not text:
        return False
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        return False
    tab_lines = sum(1 for l in lines if "\t" in l)
    return tab_lines >= len(lines) * 0.4


# ──────────────────────────────────────────────────────────────
# XLSX → HTML-таблица
# ──────────────────────────────────────────────────────────────

def _rows_to_matrix(text: str) -> list[list[str]]:
    """Текст с табами → список строк-списков ячеек."""
    rows = []
    for line in text.splitlines():
        rows.append(line.split("\t"))
    return rows


def _normalize_matrix(matrix: list[list[str]]) -> list[list[str]]:
    """Дополняет все строки до одинакового числа столбцов."""
    if not matrix:
        return matrix
    max_cols = max(len(r) for r in matrix)
    return [r + [""] * (max_cols - len(r)) for r in matrix]


def _diff_matrices(old_matrix, new_matrix):
    """
    Сравнивает две матрицы построчно.
    Возвращает list of (status, old_row|None, new_row|None, changed_cols: set)
      status: 'equal' | 'modified' | 'removed' | 'added'
    """
    import difflib

    old_keys = ["\t".join(r) for r in old_matrix]
    new_keys = ["\t".join(r) for r in new_matrix]

    matcher = difflib.SequenceMatcher(None, old_keys, new_keys, autojunk=False)
    result = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                result.append(("equal", old_matrix[i1+k], new_matrix[j1+k], set()))
        elif tag == "replace":
            old_chunk = old_matrix[i1:i2]
            new_chunk = new_matrix[j1:j2]
            # Сопоставляем попарно сколько возможно
            for k in range(max(len(old_chunk), len(new_chunk))):
                if k < len(old_chunk) and k < len(new_chunk):
                    o = old_chunk[k]
                    n = new_chunk[k]
                    changed = {c for c in range(max(len(o), len(n)))
                               if (o[c] if c < len(o) else "") !=
                                  (n[c] if c < len(n) else "")}
                    result.append(("modified", o, n, changed))
                elif k < len(old_chunk):
                    result.append(("removed", old_chunk[k], None, set()))
                else:
                    result.append(("added", None, new_chunk[k], set()))
        elif tag == "delete":
            for r in old_matrix[i1:i2]:
                result.append(("removed", r, None, set()))
        elif tag == "insert":
            for r in new_matrix[j1:j2]:
                result.append(("added", None, r, set()))

    return result


def _xlsx_diff_table_html(old_text: str, new_text: str,
                           inline: bool = False) -> str:
    """
    Рендерит diff двух xlsx-секций как одну HTML-таблицу
    с подсветкой строк и ячеек.
    inline=True — inline-стили для email, False — CSS-классы для браузера.
    """
    old_m = _normalize_matrix(_rows_to_matrix(old_text) if old_text else [])
    new_m = _normalize_matrix(_rows_to_matrix(new_text) if new_text else [])

    # Выравниваем число столбцов между старой и новой
    max_cols = max(
        (max(len(r) for r in old_m) if old_m else 0),
        (max(len(r) for r in new_m) if new_m else 0),
    )
    old_m = [r + [""] * (max_cols - len(r)) for r in old_m]
    new_m = [r + [""] * (max_cols - len(r)) for r in new_m]

    diff = _diff_matrices(old_m, new_m)

    # Цвета
    C_HEAD_BG   = "#1e40af"
    C_HEAD_FG   = "#ffffff"
    C_EQUAL_BG  = "#ffffff"
    C_MOD_ROW   = "#fffbeb"
    C_MOD_CELL  = "#fde68a"
    C_DEL_ROW   = "#fef2f2"
    C_DEL_CELL  = "#fecaca"
    C_ADD_ROW   = "#f0fdf4"
    C_ADD_CELL  = "#bbf7d0"
    C_BORDER    = "#d1d5db"
    C_LABEL_MOD = "#d97706"
    C_LABEL_DEL = "#dc2626"
    C_LABEL_ADD = "#16a34a"

    TD_BASE = (f"border:1px solid {C_BORDER};padding:5px 10px;"
               "font-size:13px;font-family:'Segoe UI',Arial,sans-serif;"
               "white-space:nowrap;max-width:300px;overflow:hidden;"
               "text-overflow:ellipsis;")

    def td(content, extra_style="", colspan=1):
        cs = f' colspan="{colspan}"' if colspan > 1 else ""
        return f'<td{cs} style="{TD_BASE}{extra_style}">{_esc(str(content))}</td>'

    def label_td(text, color):
        return (f'<td style="{TD_BASE}font-weight:bold;color:{color};'
                f'white-space:nowrap;width:70px;">{text}</td>')

    rows_html = []

    # Счётчики для итоговой строки
    n_mod = sum(1 for s, *_ in diff if s == "modified")
    n_del = sum(1 for s, *_ in diff if s == "removed")
    n_add = sum(1 for s, *_ in diff if s == "added")

    first_row = True  # для заголовка таблицы

    for status, old_row, new_row, changed_cols in diff:

        if status == "equal":
            row = old_row
            # Первая строка — делаем шапкой таблицы
            if first_row:
                cells = "".join(
                    f'<th style="border:1px solid {C_BORDER};padding:6px 10px;'
                    f'background:{C_HEAD_BG};color:{C_HEAD_FG};font-size:13px;'
                    f'font-family:\'Segoe UI\',Arial,sans-serif;white-space:nowrap;">'
                    f'{_esc(str(c))}</th>'
                    for c in row
                )
                # пустая th для колонки метки
                rows_html.append(
                    f'<tr><th style="border:1px solid {C_BORDER};padding:6px 10px;'
                    f'background:{C_HEAD_BG};width:70px;"></th>{cells}</tr>'
                )
                first_row = False
            else:
                cells = "".join(td(c, f"background:{C_EQUAL_BG};") for c in row)
                rows_html.append(f'<tr>{label_td("", "")}{cells}</tr>')

        elif status == "modified":
            first_row = False
            # Строка «было»
            old_cells = "".join(
                td(old_row[c] if c < len(old_row) else "",
                   f"background:{C_DEL_CELL};" if c in changed_cols
                   else f"background:{C_MOD_ROW};")
                for c in range(max_cols)
            )
            rows_html.append(
                f'<tr>{label_td("✕ Было", C_LABEL_DEL)}{old_cells}</tr>'
            )
            # Строка «стало»
            new_cells = "".join(
                td(new_row[c] if c < len(new_row) else "",
                   f"background:{C_ADD_CELL};" if c in changed_cols
                   else f"background:{C_MOD_ROW};")
                for c in range(max_cols)
            )
            rows_html.append(
                f'<tr>{label_td("✓ Стало", C_LABEL_ADD)}{new_cells}</tr>'
            )

        elif status == "removed":
            first_row = False
            cells = "".join(
                td(old_row[c] if c < len(old_row) else "",
                   f"background:{C_DEL_ROW};")
                for c in range(max_cols)
            )
            rows_html.append(f'<tr>{label_td("✕ Удалено", C_LABEL_DEL)}{cells}</tr>')

        elif status == "added":
            first_row = False
            cells = "".join(
                td(new_row[c] if c < len(new_row) else "",
                   f"background:{C_ADD_ROW};")
                for c in range(max_cols)
            )
            rows_html.append(f'<tr>{label_td("✚ Добавлено", C_LABEL_ADD)}{cells}</tr>')

    if not rows_html:
        return '<p style="color:#16a34a;">Содержимое идентично</p>'

    summary_parts = []
    if n_mod: summary_parts.append(
        f'<span style="color:{C_LABEL_MOD};font-weight:bold;">'
        f'✎ изменено строк: {n_mod}</span>')
    if n_del: summary_parts.append(
        f'<span style="color:{C_LABEL_DEL};font-weight:bold;">'
        f'✕ удалено строк: {n_del}</span>')
    if n_add: summary_parts.append(
        f'<span style="color:{C_LABEL_ADD};font-weight:bold;">'
        f'✚ добавлено строк: {n_add}</span>')
    summary_html = (
        f'<div style="margin-bottom:8px;font-size:12px;'
        f'display:flex;gap:16px;flex-wrap:wrap;">'
        + " &nbsp;".join(summary_parts) + "</div>"
    ) if summary_parts else ""

    table = (
        f'<div style="overflow-x:auto;">'
        f'{summary_html}'
        f'<table style="border-collapse:collapse;width:100%;'
        f'font-size:13px;min-width:400px;">'
        + "".join(rows_html)
        + "</table></div>"
    )
    return table


def _xlsx_preview_table_html(text: str, bg: str = "#f9fafb") -> str:
    """Рендерит одну xlsx-секцию (без diff) как простую таблицу."""
    matrix = _normalize_matrix(_rows_to_matrix(text))
    if not matrix:
        return ""

    C_BORDER = "#d1d5db"
    C_HEAD_BG = "#1e40af"
    C_HEAD_FG = "#ffffff"

    rows_html = []
    for i, row in enumerate(matrix):
        if i == 0:
            cells = "".join(
                f'<th style="border:1px solid {C_BORDER};padding:6px 10px;'
                f'background:{C_HEAD_BG};color:{C_HEAD_FG};font-size:13px;'
                f'font-family:\'Segoe UI\',Arial,sans-serif;white-space:nowrap;">'
                f'{_esc(str(c))}</th>'
                for c in row
            )
            rows_html.append(f"<tr>{cells}</tr>")
        else:
            cells = "".join(
                f'<td style="border:1px solid {C_BORDER};padding:5px 10px;'
                f'font-size:13px;background:{bg};">{_esc(str(c))}</td>'
                for c in row
            )
            rows_html.append(f"<tr>{cells}</tr>")

    return (
        f'<div style="overflow-x:auto;">'
        f'<table style="border-collapse:collapse;width:100%;">'
        + "".join(rows_html)
        + "</table></div>"
    )


# ──────────────────────────────────────────────────────────────
# Текстовый отчёт (не изменился)
# ──────────────────────────────────────────────────────────────

def _section_header(title: str, char: str = "─", width: int = 68) -> str:
    return f"\n{char * width}\n  {title}\n{char * width}"


def _similarity_bar(sim: float, width: int = 20) -> str:
    filled = int(sim * width)
    return "[" + "█" * filled + "░" * (width - filled) + f"] {sim:.0%}"


def _text_report(diff: DocumentDiff, old_name: str, new_name: str) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = []
    W = 70
    lines.append("=" * W)
    lines.append("  ОТЧЁТ О СРАВНЕНИИ ДОКУМЕНТОВ")
    lines.append("=" * W)
    lines.append(f"  Дата анализа : {now}")
    lines.append(f"  Старая версия: {old_name}")
    lines.append(f"  Новая версия : {new_name}")
    lines.append("=" * W)
    lines.append("\n📊 ОБЩАЯ СВОДКА")
    lines.append("─" * W)
    lines.append(f"  Добавлено секций   : {len(diff.added_sections)}")
    lines.append(f"  Удалено секций     : {len(diff.removed_sections)}")
    lines.append(f"  Изменено секций    : {len(diff.modified_sections)}")
    lines.append(f"  Без изменений      : {len(diff.unchanged_sections)}")
    lines.append(f"  Строк добавлено    : +{diff.total_additions}")
    lines.append(f"  Строк удалено      : -{diff.total_deletions}")
    if diff.total_changes == 0:
        lines.append("\n✅ Документы идентичны — изменений не обнаружено.")
        return "\n".join(lines)
    lines.append("\n" + "=" * W)
    lines.append("  Конец отчёта")
    lines.append("=" * W)
    return "\n".join(lines)


# ──────────────────────────────────────────────────────────────
# Общие блоки для HTML и email
# ──────────────────────────────────────────────────────────────

# Цветовая палитра — единая для обоих режимов
_P = {
    "blue":        "#2563eb",
    "blue_dark":   "#1e40af",
    "blue_light":  "#bfdbfe",
    "green":       "#16a34a",
    "green_light": "#f0fdf4",
    "green_border":"#bbf7d0",
    "red":         "#dc2626",
    "red_light":   "#fef2f2",
    "red_border":  "#fecaca",
    "orange":      "#d97706",
    "orange_light":"#fffbeb",
    "orange_border":"#fde68a",
    "gray":        "#6b7280",
    "gray_light":  "#f9fafb",
    "gray_border": "#e5e7eb",
    "text":        "#111827",
    "text_sub":    "#374151",
}

_STATUS_META = {
    "added":    (_P["green_light"],  _P["green"],  _P["green_border"],  "✚ Добавлена"),
    "removed":  (_P["red_light"],    _P["red"],    _P["red_border"],    "✕ Удалена"),
    "modified": (_P["orange_light"], _P["orange"], _P["orange_border"], "✎ Изменена"),
    "unchanged":(_P["gray_light"],   _P["gray"],   _P["gray_border"],   "✔ Без изменений"),
}


def _stat_cell_inline(num: str, label: str, color: str) -> str:
    return (
        f'<td align="center" style="padding:8px 20px;">'
        f'<div style="font-size:22px;font-weight:bold;color:{color};">{num}</div>'
        f'<div style="font-size:11px;color:{_P["gray"]};margin-top:2px;">{label}</div>'
        f'</td>'
    )


def _section_block_html(sd: SectionDiff, inline_styles: bool = True) -> str:
    """
    Рендерит одну секцию diff.
    inline_styles=True → inline CSS (для email и единого отчёта).
    """
    bg, fg, border, label = _STATUS_META.get(
        sd.status, (_P["gray_light"], _P["gray"], _P["gray_border"], "✔"))

    # Заголовок секции
    pct_html = ""
    if sd.status == "modified":
        pct = int(sd.similarity * 100)
        bar_color = _P["green"] if pct > 80 else _P["orange"] if pct > 50 else _P["red"]
        bar_w = int(sd.similarity * 80)
        pct_html = (
            f'<span style="margin-left:auto;font-size:11px;color:{_P["gray"]};">'
            f'Схожесть:&nbsp;'
            f'<span style="display:inline-block;width:80px;height:8px;'
            f'background:{_P["gray_border"]};border-radius:4px;vertical-align:middle;">'
            f'<span style="display:inline-block;width:{bar_w}px;height:8px;'
            f'background:{bar_color};border-radius:4px;"></span></span>'
            f'&nbsp;<b style="color:{bar_color};">{pct}%</b>'
            f'</span>'
        )

    header = (
        f'<div style="background:{border};padding:7px 14px;'
        f'display:flex;align-items:center;gap:8px;flex-wrap:wrap;">'
        f'<span style="font-weight:bold;color:{fg};font-size:13px;">'
        f'{_esc(sd.section)}</span>'
        f'<span style="background:{fg};color:white;font-size:10px;'
        f'padding:1px 8px;border-radius:10px;">{label}</span>'
        f'{pct_html}'
        f'</div>'
    )

    # Тело секции
    body = ""
    is_xlsx = _is_xlsx_content(sd.old_text or sd.new_text)

    if sd.status == "added":
        if is_xlsx:
            body = _xlsx_preview_table_html(sd.new_text, bg=_P["green_light"])
        else:
            preview = _esc(sd.new_text[:600])
            body = (
                f'<pre style="margin:0;font-family:Consolas,monospace;font-size:12px;'
                f'color:{_P["green"]};white-space:pre-wrap;">{preview}</pre>'
            )
            if len(sd.new_text) > 600:
                body += (f'<div style="color:{_P["gray"]};font-size:11px;margin-top:4px;">'
                         f'... ещё {len(sd.new_text)-600} символов</div>')

    elif sd.status == "removed":
        if is_xlsx:
            body = _xlsx_preview_table_html(sd.old_text, bg=_P["red_light"])
        else:
            preview = _esc(sd.old_text[:600])
            body = (
                f'<pre style="margin:0;font-family:Consolas,monospace;font-size:12px;'
                f'color:{_P["red"]};white-space:pre-wrap;">{preview}</pre>'
            )
            if len(sd.old_text) > 600:
                body += (f'<div style="color:{_P["gray"]};font-size:11px;margin-top:4px;">'
                         f'... ещё {len(sd.old_text)-600} символов</div>')

    elif sd.status == "modified":
        if is_xlsx:
            body = _xlsx_diff_table_html(sd.old_text, sd.new_text)
        else:
            # Для не-xlsx — таблица Было/Стало по hunk'ам
            for i, hunk in enumerate(sd.hunks, 1):
                body += (
                    f'<div style="font-size:11px;color:{_P["gray"]};'
                    f'margin:8px 0 3px;">Изменение {i}:</div>'
                )
                body += _hunk_table_html(hunk)

    return (
        f'<div style="background:{bg};border:1px solid {border};'
        f'border-radius:6px;margin:8px 0;overflow:hidden;">'
        f'{header}'
        f'<div style="padding:10px 14px;">{body}</div>'
        f'</div>'
    )


def _hunk_table_html(hunk: DiffHunk) -> str:
    """Таблица Было/Стало для одного hunk (не-xlsx)."""
    def lines_block(lines, bg, fg, label):
        if not lines:
            return f'<div style="color:{_P["gray"]};font-size:11px;font-style:italic;">— пусто —</div>'
        return "".join(
            f'<div style="background:{bg};color:{fg};padding:2px 6px;'
            f'font-family:Consolas,monospace;font-size:12px;white-space:pre-wrap;">'
            f'{_esc(l)}</div>'
            for l in lines
        )

    ctx_style = (f'color:{_P["gray"]};font-family:Consolas,monospace;'
                 f'font-size:11px;padding:1px 6px;white-space:pre-wrap;')
    ctx_before = "".join(
        f'<div style="{ctx_style}">{_esc(l)}</div>' for l in hunk.context_before)
    ctx_after = "".join(
        f'<div style="{ctx_style}">{_esc(l)}</div>' for l in hunk.context_after)

    old_block = lines_block(hunk.old_lines, "#fef2f2", "#991b1b", "Было")
    new_block = lines_block(hunk.new_lines, "#f0fdf4", "#166534", "Стало")

    def col(label, fg, border_c, content):
        return (
            f'<td width="50%" valign="top" style="padding:0 4px;">'
            f'<div style="border:1px solid {border_c};border-radius:4px;overflow:hidden;">'
            f'<div style="background:{border_c};padding:3px 8px;font-size:11px;'
            f'font-weight:bold;color:{fg};">{label}</div>'
            f'<div style="padding:4px;">{ctx_before}{content}{ctx_after}</div>'
            f'</div></td>'
        )

    return (
        f'<table width="100%" cellpadding="0" cellspacing="0" '
        f'style="border-collapse:collapse;margin:4px 0;">'
        f'<tr>'
        f'{col("✕ Было", "#991b1b", _P["red_border"], old_block)}'
        f'{col("✓ Стало", "#166534", _P["green_border"], new_block)}'
        f'</tr></table>'
    )


# ──────────────────────────────────────────────────────────────
# Единый HTML-отчёт (браузер)
# ──────────────────────────────────────────────────────────────

def generate_combined_report(results: list) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    total_pairs = len(results)
    grand_add  = sum(d.total_additions for _, _, d in results)
    grand_del  = sum(d.total_deletions for _, _, d in results)
    grand_chng = sum(d.total_changes   for _, _, d in results)

    pairs_html = ""
    for idx, (old_name, new_name, diff) in enumerate(results, 1):

        # Счётчики пары
        stat_row = (
            f'<table cellpadding="0" cellspacing="0" style="margin:10px 0 14px;">'
            f'<tr>'
            f'{_stat_cell_inline(str(len(diff.added_sections)),    "добавлено секций",  _P["green"])}'
            f'{_stat_cell_inline(str(len(diff.removed_sections)),  "удалено секций",    _P["red"])}'
            f'{_stat_cell_inline(str(len(diff.modified_sections)), "изменено секций",   _P["orange"])}'
            f'{_stat_cell_inline(f"+{diff.total_additions}",       "строк добавлено",   _P["green"])}'
            f'{_stat_cell_inline(f"−{diff.total_deletions}",       "строк удалено",     _P["red"])}'
            f'</tr></table>'
        )

        sections_html = ""
        for sd in diff.added_sections:
            sections_html += _section_block_html(sd)
        for sd in diff.removed_sections:
            sections_html += _section_block_html(sd)
        for sd in diff.modified_sections:
            sections_html += _section_block_html(sd)

        if diff.total_changes == 0:
            sections_html = (
                f'<div style="text-align:center;color:{_P["green"]};'
                f'padding:20px;font-size:14px;">✅ Документы идентичны</div>'
            )

        badge_bg  = _P["green_light"]  if diff.total_changes == 0 else _P["orange_light"]
        badge_fg  = _P["green"]        if diff.total_changes == 0 else _P["orange"]
        badge_txt = "Без изменений"    if diff.total_changes == 0 else f"{diff.total_changes} изм."

        pairs_html += f"""
<div style="margin:24px 32px 0;background:white;border-radius:10px;
            box-shadow:0 2px 8px rgba(0,0,0,.08);overflow:hidden;">
  <!-- Заголовок пары -->
  <div style="background:{_P["blue_dark"]};padding:12px 20px;
              display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
    <span style="background:white;color:{_P["blue_dark"]};font-weight:bold;
                 font-size:11px;padding:2px 10px;border-radius:10px;">Пара {idx}</span>
    <span style="color:white;font-size:14px;font-weight:bold;">
      {_esc(old_name)}
      <span style="color:{_P["blue_light"]};margin:0 6px;">↔</span>
      {_esc(new_name)}
    </span>
    <span style="margin-left:auto;background:{badge_bg};color:{badge_fg};
                 font-size:11px;padding:2px 10px;border-radius:10px;
                 font-weight:bold;">{badge_txt}</span>
  </div>
  <!-- Тело пары -->
  <div style="padding:14px 20px 10px;">
    {stat_row}
    {sections_html}
  </div>
</div>"""

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<title>Сравнение документов — {_esc(now)}</title>
</head>
<body style="margin:0;padding:0 0 32px;background:#f0f2f5;
             font-family:'Segoe UI',Arial,sans-serif;color:{_P["text"]};">

<!-- Шапка -->
<div style="background:{_P["blue"]};padding:18px 32px;">
  <div style="color:white;font-size:20px;font-weight:bold;">📄 Сравнение документов</div>
  <div style="color:{_P["blue_light"]};font-size:12px;margin-top:4px;">
    Дата: {_esc(now)} · Пар сравнено: {total_pairs}
  </div>
</div>

<!-- Итоговые счётчики -->
<div style="background:white;margin:24px 32px 0;border-radius:10px;
            box-shadow:0 2px 8px rgba(0,0,0,.08);padding:16px 24px;">
  <table cellpadding="0" cellspacing="0">
    <tr>
      {_stat_cell_inline(str(total_pairs),  "пар документов",   _P["blue"])}
      {_stat_cell_inline(str(grand_chng),   "изменений всего",  _P["orange"])}
      {_stat_cell_inline(f"+{grand_add}",   "строк добавлено",  _P["green"])}
      {_stat_cell_inline(f"−{grand_del}",   "строк удалено",    _P["red"])}
    </tr>
  </table>
</div>

{pairs_html}

<div style="text-align:center;color:{_P["gray"]};font-size:11px;padding:32px;">
  Сформировано DocCompare · {_esc(now)}
</div>
</body>
</html>"""


# ──────────────────────────────────────────────────────────────
# Email HTML (тот же визуал, inline-стили, без внешних зависимостей)
# ──────────────────────────────────────────────────────────────

def generate_email_html(results: list) -> str:
    """
    Генерирует email-safe HTML.
    Визуально идентичен generate_combined_report, но обёрнут
    в таблицы для максимальной совместимости с почтовыми клиентами.
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    grand_add  = sum(d.total_additions for _, _, d in results)
    grand_del  = sum(d.total_deletions for _, _, d in results)
    grand_chng = sum(d.total_changes   for _, _, d in results)

    pairs_html = ""
    for idx, (old_name, new_name, diff) in enumerate(results, 1):

        stat_row = (
            f'<table cellpadding="0" cellspacing="0" style="margin:10px 0 14px;">'
            f'<tr>'
            f'{_stat_cell_inline(str(len(diff.added_sections)),    "добавлено секций",  _P["green"])}'
            f'{_stat_cell_inline(str(len(diff.removed_sections)),  "удалено секций",    _P["red"])}'
            f'{_stat_cell_inline(str(len(diff.modified_sections)), "изменено секций",   _P["orange"])}'
            f'{_stat_cell_inline(f"+{diff.total_additions}",       "строк добавлено",   _P["green"])}'
            f'{_stat_cell_inline(f"−{diff.total_deletions}",       "строк удалено",     _P["red"])}'
            f'</tr></table>'
        )

        sections_html = ""
        for sd in diff.added_sections:
            sections_html += _section_block_html(sd)
        for sd in diff.removed_sections:
            sections_html += _section_block_html(sd)
        for sd in diff.modified_sections:
            sections_html += _section_block_html(sd)

        if diff.total_changes == 0:
            sections_html = (
                f'<div style="text-align:center;color:{_P["green"]};'
                f'padding:20px;font-size:14px;">✅ Документы идентичны</div>'
            )

        pairs_html += f"""
<tr><td style="padding:0 0 24px;">
  <table width="100%" cellpadding="0" cellspacing="0"
         style="border-radius:8px;overflow:hidden;
                box-shadow:0 2px 8px rgba(0,0,0,.08);">
    <tr>
      <td style="background:{_P["blue_dark"]};padding:10px 16px;">
        <span style="background:white;color:{_P["blue_dark"]};font-weight:bold;
                     font-size:11px;padding:1px 8px;border-radius:10px;">Пара {idx}</span>
        <span style="color:white;font-size:14px;font-weight:bold;margin-left:10px;">
          {_esc(old_name)}
          <span style="color:{_P["blue_light"]};margin:0 6px;">↔</span>
          {_esc(new_name)}
        </span>
      </td>
    </tr>
    <tr>
      <td style="background:white;padding:14px 16px;border:1px solid {_P["gray_border"]};
                 border-top:none;border-radius:0 0 8px 8px;">
        {stat_row}
        {sections_html}
      </td>
    </tr>
  </table>
</td></tr>"""

    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#f0f2f5;
             font-family:'Segoe UI',Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0"
       style="background:#f0f2f5;">
<tr><td align="center" style="padding:24px 16px;">

<table width="680" cellpadding="0" cellspacing="0"
       style="max-width:680px;width:100%;">

  <!-- Шапка -->
  <tr><td style="background:{_P["blue"]};border-radius:8px 8px 0 0;padding:20px 24px;">
    <div style="color:white;font-size:20px;font-weight:bold;">
      📄 Отчёт сравнения документов
    </div>
    <div style="color:{_P["blue_light"]};font-size:12px;margin-top:4px;">
      Дата: {now} · Пар сравнено: {len(results)}
    </div>
  </td></tr>

  <!-- Итоговые счётчики -->
  <tr><td style="background:white;padding:16px 24px;
                 border-bottom:2px solid {_P["gray_border"]};">
    <table cellpadding="0" cellspacing="0"><tr>
      {_stat_cell_inline(str(len(results)),  "пар документов",   _P["blue"])}
      {_stat_cell_inline(str(grand_chng),    "изменений всего",  _P["orange"])}
      {_stat_cell_inline(f"+{grand_add}",    "строк добавлено",  _P["green"])}
      {_stat_cell_inline(f"−{grand_del}",    "строк удалено",    _P["red"])}
    </tr></table>
  </td></tr>

  <!-- Пары -->
  <tr><td style="background:white;padding:20px 24px;
                 border-radius:0 0 8px 8px;">
    <table width="100%" cellpadding="0" cellspacing="0">
      {pairs_html}
    </table>
  </td></tr>

  <!-- Подвал -->
  <tr><td style="padding:16px 0;text-align:center;
                 color:{_P["gray"]};font-size:11px;">
    Сформировано DocCompare · {now}
  </td></tr>

</table>
</td></tr>
</table>
</body></html>"""


# ──────────────────────────────────────────────────────────────
# Обратная совместимость
# ──────────────────────────────────────────────────────────────

def generate_report(diff: DocumentDiff, old_name: str, new_name: str,
                    fmt: str = "text") -> str:
    if fmt == "html":
        return generate_combined_report([(old_name, new_name, diff)])
    return _text_report(diff, old_name, new_name)