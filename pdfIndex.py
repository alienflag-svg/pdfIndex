import os
import sys
import datetime
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext

import ocr
import ai
import db


def script_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def process_folder(folder, settings_path, dry_run, log, stop_event=None):
    def stopped():
        return stop_event is not None and stop_event.is_set()

    cfg = ai.load_settings(settings_path, log)
    if cfg is None:
        return

    db_path = os.path.join(script_dir(), "documents.db")
    conn = None
    if not dry_run:
        conn = db.init(db_path, log)
        if conn is None:
            return
        log(f"БД: {db_path} (перезаписана)\n")
    else:
        log("Пробный прогон: БД не создаётся.\n")

    files = [f for f in os.listdir(folder) if f.lower().endswith(".pdf")]
    if not files:
        log("В папке нет PDF-файлов.\n")
        if conn:
            conn.close()
        return

    log(f"Найдено PDF: {len(files)}\n{'=' * 60}\n")

    saved = 0
    skipped = 0

    for filename in files:
        if stopped():
            log("\n[ПРЕРВАНО] Остановка по запросу пользователя.\n")
            break

        src = os.path.join(folder, filename)
        log(f"[{filename}]\n")

        text = ocr.extract_text(src, stop_event=stop_event)
        if stopped():
            log("\n[ПРЕРВАНО] Остановка по запросу пользователя.\n")
            break
        if text is None:
            log("  пропуск — текст не получен\n")
            skipped += 1
            continue

        ai_json = ai.ask(text, cfg, log)
        if ai_json is None:
            log("  пропуск — ИИ не вернул результат\n")
            skipped += 1
            continue

        if dry_run:
            import json
            log(f"  [ПРОБА] ИИ вернул JSON ({len(json.dumps(ai_json, ensure_ascii=False))} символов)\n")
            log(f"  заголовок: {ai_json.get('документ', {}).get('заголовок', '?')}\n")
            saved += 1
        else:
            try:
                mtime = os.path.getmtime(src)
                file_created = datetime.datetime.fromtimestamp(mtime).isoformat(timespec="seconds")
            except Exception:
                file_created = None
            if db.save(conn, filename, file_created, ai_json, text, log):
                saved += 1
                log("  OK — записано в БД\n")
            else:
                skipped += 1

    if conn:
        conn.close()

    log("=" * 60 + "\n")
    if dry_run:
        log(f"Пробный прогон завершён. Успешно: {saved}, пропущено: {skipped}\n")
    else:
        log(f"Завершено. Записано в БД: {saved}, пропущено: {skipped}\n")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PDF → AI → SQLite")
        self.geometry("780x580")
        self.resizable(True, True)

        pad = {"padx": 6, "pady": 4}
        row = 0

        tk.Label(self, text="Папка с PDF:").grid(row=row, column=0, sticky="w", **pad)# type: ignore
        self.folder_var = tk.StringVar()
        tk.Entry(self, textvariable=self.folder_var, width=70).grid(row=row, column=1, sticky="we", **pad)# type: ignore
        tk.Button(self, text="Обзор…", command=self.choose_folder).grid(row=row, column=2, **pad)# type: ignore
        row += 1

        tk.Label(self, text="Файл настроек:").grid(row=row, column=0, sticky="w", **pad)# type: ignore
        self.settings_var = tk.StringVar(value=os.path.join(script_dir(), "settings.ini"))
        tk.Entry(self, textvariable=self.settings_var, width=70).grid(row=row, column=1, sticky="we", **pad) # type: ignore
        tk.Button(self, text="Обзор…", command=self.choose_settings).grid(row=row, column=2, **pad)# type: ignore
        row += 1

        tk.Label(
            self,
            text="settings.ini, секция [AI]: server, api_key, model, prompt или prompt_file "
                "(по умолчанию prompt.txt). Прокси игнорируется.",
            fg="gray", wraplength=720, justify="left",
        ).grid(row=row, column=0, columnspan=3, sticky="w", **pad) # type: ignore
        row += 1

        self.dry_run_var = tk.BooleanVar(value=False)
        tk.Checkbutton(self, text="Пробный прогон (dry run, без записи в БД)",
                       variable=self.dry_run_var).grid(row=row, column=0, columnspan=3, sticky="w", **pad) # type: ignore
        row += 1

        btn_frame = tk.Frame(self)
        btn_frame.grid(row=row, column=0, columnspan=3, sticky="we", **pad)  # type: ignore
        row += 1

        self.run_btn = tk.Button(btn_frame, text="Запуск", command=self.start, height=2)
        self.run_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))

        self.stop_btn = tk.Button(btn_frame, text="Прервать", command=self.stop,
                                  height=2, state="disabled")
        self.stop_btn.pack(side="left", fill="x", expand=True, padx=(4, 0))

        self.stop_event = threading.Event()

        self.log_widget = scrolledtext.ScrolledText(self, height=18, state="disabled")
        self.log_widget.grid(row=row, column=0, columnspan=3, sticky="nsew", **pad) # type: ignore

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(row, weight=1)

    def choose_folder(self):
        p = filedialog.askdirectory()
        if p:
            self.folder_var.set(p)

    def choose_settings(self):
        p = filedialog.askopenfilename(
            title="Файл настроек",
            filetypes=[("Все файлы", "*.*")])
        if p:
            self.settings_var.set(p)

    def log(self, msg):
        from datetime import datetime

        self.log_widget.configure(state="normal")
        self.log_widget.insert("end", datetime.now().strftime("%H:%M:%S")+" "+ msg)
        self.log_widget.see("end")
        self.log_widget.configure(state="disabled")

    def stop(self):
        self.stop_event.set()
        self.stop_btn.configure(state="disabled")
        self.log("\n[ЗАПРОС] Прерывание…\n")

    def _reset_buttons(self):
        self.run_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.stop_event.clear()

    def start(self):
        folder = self.folder_var.get().strip()
        settings = self.settings_var.get().strip()

        if not folder or not os.path.isdir(folder):
            messagebox.showerror("Ошибка", "Выберите существующую папку с PDF.")
            return
        if not settings or not os.path.isfile(settings):
            messagebox.showerror("Ошибка", "Выберите существующий файл настроек.")
            return

        self.stop_event.clear()
        self.run_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.log_widget.configure(state="normal")
        self.log_widget.delete("1.0", "end")
        self.log_widget.configure(state="disabled")

        dry_run = self.dry_run_var.get()

        def worker():
            try:
                process_folder(folder, settings, dry_run, self.log, self.stop_event)
            finally:
                self.after(0, self._reset_buttons)

        threading.Thread(target=worker, daemon=True).start()


if __name__ == "__main__":
    App().mainloop()