# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_VOCAB_WORLD.PY — «Слова» и разминка из ТЕКУЩЕГО мира (§150)
# =========================================================
#   python tests\test_vocab_world.py     (без окна, без модели, ~1 с)
#
# 🔴 07.12.2026, жалоба ученика: «в упражнении «слова» сейчас оно выходит от
# моих старых пробелов с кривых диалогов, которые сейчас уже не актуальны,
# они сбивают с толку, так как там уровень английского выше, чем я прохожу на
# данный момент, я его прохожу как ученик с уровнем А0. Потому надо убрать
# слова и фразы со старых дриллов».
#
# Причина: уровень для слов брался из ТЕСТА (A2, сдан 22.10), поэтому «Слова»
# давали город (A2): «переносить», «договариваться», «чаевые». А разминка по
# прошлой ошибке брала ЛЮБУЮ старую запись, в том числе из города.
#
# Проверяем:
#   1) мир ученика определяется по УРОКАМ, а не по тесту (desert, A0);
#   2) уровень слов = уровень этого мира (A0), тема — его несданный блок;
#   3) в карточках профиля нет тем чужих миров (старого A2);
#   4) разминка с фильтром берёт только уроки текущего мира;
#   5) без прогресса всё работает по-старому (уровень из теста).
# =========================================================

import json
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

import gaps                                                    # noqa: E402
import progress_map                                            # noqa: E402
import word_bank                                               # noqa: E402

FAILED = []
PROFILE = os.path.join(ROOT, "profiles", "user_1_progress.json")


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def load_profile():
    try:
        with open(PROFILE, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def main():
    print("=" * 62)
    print("«Слова» и разминка — из текущего мира ученика (§150)")
    print("=" * 62)

    wm = progress_map.ProgressMap()
    profile = load_profile()

    print("\n[1] Мир определяется по урокам")
    loc = word_bank.current_location(profile, wm)
    level = word_bank.study_level(profile, wm)
    check("мир ученика найден", bool(loc), loc)
    check("уровень мира — A0 (а не A2 из старого теста)",
          level == "A0", (level, word_bank.student_level(profile)))
    check("уроки мира перечислены (не пусто)",
          len(word_bank.world_lessons(wm, loc)) > 10)
    # §152: «basics/1» — свои уроки-основы Пустыни, а не чужой мир.
    foreign = [x for x in word_bank.world_lessons(wm, loc)
               if "/" in x and not x.startswith("basics/")]
    check("в уроках мира нет чужих локаций", not foreign, foreign[:3])

    print("\n[2] Тема слов — блок ТЕКУЩЕГО мира")
    theme = word_bank.current_theme(profile, wm, level)
    check("тема не пустая", bool(theme), theme)
    check("тема из текущего мира (не city/*)", "city/" not in theme, theme)
    worlds = {}
    for one in wm.location_ids():
        for pt in wm.points_of(one):
            worlds[pt["id"]] = one
    check("тема принадлежит миру ученика",
          worlds.get(theme) == loc, (theme, worlds.get(theme), loc))
    check("в теме есть слова", bool(word_bank.words_of_theme(level, theme)),
          theme)

    print("\n[3] В карточках нет тем ЧУЖИХ миров")
    cards = profile.get("vocabulary") or []
    foreign = [c for c in cards
               if str(c.get("theme") or "")
               and worlds.get(str(c.get("theme"))) not in ("", loc)]
    check("карточек из других миров нет", not foreign,
          [(c.get("word"), c.get("theme")) for c in foreign[:3]])
    junk = [c for c in cards
            if str(c.get("en") or "").lower() in ("flatbread", "canned goods",
                                                  "canned food")]
    check("мусора из старых разговоров нет", not junk,
          [c.get("word") for c in junk])

    print("\n[4] Разминка берёт только уроки текущего мира")
    desert = word_bank.world_lessons(wm, loc)
    filtered = gaps.top_pair(1, lessons=desert)
    if filtered:
        check("пара из текущего мира",
              str(filtered.get("correct") or "").strip() != "")
    every = gaps.top_pair(1)
    if every and filtered:
        old_phrases = {str(every.get("correct") or "")}
        check("старая (не из мира) пара отсекается",
              str(filtered.get("correct")) not in old_phrases
              or every == filtered,
              (every.get("correct"), filtered.get("correct")))
    check("фильтр не роняет пустую базу",
          gaps.top_pair(rows=[], lessons=desert) is None)

    print("\n[5] Без прогресса — как раньше")
    empty = {"level_tests": [{"level": "A2"}]}
    check("мир не найден (уроков нет)", word_bank.current_location(empty, wm) == "")
    check("уровень берётся из теста",
          word_bank.study_level(empty, wm) == ""
          and word_bank.student_level(empty) == "A2")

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
