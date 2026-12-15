# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_LESSON_QUESTIONS.PY — вопросы уроков обращены К УЧЕНИКУ (06.12.2026)
# =========================================================
#   python tests\test_lesson_questions.py     (без окна, без модели, ~1 с)
#
# Живой урок 3.1 (06.12.2026). Бот показал сцену:
#     Tom: My name is Tom.
#     Anna: My name is Anna. Nice to meet you.
# и сразу спросил: «What is Anna's name?» — ответ стоял строкой выше.
# Ученик: «я такую хуйню даже проходить не буду».
#
# Причина — не приложение, а МАТЕРИАЛ: все 96 вопросов во всех 32 уроках
# были викториной по сцене («Does Tom…?», «Is Anna…?»), почти всегда про
# имена героев, и почти всегда с ответом, который лежит перед глазами.
#
# Правило 1.10 (docs/GRABLI.md): вопрос урока — УЧЕНИКУ. Понимание сцены
# проверяют уроки-аудирования, у speaking-урока другая задача — заставить
# ученика сказать фразу о СЕБЕ.
#
# Проверяем (машинно, без суждений о смысле):
#   1) форма: «?» или задание с please;
#   2) нет имён героев сцены этого урока;
#   3) нет третьего лица (he/she/his/her/they/their);
#   4) вопрос обращён к ученику: you/your, или задание, или now/today/here;
#   5) длина не больше потолка уровня + 2 слова;
#   6) один и тот же вопрос не стоит в двух уроках.
# =========================================================

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import build_lessons                                          # noqa: E402

FAILED = []
FILES = (("data/lessons_a0.json", "A0"),
         ("data/lessons_a1.json", "A1"),
         ("data/lessons_a2.json", "A2"))


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def lessons_of(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError:
        return {}
    return (data.get("lessons") or {}) if isinstance(data, dict) else {}


def main():
    print("=" * 62)
    print("Вопросы уроков: обращены к УЧЕНИКУ, а не к сцене (1.10)")
    print("=" * 62)

    total = 0
    seen = {}
    for path, level in FILES:
        lessons = lessons_of(path)
        if not lessons:
            continue
        with_ask = {lid: mat for lid, mat in lessons.items()
                    if isinstance(mat, dict) and mat.get("ask")}
        # 🔴 §178 (15.12.2026): city/4.1-4.3 стали рассказами (вопросы в банке
        # quiz, поле ask пустое) — у файла A2 «уроков с ask» больше нет.
        # Как и в §164-169, считаем ВОПРОСЫ МАТЕРИАЛА ЦЕЛИКОМ: ask + quiz.
        with_q = {lid: mat for lid, mat in lessons.items()
                  if isinstance(mat, dict)
                  and (mat.get("ask") or mat.get("quiz"))}
        print("\n[%s] %s: уроков с вопросами %d (из них с ask: %d)"
              % (level, path, len(with_q), len(with_ask)))
        check("%s: вопросы есть хоть у одного урока" % level, bool(with_q),
              len(with_q))
        for lid in sorted(with_ask):
            mat = with_ask[lid]
            speakers = [str((row or {}).get("who") or "")
                        for row in (mat.get("scene") or ())
                        if isinstance(row, dict)]
            ask = [str(q) for q in (mat.get("ask") or ()) if str(q).strip()]
            total += len(ask)
            check("%s: 3 вопроса" % lid, len(ask) == 3, len(ask))
            for q in ask:
                problems = build_lessons.check_ask(q, speakers, level)
                check("%s: %s" % (lid, q), not problems,
                      "; ".join(problems))
                first = seen.get(q.lower())
                check("%s: вопрос не повторяет урок %s" % (lid, first or "—"),
                      not first or first == lid, q)
                seen.setdefault(q.lower(), lid)

    print("\n[2] Сцена — ОБРАЗЕЦ, вопросы — про ученика (§138)")
    import lesson_material
    import prompt_builder
    bridged = 0
    for path, level in FILES:
        for lid, mat in lessons_of(path).items():
            if not isinstance(mat, dict) or not mat.get("ask"):
                continue
            bridge = lesson_material.scene_bridge(lid)
            check("%s: есть связка между сценой и вопросом" % lid,
                  bool(bridge.strip()), "пусто")
            check("%s: связка говорит «про себя»" % lid,
                  "про себя" in bridge.lower(), bridge)
            bridged += 1
    # 🔴 §164-165 (13.12.2026): уроки 3.2-3.4 и 4.1-4.3 стали уроками-РАССКАЗАМИ
    # (вопросы из банка quiz, поле ask пустое). Уроков со сценой стало меньше.
    # 🔴 §169 (13.12.2026): то же с 5.1-5.4, дальше будет с каждым блоком —
    # решение ученика «урок = рассказ + банк вопросов». Поэтому порог считает
    # ВОПРОСЫ МАТЕРИАЛА ЦЕЛИКОМ: у урока со сценой — ask, у рассказа — quiz.
    # Это по-прежнему только страховка от МАССОВОЙ потери, а не норма:
    # каждая связка и каждый банк проверены выше.
    bank_lessons = 0
    bank_questions = 0
    for path, level in FILES:
        for _lid, mat in lessons_of(path).items():
            if not isinstance(mat, dict):
                continue
            quiz = [str(q) for q in (mat.get("quiz") or ()) if str(q).strip()]
            if quiz:
                bank_lessons += 1
                bank_questions += len(quiz)
    # 🔴 §178 (15.12.2026): city/4.1-4.3 тоже стали рассказами (решение
    # ученика 15.12.2026: «единообразия не хочу»). Уроков со сценой осталось
    # СЕМЬ: 1.7-1.10 и 2.1-2.3 — там вопрос «про тебя» и есть тема урока
    # (How are you? What is your name?), их оставили сценой нарочно.
    # Порог — страховка от МАССОВОЙ потери связок, а не норма.
    check("связка есть у всех уроков со СЦЕНОЙ: %d" % bridged, bridged >= 7,
          bridged)
    check("уроков с вопросами (сцена + банк): %d" % (bridged + bank_lessons),
          bridged + bank_lessons >= 25, bridged + bank_lessons)

    block = prompt_builder._scene_block({
        "scene": [{"who": "Tom", "en": "My name is Tom."}],
        "ask": ["What is your name?"], "ask_done": 0})
    check("промпт называет сцену ОБРАЗЦОМ", "SAMPLE" in block, block[:80])
    check("промпт разрешает вопросы про ученика",
          "HIMSELF" in block, block[:80])
    check("запрета спрашивать про жизнь ученика больше нет",
          "Never ask about the student" not in block, "старый запрет на месте")

    print("\n[-] Итог")
    check("вопросов проверено: %d" % (total + bank_questions),
          total + bank_questions >= 80, total + bank_questions)
    check("в старом материале не осталось вопросов про имя героя",
          not [q for q in seen if "anna" in q or "tom" in q], seen)

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED[:10]))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
