"""
Генератор отчётов о различиях документов.
Только стандартная библиотека Python.
"""

from datetime import datetime
from comparator import DocumentDiff, SectionDiff, DiffHunk


# ──────────────────────────────────────────────────────────────
# Текстовый отчёт
# ──────────────────────────────────────────────────────────────

def _section_header(title: str, char: str = "─", width: int = 68) -> str:
    return f"\n{char * width}\n  {title}\n{char * width}"


def _hunk_to_text(hunk: DiffHunk, section_name: str) -> str:
    lines = []
    if hunk.context_before:
        for l in hunk.context_before:
            lines.append(f"    {l}")
    for l in hunk.old_lines:
        lines.append(f"  - {l}")
    for l in hunk.new_lines:
        lines.append(f"  + {l}")
    if hunk.context_after:
        for l in hunk.context_after:
            lines.append(f"    {l}")
    return "\n".join(lines)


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

    # Сводка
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

    # Добавленные секции
    if diff.added_sections:
        lines.append(_section_header(f"✅ НОВЫЕ СЕКЦИИ ({len(diff.added_sections)})"))
        for sd in diff.added_sections:
            lines.append(f"\n  ▶ «{sd.section}» (полностью новая)")
            preview = sd.new_text[:300].replace("\n", "\n    ")
            lines.append(f"    {preview}")
            if len(sd.new_text) > 300:
                lines.append(f"    ... [ещё {len(sd.new_text)-300} символов]")

    # Удалённые секции
    if diff.removed_sections:
        lines.append(_section_header(f"❌ УДАЛЁННЫЕ СЕКЦИИ ({len(diff.removed_sections)})"))
        for sd in diff.removed_sections:
            lines.append(f"\n  ▶ «{sd.section}» (удалена)")
            preview = sd.old_text[:200].replace("\n", "\n    ")
            lines.append(f"    Было: {preview}")
            if len(sd.old_text) > 200:
                lines.append(f"    ... [ещё {len(sd.old_text)-200} символов]")

    # Изменённые секции
    if diff.modified_sections:
        lines.append(_section_header(f"✏️  ИЗМЕНЁННЫЕ СЕКЦИИ ({len(diff.modified_sections)})"))
        for sd in diff.modified_sections:
            lines.append(f"\n  ▶ «{sd.section}»")
            lines.append(f"    Схожесть: {_similarity_bar(sd.similarity)}")
            lines.append(f"    Блоков изменений: {len(sd.hunks)}")
            lines.append("")
            for i, hunk in enumerate(sd.hunks, 1):
                lines.append(f"    [Изменение {i}]")
                lines.append(f"    Старая версия, строки {hunk.old_start}–"
                              f"{hunk.old_start + len(hunk.old_lines) - 1}:")
                lines.append(f"    Новая версия, строки  {hunk.new_start}–"
                              f"{hunk.new_start + len(hunk.new_lines) - 1}:")
                lines.append("")
                lines.append(_hunk_to_text(hunk, sd.section))
                lines.append("")

    lines.append("\n" + "=" * W)
    lines.append("  Конец отчёта")
    lines.append("=" * W)
    return "\n".join(lines)


# ──────────────────────────────────────────────────────────────
# HTML отчёт
# ──────────────────────────────────────────────────────────────

def _esc(s: str) -> str:
    """HTML-экранирование."""
    return (s.replace("&", "&amp;")
             .replace("<", "&lt;")
             .replace(">", "&gt;")
             .replace('"', "&quot;"))


