# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_OPEN_QUESTIONS.PY — все вопросы уроков ОТКРЫТЫЕ (§149)
# =========================================================
#   python tests\test_open_questions.py     (без окна, без модели, ~1 с)
#
# Решение ученика 07.12.2026: «на такие вопросы, которые задаёт бот, часто
# приходится отвечать только yes. Можно переделать вопросы так, чтобы ученик
# не отвечал односложно, а это подвигало его на чуть более развёрнутый ответ».
#
# 07.12.2026 переписаны ВСЕ вопросы: было 73 закрытых из 117, стало 0.
# Здесь страж на будущее: новый закрытый вопрос в материал не пройдёт.
# =========================================================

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

import grabli                                                  # noqa: E402
import lesson_material                                         # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def main():
    print("=" * 62)
    print("Вопросы уроков требуют ФРАЗЫ, а не «да/нет» (§149)")
    print("=" * 62)

    closed = []
    total = 0
    for lid, mat in sorted(lesson_material.load().items()):
        for q in list(mat.get("ask") or ()) + list(mat.get("quiz") or ()):
            q = str(q or "").strip()
            if not q:
                continue
            total += 1
            if grabli.is_yes_no(q):
                closed.append((lid, q))

    print("\n[1] Весь материал")
    check("вопросов проверено больше 100", total > 100, total)
    check("закрытых вопросов НЕТ", not closed, closed[:3])

    print("\n[2] Страж ловит закрытый вопрос")
    check("«Is your city big?» — закрытый",
          grabli.is_yes_no("Is your city big?"))
    check("«Do you like coffee?» — закрытый",
          grabli.is_yes_no("Do you like coffee?"))
    check("«Can you count to ten?» — закрытый",
          grabli.is_yes_no("Can you count to ten?"))
    check("«What is your city like?» — открытый",
          not grabli.is_yes_no("What is your city like?"))
    check("«Which phone is cheaper?» — открытый",
          not grabli.is_yes_no("Which phone is cheaper?"))

    print("\n[3] Сводка робота ругается, а не молчит")
    grabli.CLOSED_QUESTIONS.clear()
    grabli.ERRORS.clear()
    grabli.WARNINGS.clear()
    grabli.CLOSED_QUESTIONS.append(("тест", ["Is your city big?"]))
    grabli.report_closed_questions()
    check("закрытый вопрос — ОШИБКА проверки", len(grabli.ERRORS) == 1,
          grabli.ERRORS)
    grabli.CLOSED_QUESTIONS.clear()
    grabli.ERRORS.clear()
    grabli.report_closed_questions()
    check("а без закрытых вопросов молчит", not grabli.ERRORS)

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО:", len(FAILED))
        for name in FAILED:
            print("  -", name)
        return 1
    print("ВСЁ ЗЕЛЁНОЕ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
