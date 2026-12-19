# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_MISTAKE_MATERIAL.PY — правка не должна спорить с рассказом (§163)
# =========================================================
#   python tests\test_mistake_material.py     (без окна, без модели, ~1 с)
#
# ЖИВОЙ УРОК 1.4 (12.12.2026). В базу и в итог урока попали 4 «ошибки», хотя
# рассказа (data/lessons_a0.json): «Sam has a key and a phone… Sam gives her
# the key… The phone is on the table.»
#
#   gave -> give                    настоящая (в рассказе «Sam gives»)
#   the sam's pocket -> Sam's pocket настоящая (с именем «the» не ставится)
#   the phone -> a phone            ВЫДУМКА (в рассказе буквально «Sam has
#                                   the phone»)
#   in -> of                        ВЫДУМКА («The phone is in Sam's pocket»)
#
# Проверяем:
#   1) предложение ученика дословно из рассказа — правки внутри него не пишем;
#   2) настоящие ошибки в тех же репликах остаются;
#   3) правка, которая ПЕРЕПИСЫВАЕТ слова рассказа, отбрасывается;
#   4) в фазе не-вопросов фильтр не работает (там свои правила).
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

import lesson as lesson_mod                                    # noqa: E402
import lesson_material                                         # noqa: E402
from controllers.chat_controller import ChatController         # noqa: E402

FAILED = []
LESSON = "1.4"


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def controller(phase=lesson_mod.TASK_ASK):
    """Контроллер без модели: только чистка разбора (§143/§163)."""
    ctl = object.__new__(ChatController)
    mat = lesson_material.get(LESSON) or {}
    ctl._lesson = {"lesson_id": LESSON, "quiz": True,
                   "ask": list(mat.get("ask") or []),
                   "story": list(mat.get("story") or []),
                   "task_phase": phase,
                   "words": list(mat.get("words") or [])}
    return ctl


def scene_controller(lesson_id="1.9", phase=lesson_mod.TASK_ASK):
    """Контроллер УРОКА СО СЦЕНОЙ (§188): сверка со сценой, а не с рассказом."""
    ctl = object.__new__(ChatController)
    mat = lesson_material.get(lesson_id) or {}
    ctl._lesson = {"lesson_id": lesson_id,
                   "scene": list(mat.get("scene") or []),
                   "ask": list(mat.get("ask") or []),
                   "words": list(mat.get("words") or []),
                   "task_phase": phase}
    return ctl


def analysis(errors):
    return {"ok": True, "answer_state": "correct", "question_ok": True,
            "errors": list(errors), "move_type": "answer"}


