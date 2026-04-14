"""
Robust XLSX parser (zipfile + xml.etree)

Исправления v2:
- Пустые строки больше не разрывают блоки сравнения:
  секция листа нормализуется — хвостовые пустые строки
  и серии внутренних пустых строк схлопываются (max 1 подряд),
  что полностью устраняет ложные diff-блоки из-за строки 3.
- Объединённые ячейки (mergeCell): значение главной ячейки
  копируется во все дочерние, чтобы таблица читалась корректно.
- Числовые, булевы, датовые и error-ячейки — все читаются.
- Формулы: берём кешированное значение (<v>), само выражение
  в текст не попадает.
- VBA (xl/vbaProject.bin) — игнорируется автоматически.
"""

import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

NS_SS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_R  = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


# ────────────────────────────────────────────────────────────────
# Shared strings
# ────────────────────────────────────────────────────────────────
def _get_shared_strings(z: zipfile.ZipFile) -> list:
    try:
        with z.open("xl/sharedStrings.xml") as f:
            tree = ET.parse(f)
        return [
            "".join(t.text or "" for t in si.findall(f".//{NS_SS}t"))
            for si in tree.getroot().findall(f".//{NS_SS}si")
        ]
    except KeyError:
        return []


# ────────────────────────────────────────────────────────────────
# Column ref → 1-based index  (A→1, Z→26, AA→27, …)
# ────────────────────────────────────────────────────────────────
def _col_to_index(ref: str) -> int:
    letters = "".join(c for c in ref if c.isalpha())
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
    return idx


def _cell_addr_to_rc(ref: str) -> tuple[int, int]:
    """'B3' → (row=3, col=2)"""
    letters = "".join(c for c in ref if c.isalpha())
    digits  = "".join(c for c in ref if c.isdigit())
    row = int(digits) if digits else 0
    col = _col_to_index(letters) if letters else 0
    return row, col


# ────────────────────────────────────────────────────────────────
# Merge-map: {(row, col): (master_row, master_col)}
# ────────────────────────────────────────────────────────────────
def _build_merge_map(ws_root) -> dict:
    """Возвращает словарь дочерних ячеек объединений → адрес главной."""
    merge_map = {}
    for mc in ws_root.findall(f".//{NS_SS}mergeCell"):
        ref = mc.get("ref", "")          # e.g. "A1:C3"
        if ":" not in ref:
            continue
        top_left, bottom_right = ref.split(":")
        master_r, master_c = _cell_addr_to_rc(top_left)
        # Диапазон столбцов/строк
        br_r, br_c = _cell_addr_to_rc(bottom_right)
        for r in range(master_r, br_r + 1):
            for c in range(master_c, br_c + 1):
                if (r, c) != (master_r, master_c):
                    merge_map[(r, c)] = (master_r, master_c)
    return merge_map


# ────────────────────────────────────────────────────────────────
# Нормализация текста листа
# ────────────────────────────────────────────────────────────────
def _normalize_sheet_text(text: str) -> str:
    """
    Убирает лишние пустые строки чтобы пропущенные строки Excel
    (строка 3 и т.п.) не ломали difflib-сравнение.

    Правила:
    - Не более одной пустой строки подряд внутри текста
    - Без ведущих и хвостовых пустых строк
    - Строки, состоящие только из табов/пробелов, считаются пустыми
    """
    lines = text.splitlines()
    result = []
    prev_empty = False
    for line in lines:
        is_empty = not line.strip()
        if is_empty:
            if not prev_empty and result:   # одна пустая строка максимум
                result.append("")
            prev_empty = True
        else:
            result.append(line)
            prev_empty = False
    # Убираем хвостовые пустые строки
    while result and result[-1] == "":
        result.pop()
    return "\n".join(result)


