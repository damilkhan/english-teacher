# -*- coding: utf-8 -*-
"""Уроки слов: ДВА этапа (решение ученика 04.12.2026).

Этап 1 «Слова: учу» — слово ВИДНО (подсказка), ученик произносит фразу с ним.
    Это обучение: баллов не даёт, порога нет, слов не жалеем.
Этап 2 «Слова: помню» — слово НЕ показано, ученик вспоминает сам.
    Работает как петля: порог и прогресс-бар, не сдал — петля закрыта.

Порядок в блоке: уроки → этап 1 → фото → этап 2 → петля.
Нарастающая трудность: частично скрытое, потом полностью скрытое.

Материал — `data/words_<уровень>.json`:
    {"level": "A2", "themes": {"city/point_1": [
        {"ru": "встречаться", "en": "meet",
         "example": "Shall we meet at six?",
         "contexts": ["Shall we meet at six?",
                      "Let's meet at the cafe.",
                      "Nice to meet you."]}]}}

`contexts` необязателен: нет — берём `example`. Контекст МЕНЯЕТСЯ от захода
к заходу (rounds в профиле), чтобы слово не прилипло к одной фразе.

Без Tk, без модели, без базы — проверяется тестом.
"""

import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")

LEVELS = ("A0", "A1", "A2", "B1", "B2", "C1", "C2")

# Сколько слов даёт ОДИН этап. Этап 2 добирает повтором из прошлых блоков:
# цель блока (per_block в плане) — это новые + повтор вместе.
STAGE_SIZE = 20

_cache = {}


def level_rank(value):
    text = str(value or "").strip().upper()
    return LEVELS.index(text) if text in LEVELS else None


def files(level=None):
    """[(уровень, путь)] словарей, по возрастанию уровня."""
    try:
        names = os.listdir(DATA)
    except OSError:
        return []
    out = []
    for name in names:
        if not name.startswith("words_") or not name.endswith(".json"):
            continue
        one = name[len("words_"):-len(".json")].upper()
        if one in LEVELS:
            out.append((one, os.path.join(DATA, name)))
    out.sort(key=lambda row: LEVELS.index(row[0]))
    if level is None:
        return out
    want = level_rank(level)
    if want is None:
        return out
    return [row for row in out if level_rank(row[0]) <= want]


def _read(path):
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return {}
    hit = _cache.get(path)
    if hit and hit[0] == stamp:
        return hit[1]
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        print("⚠️ Слова не прочитались (%s): %s" % (os.path.basename(path), exc))
        return {}
    _cache[path] = (stamp, data)
    return data


def contexts(word):
    """Все фразы-контексты слова (хотя бы одна, если она есть)."""
    card = word or {}
    out = [str(x).strip() for x in (card.get("contexts") or ())
           if str(x).strip()]
    example = str(card.get("example") or "").strip()
    if example and example not in out:
        out.insert(0, example)
    return out


def pick_context(word, rounds=0):
    """Контекст ДЛЯ ЭТОГО захода: каждый раз другой (rounds растёт)."""
    all_ctx = contexts(word)
    if not all_ctx:
        return ""
    try:
        index = int(rounds) % len(all_ctx)
    except (TypeError, ValueError):
        index = 0
    return all_ctx[index]


def block_words(point_id, level=None):
    """Слова блока: свой уровень и всё, что проще (слова копятся)."""
    out = []
    seen = set()
    for _one, path in files(level):
        data = _read(path)
        themes = data.get("themes") if isinstance(data, dict) else {}
        for card in (themes or {}).get(str(point_id or ""), ()) or ():
            if not isinstance(card, dict):
                continue
            en = str(card.get("en") or "").strip()
            if not en or en.lower() in seen:
                continue
            seen.add(en.lower())
            item = dict(card)
            item["point"] = str(point_id)
            out.append(item)
    return out


def earlier_points(point_id, level=None):
    """Блоки ЭТОЙ ЖЕ локации, которые идут СТРОГО раньше: откуда брать повтор."""
    point = str(point_id or "")
    # §187 (19.12.2026): у Пустыни (A0) ключи словаря БЕЗ локации
    # (point_1 … point_9), и старый разбор «loc = до слеша» возвращал [] —
    # в уроке «помню» 3.8 пропадал повтор прошлых блоков (в Лесу и Городе
    # он есть, 10 слов). Свои блоки для ключей без «/» — ключи без «/».
    loc = point.split("/")[0] if "/" in point else ""
    prefix = (loc + "/") if loc else ""
    order = []
    for _one, path in files(level):
        themes = (_read(path) or {}).get("themes") or {}
        for key in themes:
            key = str(key)
            same = key.startswith(prefix) if prefix else ("/" not in key)
            if same and key not in order:
                order.append(key)
    if point not in order:
        return []
    return order[:order.index(point)]

