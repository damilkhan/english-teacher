# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_IDENTITY_AND_FLOW.PY — «ты преподаватель, а не модель» (06.12.2026)
# =========================================================
#   python tests\test_identity_and_flow.py     (без окна, без модели, ~1 с)
#
# Живой урок 3.1 (logs/app.log, 17:0x), три жалобы ученика в одной реплике:
#
#   💬 Учитель: I am Gemma 4, a large language model. What is your full name?
#   💬 Учитель: Say, "Hi, my name is [your name]."
#   🎯 Task 4/7. Say it in English:  RU Я студент, а ты?      ← резкий прыжок
#
# Ученик: «зачем он перешёл на таски? это вообще не красиво, диалог же
# хороший шёл… пара-три вопросов мне, а дальше он тренирует моё говорение».
#
# Проверяем:
#   1) в промпте есть правило «ты преподаватель, а не модель» (флаг identity);
#   2) код вырезает признание модели и заглушки [your name];
#   3) переход к фразам объявляется связкой ОДИН раз за урок.
# =========================================================

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import prompt_builder                                          # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def main():
    print("=" * 62)
    print("Преподаватель, а не модель; и переход к фразам без прыжка")
    print("=" * 62)

    print("\n[1] Промпт: кто ты")
    plain = prompt_builder.build_system_prompt("lesson", {}, "en")
    on = prompt_builder.build_system_prompt("lesson", {}, "en", identity=True)
    check("без флага промпт прежний",
          "WHO YOU ARE" not in plain and "language model" not in plain, "")
    check("с флагом есть блок «WHO YOU ARE»", "WHO YOU ARE" in on, on[:60])
    check("запрещено говорить «I am an AI»",
          "NEVER say you are an AI" in on, "")
    check("названо имя преподавателя", "Verbot" in on, "")
    check("запрещены заглушки в скобках", "[your name]" in on, "")
    check("флаг есть в сигнатуре",
          "identity" in prompt_builder.build_system_prompt.__code__.co_varnames, "")
    check("флаг есть в build_prompt_parts",
          "identity" in prompt_builder.build_prompt_parts.__code__.co_varnames, "")

    print("\n[2] Код вырезает признание модели (живой лог)")
    cases = [
        ("I am Gemma 4, a large language model. What is your full name?",
         "What is your full name?"),
        ("As an AI, I cannot taste food. Nice to meet you!", "Nice to meet you!"),
        ("I am a language model. Are you a student?", "Are you a student?"),
    ]
    for src, want in cases:
        got = prompt_builder.strip_ai_confession(src)
        check("вырезано: %s" % src[:38], got == want, (got, want))
    keep = "That is correct. What is your full name?"
    check("обычная реплика не тронута",
          prompt_builder.strip_ai_confession(keep) == keep, keep)

    print("\n[3] Заглушки [your name]")
    got = prompt_builder.strip_placeholders('Say, "Hi, my name is [your name]."')
    check("предложение с заглушкой выкинуто", "[your name]" not in got, got)
    keep2 = "Tell me your name, please."
    check("фраза без скобок не тронута",
          prompt_builder.strip_placeholders(keep2) == keep2, keep2)

    print("\n[4] Переход к фразам объявляется связкой")
    src = open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8").read()
    check("в приложении есть связка «Поговорили — теперь фразы»",
          "Поговорили — теперь фразы" in src, "")
    check("связка говорится один раз за урок",
          "_phrase_part_announced" in src, "")
    check("флаг сбрасывается в начале урока",
          src.count("_phrase_part_announced") >= 3,
          src.count("_phrase_part_announced"))
    check("задание названо по-русски «Скажи по-английски»",
          "Скажи по-английски" in src, "")

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED[:10]))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