# ────────────────────────────────────────────────────────────────
# Чтение одного листа
# ────────────────────────────────────────────────────────────────
def _read_sheet(z: zipfile.ZipFile, xl_path: str, shared: list) -> str:
    try:
        with z.open(xl_path) as f:
            ws = ET.parse(f)
    except KeyError:
        return ""

    root = ws.getroot()
    merge_map = _build_merge_map(root)

    # ── Сначала собираем все значения ячеек в словарь {(r,c): val} ──
    cell_values: dict[tuple[int, int], str] = {}

    for row_el in root.findall(f".//{NS_SS}row"):
        r_attr = row_el.get("r")
        row_idx = int(r_attr) if r_attr else 0

        for c_el in row_el.findall(f"{NS_SS}c"):
            ref = c_el.get("r", "")
            r, col_idx = _cell_addr_to_rc(ref) if ref else (row_idx, 0)
            if r == 0:
                r = row_idx

            val = _read_cell_value(c_el, shared)
            if val:
                cell_values[(r, col_idx)] = val

    # ── Применяем merge-map: копируем значение мастера в дочерние ──
    for (r, c), (mr, mc) in merge_map.items():
        master_val = cell_values.get((mr, mc), "")
        if master_val and (r, c) not in cell_values:
            cell_values[(r, c)] = master_val

    if not cell_values:
        return ""

    max_row = max(r for r, _ in cell_values)
    max_col = max(c for _, c in cell_values)

    # ── Строим текст таблицы ──
    rows_text = []
    for r in range(1, max_row + 1):
        cells = []
        for c in range(1, max_col + 1):
            cells.append(cell_values.get((r, c), ""))
        rows_text.append("\t".join(cells))

    raw = "\n".join(rows_text)
    return _normalize_sheet_text(raw)


# ────────────────────────────────────────────────────────────────
# Чтение значения одной ячейки
# ────────────────────────────────────────────────────────────────
def _read_cell_value(c_el, shared: list) -> str:
    """
    Возвращает строковое значение ячейки.
    - Формулы: берём кешированный результат (<v>), формулу игнорируем.
    - VBA-скрипты в ячейках: не встречаются (они в vbaProject.bin).
    - Типы: s=shared string, b=boolean, e=error, inlineStr, число.
    """
    t = c_el.get("t", "")   # тип ячейки

    # ── Inline string ──
    is_el = c_el.find(f"{NS_SS}is")
    if is_el is not None:
        return "".join(t_el.text or "" for t_el in is_el.findall(f".//{NS_SS}t"))

    v_el = c_el.find(f"{NS_SS}v")
    if v_el is None or v_el.text is None:
        return ""

    raw = v_el.text

    if t == "s":
        # Shared string index
        try:
            idx = int(raw)
            return shared[idx] if idx < len(shared) else ""
        except (ValueError, IndexError):
            return ""

    if t == "b":
        return "TRUE" if raw == "1" else "FALSE"

    if t == "e":
        return raw   # #DIV/0!, #N/A, …

    if t == "str":
        # Формульная строка — возвращаем кешированный текст как есть
        return raw

    # Число или дата (хранится как число) — возвращаем как есть
    # Форматирование не применяем: нас интересует значение, не вид
    return raw


# ────────────────────────────────────────────────────────────────
# Публичный интерфейс
# ────────────────────────────────────────────────────────────────
def read_xlsx(path: Path) -> dict:
    """
    Читает все листы .xlsx и возвращает {sheet_name: normalized_text}.
    """
    sections: dict[str, str] = {}

    with zipfile.ZipFile(path) as z:
        shared = _get_shared_strings(z)

        # Workbook — список листов
        with z.open("xl/workbook.xml") as f:
            wb = ET.parse(f)

        sheets = []
        for i, sh in enumerate(wb.getroot().findall(f".//{NS_SS}sheet"), 1):
            name = sh.get(f"{NS_SS}name") or sh.get("name", f"Sheet{i}")
            rid  = (sh.get(f"{NS_R}id")
                    or sh.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"))
            sheets.append((name, rid))

        # Relationships: rId → файл
        with z.open("xl/_rels/workbook.xml.rels") as f:
            rels_tree = ET.parse(f)
        rid_map = {r.get("Id"): r.get("Target") for r in rels_tree.getroot()}

        for sheet_name, rid in sheets:
            target = rid_map.get(rid, "")
            xl_path = f"xl/{target}" if not target.startswith("xl/") else target

            text = _read_sheet(z, xl_path, shared)
            sections[sheet_name] = text

    return sections if sections else {"__document__": ""}


# ────────────────────────────────────────────────────────────────
# CLI
# ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python xlsx_reader.py file.xlsx")
        sys.exit(1)
    for sheet, content in read_xlsx(Path(sys.argv[1])).items():
        print(f"=== {sheet} ===")
        print(content)
        print()