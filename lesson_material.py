"""Материал урока: мини-сцена, вопросы по ней, фразы (17.11.2026).

Зачем: в живом уроке city/4.1 (16.11.2026) модель НЕ знала, о чём говорить —
в промпт уходило только название блока («Comparing Things»), и она выдумывала
вопросы («какое самое большое здание рядом»). Теперь материал лежит в
data/lessons_<уровень>.json (a0, a1, a2 …): короткая сцена (4-6
реплик), 2-3 вопроса ТОЛЬКО по сцене и фразы, которые ученик должен уметь
сказать сам. С 24.11.2026 читаются ВСЕ такие файлы, а не только a2.

Тексты пишет человек, модель их НЕ сочиняет (решение 67). Урока нет в файле —
поведение прежнее, байт-в-байт (smoke_test).

Фразы идут в формате data/tasks_a2.json (ru / en / rule / why), поэтому
их читает translate_task — приложение само сверяет ответ с эталоном.
"""

import config as _config
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
# Первый файл материала — для обратной совместимости (и для проб в logs/).
LESSONS_PATH = os.path.join(DATA_DIR, "lessons_a2.json")

_cache = {"stamp": None, "lessons": {}}


def material_files():
    """Все файлы материала по порядку: data/lessons_<уровень>.json.

    РЕШЕНИЕ 24.11.2026: материал больше НЕ лежит в одном файле. Раньше путь
    был жёстко `lessons_a2.json`, и уроки Пустыни (A0) пришлось бы писать в
    файл с именем «a2» — файл врал бы о своём содержимом. Теперь читаются
    ВСЕ `data/lessons_*.json` по алфавиту (a0, a1, a2 …); если id встретился
    дважды, побеждает файл, прочитанный позже.
    """
    try:
        names = sorted(n for n in os.listdir(DATA_DIR)
                       if n.startswith("lessons_") and n.endswith(".json"))
    except OSError:
        return []
    return [os.path.join(DATA_DIR, n) for n in names]


def _parse_file(path):
    """Материал одного файла: {id урока: разобранный материал}.

    Битый файл не роняет остальные: печатаем предупреждение и идём дальше.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        print("\u26a0\ufe0f Материал уроков не прочитался (%s): %s"
              % (os.path.basename(path), exc))
        return {}
    raw = data.get("lessons") if isinstance(data, dict) else {}
    out = {}
    for lesson_id, item in (raw or {}).items():
        if not isinstance(item, dict):
            continue
        scene = []
        for line in (item.get("scene") or ()):
            if not isinstance(line, dict):
                continue
            en = str(line.get("en") or "").strip()
            if en:
                scene.append({"who": str(line.get("who") or "").strip(),
                              "en": en})
        ask = [str(q).strip() for q in (item.get("ask") or ()) if str(q).strip()]
        phrases = []
        for row in (item.get("phrases") or ()):
            if not isinstance(row, dict):
                continue
            ru = str(row.get("ru") or "").strip()
            en = str(row.get("en") or "").strip()
            if ru and en:
                phrases.append({"ru": ru, "en": en,
                                "rule": str(row.get("rule") or "").strip().lower(),
                                "why": str(row.get("why") or "").strip()})
        # §97.2 (30.11.2026): урок-аудирование (тип listening). Материал даёт
        # ГОТОВЫЙ текст рассказа: живой урок 1.5 обещал историю «про встречу
        # у двери», а модель вместо рассказа начала допрашивать ученика про
        # завтрак и работу. Идея одна, а вышло другое — нестыковка.
        story = []
        for line in (item.get("story") or ()):
            if isinstance(line, dict):
                text = str(line.get("en") or "").strip()
            else:
                text = str(line or "").strip()
            if text:
                story.append(text)
        if not scene and not ask and not story:
            continue        # ни сцены, ни вопросов, ни рассказа — как раньше
        out[str(lesson_id)] = {
            "topic": str(item.get("topic") or "").strip(),
            "title": str(item.get("title") or "").strip(),
            "words": [str(w).strip() for w in (item.get("words") or ())
                      if str(w).strip()],
            "scene": scene,
            "ask": ask,
            "phrases": phrases,
            "story": story,
            "picture": str(item.get("picture") or "").strip(),
        }
    return out


def load(force=False):
    """{id урока: материал} из ВСЕХ файлов data/lessons_*.json.

    Кэш по mtime: правишь любой файл — видно сразу.
    """
    paths = material_files()
    if not paths:
        return {}
    stamp = []
    for one in paths:
        try:
            stamp.append((one, os.path.getmtime(one)))
        except OSError:
            pass
    stamp = tuple(stamp)
    if not force and _cache["stamp"] == stamp:
        return _cache["lessons"]
    out = {}
    for one in paths:
        out.update(_parse_file(one))
    _cache["stamp"] = stamp
    _cache["lessons"] = out
    return out


def get(lesson_id):
    """Материал урока или None (урок идёт как раньше)."""
    return load().get(str(lesson_id or ""))


def has(lesson_id):
    """Есть ли у урока готовая сцена (иначе промпт прежний)."""
    return get(lesson_id) is not None


def scene_lines(lesson_id):
    """Реплики сцены [{"who","en"}] — для промпта и для чата."""
    return list((get(lesson_id) or {}).get("scene") or [])


def ask(lesson_id):
    """Вопросы ТОЛЬКО по сцене."""
    return list((get(lesson_id) or {}).get("ask") or [])


def phrases(lesson_id):
    """Фразы урока в формате tasks_a2.json (ru / en / rule / why)."""
    return list((get(lesson_id) or {}).get("phrases") or [])


def picture(lesson_id):
    """Ключ фото по теме урока (пусто — фото берётся случайное)."""
    return str((get(lesson_id) or {}).get("picture") or "")


def scene_text(lesson_id):
    """Сцена одной строкой для чата: \"Ann: ...  /  Jack: ...\"."""
    rows = []
    for line in scene_lines(lesson_id):
        who = line.get("who") or ""
        rows.append(("%s: %s" % (who, line.get("en"))) if who else line.get("en"))
    return "\n".join(rows)


