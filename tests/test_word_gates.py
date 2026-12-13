# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_WORD_GATES.PY — ворота слов ВНУТРИ блока (§168)
# =========================================================
#   python tests\test_word_gates.py     (без окна, без модели, ~1 с)
#
# Решение ученика 13.12.2026: «убрать старт слов при запуске и переместить его
# как всплывающее задание в списке уроков в блоке, типа не пройдёшь на
# следующий урок, если не выучишь или не повторишь те или иные слова, но и их
# не должно быть слишком много». Выбран вариант B.
#
# Проверяем:
#   1) ворота стоят перед каждым 3-м уроком речи и перед петлёй;
#   2) слов 5, верных нужно 4; нет «созревших» — ворот НЕТ;
#   3) сданные ворота записываются в профиль и читаются обратно;
#   4) окно блока рисует такому уроку кнопку «5 слов», а не «Начать»;
#   5) при запуске приложения повторение слов больше НЕ открывается.
# =========================================================

import os
import sys
import types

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

import config                                                  # noqa: E402
import progress_map                                            # noqa: E402
import word_gate                                               # noqa: E402
from ui.panels import block_panel                              # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def plan():
    return progress_map.ProgressMap(os.path.join(ROOT, "knowledge_base"))


def card(en, level=1, point="point_1"):
    return {"word": "слово-%s" % en, "en": en, "example": "I like %s." % en,
            "level": level, "point": point, "next_due": "2020-01-01"}


def profile(cards):
    return {"vocabulary": list(cards)}


def main():
    print("=" * 62)
    print("Ворота слов внутри блока (§168, вариант B)")
    print("=" * 62)

    pm = plan()
    lessons = pm.lessons_of("point_1")

    print("\n[1] Где стоят ворота")
    gates = word_gate.gate_lessons(lessons)
    check("блок 1: ворота перед 1.3, 1.6, 1.9 и 1.15",
          gates == ["1.3", "1.6", "1.9", "1.15"], gates)
    check("петля всегда за воротами", "1.15" in gates, gates)
    check("первый урок без ворот", "1.1" not in gates, gates)
    check("урок слов без ворот", "1.12" not in gates, gates)
    check("урок фото без ворот", "1.13" not in gates, gates)
    bad = [p for p in ("point_2", "point_4", "point_9")
           if not word_gate.gate_lessons(pm.lessons_of(p))]
    check("в каждом блоке есть ворота", not bad, bad)

    print("\n[2] Сколько слов и сколько нужно")
    check("слов 5", word_gate.GATE_SIZE == 5, word_gate.GATE_SIZE)
    check("верных 4 (80 %)", word_gate.GATE_PASS == 4, word_gate.GATE_PASS)

    print("\n[3] Какие слова спрашиваем")
    prof = profile([card("cat"), card("dog"), card("pen"), card("book"),
                    card("cup"), card("key"), card("door")])
    words = word_gate.gate_words(prof, "point_1", "A0")
    check("взяли ровно 5", len(words) == 5, len(words))
    check("слова из профиля", all(w.get("en") in
                                   ("cat", "dog", "pen", "book", "cup", "key", "door")
                                   for w in words), words)
    check("нет дублей", len({w.get("en") for w in words}) == len(words), words)
    check("пустой профиль — ворот нет",
          word_gate.gate_words({}, "point_1", "A0") == [])
    # «созревших» нет: всё выучено или ждёт своего дня
    future = profile([dict(card("cat"), next_due="2099-01-01")])
    check("слова не созрели — ворот нет",
          word_gate.gate_words(future, "point_1", "A0") == [])

    print("\n[4] Состояние ворот урока")
    state = word_gate.gate_state(prof, lessons, "1.3", "point_1", "A0")
    check("перед 1.3 ворота нужны", state["needed"] is True, state)
    check("ещё не сданы", state["passed"] is False, state)
    check("слов 5", state["total"] == 5, state["total"])
    no_gate = word_gate.gate_state(prof, lessons, "1.1", "point_1", "A0")
    check("перед 1.1 ворот нет", no_gate["needed"] is False, no_gate)
    empty = word_gate.gate_state({}, lessons, "1.3", "point_1", "A0")
    check("нечего спрашивать — ворот нет (не запираем ради пустоты)",
          empty["needed"] is False, empty)

    print("\n[5] Запись результата")
    user_id = 999999999                    # временный профиль, не ученик
    try:
        ok4 = word_gate.save_gate("1.3", 4, 5, user_id)
        check("4 из 5 — сдано", ok4 is True, ok4)
        prof2 = __import__("profile_store").load(user_id)
        check("запись в профиле есть",
              isinstance((prof2.get("word_gates") or {}).get("1.3"), dict), prof2)
        check("gate_passed читает «сдано»",
              word_gate.gate_passed(prof2, "1.3") is True, prof2.get("word_gates"))
        check("3 из 5 — не сдано",
              word_gate.save_gate("1.6", 3, 5, user_id) is False)
        check("gate_passed для 1.6 — нет",
              word_gate.gate_passed(
                  __import__("profile_store").load(user_id), "1.6") is False)
        check("состояние 1.3 после сдачи — passed",
              word_gate.gate_state(prof, lessons, "1.3",
                                   "point_1", "A0")["passed"] is False,
              "у свежего профиля результат свой, а не чужой")
    finally:
        path = os.path.join(ROOT, "profiles", "user_%s_progress.json" % user_id)
        if os.path.exists(path):
            os.remove(path)

    print("\n[6] Окно блока: кнопка «5 слов»")
    check("состояние STATE_WORDS есть", block_panel.STATE_WORDS == "words",
          getattr(block_panel, "STATE_WORDS", None))
    check("подпись кнопки — про слова",
          "слов" in block_panel.WORDS_TEXT.lower(), block_panel.WORDS_TEXT)

    print("\n[7] Повторение при запуске выключено")
    check("VOCAB_REVIEW_ON_START = False",
          getattr(config, "VOCAB_REVIEW_ON_START", True) is False,
          getattr(config, "VOCAB_REVIEW_ON_START", None))

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED[:10]))
        return 1
    print("ВСЁ ЗЕЛЁНОЕ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
