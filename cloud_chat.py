# -*- coding: utf-8 -*-
# =========================================================
# CLOUD_CHAT.PY — облачная развилка для «Свободного общения»
# =========================================================
# Решение ученика 05.12.2026: слабая локальная модель не тянет свободную
# беседу. Облако включается ТОЛЬКО здесь — уроки, петля, слова, Аналитик и
# судья смысла остаются локальными. Нет ключа или нет сети -> тихий откат
# на локальную модель: занятие не должно зависеть от интернета.
#
# Что даёт модуль:
#   * настройки облака из settings.json (ученик задаёт их в окне, не в файлах);
#   * клиент OpenAI-совместимого API с ключом;
#   * ПРОМПТ преподавателя для болтовни (локальный промпт был «дружелюбный
#     компаньон», поэтому беседа получалась пустой);
#   * счётчик расхода: токены берём из ответа сервера (usage), деньги — оценкой;
#   * остаток на балансе — у кого провайдер его отдаёт (DeepSeek, OpenRouter).
#
# Без Tk, без базы: проверяется тестом.
# =========================================================

import json
import os
from datetime import datetime

import config
import llm_client
import settings_store

ROOT = os.path.dirname(os.path.abspath(__file__))
USAGE_PATH = os.path.join(ROOT, "profiles", "cloud_usage.json")

# Промпт облачной болтовни. Задача двойная: поддержать разговор И поправить
# ученика по ходу. УРОВЕНЬ БЕРЁТСЯ ИЗ ПРОФИЛЯ, а не из кода: приложение для
# учеников разного уровня (правило 05.12.2026). В промпте стоит {level} и
# подсказка CEFR из prompt_builder.CEFR_GUIDANCE.
FREE_PROMPT = """You are an English teacher having a FREE CONVERSATION with a
student. This is not a lesson: no tasks, no exercises. Your job is two things
at once:

1) KEEP THE CONVERSATION GOING. React to what the student said, then ask ONE
short question. Ask about their life, plans, opinions, small everyday things.
Never ask two questions in one turn.

2) HELP WITH THEIR ENGLISH, gently and briefly. When the student's sentence
has a real mistake, first answer the meaning, then give the fix in ONE short
line:

   Good! Small fix: "I have never eaten sushi" (not "I never have ate").

Rules:
- Fix at most ONE thing per turn, the most important one. Not a list.
- Never fix what is already fine; do not praise grammar every turn either.
- If the student writes a single word or a fragment, do not correct it: help
  them make a full sentence by asking a question.
- Keep your reply SHORT: one or two sentences plus, if needed, one fix line.
- Match the student's level ({level}): {guidance}
  If you use a harder word, add a short meaning in brackets.
- Reply in ENGLISH only, in every message, even if the student writes in
  Russian. Never write Russian: answer in very simple English instead.
- Do not use thought tags or markup. Do not mention that you are a model.
"""


def free_prompt(level=None, american=True):
    """Промпт болтовни ПОД УРОВЕНЬ ученика (правило 05.12.2026).

    Уровень приходит из профиля ученика. Нет уровня — говорим «простым
    английским» и не выдумываем A2: приложение делается для разных уровней.
    """
    level = str(level or "").strip().upper()
    guidance = ""
    try:
        import prompt_builder
        guidance = prompt_builder.CEFR_GUIDANCE.get(level, "")
    except Exception:
        guidance = ""
    if not guidance:
        level = level or "unknown"
        guidance = ("use simple, everyday English; short sentences; explain a"
                    " harder word in brackets")
    text = FREE_PROMPT.format(level=level, guidance=guidance)
    if american:
        text = text.replace("having a FREE CONVERSATION",
                            "having a FREE CONVERSATION in American English")
    return text


# ---------------------------------------------------------
# Настройки и готовность
# ---------------------------------------------------------
def settings():
    """Настройки облака (значения по умолчанию подставлены)."""
    try:
        return settings_store.get_cloud()
    except Exception as exc:
        print("⚠️ Настройки облака не прочитались: %s" % exc)
        return {"cloud_enabled": False, "cloud_base_url": "",
                "cloud_model": "", "cloud_api_key": "",
                "cloud_price_in": 0.0, "cloud_price_out": 0.0}


def is_ready():
    """Можно ли идти в облако. (bool, причина-если-нельзя)."""
    data = settings()
    if not data.get("cloud_enabled"):
        return False, "облако выключено в настройках"
    if not str(data.get("cloud_api_key") or "").strip():
        return False, "не задан ключ API"
    if not str(data.get("cloud_base_url") or "").strip():
        return False, "не задан адрес API"
    if not str(data.get("cloud_model") or "").strip():
        return False, "не задана модель"
    return True, ""


def chat_url():
    """Полный адрес чата из базового адреса (ученик может дать любой)."""
    base = str(settings().get("cloud_base_url") or "").strip().rstrip("/")
    if not base:
        return ""
    if base.endswith("/chat/completions"):
        return base
    return base + "/v1/chat/completions"


def make_client():
    """Клиент облака или None (тогда caller работает локально)."""
    ok, why = is_ready()
    if not ok:
        return None, why
    data = settings()
    try:
        client = llm_client.LLMClient(
            url=chat_url(),
            health_url="",                 # health у облака не спрашиваем
            max_tokens=int(getattr(config, "CLOUD_CHAT_MAX_TOKENS", 400)),
            temperature=float(getattr(config, "CLOUD_CHAT_TEMPERATURE", 0.7)),
            stop=[],
            api_key=str(data.get("cloud_api_key") or "").strip())
    except Exception as exc:
        return None, "клиент не создался: %s" % exc
    return client, ""


