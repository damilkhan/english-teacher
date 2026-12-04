# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_WORD_DRILL.PY - два этапа уроков слов (04.12.2026)
# =========================================================
#   python tests\test_word_drill.py
#
# Этап 1 «учу»: слово ВИДНО, это обучение (порога нет).
# Этап 2 «помню»: слово СКРЫТО, работает как петля (порог и процент).
# Контекст меняется от захода к заходу.
#
#   1) материал читается по уровням (A2 не выше A2);
#   2) этап 1 показывает слово, этап 2 — нет;
#   3) этап 2 добирает повтор прошлых блоков;
#   4) контекст ротируется, без контекстов не падает;
#   5) оценка этапа: 25 из 30 = 83 % -> сдано, 20 из 30 = 67 % -> нет.
# =========================================================

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import word_drill                                        # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def test_files():
    print("\n[1] Материал по уровням")
    rows = word_drill.files()
    check("словари нашлись", bool(rows), rows)
    check("уровень берётся из имени файла",
          all(str(one).upper() == one for one, _p in rows), rows)
    a0 = word_drill.files("A0")
    check("на A0 не подсовывается A2",
          all(word_drill.level_rank(one) <= 0 for one, _p in a0), a0)


def test_stages():
    print("\n[2] Этап 1 — слово видно, этап 2 — скрыто")
    one = word_drill.stage_one("city/point_1", "A2")
    two = word_drill.stage_two("city/point_1", "A2")
    check("этап 1 не пустой", len(one) > 0, len(one))
    check("в этапе 1 слово показано", all(it["show"] is True for it in one),
          [it["show"] for it in one][:5])
    check("в этапе 2 слово СКРЫТО", all(it["show"] is False for it in two),
          [it["show"] for it in two][:5])
    check("этап 2 не меньше этапа 1", len(two) >= len(one), (len(two), len(one)))
    check("у пункта есть русское слово и контекст",
          bool(one[0]["ru"]) and bool(one[0]["context"]), one[0])


def test_review():
    print("\n[3] Этап 2 добирает повтор прошлых блоков")
    two = word_drill.stage_two("city/point_2", "A2")
    own = [it for it in two if it["point"] == "city/point_2"]
    old = [it for it in two if it["point"] != "city/point_2"]
    check("свои слова блока есть", bool(own), len(own))
    check("повтор прошлого блока есть", bool(old), len(old))
    check("в повторе слово другое", 
          not ({it["en"] for it in own} & {it["en"] for it in old}),
          "пересечение")
    first = word_drill.stage_two("city/point_1", "A2")
    check("у ПЕРВОГО блока повтора нет — брать неоткуда",
          all(it["point"] == "city/point_1" for it in first),
          {it["point"] for it in first})


def test_contexts():
    print("\n[4] Контекст меняется от захода к заходу")
    card = {"en": "meet", "example": "Shall we meet at six?",
            "contexts": ["Shall we meet at six?", "Let's meet at the cafe.",
                         "Nice to meet you."]}
    check("контексты собраны (без повторов)", len(word_drill.contexts(card)) == 3,
          word_drill.contexts(card))
    seen = [word_drill.pick_context(card, r) for r in range(3)]
    check("три захода — три разных контекста", len(set(seen)) == 3, seen)
    check("четвёртый заход возвращается к первому",
          word_drill.pick_context(card, 3) == seen[0],
          word_drill.pick_context(card, 3))
    check("без контекстов — пусто, без падения",
          word_drill.pick_context({"en": "x"}, 0) == "")
    check("один example тоже считается контекстом",
          word_drill.contexts({"example": "Hi there."}) == ["Hi there."])
    check("материал без contexts живёт по-старому",
          bool(word_drill.stage_one("mountain/point_1", "A2")), "пусто")


def test_score():
    print("\n[5] Оценка этапа (как петля)")
    good = word_drill.score(25, 30, 80)
    check("25 из 30 = 83 %% — сдано", good["pass"] is True and good["percent"] == 83,
          good)
    bad = word_drill.score(20, 30, 80)
    check("20 из 30 = 67 %% — не сдано", bad["pass"] is False and bad["percent"] == 67,
          bad)
    check("ноль не делит на ноль", word_drill.score(0, 0)["total"] == 1,
          word_drill.score(0, 0))
    check("лишние верные не выходят за total",
          word_drill.score(99, 10)["correct"] == 10, word_drill.score(99, 10))


def main():
    print("=" * 62)
    print("ТЕСТ: уроки слов — этап «учу» и этап «помню»")
    print("=" * 62)
    test_files()
    test_stages()
    test_review()
    test_contexts()
    test_score()
    print("\n" + "=" * 62)
    if FAILED:
        print("\u274c ПРОВАЛЕНО: %d" % len(FAILED))
        for name in FAILED:
            print("   - " + name)
        return 1
    print("\u2705 ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
