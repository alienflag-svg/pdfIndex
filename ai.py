"""Запрос к модели. Интерфейс:
   load_settings(path, log) -> dict | None
   ask(text, cfg, log) -> dict | None
"""

import json
import httpx
import os
from httpx2 import Client
from openai import OpenAI
import threading
import re
import sys
import shutil


RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "документ": {
            "type": "object",
            "properties": {
                "заголовок": {"type": "string"},
                "подзаголовок": {"type": "string"},
                "описание": {"type": "string"},
                "дата": {"type": "string"},
                "местоположение": {"type": "string"},
                "участники": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "имя": {"type": "string"},
                            "роль": {"type": "string"},
                            "идентификационные_данные": {"type": "string"},
                            "контактные_данные": {"type": "string"}
                        },
                        "required": ["имя", "роль", "идентификационные_данные", "контактные_данные"],
                        "additionalProperties": False
                    }
                }
            },
            "required": ["заголовок", "подзаголовок", "описание", "дата", "местоположение", "участники"],
            "additionalProperties": False
        }
    },
    "required": ["документ"],
    "additionalProperties": False
}


def load_settings(path, log):
    """Читает settings.ini, секцию [AI]. Возвращает dict или None.

    Обязательные поля: server, api_key, model.
    Должен быть задан prompt или prompt_file (файл имеет приоритет).
    prompt_file по умолчанию — prompt.txt рядом с settings.ini.
    """
    import configparser

    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str  # type: ignore # сохраняем регистр ключей
    try:
        with open(path, "r", encoding="utf-8") as f:
            parser.read_file(f)
    except OSError as e:
        log(f"[НАСТРОЙКИ] Не удалось прочитать {path}: {e}\n")
        return None
    except configparser.Error as e:
        log(f"[НАСТРОЙКИ] Ошибка в {path}: {e}\n")
        return None

    if not parser.has_section("AI"):
        log("[НАСТРОЙКИ] В settings.ini нет секции [AI]\n")
        return None

    sec = parser["AI"]

    def get(key, default=""):
        try:
            return (sec.get(key, default) or "").strip()
        except Exception:
            return default

    cfg = {
        "server": get("server"),
        "api_key": get("api_key"),
        "model": get("model"),
        "prompt": get("prompt"),
        "prompt_file": get("prompt_file"),
    }

    for k in ("server", "api_key", "model"):
        if not cfg[k]:
            log(f"[НАСТРОЙКИ] В секции [AI] отсутствует поле: {k}\n")
            return None

    base_dir = os.path.dirname(os.path.abspath(path))

    # prompt_file имеет приоритет; по умолчанию — prompt.txt рядом с settings.ini
    prompt_file = cfg["prompt_file"] or "prompt.txt"
    p = prompt_file
    if not os.path.isabs(p):
        p = os.path.join(base_dir, p)

    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as pf:
                cfg["prompt"] = pf.read().strip()
        except OSError as e:
            log(f"[НАСТРОЙКИ] Не удалось прочитать prompt_file '{p}': {e}\n")
            return None
        if not cfg["prompt"]:
            log(f"[НАСТРОЙКИ] prompt_file '{p}' пуст\n")
            return None
    elif cfg["prompt"]:
        # файла нет, но prompt задан в INI — используем его
        pass
    else:
        log(f"[НАСТРОЙКИ] Нет ни prompt в [AI], ни файла '{p}'\n")
        return None

    return cfg


def ask(text, cfg, log):
    """Отправляет текст в модель, возвращает dict (JSON) или None.

    trust_env=False — игнорируем системный прокси (HTTP_PROXY/HTTPS_PROXY),
    иначе запросы к локальным серверам падают.
    """
    try:
        http_client = httpx.Client(trust_env=False, timeout=600.0)
        client = OpenAI(
            base_url=cfg["server"],
            api_key=cfg["api_key"],
            http_client=http_client, # type: ignore
        )
        response = client.chat.completions.create(
            model=cfg["model"],
            messages=[
                {"role": "system", "content": cfg["prompt"]},
                {"role": "user", "content": text[:12000]},
            ],
            temperature = 0,
            top_p = 1,
            timeout = 600,
            seed = 42,
            max_tokens = cfg.get("max_tokens",1024),
            extra_body={
                "top_k":0,
                "repeat_penalty":1.0,
                "chat_template_kwargs": {
                    "enable_thinking": cfg.get("enable_thinking",False)
                }
            },
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "document_analysis",
                    "strict": True,
                    "schema": RESPONSE_SCHEMA,
                },
            },
        )
        raw = response.choices[0].message.content or ""
        return json.loads(raw)
    except Exception as e:
        log(f"[ИИ] Ошибка: {e}\n")
        return None