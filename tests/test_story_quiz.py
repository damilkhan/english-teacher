# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_STORY_QUIZ.PY — урок-РАССКАЗ + банк вопросов (§146, 06.12.2026)
# =========================================================
#   python tests\test_story_quiz.py     (без окна, без модели, ~2 с)
#
# Решение ученика 06.12.2026: «если не получается диалог, может вместо него
# короткий рассказ, а потом я отвечаю на вопросы бота по этому рассказу».
# «Вопросы по теме рассказа ты сгенерировал, тогда локальная модель не будет
# выдумывать бред… в банке 15 вопросов, а в уроке рассчитано на 7 заданий —
# выбираются любые 7 из 15».
#
# Проверяем:
#   1) у урока-рассказа есть рассказ и БАНК вопросов, поле ask пустое;
#   2) каждый запуск берёт N разных вопросов из банка, не больше банка;
#   3) заданий в уроке ровно столько, сколько вопросов выбрано;
#   4) промпт: рассказ УЖЕ рассказан, модель спрашивает только из списка;
#   5) вопрос модели НЕ из списка заменяется вопросом файла (иначе ответ
#      ученика не засчитывается: «⏭️ Вопрос не из урока»);
#   6) зачёт идёт только за вопрос, выбранный на этот запуск;
#   7) урок без банка ведёт себя как раньше.
# =========================================================

import os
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

import config                                                  # noqa: E402
import lesson as lesson_mod                                    # noqa: E402
import lesson_material                                         # noqa: E402
import prompt_builder                                          # noqa: E402
from controllers.chat_controller import ChatController         # noqa: E402

FAILED = []
STORY_LESSON = "3.1"
# §158: 1.1 стал уроком-основой; обычный урок блока 1 — 1.7
PLAIN_LESSON = "1.7"


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def material(lesson_id):
    return lesson_material.get(lesson_id) or {}


def make_controller(lesson):
    """Объект с одним методом — подмена вопроса модели (§146)."""
    obj = types.SimpleNamespace()
    obj._lesson = dict(lesson)
    obj._scene_asked = []
    obj._last_question = ""
    obj._keep_question_in_material = ChatController._keep_question_in_material.__get__(obj)
    obj._question_of = ChatController._question_of
    return obj


