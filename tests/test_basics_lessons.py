# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_BASICS_LESSONS.PY — уроки-ОСНОВЫ (блок «Основы», §152)
# =========================================================
#   python tests\test_basics_lessons.py     (без окна, без модели, ~1 с)
#
# Ученик: «ученик уровня A0 ещё не знает, когда ставить the, a, an, is, it…
# Может, добавить такого вида упражнения? Задать основы для начала?»
#
# Проверяем:
#   1) в карте есть блок «Основы» (kind=basics) с 6 уроками;
#   2) у каждого урока есть рассказ (повествование), банк вопросов и ответы;
#   3) вопросы — открытые, банк не расходится с текстом;
#   4) у каждого урока 4 фразы с правилом и объяснением;
#   5) блок НЕ перехватывает «следующий урок» плана;
#   6) блок не съедает «Слова» (тема слов остаётся из обычного блока).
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

import gaps                                                    # noqa: E402
import grabli                                                  # noqa: E402
import lesson_material                                         # noqa: E402
import progress_map                                            # noqa: E402
import word_bank                                               # noqa: E402

FAILED = []
# 🔴 §158 (09.12.2026): отдельного блока «Основы» больше нет — его уроки
# влиты в блок 1 и получили номера 1.1…1.6 (вводный блок, 15 уроков).
BLOCK = "point_1"
LESSONS = ["1.%d" % n for n in range(1, 7)]


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def load_profile():
    path = os.path.join(ROOT, "profiles", "user_1_progress.json")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def main():
    print("=" * 62)
    print("Уроки-основы: am/is/are, a/an, it, the, have, do/are (§152)")
    print("=" * 62)

    wm = progress_map.ProgressMap(os.path.join(ROOT, "knowledge_base"))
    profile = load_profile()

    print("\n[1] Основы — первые уроки блока 1")
    first = [l["id"] for l in wm.lessons_of(BLOCK)][:6]
    check("первые шесть уроков блока — основы", first == LESSONS, first)
    check("отдельного блока «Основы» на карте нет",
          not [p for p in wm.points_of("desert")
               if str(p.get("kind") or "") == "basics"])
    check("вводный блок 1 стал больше (15 уроков)",
          len(wm.lessons_of(BLOCK)) == 15, len(wm.lessons_of(BLOCK)))
    # §178 (15.12.2026): тест читает ЖИВОЙ профиль ученика, а блок 1 он уже
    # ПРОШЁЛ (state == COMPLETED). Проверяем главное: блок НЕ закрыт.
    check("блок открыт ученику (не закрыт)",
          wm.get_point_state(BLOCK, profile)
          in (progress_map.UNLOCKED, progress_map.COMPLETED),
          wm.get_point_state(BLOCK, profile))

    print("\n[2] Материал каждого урока")
    lesson_material.clear_runs()
    for lid in LESSONS:
        mat = lesson_material.get(lid) or {}
        story = lesson_material.story_lines(lid)
        bank = [str(q) for q in (mat.get("quiz") or ())]
        check("%s: рассказ 5+ фраз" % lid, len(story) >= 5, len(story))
        check("%s: банк 10+ вопросов" % lid, len(bank) >= 10, len(bank))
        check("%s: есть ответ на каждый вопрос" % lid,
              all(str((mat.get("answers") or {}).get(q) or "").strip()
                  for q in bank))
        check("%s: 4 фразы с правилом" % lid,
              len(mat.get("phrases") or ()) == 4
              and all(p.get("why") and p.get("rule") in gaps.RULE_RU
                      for p in mat.get("phrases") or ()))

    print("\n[3] Вопросы — открытые, по тексту")
    for lid in LESSONS:
        mat = lesson_material.get(lid) or {}
        story = lesson_material.story_lines(lid)
        problems = grabli.quiz_problems(mat.get("quiz"), mat.get("answers"),
                                        story, "A0", basics=True)
        check("%s: банк не расходится с рассказом" % lid, not problems,
              problems[:2])
        facts = grabli.fact_problems(mat.get("quiz"), mat.get("answers"),
                                     story)
        check("%s: нет вопросов без ответа в тексте (§156)" % lid,
              not facts, facts[:2])
        # 🔴 §155: вопросы — про ПЕРСОНАЖЕЙ, не про ученика
        about_me = [q for q in (mat.get("quiz") or ())
                    if " you" in (" " + q.lower() + " ")
                    or " your" in (" " + q.lower() + " ")]
        check("%s: нет вопросов про ученика (§155)" % lid, not about_me,
              about_me[:2])
        closed = [q for q in (mat.get("quiz") or ()) if grabli.is_yes_no(q)]
        check("%s: нет вопросов «да/нет»" % lid, not closed, closed[:2])
        bad = grabli.story_problems(story)
        check("%s: рассказ — не диалог" % lid, not bad, bad[:1])

    print("\n[4] Основы не ломают обычный ход занятий")
    nxt = wm.next_lesson(profile)
    check("«следующий урок» — не из основ",
          not str(nxt or "").startswith("basics/"), nxt)
    level = word_bank.study_level(profile, wm)
    theme = word_bank.current_theme(profile, wm, level)
    # §158: основы теперь внутри блока 1, поэтому тема слов — обычный блок
    # (может быть и point_1: словарь там свой, у основ его нет).
    check("тема слов найдена и не пустая", bool(theme), theme)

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
