# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_TATOEBA_FILTER.PY — фильтр корпуса Tatoeba (06.12.2026)
# =========================================================
#   python tests\test_tatoeba_filter.py     (без сети, ~1 с)
#
# Ученик: «давай возьмём материалы те, которые в общественном достоянии».
# Замер по словарю блока 3 Пустыни показал, зачем корпусу фильтр:
#
#   country  -> «Fuck your country.»        (нецензурное)
#   live     -> «Live!»                     (обрывок, не фраза)
#   Russia   -> «Goodbye, mother.» / «Hi, Ken.»  (имена в каждом втором)
#
# Эти проверки держат фильтр на месте: сеть НЕ нужна, items задаются руками.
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

import tatoeba                                                # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def main():
    print("=" * 62)
    print("Tatoeba: что корпус отдаёт и что фильтр НЕ пропускает")
    print("=" * 62)

    good = {"en": "Where are you from?", "ru": "Ты откуда?"}
    check("годная фраза проходит", tatoeba.usable(good, "A0")[0],
          tatoeba.usable(good, "A0"))

    print("\n[1] Нецензурное и грубое")
    for en in ("Fuck your country.", "Russians never laugh.", "I hate you."):
        ok, why = tatoeba.usable({"en": en, "ru": "перевод"}, "A0")
        check("отклонено: %s" % en, not ok, why)

    print("\n[2] Имена и города")
    for en in ("Nice to meet you, Ken.", "Where are you from, Tom?",
               "Goodbye, mother.", "I live in Moscow."):
        ok, why = tatoeba.usable({"en": en, "ru": "перевод"}, "A0")
        check("отклонено: %s" % en, not ok, why)

    print("\n[3] Длина по уровню")
    ok, why = tatoeba.usable(
        {"en": "I would like to know where your friend lives now.",
         "ru": "перевод"}, "A0")
    check("A0: 10 слов отклонено", not ok, why)
    ok2, _ = tatoeba.usable(
        {"en": "I would like to know where your friend lives now.",
         "ru": "перевод"}, "A2")
    check("A2: та же фраза проходит", ok2, "A2-потолок 12 слов")

    print("\n[4] Сложная грамматика на A0")
    for en in ("I have eaten.", "She was reading.", "It would be nice."):
        ok, why = tatoeba.usable({"en": en, "ru": "перевод"}, "A0")
        check("отклонено: %s" % en, not ok, why)

    print("\n[5] Обрывки и куски диалога")
    for en in ('"How are you?" "Good."', "Live!"):
        ok, why = tatoeba.usable({"en": en, "ru": "перевод"}, "A0")
        check("отклонено: %s" % en, not ok, why)

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED[:10]))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
