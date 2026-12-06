"""SQLite. Интерфейс:
   init(path, log) -> connection | None
   save(conn, filename, file_created, ai_json, extracted_text, log) -> bool
"""

import os
import json
import sqlite3
import datetime


def init(path, log):
    """Создаёт БД заново. Возвращает соединение или None."""
    try:
        if os.path.exists(path):
            os.remove(path)
        conn = sqlite3.connect(path)
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                file_created TEXT,
                ai_response TEXT NOT NULL,
                extracted_text TEXT,
                processed_at TEXT NOT NULL
            )
        """)
        conn.commit()
        return conn
    except Exception as e:
        log(f"[БД] Ошибка инициализации: {e}\n")
        return None


def save(conn, filename, file_created, ai_json, extracted_text, log):
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO documents (filename, file_created, ai_response, extracted_text, processed_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                filename,
                file_created,
                json.dumps(ai_json, ensure_ascii=False),
                extracted_text,
                datetime.datetime.now().isoformat(timespec="seconds"),
            ),
        )
        conn.commit()
        return True
    except Exception as e:
        log(f"[БД] Ошибка записи {filename}: {e}\n")
        return False