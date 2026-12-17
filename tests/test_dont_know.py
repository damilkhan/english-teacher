# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_DONT_KNOW.PY — «я не знаю» это НЕ ответ (§182)
# =========================================================
#   python tests\test_dont_know.py     (без окна, без модели, ~1 с)
#
# ЖИВОЙ УРОК 3.5 (16.12.2026, лог ученика):
#   ученик не вспомнил деталь рассказа и сказал «я не знаю» →
#   «✅ Задание засчитано: 4/6 (реплика: 'я не знаю')», учитель похвалил.
#   Ученик: «я ответил не знаю, а тупой бот сказал — не правильно, это так
#   тупо».
#
# Проверяем:
#   1) отказ узнаётся (русский и английский), обычные ответы — нет;
#   2) в уроке-рассказе «не знаю» НЕ даёт чистого зачёта — только с пометкой,
#      чтобы урок не встал навсегда;
#   3) обычный ответ по-прежнему засчитывается чисто;
#   4) учителю в промпт уходит блок «ученик не знает»: без похвалы, с
#      правильным ответом и следующим вопросом.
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

import lesson as lesson_mod                                    # noqa: E402
import lesson_material                                         # noqa: E402
import prompt_builder                                          # noqa: E402
from controllers.chat_controller import ChatController         # noqa: E402
from ui.app import EnglishTeacherApp                           # noqa: E402

FAILED = []
STORY = "1.2"                      # урок-рассказ с банком вопросов
Q_BAG = "What is in the bag?"


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


class FakeSession:
    """Сессия урока без Tk: только то, что читает _task_from_analysis."""

    def __init__(self, lesson_id=STORY, tasks_done=3, tasks_total=5):
        self.lesson_id = lesson_id
        self.is_active = True
        self.has_tasks = True
        self.task_phase = lesson_mod.TASK_ASK
        self.tasks_done = tasks_done
        self.tasks_total = tasks_total
        self.attempts = 0

    def already_credited(self, text):
        return False

    def note_task_attempt(self):
        self.attempts += 1
        return self.attempts


def make_app(session, asked_count=5):
    app = types.SimpleNamespace()
    app.lesson = types.SimpleNamespace(current=lambda: session)
    app._lesson_payload = {}
    app._last_student_text = ""
    app._question_being_answered = Q_BAG
    app.teacher_name = "Verbot"
    app.said = []
    app.credited = []
    app.calls = []
    app._material_of = lambda lid: lesson_material.get(lid)
    app._answer_fits_material = EnglishTeacherApp._answer_fits_material.__get__(app)
    app._quiz_reask_state = EnglishTeacherApp._quiz_reask_state.__get__(app)
    app._retell_pending = EnglishTeacherApp._retell_pending.__get__(app)
    app._scene_asked_count = lambda s: asked_count
    app._credit_task = lambda s, t="", marked=False: (
        app.credited.append(marked) or ("credit", marked))
    app.add_message = lambda who, text: app.said.append(text) or "mark"
    app._say_after_current = lambda text, mark=None: app.calls.append(text)
    return app


def answer(said, qok=None, question=Q_BAG, asked_count=5):
    session = FakeSession()
    app = make_app(session, asked_count=asked_count)
    app._last_student_text = said
    result = {"ok": True, "question_ok": qok, "question": question,
              "answer_state": "unclear", "errors": []}
    out = EnglishTeacherApp._task_from_analysis(app, result)
    return out, app


def main():
    print("=" * 62)
    print("«Я не знаю» — это не ответ (§182)")
    print("=" * 62)

    print("\n[1] Отказ узнаётся")
    for said in ("я не знаю", "Не знаю.", "ну не знаю", "я не помню",
                 "не могу вспомнить", "без понятия",
                 "I don't know", "i dont know", "I do not know.",
                 "no idea", "I have no idea", "I don't remember",
                 "I forgot"):
        check("%r — отказ" % said, lesson_mod.says_dont_know(said) is True)
    for said in ("The book is in the bag.", "Her name is Anna.",
                 "Он живёт рядом со школой.", "yes", "I know him", ""):
        check("%r — обычная реплика" % said,
              lesson_mod.says_dont_know(said) is False)

    print("\n[2] В уроке-рассказе — НЕ чистый зачёт, а с пометкой")
    lesson_material.clear_runs()
    lesson_material.new_run(STORY)
    out, app = answer("я не знаю")
    check("зачёт был", app.credited == [True], app.credited)
    check("он С ПОМЕТКОЙ (не чистый)", app.credited and app.credited[0] is True,
          app.credited)
    check("урок не остался без ответа (вернулось True)", bool(out), out)
    check("в чат лишнего не писали", app.said == [], app.said)
    out2, app2 = answer("I don't know.")
    check("по-английски — тоже с пометкой", app2.credited == [True],
          app2.credited)

    print("\n[3] Обычный ответ по-прежнему засчитывается чисто")
    out3, app3 = answer("the book is in a bag", qok=True)
    check("верный ответ — чистый зачёт", app3.credited == [False],
          app3.credited)
    out4, app4 = answer("the pen is blue", qok=False, asked_count=2)
    check("неверный ответ без пометки НЕ засчитан", app4.credited == [],
          app4.credited)

    print("\n[4] Учителю — блок «ученик не знает», без похвалы")
    block = prompt_builder._check_block(
        {"said": "я не знаю", "errors": [], "question": Q_BAG,
         "dontknow": True})
    low = block.lower()
    check("блок не пустой", bool(block.strip()), block[:80])
    check("сказано, что ученик НЕ знает", "does not know" in low, block[:120])
    check("запрещена похвала", "never say" in low and "correct" in low,
          block[:200])
    check("велено дать правильный ответ", "right answer" in low, block[:200])
    check("велено спросить следующий вопрос",
          "next question" in low, block[:200])
    check("вопрос из урока попал в блок", Q_BAG in block, block[-160:])
    check("без dontknow блока нет",
          prompt_builder._check_block(
              {"said": "the pen is blue", "errors": []}) == "")
    plain = prompt_builder._check_block(
        {"said": "the pen is blue", "errors": [{"wrong": "pen",
                                                "correct": "book"}]})
    check("обычная правка не тронута", "CORRECTION FIRST" in plain,
          plain[:120])

    print("\n[5] Контроллер: «не знаю» превращается в блок промпта")
    ctl = types.SimpleNamespace()
    ctl._lesson = {"ask": [Q_BAG], "task_phase": "ask"}
    ctl.last_prechecked = False
    ctl._prepare_check = ChatController._prepare_check.__get__(ctl)
    got = ctl._prepare_check("я не знаю",
                             {"ok": True, "said": "я не знаю", "errors": [],
                              "question_ok": None, "question": Q_BAG,
                              "dontknow": True, "answer_state": "unclear",
                              "move_type": "A"})
    check("вернулся блок dontknow", bool(got) and got.get("dontknow") is True,
          got)
    check("в нём вопрос урока", bool(got) and got.get("question") == Q_BAG, got)
    check("своё «скажи ещё раз» не нужно", ctl.last_prechecked is True,
          ctl.last_prechecked)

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
