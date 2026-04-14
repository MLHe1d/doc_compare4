#!/usr/bin/env python3
"""
app.py — Графический интерфейс для сравнения документов.
Только стандартная библиотека Python 3.

Outlook-интеграция:
  Создаём .eml (MIME multipart) и открываем через os.startfile().
  Windows передаёт файл почтовому клиенту по умолчанию (Outlook).
  Outlook открывает письмо в режиме черновика — пользователь
  сам дописывает текст, выбирает получателей и при желании
  добавляет вложения, после чего нажимает «Отправить».
  Никакой COM-автоматизации, win32com, subprocess — только
  стандартный os.startfile, который Windows воспринимает как
  обычный двойной клик по файлу. Никаких подозрений у антивируса
  и Outlook Security Guard.
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from comparator import compare_texts
from reporter import generate_report, generate_combined_report, generate_email_html

# ──────────────────────────────────────────────────────────────
# Цвета и стили
# ──────────────────────────────────────────────────────────────
BG       = "#f0f2f5"
BG_CARD  = "#ffffff"
ACCENT   = "#2563eb"
ACCENT_H = "#1d4ed8"
RED      = "#dc2626"
GREEN    = "#16a34a"
ORANGE   = "#d97706"
GRAY     = "#6b7280"
BORDER   = "#e5e7eb"
TEXT     = "#111827"
TEXT_SUB = "#6b7280"

SUPPORTED = [".docx", ".doc", ".pdf", ".xlsx", ".xlsb"]

FILETYPES = [
    ("Документы", "*.docx *.doc *.pdf *.xlsx *.xlsb"),
    ("Word документы", "*.docx *.doc"),
    ("PDF файлы", "*.pdf"),
    ("Excel файлы", "*.xlsx *.xlsb"),
    ("Все файлы", "*.*"),
]


def read_document(path: Path) -> dict:
    """Читает документ нужным ридером."""
    ext = path.suffix.lower()
    if ext == ".docx":
        from readers.docx_reader import read_docx
        return read_docx(path)
    elif ext == ".doc":
        from doc_reader import read_doc
        return read_doc(path)
    elif ext == ".pdf":
        from pdf_reader import read_pdf
        return read_pdf(path)
    elif ext == ".xlsx":
        from readers.xlsx_reader import read_xlsx
        return read_xlsx(path)
    elif ext == ".xlsb":
        from xlsb_reader import read_xlsb
        return read_xlsb(path)
    else:
        raise ValueError(f"Неподдерживаемый формат: {ext}")


# ──────────────────────────────────────────────────────────────
# Виджет одной пары документов
# ──────────────────────────────────────────────────────────────
class PairRow(tk.Frame):
    """Одна строка: [Старый файл] [Новый файл] [Удалить]"""

    def __init__(self, master, index: int, on_delete, **kw):
        super().__init__(master, bg=BG_CARD, **kw)
        self.index = index
        self.on_delete = on_delete
        self.old_var = tk.StringVar()
        self.new_var = tk.StringVar()
        self._build()

    def _build(self):
        self.num_label = tk.Label(self, text=f"#{self.index + 1}",
                                  bg=BG_CARD, fg=ACCENT,
                                  font=("Segoe UI", 10, "bold"), width=3)
        self.num_label.grid(row=0, column=0, padx=(8, 4), pady=6)

        tk.Label(self, text="Старый:", bg=BG_CARD, fg=TEXT_SUB,
                 font=("Segoe UI", 9)).grid(row=0, column=1, padx=(0, 2))
        self._make_file_entry(self.old_var, column=2)

        tk.Label(self, text="Новый:", bg=BG_CARD, fg=TEXT_SUB,
                 font=("Segoe UI", 9)).grid(row=0, column=4, padx=(8, 2))
        self._make_file_entry(self.new_var, column=5)

        btn = tk.Button(self, text="✕", bg=BG_CARD, fg=RED,
                        font=("Segoe UI", 11, "bold"),
                        relief="flat", cursor="hand2",
                        command=self._delete, bd=0,
                        activebackground=BG_CARD, activeforeground=RED)
        btn.grid(row=0, column=7, padx=(6, 8))

        sep = tk.Frame(self, bg=BORDER, height=1)
        sep.grid(row=1, column=0, columnspan=8, sticky="ew", padx=8)

        self.columnconfigure(2, weight=1)
        self.columnconfigure(5, weight=1)

    def _make_file_entry(self, var, column):
        frame = tk.Frame(self, bg=BORDER, bd=1)
        frame.grid(row=0, column=column, sticky="ew", padx=2)

        entry = tk.Entry(frame, textvariable=var, font=("Segoe UI", 9),
                         bg=BG_CARD, fg=TEXT, relief="flat", width=28)
        entry.pack(side="left", fill="x", expand=True, padx=4, pady=3)

        btn = tk.Button(frame, text="📂", bg=BG_CARD, fg=ACCENT,
                        font=("Segoe UI", 9), relief="flat", cursor="hand2",
                        command=lambda v=var: self._browse(v),
                        bd=0, activebackground=BG_CARD)
        btn.pack(side="right", padx=2)

        if column == 2:
            self.old_entry_frame = frame
        else:
            self.new_entry_frame = frame

        self.columnconfigure(column, weight=1)

    def _browse(self, var):
        path = filedialog.askopenfilename(filetypes=FILETYPES)
        if path:
            var.set(path)

    def _delete(self):
        self.on_delete(self)

    def renumber(self, idx):
        self.index = idx
        self.num_label.config(text=f"#{idx + 1}")

    def get_paths(self):
        return self.old_var.get().strip(), self.new_var.get().strip()

    def validate(self):
        old, new = self.get_paths()
        errors = []
        if not old:
            errors.append(f"Пара #{self.index+1}: не выбран старый файл")
        elif not os.path.exists(old):
            errors.append(f"Пара #{self.index+1}: старый файл не найден")
        if not new:
            errors.append(f"Пара #{self.index+1}: не выбран новый файл")
        elif not os.path.exists(new):
            errors.append(f"Пара #{self.index+1}: новый файл не найден")
        return errors


# ──────────────────────────────────────────────────────────────
# Основное окно
# ──────────────────────────────────────────────────────────────
class DocCompareApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("DocCompare — Сравнение документов")
        self.geometry("860x640")
        self.minsize(700, 480)
        self.configure(bg=BG)
        self._set_icon()
        self._pairs: list[PairRow] = []
        self._last_html: str = ""
        self._last_results: list = []
        self._build_ui()
        self._add_pair()

    def _set_icon(self):
        try:
            self.iconbitmap(default="")
        except Exception:
            pass

    # ── UI ────────────────────────────────────────────────────
    def _build_ui(self):
        header = tk.Frame(self, bg=ACCENT)
        header.pack(fill="x")
        tk.Label(header, text="📄  DocCompare",
                 bg=ACCENT, fg="white",
                 font=("Segoe UI", 14, "bold"),
                 pady=12).pack(side="left", padx=20)
        tk.Label(header,
                 text="Сравнение версий документов",
                 bg=ACCENT, fg="#bfdbfe",
                 font=("Segoe UI", 10)).pack(side="left")

        pairs_outer = tk.Frame(self, bg=BG)
        pairs_outer.pack(fill="both", expand=True, padx=20, pady=(16, 0))

        tk.Label(pairs_outer, text="Пары документов для сравнения",
                 bg=BG, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(anchor="w")

        container = tk.Frame(pairs_outer, bg=BG_CARD,
                             relief="solid", bd=1,
                             highlightbackground=BORDER)
        container.pack(fill="both", expand=True, pady=(6, 0))

        self._canvas = tk.Canvas(container, bg=BG_CARD,
                                 highlightthickness=0, bd=0)
        scrollbar = ttk.Scrollbar(container, orient="vertical",
                                  command=self._canvas.yview)
        self._pairs_frame = tk.Frame(self._canvas, bg=BG_CARD)

        self._pairs_frame.bind("<Configure>",
            lambda e: self._canvas.configure(
                scrollregion=self._canvas.bbox("all")))

        self._canvas_window = self._canvas.create_window(
            (0, 0), window=self._pairs_frame, anchor="nw")
        self._canvas.bind("<Configure>",
            lambda e: self._canvas.itemconfig(
                self._canvas_window, width=e.width))

        self._canvas.configure(yscrollcommand=scrollbar.set)
        self._canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        add_btn = tk.Button(pairs_outer, text="+ Добавить пару",
                            bg=BG, fg=ACCENT,
                            font=("Segoe UI", 9, "bold"),
                            relief="flat", cursor="hand2",
                            command=self._add_pair, bd=0,
                            activebackground=BG, activeforeground=ACCENT_H)
        add_btn.pack(anchor="w", pady=(6, 0))

        bottom = tk.Frame(self, bg=BG, pady=12)
        bottom.pack(fill="x", padx=20)

        self._status_var = tk.StringVar(value="Готов к работе")
        self._status_lbl = tk.Label(bottom, textvariable=self._status_var,
                                    bg=BG, fg=GRAY, font=("Segoe UI", 9),
                                    anchor="w")
        self._status_lbl.pack(side="left", fill="x", expand=True)

        self._progress = ttk.Progressbar(bottom, mode="indeterminate",
                                         length=160)

        btn_frame = tk.Frame(bottom, bg=BG)
        btn_frame.pack(side="right")

        self._html_btn = self._make_btn(btn_frame, "🌐  HTML-отчёт",
                                        ORANGE, self._save_html)
        self._html_btn.pack(side="left", padx=(0, 8))
        self._html_btn.config(state="disabled")

        self._outlook_btn = self._make_btn(btn_frame, "✉️  Открыть в Outlook",
                                           GREEN, self._send_outlook)
        self._outlook_btn.pack(side="left", padx=(0, 8))
        self._outlook_btn.config(state="disabled")

        self._run_btn = self._make_btn(btn_frame, "▶  Сравнить",
                                       ACCENT, self._run)
        self._run_btn.pack(side="left")

    def _make_btn(self, parent, text, color, cmd):
        return tk.Button(parent, text=text, bg=color, fg="white",
                         font=("Segoe UI", 9, "bold"),
                         relief="flat", cursor="hand2",
                         command=cmd, bd=0, padx=14, pady=7,
                         activebackground=color, activeforeground="white")

    # ── Управление парами ────────────────────────────────────
    def _add_pair(self):
        idx = len(self._pairs)
        row = PairRow(self._pairs_frame, idx, on_delete=self._delete_pair)
        row.pack(fill="x", pady=0)
        self._pairs.append(row)

    def _delete_pair(self, row: PairRow):
        if len(self._pairs) <= 1:
            messagebox.showwarning("Внимание", "Должна остаться хотя бы одна пара.")
            return
        row.pack_forget()
        row.destroy()
        self._pairs.remove(row)
        for i, p in enumerate(self._pairs):
            p.renumber(i)

    # ── Сравнение ────────────────────────────────────────────
    def _validate(self) -> list:
        errors = []
        if not self._pairs:
            errors.append("Добавьте хотя бы одну пару документов.")
        for p in self._pairs:
            errors.extend(p.validate())
        return errors

    def _run(self):
        errors = self._validate()
        if errors:
            messagebox.showerror("Ошибки", "\n".join(errors))
            return

        self._set_busy(True)
        self._status("Чтение и сравнение документов…")
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        try:
            results = []
            for i, pair in enumerate(self._pairs):
                old_p = Path(pair.get_paths()[0])
                new_p = Path(pair.get_paths()[1])
                self._status(f"Читаю пару {i+1}/{len(self._pairs)}: "
                             f"{old_p.name} ↔ {new_p.name}")

                old_sec = read_document(old_p)
                new_sec = read_document(new_p)
                diff    = compare_texts(old_sec, new_sec)
                results.append((old_p.name, new_p.name, diff))

            self._status("Генерирую отчёт…")
            html = generate_combined_report(results)
            self._last_html = html
            self._last_results = results
            self.after(0, self._on_done)
        except Exception as exc:
            msg =str(exc)
            self.after(0, lambda m=msg: self._on_error(m))

    def _on_done(self):
        self._set_busy(False)
        self._status(f"✅ Готово! Сравнено пар: {len(self._pairs)}")
        self._html_btn.config(state="normal")
        self._outlook_btn.config(state="normal")
        ans = messagebox.askquestion(
            "Готово",
            "Сравнение завершено!\n\nОткрыть HTML-отчёт в браузере?",
            icon="info"
        )
        if ans == "yes":
            self._open_in_browser()

    def _on_error(self, msg):
        self._set_busy(False)
        self._status("❌ Ошибка")
        messagebox.showerror("Ошибка при сравнении", msg)

    # ── Действия с отчётом ───────────────────────────────────
    def _require_report(self) -> bool:
        if not self._last_html:
            messagebox.showwarning("Нет отчёта",
                                   "Сначала выполните сравнение (кнопка ▶ Сравнить).")
            return False
        return True

    def _save_html(self):
        if not self._require_report():
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".html",
            filetypes=[("HTML файл", "*.html"), ("Все файлы", "*.*")],
            initialfile="report.html",
        )
        if path:
            Path(path).write_text(self._last_html, encoding="utf-8")
            self._status(f"Отчёт сохранён: {Path(path).name}")
            ans = messagebox.askquestion(
                "Сохранено",
                f"Файл сохранён:\n{path}\n\nОткрыть в браузере?"
            )
            if ans == "yes":
                self._open_html_file(path)

    def _open_in_browser(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".html", delete=False,
                                          mode="w", encoding="utf-8")
        tmp.write(self._last_html)
        tmp.close()
        self._open_html_file(tmp.name)

    def _open_html_file(self, path: str):
        import webbrowser
        webbrowser.open(f"file:///{Path(path).as_posix()}")

    # ── Outlook через .eml ───────────────────────────────────
    def _send_outlook(self):
        """
        Создаёт .eml (MIME, только стандартная библиотека) и открывает
        его через os.startfile — Windows передаёт файл Outlook.
        Outlook открывает его как черновик: пользователь сам выбирает
        получателей, дописывает текст и при желании добавляет вложения.

        Почему это не вызывает подозрений у Outlook Security Guard:
        - os.startfile == двойной клик в Проводнике с точки зрения Windows.
        - Нет вызовов Outlook Object Model, нет COM/win32com/subprocess.
        - .eml — обычный почтовый файл, открытый пользователем вручную.
        - Outlook Security Guard блокирует только programmatic send
          (Application.Send/Namespace.SendAndReceive через автоматизацию),
          а не открытие черновиков.
        """
        if not self._require_report():
            return

        self._set_busy(True)
        self._status("Формирую письмо…")
        threading.Thread(target=self._outlook_worker, daemon=True).start()

    def _outlook_worker(self):
        try:
            from email.mime.multipart import MIMEMultipart
            from email.mime.text import MIMEText

            subject = f"Отчёт сравнения документов — {datetime.now():%Y-%m-%d}"
            email_html = generate_email_html(self._last_results)

            # ── Собираем MIME-письмо ──────────────────────────────
            # multipart/mixed — так Outlook понимает, что это черновик
            # с телом письма; To и From намеренно пустые —
            # пользователь заполнит сам перед отправкой.
            msg = MIMEMultipart("mixed")
            msg["Subject"] = subject
            msg["From"]    = ""
            msg["To"]      = ""
            msg["MIME-Version"] = "1.0"

            # Альтернативные части: plain-текст + HTML-тело с таблицами
            alt = MIMEMultipart("alternative")
            plain_text = (
                "Отчёт сравнения документов.\n"
                "Для просмотра таблиц изменений откройте письмо в HTML-режиме."
            )
            alt.attach(MIMEText(plain_text, "plain", "utf-8"))
            alt.attach(MIMEText(email_html, "html", "utf-8"))
            msg.attach(alt)

            # Опционально: вложить HTML-отчёт как файл
            # (пользователь может скачать полный отчёт)
            html_attachment = MIMEText(self._last_html, "html", "utf-8")
            html_attachment.add_header(
                "Content-Disposition", "attachment",
                filename=f"doc_compare_report_{datetime.now():%Y%m%d}.html"
            )
            msg.attach(html_attachment)

            # ── Определяем путь сохранения ───────────────────────
            # Сохраняем во временную папку (не засоряем Документы)
            save_dir = Path(tempfile.gettempdir())
            eml_path = save_dir / f"doc_compare_{datetime.now():%Y%m%d_%H%M%S}.eml"

            # Пишем в UTF-8; стандарт .eml требует ASCII,
            # но Outlook корректно обрабатывает UTF-8 BOM-less
            eml_path.write_text(msg.as_string(), encoding="utf-8")

            self.after(0, lambda: self._open_eml(eml_path))

        except Exception as exc:
            self.after(0, lambda: self._on_error(str(exc)))
        finally:
            self.after(0, lambda: self._set_busy(False))

    def _open_eml(self, eml_path: Path):
        """
        Передаёт .eml Windows через ShellExecute (os.startfile).
        Windows ищет ассоциацию для .eml — обычно это Outlook —
        и открывает файл точно так же, как при двойном клике
        в Проводнике. Письмо появляется в окне создания/редактирования,
        готово к редактированию и НЕ отправляется автоматически.
        """
        try:
            os.startfile(str(eml_path))
            self._status("✅ Письмо открыто в Outlook")
            messagebox.showinfo(
                "Письмо открыто",
                "Outlook открыл готовое письмо.\n\n"
                "В теле письма — таблицы изменений.\n"
                "Во вложении — полный HTML-отчёт.\n\n"
                "Добавьте получателей, допишите сообщение\n"
                "и нажмите «Отправить» когда будете готовы.\n\n"
                f"Файл письма (если не открылся):\n{eml_path}"
            )
        except Exception as e:
            messagebox.showerror(
                "Не удалось открыть письмо",
                f"Файл .eml сохранён, но не открылся автоматически:\n{eml_path}\n\n"
                f"Откройте его двойным кликом в Проводнике.\n\nОшибка: {e}"
            )

    # ── Утилиты ─────────────────────────────────────────────
    def _set_busy(self, busy: bool):
        state = "disabled" if busy else "normal"
        self._run_btn.config(state=state)
        if busy:
            self._progress.pack(side="left", padx=(0, 10))
            self._progress.start(12)
        else:
            self._progress.stop()
            self._progress.pack_forget()

    def _status(self, msg: str):
        self.after(0, lambda: self._status_var.set(msg))


# ──────────────────────────────────────────────────────────────
def main():
    app = DocCompareApp()
    app.mainloop()


if __name__ == "__main__":
    main()