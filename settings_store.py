# -*- coding: utf-8 -*-
# =========================================================
# SETTINGS_STORE.PY — настройки приложения (модель, английский голос)
# =========================================================
# Маленькое надёжное хранилище настроек в settings.json (рядом с config.py).
# Файл НЕ обязателен: нет/битый → берём значения по умолчанию, не падаем.
# Читается ОДИН раз при старте сервера — до появления окна, поэтому модуль
# не зависит ни от tkinter, ни от ролей.
# =========================================================

import json
import os

import config

SETTINGS_PATH = os.path.join(config.BASE_DIR, "settings.json")

DEFAULTS = {
    "model_id": config.DEFAULT_MODEL_ID,
    "voice_en": "",          # "" → английский голос по умолчанию (см. tts.py)
    # --- звуки кнопок и ответов (05.12.2026, просьба ученика) ---
    "sfx_enabled": True,
    # --- облачный разговор (05.12.2026): задаётся в «Настройках» ---
    "cloud_enabled": bool(getattr(config, "CLOUD_CHAT_ENABLED", True)),
    "cloud_base_url": getattr(config, "CLOUD_CHAT_BASE_URL", ""),
    "cloud_model": getattr(config, "CLOUD_CHAT_MODEL", ""),
    "cloud_api_key": "",     # ключ ученика; в git НЕ попадает (settings.json)
    "cloud_price_in": getattr(config, "CLOUD_PRICE_IN_USD", 0.0),
    "cloud_price_out": getattr(config, "CLOUD_PRICE_OUT_USD", 0.0),
}


def load():
    """Все настройки словарём. Нет/битый файл → {} (кладём дефолты ниже)."""
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return data
    except (FileNotFoundError, ValueError, OSError):
        pass
    return {}


def save(data):
    """Полностью перезаписывает настройки. True при успехе."""
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as fh:
            json.dump(data if isinstance(data, dict) else {}, fh,
                      indent=4, ensure_ascii=False)
        return True
    except OSError as exc:
        print(f"⚠️ Не удалось сохранить настройки: {exc}")
        return False


def get(key, default=None):
    value = load().get(key)
    if value is None:
        return DEFAULTS.get(key, default)
    return value


def set_value(key, value):
    """Меняет один ключ, остальные сохраняет."""
    data = load()
    data[key] = value
    return save(data)


def get_overrides():
    """Ручные переопределения записей моделей: {model_id: {ctx, extra_args, ...}}."""
    data = load().get("model_overrides")
    return data if isinstance(data, dict) else {}


def set_override(model_id, patch):
    """Переопределить поля модели (ctx/mmproj/extra_args/...). None-поля стирают."""
    data = load()
    overrides = data.get("model_overrides")
    if not isinstance(overrides, dict):
        overrides = {}
    if patch is None:
        overrides.pop(model_id, None)
    else:
        overrides[model_id] = dict(patch)
    data["model_overrides"] = overrides
    return save(data)


def get_selected_model_id():
    """id выбранной модели. Недоступную заменяем на доступную/дефолт."""
    model_id = load().get("model_id") or config.DEFAULT_MODEL_ID
    # доступность спрашиваем у РЕЕСТРА (учитывает авто-найденные), с откатом
    # на ручной список, если реестр недоступен (например, в ранних тестах)
    try:
        import model_registry
        if model_registry.model_is_available(model_id):
            return model_id
        available = model_registry.available_models()
        if available:
            return available[0]["id"]
        return model_id
    except Exception:
        if config.model_is_available(model_id):
            return model_id
        available = config.available_models()
        if available:
            return available[0]["id"]
        return model_id


def set_selected_model(model_id):
    return set_value("model_id", model_id)


# ---------- облачный разговор (05.12.2026) ----------
CLOUD_KEYS = ("cloud_enabled", "cloud_base_url", "cloud_model",
              "cloud_api_key", "cloud_price_in", "cloud_price_out")


def get_cloud():
    """Настройки облака одним словарём (недостающее — из DEFAULTS)."""
    data = load()
    out = {}
    for key in CLOUD_KEYS:
        value = data.get(key)
        out[key] = DEFAULTS.get(key) if value is None else value
    return out


def set_cloud(**fields):
    """Сохранить ТОЛЬКО переданные поля облака; остальные не трогаем.

    Пустое значение = «как по умолчанию» (ключ удаляем, а не пишем "").
    """
    data = load()
    for key, value in (fields or {}).items():
        if key not in CLOUD_KEYS:
            continue
        data[key] = value
    return save(data)


def has_cloud_key():
    """Задан ли ключ (без него развилка не работает)."""
    value = load().get("cloud_api_key")
    return isinstance(value, str) and bool(value.strip())


# ---------- звуки (05.12.2026) ----------
def get_sfx():
    """Включены ли звуки (по умолчанию — да)."""
    value = load().get("sfx_enabled")
    if value is None:
        return bool(DEFAULTS.get("sfx_enabled", True))
    return bool(value)


def set_sfx(on):
    """Запомнить включены ли звуки."""
    return set_value("sfx_enabled", bool(on))


def get_voice_en():

    """id выбранного английского голоса; "" — значит «по умолчанию в tts.py»."""
    value = load().get("voice_en")
    return value if isinstance(value, str) else ""


def set_voice_en(voice_id):
    """Запомнить английский голос (id edge-tts). Пустое → по умолчанию."""
    return set_value("voice_en", voice_id or "")
