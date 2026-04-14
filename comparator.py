"""
Сравнение двух версий документа.
Использует только стандартный difflib.
"""

import difflib
from dataclasses import dataclass, field


@dataclass
class SectionDiff:
    """Результат сравнения одной секции."""
    section: str
    status: str           # "added", "removed", "modified", "unchanged"
    old_text: str = ""
    new_text: str = ""
    hunks: list = field(default_factory=list)
    similarity: float = 1.0


@dataclass
class DocumentDiff:
    """Полный результат сравнения двух документов."""
    added_sections: list        # секции только в новой версии
    removed_sections: list      # секции только в старой версии
    modified_sections: list     # изменённые секции
    unchanged_sections: list    # неизменённые секции
    total_additions: int = 0    # строки добавлено
    total_deletions: int = 0    # строки удалено
    total_changes: int = 0      # изменённых секций всего


@dataclass
class DiffHunk:
    """Один блок изменений."""
    old_start: int
    old_lines: list
    new_start: int
    new_lines: list
    context_before: list = field(default_factory=list)
    context_after: list  = field(default_factory=list)


def _compute_similarity(text_a: str, text_b: str) -> float:
    """Вычисляет коэффициент схожести двух текстов [0..1]."""
    if not text_a and not text_b:
        return 1.0
    if not text_a or not text_b:
        return 0.0
    return difflib.SequenceMatcher(None, text_a, text_b, autojunk=False).ratio()


def _diff_section(old_text: str, new_text: str,
                  context_lines: int = 2) -> tuple[list, int, int]:
    """
    Сравнивает два текста и возвращает (hunks, добавлено, удалено).
    """
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()

    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    opcodes = matcher.get_opcodes()

    hunks = []
    total_add = 0
    total_del = 0

    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "equal":
            continue

        removed = old_lines[i1:i2]
        added   = new_lines[j1:j2]
        total_del += len(removed)
        total_add += len(added)

        # Контекст вокруг изменения
        ctx_before = old_lines[max(0, i1 - context_lines): i1]
        ctx_after  = old_lines[i2: min(len(old_lines), i2 + context_lines)]

        hunks.append(DiffHunk(
            old_start=i1 + 1,
            old_lines=removed,
            new_start=j1 + 1,
            new_lines=added,
            context_before=ctx_before,
            context_after=ctx_after,
        ))

    return hunks, total_add, total_del


def _match_sections(old_sections: dict, new_sections: dict) -> dict:
    """
    Сопоставляет секции двух документов.
    Для переименованных секций — ищем по схожести.
    Возвращает {new_key: old_key | None}.
    """
    mapping = {}
    used_old = set()

    # Прямые совпадения по имени
    for key in new_sections:
        if key in old_sections:
            mapping[key] = key
            used_old.add(key)

    # Для оставшихся новых секций ищем похожие старые
    unmatched_new = [k for k in new_sections if k not in mapping]
    unmatched_old = [k for k in old_sections if k not in used_old]

    for new_key in unmatched_new:
        best_score = 0.0
        best_old   = None
        for old_key in unmatched_old:
            # Схожесть по названию секции + содержимому
            name_sim = difflib.SequenceMatcher(None, new_key, old_key).ratio()
            text_sim = _compute_similarity(
                new_sections[new_key][:500],
                old_sections[old_key][:500]
            )
            score = 0.3 * name_sim + 0.7 * text_sim
            if score > best_score:
                best_score = score
                best_old = old_key

        if best_old and best_score > 0.3:
            mapping[new_key] = best_old
            used_old.add(best_old)
        else:
            mapping[new_key] = None  # новая секция без пары

    return mapping


def compare_texts(old_sections: dict, new_sections: dict,
                  context_lines: int = 2) -> DocumentDiff:
    """
    Сравнивает два словаря секций и возвращает DocumentDiff.
    """
    mapping = _match_sections(old_sections, new_sections)

    added_sections    = []
    removed_sections  = []
    modified_sections = []
    unchanged_sections= []
    total_add = 0
    total_del = 0

    matched_old_keys = set(v for v in mapping.values() if v is not None)

    # Обрабатываем новые секции
    for new_key, old_key in mapping.items():
        new_text = new_sections[new_key]

        if old_key is None:
            # Полностью новая секция
            hunks, a, d = _diff_section("", new_text, context_lines)
            total_add += len(new_text.splitlines())
            added_sections.append(SectionDiff(
                section=new_key,
                status="added",
                old_text="",
                new_text=new_text,
                hunks=hunks,
                similarity=0.0,
            ))
        else:
            old_text = old_sections[old_key]
            sim = _compute_similarity(old_text, new_text)

            if sim == 1.0:
                unchanged_sections.append(SectionDiff(
                    section=new_key,
                    status="unchanged",
                    old_text=old_text,
                    new_text=new_text,
                    similarity=1.0,
                ))
            else:
                hunks, a, d = _diff_section(old_text, new_text, context_lines)
                total_add += a
                total_del += d
                modified_sections.append(SectionDiff(
                    section=new_key,
                    status="modified",
                    old_text=old_text,
                    new_text=new_text,
                    hunks=hunks,
                    similarity=sim,
                ))

    # Удалённые секции (были в старой, нет в новой)
    for old_key in old_sections:
        if old_key not in matched_old_keys:
            old_text = old_sections[old_key]
            total_del += len(old_text.splitlines())
            removed_sections.append(SectionDiff(
                section=old_key,
                status="removed",
                old_text=old_text,
                new_text="",
                similarity=0.0,
            ))

    return DocumentDiff(
        added_sections=added_sections,
        removed_sections=removed_sections,
        modified_sections=modified_sections,
        unchanged_sections=unchanged_sections,
        total_additions=total_add,
        total_deletions=total_del,
        total_changes=len(added_sections) + len(removed_sections) + len(modified_sections),
    )