def scene_bridge(lesson_id):
    """Связка между сценой и вопросами: сцена — ОБРАЗЕЦ, вопросы — про ученика.

    🔴 06.12.2026 (§138). Живой урок 3.1: бот показал сцену про Тома и Анну и
    сразу спросил «Hi! What is your name?». Ученик: «почему бот спрашивает,
    как меня зовут, но при этом текст про Тома и Анну?» Вопрос верный: без
    связки сцена выглядит как задание «перескажи», а вопрос — как ошибка.

    Связку говорит ПРИЛОЖЕНИЕ, а не модель: одно предложение, всегда одно и
    то же, повторить его модель не может.
    """
    material = get(lesson_id) or {}
    if not material.get("ask"):
        return ""
    return ("🧩 Это образец разговора — так говорят двое между собой. "
            "Дальше я спрошу про ТЕБЯ: отвечай про себя, по-английски.")

def _phrases_on():
    """Идут ли в уроке ФРАЗЫ НА ПЕРЕВОД после вопросов (§144)."""
    return bool(getattr(_config, "LESSON_PHRASES", True))


def tasks_count(lesson_id):
    """Сколько заданий в уроке: вопросы по сцене + фразы на перевод.

    Урок-аудирование (есть `story`, нет сцены и фраз) — ОДНО задание:
    пересказ. Решение ученика 01.12.2026 (вариант Б): «рассказал — задание
    сдано». Без этого у 1.5 было НОЛЬ заданий, `🏁 Все задания сданы` не
    наступало никогда, и урок кончался без итога и без фото (Б1-20).
    """
    count = len(ask(lesson_id)) + len(phrases(lesson_id))
    if count:
        # §144 (06.12.2026): фразы на перевод выключены — урок идёт диалогом.
        # Заданий столько же, сколько ВОПРОСОВ, плюс реплики разговора.
        if not _phrases_on():
            talk = int(getattr(_config, "LESSON_TALK_TURNS", 0) or 0)
            return len(ask(lesson_id)) + max(0, talk)
        return count
    material = get(lesson_id) or {}
    if material.get("story") and not material.get("scene"):
        return 1
    return 0


def covered_lessons():
    """Для каких уроков материал уже написан (проверка полноты)."""
    return sorted(load().keys())
