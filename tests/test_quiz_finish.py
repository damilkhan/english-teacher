# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_QUIZ_FINISH.PY — урок-рассказ не встаёт на последнем вопросе
# =========================================================
#   python tests\test_quiz_finish.py     (без окна, без модели, ~1 с)
#
# ЖИВОЙ УРОК 1.2 (12.12.2026, лог ученика):
#   «What is in the bag?» -> ученик: «the book is in a bag»  (ВЕРНО по смыслу)
#   модель-судья §89: НЕТ  -> зачёта нет, урок 4/5;
#   все 5 вопросов банка заданы -> спрашивать нечего, бот молчит
#   -> «я прошел все задания, но урок не закончен».
#
# Проверяем:
#   1) сверка с ГОТОВЫМ ответом из файла (второй взгляд вместо модели);
#   2) при qok=False и совпадении с файлом — зачёт;
#   3) банк кончился, задание открыто — вопрос задаётся ЕЩЁ РАЗ (один раз);
#   4) второй раз мимо — зачёт с пометкой (урок закрывается, а не висит);
#   5) пока есть незаданные вопросы — ничего не переспрашиваем.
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
from ui.app import EnglishTeacherApp                           # noqa: E402

FAILED = []
STORY = "1.2"                     # урок-рассказ: Mark, Nina, bag, apple
Q_BAG = "What is in the bag?"


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


class FakeSession:
    """Сессия урока без Tk: только то, что читает _task_from_analysis."""

    def __init__(self, lesson_id=STORY, tasks_done=4, tasks_total=5):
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
    """Приложение-заглушка: связываем ТОЛЬКО методы §160."""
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
    # §167: _quiz_reask_state спрашивает `_retell_pending` — в заглушке его не было,
    # и тест падал с §167 (до §172 он не доходил).
    app._retell_pending = EnglishTeacherApp._retell_pending.__get__(app)
    app._scene_asked_count = lambda s: asked_count
    app._credit_task = lambda s, t="", marked=False: (
        app.credited.append(marked) or ("credit", marked))
    app.add_message = lambda who, text: app.said.append(text) or "mark"
    app._say_after_current = lambda text, mark=None: app.calls.append(text)
    return app


def answer(session, said, qok=False, question=Q_BAG, asked_count=5):
    """Один ход: ученик ответил, модель сказала qok."""
    app = make_app(session, asked_count=asked_count)
    app._last_student_text = said
    result = {"ok": True, "question_ok": qok, "question": question,
              "answer_state": "wrong", "errors": []}
    out = EnglishTeacherApp._task_from_analysis(app, result)
    return out, app


def main():
    print("=" * 62)
    print("Урок-рассказ: зачёт по файлу и конец урока (§160)")
    print("=" * 62)

    lesson_material.clear_runs()
    mat = lesson_material.get(STORY) or {}
    asked = lesson_material.new_run(STORY)         # вопросы этого запуска
    check("урок %s — с банком вопросов" % STORY, bool(mat.get("quiz")),
          len(mat.get("quiz") or []))
    check("вопрос из лога есть в банке", Q_BAG in (mat.get("quiz") or ()),
          Q_BAG)
    check("выбрано вопросов на запуск: %d" % len(asked), len(asked) > 0, asked)

    print("\n[1] Сверка с готовым ответом из файла")
    good = lesson_material.answer_matches(STORY, Q_BAG, "the book is in a bag")
    check("«the book is in a bag» сходится с ответом файла", good, good)
    bad = lesson_material.answer_matches(STORY, Q_BAG, "the pen is blue")
    check("«the pen is blue» — другой ответ, не сходится", not bad, bad)
    check("готовый ответ читается из файла",
          "book" in lesson_material.prepared_answer(STORY, Q_BAG).lower(),
          lesson_material.prepared_answer(STORY, Q_BAG))
    check("вопроса нет в файле — пусто",
          lesson_material.prepared_answer(STORY, "Who is the king?") == "")

    print("\n[2] Модель сказала «не на вопрос», а файл подтверждает — зачёт")
    session = FakeSession()
    out, app = answer(session, "the book is in a bag", qok=False)
    check("задание засчитано без пометки", app.credited == [False], app.credited)
    check("урок на этом не закрылся раньше времени",
          out == ("credit", False) and session.attempts == 0,
          (out, session.attempts))

    print("\n[3] Ответ мимо и банк кончился — вопрос задаётся ЕЩЁ РАЗ")
    session = FakeSession()
    out, app = answer(session, "banana", qok=False)
    check("зачёта нет", app.credited == [], app.credited)
    check("вопрос прозвучал повторно", bool(app.said), app.said)
    check("повтор — тот же вопрос", Q_BAG in (app.said[0] if app.said else ""),
          app.said)
    # Попытку НЕ тратим: повтор вопроса — вторая попытка, а не промах.
    check("попытка не потрачена (переспрос, а не промах)",
          session.attempts == 0, session.attempts)

    print("\n[4] Второй раз мимо — зачёт С ПОМЕТКОЙ (урок закрывается)")
    # Список повторов живёт в приложении, поэтому оба хода — на одном app.
    session2 = FakeSession()
    app2 = make_app(session2)
    app2._last_student_text = "banana"
    result = {"ok": True, "question_ok": False, "question": Q_BAG,
              "answer_state": "wrong", "errors": []}
    EnglishTeacherApp._task_from_analysis(app2, result)      # первый повтор
    app2._last_student_text = "banana again"
    out2 = EnglishTeacherApp._task_from_analysis(app2, result)   # второй раз мимо
    check("второй раз — зачёт с пометкой", app2.credited == [True],
          app2.credited)
    check("второй раз вопрос не повторяется", len(app2.said) == 1, app2.said)
    check("вернулся зачёт", out2 == ("credit", True), out2)

    print("\n[5] Есть НЕзаданные вопросы — переспрашивать нечего")
    session = FakeSession(tasks_done=2)
    out, app = answer(session, "banana", qok=False, asked_count=3)
    check("вопрос повторно не задаётся", app.said == [], app.said)
    check("зачёта нет (ждём следующий вопрос модели)", app.credited == [],
          app.credited)

    print("\n[6] Обычный урок (без банка) не затронут")
    session = FakeSession(lesson_id="1.7", tasks_done=1, tasks_total=3)
    session.task_phase = lesson_mod.TASK_ASK
    app = make_app(session)
    state = EnglishTeacherApp._quiz_reask_state(app, session, "What is red?")
    check("для урока со сценой — «na»", state == "na", state)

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