def main():
    print("=" * 62)
    print("Правка Аналитика не должна спорить с рассказом урока (§163)")
    print("=" * 62)

    lesson_material.clear_runs()
    mat = lesson_material.get(LESSON) or {}
    story = " ".join(mat.get("story") or ())
    check("материал урока 1.4 на месте", bool(story), story[:60])
    check("в рассказе есть «Sam has the phone»",
          "sam has the phone" in story.lower(), story)

    print("\n[1] Дословная реплика из рассказа — «правки» не принимаем")
    check("«Sam has the phone» найдено в рассказе",
          lesson_material.said_matches_material(
              LESSON, "Sam has the phone", "the phone"))
    check("«Sara gave the key» в рассказе НЕТ",
          not lesson_material.said_matches_material(
              LESSON, "Sara gave the key.", "gave"))
    check("«the sam's pocket» в рассказе НЕТ",
          not lesson_material.said_matches_material(
              LESSON, "the key is in the sam's pocket", "the sam's pocket"))

    print("\n[2] Контроллер: выдумка отброшена, настоящая ошибка осталась")
    invent = {"wrong": "the phone", "correct": "a phone", "rule": "article",
              "note": "Needs an article before 'phone'"}
    ctl = controller()
    got = ctl._clean_analysis(analysis([invent]), "Sam has the phone")
    check("«the phone -> a phone» выброшена", not (got.get("errors") or []),
          got.get("errors"))

    real = {"wrong": "gave", "correct": "give", "rule": "verb_form",
            "note": "Simple past tense is not needed here"}
    got = controller()._clean_analysis(analysis([real]), "Sara gave the key.")
    check("«gave -> give» осталась ошибкой",
          len(got.get("errors") or []) == 1, got.get("errors"))

    poss = {"wrong": "the sam's pocket", "correct": "Sam's pocket",
            "rule": "article", "note": "no article before a name"}
    got = controller()._clean_analysis(analysis([poss]),
                                       "the key is in the sam's pocket")
    check("«the sam's pocket -> Sam's pocket» осталась",
          len(got.get("errors") or []) == 1, got.get("errors"))

    print("\n[3] Правка, которая переписывает слова рассказа")
    check("«his pocket -> the pocket» — спор с рассказом",
          lesson_material.contradicts_material(LESSON, "his pocket",
                                               "the pocket"))
    check("«kitchen -> room» — не спор (такого в рассказе нет)",
          not lesson_material.contradicts_material(LESSON, "kitchen", "room"))

    print("\n[4] Две реплики в одном ходе: верная не прячет ошибочную")
    got = controller()._clean_analysis(
        analysis([real]), "Sam has the phone. Sara gave the key.")
    check("ошибка во ВТОРОМ предложении осталась",
          len(got.get("errors") or []) == 1, got.get("errors"))

    print("\n[5] Сторож не зависит от ФАЗЫ урока (§163.1)")
    # §163.1: правка дословной фразы урока неверна в ЛЮБОЙ фазе — и в
    # вопросах, и в разговоре, и на фразах. Материала нет — молчим.
    for phase in (lesson_mod.TASK_ASK, lesson_mod.TASK_TALK,
                  lesson_mod.TASK_TRANSLATE):
        got = controller(phase=phase)._clean_analysis(
            analysis([invent]), "Sam has the phone")
        check("фаза %s: «the phone -> a phone» выброшена" % phase,
              not (got.get("errors") or []), got.get("errors"))
        got = controller(phase=phase)._clean_analysis(
            analysis([poss]), "the key is in the sam's pocket")
        check("фаза %s: настоящая ошибка осталась" % phase,
              len(got.get("errors") or []) == 1, got.get("errors"))

    print("\n[6] Правка НАСТОЯЩЕЙ ошибки в фразе урока не блокируется")
    # ученик исказил фразу задания: «is» пропущено — правка не спор
    got = controller(phase=lesson_mod.TASK_TRANSLATE)._clean_analysis(
        analysis([{"wrong": "the key in his pocket",
                  "correct": "The key is in his pocket.",
                  "rule": "verb_form", "note": "missed the verb"}]),
        "the key in his pocket")
    check("правка искажённой фразы осталась",
          len(got.get("errors") or []) == 1, got.get("errors"))

    print("\n[7] Уроки СО СЦЕНОЙ (1.7–1.10, 2.1–2.3): сверка СО СЦЕНОЙ (§188)")
    SCENE = "1.9"
    smat = lesson_material.get(SCENE) or {}
    sline = " ".join(str(x.get("en") or "") for x in (smat.get("scene") or []))
    check("у 1.9 есть сцена и НЕТ рассказа/answers",
          bool(sline) and not (smat.get("story") or smat.get("answers")),
          sline[:60])
    check("«I am fine, thanks» — дословно из сцены",
          lesson_material.said_matches_material(
              SCENE, "I am fine, thanks.", "thanks"))
    check("«I am fine, thank you» из сцены НЕ берётся",
          not lesson_material.said_matches_material(
              SCENE, "I am fine, thank you.", "thanks"))
    check("«thanks -> thank you» — спор со сценой",
          lesson_material.contradicts_material(SCENE, "thanks",
                                               "thank you"))
    check("«kitchen -> room» — не спор (в сцене такого нет)",
          not lesson_material.contradicts_material(SCENE, "kitchen", "room"))
    thanks = {"wrong": "thanks", "correct": "thank you",
              "rule": "word_choice", "note": "More polite"}
    got = scene_controller()._clean_analysis(analysis([thanks]),
                                             "I am fine, thanks.")
    check("фаза вопросов: «thanks -> thank you» выброшена",
          not (got.get("errors") or []), got.get("errors"))
    missed = {"wrong": "I fine", "correct": "I am fine", "rule": "verb_form",
              "note": "Missed the verb"}
    got = scene_controller()._clean_analysis(analysis([missed]),
                                             "I fine, thanks.")
    check("настоящая ошибка (пропущено am) осталась",
          len(got.get("errors") or []) == 1, got.get("errors"))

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