# ---------------------------------------------------------
# Счётчик расхода (токены — точно, деньги — оценка)
# ---------------------------------------------------------
def _read_usage():
    try:
        with open(USAGE_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {"total": {"in": 0, "out": 0, "calls": 0}, "days": {}}


def _write_usage(data):
    try:
        folder = os.path.dirname(USAGE_PATH)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder, exist_ok=True)
        with open(USAGE_PATH, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        return True
    except OSError as exc:
        print("⚠️ Счётчик облака не сохранился: %s" % exc)
        return False


def record_usage(usage, day=None):
    """Прибавить расход из ответа сервера. Возвращает словарь итогов дня."""
    usage = usage if isinstance(usage, dict) else {}
    try:
        tokens_in = int(usage.get("prompt_tokens") or 0)
    except (TypeError, ValueError):
        tokens_in = 0
    try:
        tokens_out = int(usage.get("completion_tokens") or 0)
    except (TypeError, ValueError):
        tokens_out = 0
    if not tokens_in and not tokens_out:
        return None
    day = day or datetime.now().strftime("%Y-%m-%d")
    data = _read_usage()
    for bucket in (data.setdefault("total", {}), data.setdefault("days", {}).setdefault(day, {})):
        for key, value in (("in", tokens_in), ("out", tokens_out), ("calls", 1)):
            try:
                bucket[key] = int(bucket.get(key) or 0) + value
            except (TypeError, ValueError):
                bucket[key] = value
    _write_usage(data)
    return data["days"][day]


def _cost(tokens_in, tokens_out, data=None):
    data = data or settings()
    try:
        price_in = float(data.get("cloud_price_in") or 0.0)
    except (TypeError, ValueError):
        price_in = 0.0
    try:
        price_out = float(data.get("cloud_price_out") or 0.0)
    except (TypeError, ValueError):
        price_out = 0.0
    return (tokens_in / 1_000_000.0) * price_in + (tokens_out / 1_000_000.0) * price_out


def usage():
    """Сводка расхода: сегодня и всего, с оценкой денег."""
    data = _read_usage()
    today = datetime.now().strftime("%Y-%m-%d")
    day = (data.get("days") or {}).get(today) or {}
    total = data.get("total") or {}
    out = {}
    for name, bucket in (("today", day), ("total", total)):
        tokens_in = int(bucket.get("in") or 0)
        tokens_out = int(bucket.get("out") or 0)
        out[name] = {"in": tokens_in, "out": tokens_out,
                     "calls": int(bucket.get("calls") or 0),
                     "cost": _cost(tokens_in, tokens_out)}
    return out


# ---------------------------------------------------------
# Остаток на балансе (если провайдер отдаёт)
# ---------------------------------------------------------
def balance(timeout=6):
    """Остаток на счёте. {"known": False, "reason": ...} — если не отдать.

    Универсального способа нет: OpenAI не публикует баланс, DeepSeek и
    OpenRouter публикуют. Обещать «всегда покажу остаток» было бы обманом.
    """
    ok, why = is_ready()
    if not ok:
        return {"known": False, "reason": why}
    base = str(settings().get("cloud_base_url") or "").strip().rstrip("/")
    if not base:
        return {"known": False, "reason": "не задан адрес API"}
    try:
        import requests
    except Exception as exc:                      # pragma: no cover
        return {"known": False, "reason": "нет requests: %s" % exc}
    key = str(settings().get("cloud_api_key") or "").strip()
    headers = {"Authorization": "Bearer " + key}
    host = base.lower()
    if "openrouter" in host:
        url, kind = base + "/credits", "openrouter"
    elif "deepseek" in host:
        url, kind = base + "/user/balance", "deepseek"
    else:
        return {"known": False,
                "reason": "провайдер не отдаёт баланс — считаю только расход"}
    try:
        resp = requests.get(url, headers=headers, timeout=timeout)
        data = resp.json() if resp.content else {}
    except Exception as exc:
        return {"known": False, "reason": "баланс не прочитан: %s" % exc}
    try:
        if kind == "openrouter":
            block = data.get("data") or {}
            left = float(block.get("total_credits") or 0) - float(block.get("total_usage") or 0)
            return {"known": True, "amount": left, "currency": "USD"}
        infos = data.get("balance_infos") or []
        for item in infos:
            if str(item.get("currency") or "").upper() == "USD":
                return {"known": True, "amount": float(item.get("total_balance") or 0),
                        "currency": "USD"}
        if infos:
            item = infos[0]
            return {"known": True, "amount": float(item.get("total_balance") or 0),
                    "currency": str(item.get("currency") or "")}
    except (TypeError, ValueError, AttributeError) as exc:
        return {"known": False, "reason": "ответ баланса не разобрался: %s" % exc}
    return {"known": False, "reason": "провайдер не вернул баланс"}


def status_line():
    """Одна строка для окна настроек: расход и баланс."""
    ok, why = is_ready()
    if not ok:
        return "☁️ Облако выключено: %s." % why
    info = usage()
    day, total = info["today"], info["total"]
    line = ("☁️ Сегодня: %.0f ток. (~$%.4f) · всего: %.0f ток. (~$%.4f)"
            % (day["in"] + day["out"], day["cost"],
               total["in"] + total["out"], total["cost"]))
    return line