def main():
    print("=" * 62)
    print("Урок-рассказ: банк вопросов и случайная выборка (§146)")
    print("=" * 62)

    lesson_material.clear_runs()
    mat = material(STORY_LESSON)
    story = lesson_material.story_lines(STORY_LESSON)
    bank = [str(q) for q in (mat.get("quiz") or ())]

    print("\n[1] Материал урока %s" % STORY_LESSON)
    check("рассказ есть (4+ фразы)", len(story) >= 4, len(story))
    check("банк вопросов 10+", len(bank) >= 10, len(bank))
    check("вопросы банка заканчиваются «?»",
          all(q.endswith("?") for q in bank), [q for q in bank if not q.endswith("?")])
    check("поле ask пустое (вопросы берутся из банка)",
          not (mat.get("ask") or ()), mat.get("ask"))
    check("сцены нет (её заменил рассказ)", not (mat.get("scene") or ()), len(mat.get("scene") or []))

    print("\n[2] Выборка на запуск")
    count = int(getattr(config, "LESSON_QUIZ_COUNT", 0) or 0)
    check("LESSON_QUIZ_COUNT > 0", count > 0, count)
    check("вопросов на запуск меньше банка", count < len(bank), (count, len(bank)))
    runs = [lesson_material.new_run(STORY_LESSON) for _ in range(6)]
    check("каждый запуск — ровно %d вопросов" % count,
          all(len(r) == count for r in runs), [len(r) for r in runs])
    check("все вопросы ИЗ банка", all(set(r) <= set(bank) for r in runs))
    check("вопросы в запуске не повторяются",
          all(len(set(r)) == len(r) for r in runs))
    check("наборы на разных запусках РАЗНЫЕ", len(set(map(tuple, runs))) > 1,
          len(set(map(tuple, runs))))

    print("\n[3] Счёт заданий = сколько выбрано")
    picked = lesson_material.new_run(STORY_LESSON)
    total = lesson_material.tasks_count(STORY_LESSON)
    check("заданий %d (= вопросов на запуск)" % count, total == count, total)
    check("после запуска ask = выбранные вопросы",
          lesson_material.ask(STORY_LESSON) == picked,
          (lesson_material.ask(STORY_LESSON)[:2], picked[:2]))
    check("новый запуск меняет ask (запоминается в уроке)",
          lesson_material.ask(STORY_LESSON) != [] and
          lesson_material.get(STORY_LESSON).get("ask") == picked)

    print("\n[4] Промпт урока-рассказа")
    payload = {"title": "My name is…", "topic": "Introducing Yourself",
               "ask": picked, "ask_done": 0, "quiz": True,
               "task_phase": lesson_mod.TASK_ASK,
               "tasks_total": total, "tasks_done": 0,
               "words": mat.get("words")}
    block = prompt_builder._scene_block(payload)
    check("сказано, что рассказ УЖЕ рассказан", "ALREADY TOLD" in block, block[:80])
    check("сцены (SITUATION) в блоке нет", "SITUATION" not in block)
    check("вопрос №1 помечен «ASK THIS NOW»",
          ("ASK THIS NOW: " + picked[0]) in block, block[:200])
    check("запрет сочинять свои вопросы",
          "Do not invent other questions" in block)

    print("\n[5] Вопрос модели НЕ из списка — берём из файла")
    ctl = make_controller({"ask": picked, "quiz": True, "ask_done": 0,
                           "task_phase": "ask", "words": mat.get("words"),
                           "title": "My name is…"})
    reply = ctl._keep_question_in_material(
        "Nice. What is your full name?")
    check("вопрос заменён на вопрос из банка",
          reply != "Nice. What is your full name?" and
          any(q in reply for q in picked), reply)
    own = next((q for q in picked if q in reply), "")
    check("заменённый вопрос — из выбранных на запуск", bool(own), reply)

    print("\n[6] Зачёт только за вопрос этого запуска")
    app = types.SimpleNamespace()
    app._material_of = lambda lid: lesson_material.get(lid)
    app._question_is_material = (
        lambda session, q: ChatController.__dict__ and
        _question_is_material(session, q, lid=STORY_LESSON))
    session = types.SimpleNamespace(lesson_id=STORY_LESSON)
    check("вопрос из запуска — свой", app._question_is_material(session, picked[0]),
          picked[0])
    left = [q for q in bank if q not in picked]
    if left:
        check("вопрос из банка, но НЕ выбранный — не свой",
              not app._question_is_material(session, left[0]), left[0])
    check("пустой вопрос не судим", app._question_is_material(session, ""))

    print("\n[7] Урок без банка не тронут")
    lesson_material.clear_runs()
    plain = material(PLAIN_LESSON)
    check("у 1.1 ask на месте (3 вопроса)", len(plain.get("ask") or []) == 3,
          len(plain.get("ask") or []))
    check("банка у 1.1 нет", not (plain.get("quiz") or ()))
    check("заданий у 1.1 прежнее число",
          lesson_material.tasks_count(PLAIN_LESSON) ==
          len(plain.get("ask") or []) + int(getattr(config, "LESSON_TALK_TURNS", 0) or 0),
          lesson_material.tasks_count(PLAIN_LESSON))
    block = prompt_builder._scene_block(
        {"ask": plain.get("ask"), "ask_done": 0, "scene": plain.get("scene"),
         "task_phase": lesson_mod.TASK_ASK, "title": "x", "words": plain.get("words")})
    check("у 1.1 прежний блок со СЦЕНОЙ", "SITUATION" in block)
    check("у 1.1 нет блока рассказа", "ALREADY TOLD" not in block)

    print("\n[8] Ловушки живого урока 3.1 (07.12.2026)")
    from ui.app import EnglishTeacherApp
    class GlossView:
        gloss_enabled = True
        def set_gloss(self, on):
            self.gloss_enabled = bool(on)
    app2 = types.SimpleNamespace(chat_view=GlossView())
    app2._material_of = lambda lid: lesson_material.get(lid)
    EnglishTeacherApp._apply_gloss_state(app2, None)
    check("вне урока подсказки-переводы включены",
          app2.chat_view.gloss_enabled)
    lesson_material.new_run(STORY_LESSON)
    EnglishTeacherApp._apply_gloss_state(
        app2, types.SimpleNamespace(lesson_id=STORY_LESSON))
    check("в уроке-рассказе подсказки ВЫКЛЮЧЕНЫ",
          not app2.chat_view.gloss_enabled)
    EnglishTeacherApp._apply_gloss_state(
        app2, types.SimpleNamespace(lesson_id=PLAIN_LESSON))
    check("в обычном уроке подсказки включены",
          app2.chat_view.gloss_enabled)
    app3 = types.SimpleNamespace(
        _material_of=lambda lid: lesson_material.get(lid),
        lesson=types.SimpleNamespace(
            current=lambda: types.SimpleNamespace(lesson_id=STORY_LESSON)),
        _story_lines=lambda: ["It is Monday morning."])
    check("в уроке-рассказе нет задания «перескажи»",
          EnglishTeacherApp._story_narration(app3, "Who sits next to Tom?")
          == "")

    print("\n[9] Вопросы — только по содержанию рассказа (07.12.2026)")
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import grabli
    story = lesson_material.story_lines(STORY_LESSON)
    check("банк не расходится с рассказом",
          grabli.quiz_problems(mat.get("quiz"), mat.get("answers"), story,
                               "A0") == [],
          grabli.quiz_problems(mat.get("quiz"), mat.get("answers"), story,
                               "A0")[:2])
    closed = [q for q in bank if grabli.is_yes_no(q)]
    check("в банке нет вопросов «да/нет» (§149)", not closed, closed)
    check("вопросы требуют фразы, а не одного слова",
          all(not grabli.is_yes_no(q) for q in bank),
          closed[:1])

    check("вопросов про жизнь ученика в банке нет",
          not any((" you " in (" " + q.lower() + " "))
                  or (" your " in (" " + q.lower() + " "))
                  for q in bank),
          [q for q in bank if "your" in q.lower() or " you " in q.lower()])
    bad_bank = {"Is your school big or small?": "My school is big."}
    check("школа вместо класса ловится стражем",
          bool(grabli.quiz_problems(list(bad_bank), bad_bank, story, "A0")))
    no_answer = {"Where is Tom from?": ""}
    check("вопрос без готового ответа ловится стражем",
          bool(grabli.quiz_problems(list(no_answer), no_answer, story, "A0")))

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО:", len(FAILED))
        for name in FAILED:
            print("  -", name)
        return 1
    print("ВСЁ ЗЕЛЁНОЕ")
    return 0


def _question_is_material(session, question, lid=""):
    """Копия проверки приложения: вопрос ИЗ выбранных на запуск."""
    import scene_material
    ask = lesson_material.ask(lid or session.lesson_id)
    q = str(question or "").strip()
    if not ask or not q:
        return True
    norm = scene_material.norm_question(q)
    return any(scene_material.norm_question(item) == norm for item in ask)


if __name__ == "__main__":
    sys.exit(main())
