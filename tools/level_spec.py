# -*- coding: utf-8 -*-
"""tools/level_spec.py — ЛЕСТНИЦА УРОВНЕЙ: чем выше уровень, тем сложнее.

Зачем: материал обязан УСЛОЖНЯТЬСЯ с уровнем, иначе ученик A2 читает
«Hi!» и не растёт. Здесь одна таблица, по которой проверяются и словари,
и материал уроков. Правила короткие и проверяемые роботом.

Ориентиры (CEFR, Cambridge, «English Vocabulary Profile»):
  уровень | слов в запасе | слов на блок | длина фразы | фраз в уроке
  A0      |      ~400     |     45       |    ≤ 6      |     4
  A1      |      ~800     |     34       |    ≤ 8      |     4
  A2      |    ~1500      |     45       |   ≤ 12      |     4
  B1      |    ~2500      |     41       |   ≤ 16      |     5
  B2      |    ~4000      |     49       |   ≤ 20      |     5
  C1      |    ~6000      |    100       |   ≤ 25      |     6

«Длина фразы» — сколько слов в ОДНОЙ английской фразе урока (не в сцене).
Это главный измеритель сложности: чем длиннее фраза, тем больше в ней
грамматики. Робот считает среднее по уроку и ругается, если фраза длиннее
потолка уровня.
"""

LEVELS = ("A0", "A1", "A2", "B1", "B2", "C1")

SPEC = {
    "A0": {"vocab": 400, "per_block": 45, "max_phrase": 6, "phrases": 4,
           "scene": 5, "vocab_note": "только личные темы: привет, еда, семья"},
    "A1": {"vocab": 800, "per_block": 34, "max_phrase": 8, "phrases": 4,
           "scene": 5, "vocab_note": "быт, покупки, дорога, прошедшее время"},
    "A2": {"vocab": 1500, "per_block": 45, "max_phrase": 12, "phrases": 4,
           "scene": 6, "vocab_note": "планы, опыт, сравнение, связки and/but/because"},
    "B1": {"vocab": 2500, "per_block": 41, "max_phrase": 16, "phrases": 5,
           "scene": 6, "vocab_note": "мнение, цель, условия, present perfect"},
    "B2": {"vocab": 4000, "per_block": 49, "max_phrase": 20, "phrases": 5,
           "scene": 7, "vocab_note": "пассив, относительные придаточные, идиомы"},
    "C1": {"vocab": 6000, "per_block": 100, "max_phrase": 25, "phrases": 6,
           "scene": 7, "vocab_note": "абстрактные темы, оттенки смысла, стиль"},
}


def of(level):
    """Правила для уровня ('A0'…'C1'); неизвестный уровень — самый мягкий."""
    return SPEC.get(str(level or "").strip().upper(), SPEC["A0"])


def phrase_words(text):
    """Сколько английских слов во фразе (знаки не считаем)."""
    import re
    return len(re.findall(r"[A-Za-z']+", str(text or "")))


def check_phrases(level, phrases):
    """Проверить фразы урока по уровню → список замечаний (пусто — ок)."""
    spec = of(level)
    rules = spec["max_phrase"]
    out = []
    for row in phrases or ():
        en = str((row or {}).get("en") or "")
        n = phrase_words(en)
        if n > rules:
            out.append("фраза длиннее уровня %s: %d слов (потолок %d): %r"
                       % (level, n, rules, en))
    return out
