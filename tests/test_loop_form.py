# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_LOOP_FORM.PY - судья ФОРМЫ в петле + болевые точки
# =========================================================
#   python tests\test_loop_form.py
#
# Правило 1.6 и 1.7 (docs/GRABLI.md). Проверяем БЕЗ Tk, без модели и на
# ВРЕМЕННОЙ базе (живой stats_1.db не трогаем).
#
#   1) судья формы: ключ есть -> форма судится, ключа нет -> молчит;
#   2) стяжки и разворот (i've = i have);
#   3) ключ конструкции: pain_key;
#   4) болевая точка: промах -> запись, оригинал НЕ закрывает, новые слова
#      закрывают (PAIN_WINS раз);
#   5) ловушка: та же конструкция другими словами, без повтора плана;
#   6) материал по уровням: A0 не берёт A2.
# =========================================================

import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import loop_form                                          # noqa: E402
import loop_tasks                                         # noqa: E402
import stats_store                                        # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def test_form():
    print("\n[1] Судья формы: ключ есть — судим, нет — молчим")
    want = "Have you ever flown on a plane?"
    key = ["flown"]
    check("без ключа — NONE",
          loop_form.check("did you see that", want) == loop_form.NONE)
    # §121 (05.12.2026): ключ БЕЗ запрещённого слова больше не приговор —
    # решает модель-судья смысла. Грубое ловит ЗАПРЕЩЁННОЕ слово.
    check("«have you ever fly» без absent — NONE (решает модель)",
          loop_form.check("have you ever fly by plane?", want, key)
          == loop_form.NONE)
    check("ключ без absent — NONE, а не FORM",
          loop_form.check("did you see that mountain sometime?",
                          "Have you ever seen this mountain?",
                          ["ever", "seen"]) == loop_form.NONE)
    check("верная фраза — OK",
          loop_form.check("have you ever flown on a plane?", want, key)
          == loop_form.OK)
    check("запрещённая форма — FORM",
          loop_form.check("have you ever fly?", want, key, ["fly"])
          == loop_form.FORM)
    check("пустой ответ — NONE",
          loop_form.check("   ", want, key) == loop_form.NONE)
    check("подсказка называет ключ",
          "flown" in loop_form.hint(want, key), loop_form.hint(want, key))


def test_natural_variant():
    print("\n[1b] Живой вариант ученика: «we never ate» не наказывается")
    want = "We have never eaten anything like this."
    key = ["eaten"]
    check("полная форма — OK",
          loop_form.check("we have never eaten anything like this", want, key)
          == loop_form.OK)
    check("«we never ate anything like that» — NONE (спросим модель)",
          loop_form.check("we never ate anything like that", want, key)
          == loop_form.NONE)
    check("грубое «never eat» с absent — FORM",
          loop_form.check("we have never eat anything like this", want, key,
                          ["eat"]) == loop_form.FORM)
    check("absent «ate» — тоже FORM (автор материала решил строго)",
          loop_form.check("we never ate anything like that", want, key,
                          ["ate"]) == loop_form.FORM)


def test_contractions():
    print("\n[2] Стяжки: i've = i have, doesn't = does not")
    check("i've -> have",
          loop_form.words("I've never been") == ["i", "have", "never", "been"],
          loop_form.words("I've never been"))
    check("doesn't -> does not",
          loop_form.words("He doesn't like") == ["he", "does", "not", "like"],
          loop_form.words("He doesn't like"))
    check("been в «i've been there» засчитывается",
          loop_form.check("I've been there", None, ["been"]) == loop_form.OK)
    check("«an» не считается за «a»",
          loop_form.check("this is an apple", None, ["a"]) == loop_form.FORM)


def test_pain_key():
    print("\n[3] Ключ конструкции")
    check("порядок не важен",
          stats_store.pain_key(["seen", "ever"]) == "ever+seen")
    check("регистр и повторы гасятся",
          stats_store.pain_key(["Flown", "flown"]) == "flown")
    check("пусто — пусто", stats_store.pain_key([]) == "")