def stage_one(point_id, level=None, rounds=0, size=STAGE_SIZE):
    """Этап 1 «учу»: ВСЕ слова блока, слово видно.

    Обучение, а не проверка: порога нет, объём не режем — цель уровня важнее
    (решение ученика: слов должно быть как можно больше).
    """
    items = []
    for card in block_words(point_id, level):
        items.append({
            "ru": str(card.get("ru") or ""),
            "en": str(card.get("en") or ""),
            "context": pick_context(card, rounds),
            # 05.12.2026: ВСЕ фразы карточки. На экране одна, но имена
            # (Tom, Anna) живут во всех — их подсказываем распознаванию.
            "contexts": contexts(card),
            "show": True,          # слово ВИДНО — это обучение
            "point": card.get("point"),
        })
    return items


def rotate(cards, size, rounds):
    """Взять своё ОКНО из списка так, чтобы за несколько заходов пройти всё.

    Почему не «первые size штук» (как было до 06.12.2026): при 45 карточках в
    блоке слова 21-45 не спрашивались НИКОГДА, и выучены они или нет — никто
    не знал. Окно сдвигается на size каждый заход, поэтому все слова блока
    проходятся за ceil(N/size) заходов, и ни одно не выпадает навсегда.
    """
    items = list(cards or ())
    if not items:
        return []
    size = max(1, int(size or 1))
    if len(items) <= size:
        return items
    start = (int(rounds or 0) * size) % len(items)
    return [items[(start + i) % len(items)] for i in range(size)]


def stage_two(point_id, level=None, rounds=0, size=STAGE_SIZE, review=10,
              weak=None):
    """Этап 2 «помню»: слово СКРЫТО. Свои слова + повтор прошлых блоков.

    Раньше (петля для грамматики) проверялось ТОЛЬКО своё. Здесь — своё
    плюс review слов из прошлых блоков этой же карты: иначе слова блока 1
    никто больше никогда не спросит, а цель уровня — держать запас.
    """
    cards = block_words(point_id, level)
    # 🔴 06.12.2026: слабые слова спрашиваем ПЕРВЫМИ, остальные — окном по
    # кругам. weak — слова, в которых ученик ошибался или которые ещё ни разу
    # не подтвердил (их даёт приложение из словаря повторов).
    weak_set = {str(w).strip().lower() for w in (weak or ()) if str(w).strip()}
    first, rest = [], []
    for card in cards:
        en = str(card.get("en") or "").strip().lower()
        (first if en and en in weak_set else rest).append(card)
    chosen = first + rotate(rest, size, rounds)
    own = []
    for card in chosen[:size]:
        own.append({
            "ru": str(card.get("ru") or ""),
            "en": str(card.get("en") or ""),
            "context": pick_context(card, rounds + 1),
            "contexts": contexts(card),
            "show": False,         # слова НЕТ — вспоминай сам
            "point": card.get("point"),
        })
    have = {str(it.get("en") or "").lower() for it in own}
    added = 0
    for old_point in earlier_points(point_id, level):
        if added >= review:
            break
        for card in block_words(old_point, level):
            if added >= review:
                break
            en = str(card.get("en") or "").strip()
            if not en or en.lower() in have:
                continue
            have.add(en.lower())
            own.append({
                "ru": str(card.get("ru") or ""),
                "en": en,
                "context": pick_context(card, rounds + 1),
                "contexts": contexts(card),
                "show": False,
                "point": old_point,
            })
            added += 1
    return own

def score(correct, total, pass_percent=80):
    """Оценка этапа: доля верных ответов и «сдано/нет» (как петля)."""
    total = max(1, int(total or 0))
    correct = max(0, min(int(correct or 0), total))
    percent = int(round(100.0 * correct / total))
    return {"percent": percent, "correct": correct, "total": total,
            "pass": percent >= int(pass_percent),
            "pass_percent": int(pass_percent)}
