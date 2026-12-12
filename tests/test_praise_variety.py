# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_PRAISE_VARIETY.PY — похвала без повторов (§160, 12.12.2026)
# =========================================================
#   python tests\test_praise_variety.py     (без окна, без модели, ~1 с)
#
# Жалоба ученика (живой урок 1.2): «давай сделаем так, чтобы бот не
# повторялся, когда он мне отвечает, типа "That is correct" — можно это
# одобрительную фразу разнообразить».
#
# Проверяем:
#   1) модуль praise: находит похвалу в начале, заменяет заезженную;
#   2) чужой текст НЕ трогает (не похвала — не наше дело);
#   3) контроллер применяет замену к ответу модели;
#   4) похвала считается РАДОСТЬЮ (лицо улыбается на верный ответ);
#   5) правило про похвалу есть в STYLE-блоке промпта.
# =========================================================

import os
import random
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import mood                                                    # noqa: E402
import praise                                                  # noqa: E402
import prompt_builder                                          # noqa: E402
from controllers.chat_controller import ChatController         # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def main():
    print("=" * 62)
    print("Похвала без повторов (§160)")
    print("=" * 62)

    print("\n[1] Модуль praise")
    check("«That is correct.» — похвала",
          praise.is_praise("That is correct."))
    check("«Nice!» — похвала", praise.is_praise("Nice!"))
    check("«What is blue?» — НЕ похвала", not praise.is_praise("What is blue?"))
    head, rest = praise.split_leading("That is correct. What is blue?")
    check("похвала отделяется от вопроса",
          head == "That is correct." and rest == "What is blue?", (head, rest))
    head, rest = praise.split_leading("Your answer is correct, but the story")
    check("длинную придирку похвалой не считаем", head == "", head)

    print("\n[2] Замена: одна и та же похвала не звучит подряд")
    pr = praise.Praiser(rng=random.Random(3))
    seen = []
    for _ in range(8):
        text = pr.vary("That is correct. What is blue?")
        seen.append(text.split(".")[0].replace("!", "").strip())
        check("вопрос на месте: %r" % text,
              text.rstrip().endswith("What is blue?"), text)
    repeats = [b for a, b in zip(seen, seen[1:]) if a == b]
    check("одинаковых похвал подряд нет", not repeats, repeats)
    check("разных похвал не меньше пяти", len(set(seen)) >= 5, seen)

    print("\n[3] Чужой текст не трогаем")
    pr2 = praise.Praiser(rng=random.Random(5))
    same = ["What is in the bag?", "Tell me about your family.",
            "Hmm, try again.", "Excellent work, well done."]
    check("реплики без похвалы в начале возвращаются как есть",
          all(pr2.vary(t) == t for t in same), [pr2.vary(t) for t in same])

    print("\n[4] Контроллер: чистка ответа перед отправкой")
    ctl = types.SimpleNamespace()
    ctl._vary_praise = ChatController._vary_praise.__get__(ctl)
    first = ctl._vary_praise("That is correct. What is blue?")
    second = ctl._vary_praise("That is correct. What is red?")
    check("первая реплика не изменилась", first == "That is correct. What is blue?",
          first)
    check("вторая — другая похвала", second != "That is correct. What is red?",
          second)
    check("вопрос второй реплики цел", second.rstrip().endswith("What is red?"),
          second)

    print("\n[5] Похвала = радость (лицо улыбается)")
    for line in ("That is correct.", "Nice!", "Right!", "Well done!"):
        check("%r — настроение happy" % line,
              mood.sentence_mood(line) == mood.HAPPY, mood.sentence_mood(line))
    check("обычный вопрос остаётся нейтральным",
          mood.sentence_mood("What is blue?") == mood.NEUTRAL,
          mood.sentence_mood("What is blue?"))

    print("\n[6] Правило в промпте (просьба) + гарантия в коде")
    check("в STYLE есть правило про похвалу",
          "never praise with the same words" in prompt_builder.BRIEF_BLOCK,
          prompt_builder.BRIEF_BLOCK[-160:])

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