def test_pain_points(tmp):
    print("\n[4] Болевая точка: оригинал не закрывает, новые слова закрывают")
    real = stats_store.db_path
    stats_store.db_path = lambda user_id=None: tmp
    try:
        key = stats_store.pain_miss(["flown"], rule="verb_form",
                                    want="Have you ever flown on a plane?",
                                    said="have you ever fly", lesson="1.7")
        check("промах записался", key == "flown", key)
        stats_store.pain_miss(["flown"], rule="verb_form",
                              want="Have you ever flown on a plane?")
        points = stats_store.pain_points(only_open=True)
        check("одна точка, два промаха",
              len(points) == 1 and points[0]["misses"] == 2, points)
        check("ОРИГИНАЛ не закрывает точку",
              stats_store.pain_win(
                  ["flown"], phrase_en="Have you ever flown on a plane?") is False)
        still = stats_store.pain_points(only_open=True)
        check("после оригинала точка открыта и wins = 0",
              len(still) == 1 and still[0]["wins"] == 0, still)
        check("новые слова — первый win",
              stats_store.pain_win(["flown"],
                                   phrase_en="Have you ever eaten real pizza?")
              is False)
        closed = stats_store.pain_win(["flown"],
                                      phrase_en="Have you ever been to New York?")
        check("второй win закрывает точку", closed is True, closed)
        check("закрытых точек в открытых нет",
              stats_store.pain_points(only_open=True) == [],
              stats_store.pain_points(only_open=True))
    finally:
        stats_store.db_path = real


def test_traps():
    print("\n[5] Ловушка: та же конструкция другими словами")
    table = {"verb_form": [
        {"ru": "Ты летал?", "en": "Have you ever flown on a plane?",
         "rule": "verb_form", "key": ["flown"]},
        {"ru": "Ты ел пиццу?", "en": "Have you ever eaten real pizza?",
         "rule": "verb_form", "key": ["eaten"]},
        {"ru": "Она работает?", "en": "She works here", "rule": "verb_form",
         "key": ["works"]}]}
    real = loop_tasks.by_rule
    loop_tasks.by_rule = lambda level=None: table
    try:
        points = [{"key": "eaten", "rule": "verb_form"}]
        traps = loop_tasks.trap_items(points)
        check("ловушка нашлась по ключу",
              len(traps) == 1 and traps[0]["en"].startswith("Have you ever eaten"),
              traps)
        check("ловушка помечена", traps and traps[0].get("trap") is True)
        check("точка записана в пункте",
              traps and traps[0].get("pain") == "eaten", traps)
        none = loop_tasks.trap_items([{"key": "flown", "rule": "verb_form"}],
                                     exclude=[{"en": "Have you ever flown on a plane?"}])
        check("фраза из плана не повторяется", none == [], none)
        check("пустая точка — нет ловушки",
              loop_tasks.trap_items([{"key": "", "rule": "verb_form"}]) == [])
    finally:
        loop_tasks.by_rule = real


def test_levels():
    print("\n[6] Материал по уровням (правило 1.6)")
    a0 = loop_tasks.items_for("word_choice", level="A0")
    check("на A0 есть материал", bool(a0), len(a0))
    check("на A0 не выше A0",
          all(str(it.get("level")) == "A0" for it in a0),
          sorted({str(it.get("level")) for it in a0}))
    a2 = loop_tasks.items_for("word_choice", level="A2")
    check("на A2 берётся и A0, и A2",
          {str(it.get("level")) for it in a2} >= {"A0", "A2"},
          sorted({str(it.get("level")) for it in a2}))
    check("A0-план не содержит present perfect",
          not any("have you ever" in str(it.get("en")).lower()
                  for it in loop_tasks.plan(["word_choice", "verb_form",
                                             "article"], level="A0")))


def main():
    print("=" * 62)
    print("ТЕСТ: судья формы в петле + болевые точки (правило 1.6/1.7)")
    print("=" * 62)
    test_form()
    test_natural_variant()
    test_contractions()
    test_pain_key()
    tmp = os.path.join(tempfile.mkdtemp(), "stats_test.db")
    test_pain_points(tmp)
    test_traps()
    test_levels()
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