def _html_report(diff: DocumentDiff, old_name: str, new_name: str) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    def hunk_html(hunk: DiffHunk) -> str:
        h = ['<div class="hunk">']
        for l in hunk.context_before:
            h.append(f'<div class="ctx">&nbsp; {_esc(l)}</div>')
        for l in hunk.old_lines:
            h.append(f'<div class="del">- {_esc(l)}</div>')
        for l in hunk.new_lines:
            h.append(f'<div class="add">+ {_esc(l)}</div>')
        for l in hunk.context_after:
            h.append(f'<div class="ctx">&nbsp; {_esc(l)}</div>')
        h.append("</div>")
        return "\n".join(h)

    def section_html(sd: SectionDiff, kind: str) -> str:
        cls = {"added": "sec-add", "removed": "sec-del",
               "modified": "sec-mod"}.get(kind, "sec-unch")
        icon = {"added": "✅", "removed": "❌", "modified": "✏️"}.get(kind, "✔️")
        h = [f'<div class="section {cls}">']
        h.append(f'<h3>{icon} {_esc(sd.section)}</h3>')

        if kind == "added":
            h.append(f'<p class="badge add-badge">Новая секция</p>')
            h.append(f'<pre class="preview">{_esc(sd.new_text[:400])}</pre>')
        elif kind == "removed":
            h.append(f'<p class="badge del-badge">Удалена</p>')
            h.append(f'<pre class="preview">{_esc(sd.old_text[:400])}</pre>')
        elif kind == "modified":
            pct = int(sd.similarity * 100)
            color = "#27ae60" if pct > 80 else "#e67e22" if pct > 50 else "#e74c3c"
            h.append(f'<p>Схожесть: <span style="color:{color};font-weight:bold">{pct}%</span></p>')
            for i, hunk in enumerate(sd.hunks, 1):
                h.append(f'<div class="hunk-header">Изменение {i}</div>')
                h.append(hunk_html(hunk))
        h.append("</div>")
        return "\n".join(h)

    total = (len(diff.added_sections) + len(diff.removed_sections)
             + len(diff.modified_sections))

    body_parts = []
    if diff.added_sections:
        body_parts.append('<h2>✅ Новые секции</h2>')
        for sd in diff.added_sections:
            body_parts.append(section_html(sd, "added"))
    if diff.removed_sections:
        body_parts.append('<h2>❌ Удалённые секции</h2>')
        for sd in diff.removed_sections:
            body_parts.append(section_html(sd, "removed"))
    if diff.modified_sections:
        body_parts.append('<h2>✏️ Изменённые секции</h2>')
        for sd in diff.modified_sections:
            body_parts.append(section_html(sd, "modified"))

    if total == 0:
        body_parts.append('<div class="no-changes">✅ Документы идентичны</div>')

    body = "\n".join(body_parts)

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<title>Сравнение документов</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; margin: 0; padding: 24px;
          background: #f4f6f9; color: #222; }}
  h1 {{ color: #2c3e50; border-bottom: 3px solid #3498db; padding-bottom: 8px; }}
  h2 {{ color: #2c3e50; margin-top: 32px; }}
  h3 {{ margin: 0 0 8px 0; }}
  .meta {{ background: #fff; border-radius: 8px; padding: 16px;
           box-shadow: 0 2px 6px rgba(0,0,0,.1); margin-bottom: 24px; }}
  .stats {{ display: flex; gap: 16px; flex-wrap: wrap; margin-bottom: 24px; }}
  .stat {{ background: #fff; border-radius: 8px; padding: 12px 20px;
           box-shadow: 0 2px 6px rgba(0,0,0,.08); text-align: center; min-width: 120px; }}
  .stat .num {{ font-size: 2em; font-weight: bold; }}
  .stat .lbl {{ font-size: .8em; color: #666; }}
  .section {{ background: #fff; border-radius: 8px; padding: 16px;
              box-shadow: 0 2px 6px rgba(0,0,0,.08); margin-bottom: 16px; }}
  .sec-add {{ border-left: 5px solid #27ae60; }}
  .sec-del {{ border-left: 5px solid #e74c3c; }}
  .sec-mod {{ border-left: 5px solid #f39c12; }}
  .sec-unch {{ border-left: 5px solid #bdc3c7; opacity: .6; }}
  .hunk {{ background: #f8f9fa; border-radius: 4px; padding: 8px;
           font-family: monospace; font-size: .85em; margin: 8px 0;
           overflow-x: auto; white-space: pre-wrap; }}
  .hunk-header {{ color: #888; font-size: .8em; margin-top: 12px; }}
  .del {{ color: #c0392b; background: #fdf0ee; }}
  .add {{ color: #27ae60; background: #eafaf1; }}
  .ctx {{ color: #666; }}
  .preview {{ background: #f8f9fa; padding: 8px; border-radius: 4px;
              font-size: .85em; white-space: pre-wrap; overflow-x: auto; }}
  .badge {{ display: inline-block; padding: 2px 10px; border-radius: 12px;
            font-size: .8em; font-weight: bold; }}
  .add-badge {{ background: #eafaf1; color: #27ae60; }}
  .del-badge {{ background: #fdf0ee; color: #e74c3c; }}
  .no-changes {{ font-size: 1.3em; text-align: center; color: #27ae60;
                 padding: 40px; background: #eafaf1; border-radius: 8px; }}
</style>
</head>
<body>
<h1>📄 Сравнение документов</h1>
<div class="meta">
  <strong>Дата анализа:</strong> {_esc(now)}<br>
  <strong>Старая версия:</strong> {_esc(old_name)}<br>
  <strong>Новая версия:</strong> {_esc(new_name)}
</div>
<div class="stats">
  <div class="stat"><div class="num" style="color:#27ae60">+{diff.total_additions}</div>
    <div class="lbl">строк добавлено</div></div>
  <div class="stat"><div class="num" style="color:#e74c3c">-{diff.total_deletions}</div>
    <div class="lbl">строк удалено</div></div>
  <div class="stat"><div class="num" style="color:#27ae60">{len(diff.added_sections)}</div>
    <div class="lbl">новых секций</div></div>
  <div class="stat"><div class="num" style="color:#e74c3c">{len(diff.removed_sections)}</div>
    <div class="lbl">удалено секций</div></div>
  <div class="stat"><div class="num" style="color:#f39c12">{len(diff.modified_sections)}</div>
    <div class="lbl">изменено секций</div></div>
</div>
{body}
</body>
</html>"""


# ──────────────────────────────────────────────────────────────
# Публичный интерфейс
# ──────────────────────────────────────────────────────────────

def generate_report(diff: DocumentDiff, old_name: str, new_name: str,
                    fmt: str = "text") -> str:
    if fmt == "html":
        return _html_report(diff, old_name, new_name)
    return _text_report(diff, old_name, new_name)


# ──────────────────────────────────────────────────────────────
# Объединённый HTML-отчёт для нескольких пар
# ──────────────────────────────────────────────────────────────

def generate_combined_report(results: list) -> str:
    """
    results: список кортежей (old_name, new_name, DocumentDiff)
    Возвращает единый HTML-отчёт по всем парам.
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    total_pairs = len(results)

    # Итоговые счётчики
    grand_add  = sum(d.total_additions  for _, _, d in results)
    grand_del  = sum(d.total_deletions  for _, _, d in results)
    grand_chng = sum(d.total_changes    for _, _, d in results)

    # Генерируем секцию для каждой пары
    pair_sections = []
    for idx, (old_name, new_name, diff) in enumerate(results, 1):
        inner = _html_report(diff, old_name, new_name)
        # Вырезаем только body из одиночного отчёта
        body_start = inner.find("<body>") + len("<body>")
        body_end   = inner.rfind("</body>")
        body_inner = inner[body_start:body_end].strip()

        # Оборачиваем в секцию пары
        pair_sections.append(f"""
<div class="pair-block">
  <div class="pair-header">
    <span class="pair-num">Пара {idx}</span>
    <span class="pair-names">{_esc(old_name)} <span class="arrow">↔</span> {_esc(new_name)}</span>
    <span class="pair-badge {'badge-ok' if diff.total_changes == 0 else 'badge-chng'}">
      {'Без изменений' if diff.total_changes == 0 else f'{diff.total_changes} изм.'}
    </span>
  </div>
  <div class="pair-body">
    {body_inner}
  </div>
</div>
""")

    pairs_html = "\n".join(pair_sections)

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<title>Сравнение документов — {_esc(now)}</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; margin: 0; padding: 0;
          background: #f0f2f5; color: #111827; }}
  /* ── Шапка ── */
  .top-header {{ background: #2563eb; color: white; padding: 18px 32px;
                 display: flex; align-items: center; gap: 16px; }}
  .top-header h1 {{ margin: 0; font-size: 1.4em; }}
  .top-header .meta {{ font-size: .85em; color: #bfdbfe; margin-top: 4px; }}
  /* ── Итоговые счётчики ── */
  .grand-stats {{ background: white; margin: 24px 32px 0;
                  border-radius: 10px; padding: 18px 24px;
                  box-shadow: 0 2px 8px rgba(0,0,0,.08);
                  display: flex; gap: 24px; flex-wrap: wrap; }}
  .gstat {{ text-align: center; min-width: 100px; }}
  .gstat .num {{ font-size: 1.8em; font-weight: bold; }}
  .gstat .lbl {{ font-size: .78em; color: #6b7280; margin-top: 2px; }}
  /* ── Пары ── */
  .pair-block {{ margin: 24px 32px 0;
                 background: white; border-radius: 10px;
                 box-shadow: 0 2px 8px rgba(0,0,0,.08);
                 overflow: hidden; }}
  .pair-header {{ background: #f8fafc; border-bottom: 2px solid #e5e7eb;
                  padding: 12px 20px; display: flex; align-items: center;
                  gap: 12px; flex-wrap: wrap; }}
  .pair-num {{ background: #2563eb; color: white; border-radius: 6px;
               padding: 2px 10px; font-weight: bold; font-size: .9em; }}
  .pair-names {{ font-weight: 600; font-size: 1em; color: #1e293b; }}
  .pair-names .arrow {{ color: #2563eb; margin: 0 4px; }}
  .badge-ok   {{ background: #dcfce7; color: #16a34a; border-radius: 12px;
                 padding: 2px 10px; font-size: .8em; font-weight: bold; }}
  .badge-chng {{ background: #fef3c7; color: #d97706; border-radius: 12px;
                 padding: 2px 10px; font-size: .8em; font-weight: bold; }}
  .pair-body {{ padding: 16px 20px 8px; }}
  /* Переопределяем стили вложенного отчёта */
  .pair-body h1 {{ display: none; }}
  .pair-body .meta {{ display: none; }}
  .pair-body h2 {{ font-size: 1em; color: #374151; margin: 16px 0 8px; }}
  /* Остальные стили из _html_report */
  .section {{ background: #f9fafb; border-radius: 8px; padding: 14px;
              box-shadow: none; border: 1px solid #e5e7eb;
              margin-bottom: 10px; }}
  .sec-add {{ border-left: 5px solid #16a34a; }}
  .sec-del {{ border-left: 5px solid #dc2626; }}
  .sec-mod {{ border-left: 5px solid #d97706; }}
  .sec-unch {{ border-left: 5px solid #d1d5db; opacity: .6; }}
  h3 {{ margin: 0 0 6px; font-size: .95em; }}
  .hunk {{ background: #f3f4f6; border-radius: 4px; padding: 8px;
           font-family: monospace; font-size: .82em; margin: 6px 0;
           overflow-x: auto; white-space: pre-wrap; }}
  .hunk-header {{ color: #9ca3af; font-size: .78em; margin-top: 10px; }}
  .del {{ color: #b91c1c; background: #fef2f2; }}
  .add {{ color: #15803d; background: #f0fdf4; }}
  .ctx {{ color: #6b7280; }}
  .preview {{ background: #f3f4f6; padding: 6px; border-radius: 4px;
              font-size: .82em; white-space: pre-wrap; overflow-x: auto; }}
  .badge {{ display:inline-block; padding: 2px 8px; border-radius: 10px;
            font-size: .78em; font-weight: bold; }}
  .add-badge {{ background:#dcfce7; color:#16a34a; }}
  .del-badge {{ background:#fef2f2; color:#dc2626; }}
  .no-changes {{ font-size: 1.1em; text-align:center; color:#16a34a;
                 padding: 30px; background:#f0fdf4; border-radius:8px; }}
  .stats {{ display:flex; gap:12px; flex-wrap:wrap; margin-bottom:12px; }}
  .stat {{ background:#f9fafb; border-radius:6px; padding:8px 14px;
           border:1px solid #e5e7eb; text-align:center; min-width:90px; }}
  .stat .num {{ font-size:1.4em; font-weight:bold; }}
  .stat .lbl {{ font-size:.72em; color:#6b7280; }}
  /* Скрываем дублирующие .meta блоки внутри пар */
  .pair-body > .meta {{ display: none !important; }}
  footer {{ text-align:center; color:#9ca3af; font-size:.8em;
            padding: 32px; margin-top:24px; }}
</style>
</head>
<body>

<div class="top-header">
  <div>
    <h1>📄 Сравнение документов</h1>
    <div class="meta">Дата анализа: {_esc(now)} · Пар сравнено: {total_pairs}</div>
  </div>
</div>

<div class="grand-stats">
  <div class="gstat">
    <div class="num" style="color:#2563eb">{total_pairs}</div>
    <div class="lbl">пар документов</div>
  </div>
  <div class="gstat">
    <div class="num" style="color:#d97706">{grand_chng}</div>
    <div class="lbl">изменений всего</div>
  </div>
  <div class="gstat">
    <div class="num" style="color:#16a34a">+{grand_add}</div>
    <div class="lbl">строк добавлено</div>
  </div>
  <div class="gstat">
    <div class="num" style="color:#dc2626">−{grand_del}</div>
    <div class="lbl">строк удалено</div>
  </div>
</div>

{pairs_html}

<footer>Сформировано DocCompare · {_esc(now)}</footer>
</body>
</html>"""


# ──────────────────────────────────────────────────────────────
# HTML-тело письма (email-safe: только inline-стили, таблицы)
# ──────────────────────────────────────────────────────────────

def _esc_email(s: str) -> str:
    return (s.replace("&", "&amp;")
             .replace("<", "&lt;")
             .replace(">", "&gt;"))


def _hunk_table(hunk) -> str:
    """Таблица «Было / Стало» для одного блока изменений."""
    old_html = "\n".join(
        f'<div style="background:#fff0f0;color:#b91c1c;padding:2px 4px;'
        f'font-family:Consolas,monospace;font-size:12px;white-space:pre-wrap;">'
        f'− {_esc_email(l)}</div>' for l in hunk.old_lines
    ) or '<div style="color:#9ca3af;font-size:11px;font-style:italic;">— пусто —</div>'

    new_html = "\n".join(
        f'<div style="background:#f0fff4;color:#15803d;padding:2px 4px;'
        f'font-family:Consolas,monospace;font-size:12px;white-space:pre-wrap;">'
        f'+ {_esc_email(l)}</div>' for l in hunk.new_lines
    ) or '<div style="color:#9ca3af;font-size:11px;font-style:italic;">— пусто —</div>'

    ctx_before = "".join(
        f'<div style="color:#6b7280;font-family:Consolas,monospace;font-size:11px;'
        f'padding:1px 4px;white-space:pre-wrap;">  {_esc_email(l)}</div>'
        for l in hunk.context_before
    )
    ctx_after = "".join(
        f'<div style="color:#6b7280;font-family:Consolas,monospace;font-size:11px;'
        f'padding:1px 4px;white-space:pre-wrap;">  {_esc_email(l)}</div>'
        for l in hunk.context_after
    )

    return f"""
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:6px 0;">
  <tr>
    <td width="50%" valign="top" style="padding:0 4px 0 0;">
      <div style="background:#fef2f2;border:1px solid #fecaca;border-radius:4px;
                  padding:4px;margin-bottom:4px;">
        <div style="font-size:11px;font-weight:bold;color:#991b1b;
                    padding:2px 4px 4px;border-bottom:1px solid #fecaca;margin-bottom:4px;">
          ✕ Было
        </div>
        {ctx_before}
        {old_html}
        {ctx_after}
      </div>
    </td>
    <td width="50%" valign="top" style="padding:0 0 0 4px;">
      <div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:4px;
                  padding:4px;margin-bottom:4px;">
        <div style="font-size:11px;font-weight:bold;color:#166534;
                    padding:2px 4px 4px;border-bottom:1px solid #bbf7d0;margin-bottom:4px;">
          ✓ Стало
        </div>
        {ctx_before}
        {new_html}
        {ctx_after}
      </div>
    </td>
  </tr>
</table>"""


def _section_email_html(sd) -> str:
    """HTML-блок для одной секции в email."""
    status_colors = {
        "added":    ("#f0fdf4", "#166534", "#bbf7d0", "✚ Добавлена"),
        "removed":  ("#fef2f2", "#991b1b", "#fecaca", "✕ Удалена"),
        "modified": ("#fffbeb", "#92400e", "#fde68a", "✎ Изменена"),
    }
    bg, fg, border, label = status_colors.get(
        sd.status, ("#f9fafb", "#374151", "#e5e7eb", "✔ Без изменений"))

    header = f"""
<div style="background:{bg};border:1px solid {border};border-radius:6px;
            margin:8px 0;padding:0;overflow:hidden;">
  <div style="background:{border};padding:6px 12px;display:flex;align-items:center;">
    <span style="font-weight:bold;color:{fg};font-size:13px;">{_esc_email(sd.section)}</span>
    <span style="margin-left:8px;background:{fg};color:white;font-size:10px;
                 padding:1px 7px;border-radius:10px;">{label}</span>"""

    if sd.status == "modified":
        pct = int(sd.similarity * 100)
        bar_w = int(sd.similarity * 80)
        bar_color = "#16a34a" if pct > 80 else "#d97706" if pct > 50 else "#dc2626"
        header += f"""
    <span style="margin-left:auto;font-size:10px;color:#6b7280;">
      Схожесть:&nbsp;
      <span style="display:inline-block;width:80px;height:8px;
                   background:#e5e7eb;border-radius:4px;vertical-align:middle;">
        <span style="display:inline-block;width:{bar_w}px;height:8px;
                     background:{bar_color};border-radius:4px;"></span>
      </span>
      &nbsp;<b style="color:{bar_color};">{pct}%</b>
    </span>"""

    header += "</div>\n  <div style='padding:8px 12px;'>"

    body = ""
    if sd.status == "added":
        preview = _esc_email(sd.new_text[:400])
        body = (f'<pre style="margin:0;font-family:Consolas,monospace;font-size:12px;'
                f'color:#166534;white-space:pre-wrap;">{preview}</pre>')
        if len(sd.new_text) > 400:
            body += f'<div style="color:#6b7280;font-size:11px;margin-top:4px;">'
            body += f'... ещё {len(sd.new_text)-400} символов</div>'

    elif sd.status == "removed":
        preview = _esc_email(sd.old_text[:400])
        body = (f'<pre style="margin:0;font-family:Consolas,monospace;font-size:12px;'
                f'color:#991b1b;white-space:pre-wrap;">{preview}</pre>')
        if len(sd.old_text) > 400:
            body += f'<div style="color:#6b7280;font-size:11px;margin-top:4px;">'
            body += f'... ещё {len(sd.old_text)-400} символов</div>'

    elif sd.status == "modified":
        for i, hunk in enumerate(sd.hunks, 1):
            body += (f'<div style="font-size:11px;color:#6b7280;'
                     f'margin:8px 0 2px;">Изменение {i}:</div>')
            body += _hunk_table(hunk)

    return header + body + "</div></div>"


def _stat_cell(num: str, label: str, color: str) -> str:
    return (f'<td align="center" style="padding:8px 16px;">'
            f'<div style="font-size:22px;font-weight:bold;color:{color};">{num}</div>'
            f'<div style="font-size:11px;color:#6b7280;margin-top:2px;">{label}</div>'
            f'</td>')


def generate_email_html(results: list) -> str:
    """
    Генерирует email-safe HTML с таблицами «Было / Стало».
    results: [(old_name, new_name, DocumentDiff), ...]
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    grand_add  = sum(d.total_additions for _, _, d in results)
    grand_del  = sum(d.total_deletions for _, _, d in results)
    grand_chng = sum(d.total_changes   for _, _, d in results)

    pairs_html = ""
    for idx, (old_name, new_name, diff) in enumerate(results, 1):
        # Счётчики пары
        stat_row = (
            f'<table cellpadding="0" cellspacing="0" style="margin:8px 0 12px;">'
            f'<tr>'
            f'{_stat_cell(str(len(diff.added_sections)),    "добавлено секций",  "#16a34a")}'
            f'{_stat_cell(str(len(diff.removed_sections)),  "удалено секций",    "#dc2626")}'
            f'{_stat_cell(str(len(diff.modified_sections)), "изменено секций",   "#d97706")}'
            f'{_stat_cell(f"+{diff.total_additions}",       "строк добавлено",   "#16a34a")}'
            f'{_stat_cell(f"−{diff.total_deletions}",       "строк удалено",     "#dc2626")}'
            f'</tr></table>'
        )

        sections_html = ""
        for sd in diff.added_sections:
            sections_html += _section_email_html(sd)
        for sd in diff.removed_sections:
            sections_html += _section_email_html(sd)
        for sd in diff.modified_sections:
            sections_html += _section_email_html(sd)

        if diff.total_changes == 0:
            sections_html = ('<div style="text-align:center;color:#16a34a;'
                             'padding:16px;font-size:14px;">✅ Документы идентичны</div>')

        pairs_html += f"""
<div style="margin:0 0 24px 0;">
  <!-- Заголовок пары -->
  <table width="100%" cellpadding="0" cellspacing="0"
         style="background:#1e40af;border-radius:6px 6px 0 0;">
    <tr>
      <td style="padding:10px 16px;">
        <span style="background:white;color:#1e40af;font-weight:bold;
                     font-size:11px;padding:1px 8px;border-radius:10px;">Пара {idx}</span>
        <span style="color:white;font-size:14px;font-weight:bold;margin-left:10px;">
          {_esc_email(old_name)}
          <span style="color:#93c5fd;margin:0 6px;">↔</span>
          {_esc_email(new_name)}
        </span>
      </td>
    </tr>
  </table>
  <!-- Тело пары -->
  <div style="border:1px solid #dbeafe;border-top:none;border-radius:0 0 6px 6px;
              padding:12px 16px;background:#ffffff;">
    {stat_row}
    {sections_html}
  </div>
</div>"""

    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#f0f2f5;font-family:'Segoe UI',Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f0f2f5;">
<tr><td align="center" style="padding:24px 16px;">

  <!-- Контейнер письма, max 700px -->
  <table width="700" cellpadding="0" cellspacing="0"
         style="max-width:700px;width:100%;">

    <!-- Шапка -->
    <tr>
      <td style="background:#2563eb;border-radius:8px 8px 0 0;padding:20px 24px;">
        <div style="color:white;font-size:20px;font-weight:bold;">
          📄 Отчёт сравнения документов
        </div>
        <div style="color:#bfdbfe;font-size:12px;margin-top:4px;">
          Дата: {now} · Пар сравнено: {len(results)}
        </div>
      </td>
    </tr>

    <!-- Итоговые счётчики -->
    <tr>
      <td style="background:white;padding:16px 24px;border-bottom:2px solid #e5e7eb;">
        <table cellpadding="0" cellspacing="0">
          <tr>
            {_stat_cell(str(len(results)),  "пар документов",   "#2563eb")}
            {_stat_cell(str(grand_chng),    "изменений всего",  "#d97706")}
            {_stat_cell(f"+{grand_add}",    "строк добавлено",  "#16a34a")}
            {_stat_cell(f"−{grand_del}",    "строк удалено",    "#dc2626")}
          </tr>
        </table>
      </td>
    </tr>

    <!-- Пары -->
    <tr>
      <td style="background:white;padding:20px 24px;border-radius:0 0 8px 8px;">
        {pairs_html}
      </td>
    </tr>

    <!-- Подвал -->
    <tr>
      <td style="padding:16px 0;text-align:center;color:#9ca3af;font-size:11px;">
        Сформировано DocCompare · {now}
      </td>
    </tr>

  </table>

</td></tr>
</table>
</body></html>"""
