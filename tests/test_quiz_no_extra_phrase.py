# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_QUIZ_NO_EXTRA_PHRASE.PY — бот не просит повторить вопрос,
# который сам только что задал (§172)
# =========================================================
#   python tests\test_quiz_no_extra_phrase.py   (без окна, без модели, ~1 с)
#
# ЖИВОЙ УРОК 14.12.2026 (скриншот ученика):
#     Verbot:  Right! Where is the shop?
#     Verbot:  🔁 One more try, please: "Where is the shop?"
# В логе: «✅ Задание засчитано: 4/5» → «🔁 §160: банк кончился, вопрос
# открыт — спрашиваю снова». Ученик ещё НЕ отвечал на пятый вопрос, а
# приложение уже просило его повторить.
#
# Проверяем:
#   1) открытый вопрос задан ТОЛЬКО ЧТО (ученик отвечал на другой) —
#      лишней фразы нет, урок не закрыт, ждём ответ;
#   2) вопрос был задан раньше, и ответ на него не зачли — повтор есть
#      (старое поведение §160 не сломано);
#   3) второй раз мимо — урок закрывается честно, как и было.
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

import lesson_material                                         # noqa: E402
import scene_material                                          # noqa: E402
from ui.app import EnglishTeacherApp                           # noqa: E402

FAILED = []
STORY = "1.2"                       # урок-рассказ с банком вопросов


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


class FakeLesson:
    """Заглушка занятия: помним, закрыли ли урок."""

    def __init__(self, session):
        self.session = session
        self.finished = 0
        self.credited_finished = 0

    def current(self):
        return self.session

    def finish(self):
        self.finished += 1

    def credit_finished(self):
        self.credited_finished += 1


class FakeSession:
    def __init__(self, lesson_id=STORY):
        self.lesson_id = lesson_id
        self.is_active = True
        self.has_tasks = True
        self.tasks_done = 4
        self.tasks_total = 5


def make_app(asked, credited_count, answered):
    """Приложение-заглушка: настоящие методы §160 и §172."""
    session = FakeSession()
    app = types.SimpleNamespace()
    lesson = FakeLesson(session)
    app.lesson = lesson
    app._lesson_payload = {}
    app._last_student_text = ""
    app._question_being_answered = answered
    app.teacher_name = "Verbot"
    app.said = []
    app.calls = []
    app.ask_credited_norms = set(
        scene_material.norm_question(q) for q in asked[:credited_count])
    app._ask_credited = app.ask_credited_norms
    app._ask_credited_key = STORY

    app._material_of = lambda lid: lesson_material.get(lid)
    app._retell_pending = EnglishTeacherApp._retell_pending.__get__(app)
    app._scene_asked_count = lambda s: len(asked)
    app._quiz_open_questions = EnglishTeacherApp._quiz_open_questions.__get__(app)
    app._quiz_reask_state = EnglishTeacherApp._quiz_reask_state.__get__(app)
    app._quiz_answer_pending = EnglishTeacherApp._quiz_answer_pending.__get__(app)
    app._quiz_close_if_exhausted = (
        EnglishTeacherApp._quiz_close_if_exhausted.__get__(app))
    app.add_message = lambda who, text: app.said.append(text) or "mark"
    app._say_after_current = lambda text, mark=None: app.calls.append(text)
    app._credit_rest_tasks = lambda s: 0
    return app, session, lesson


def main():
    print("=" * 62)
    print("Бот не просит повторить вопрос, который только что задал (§172)")
    print("=" * 62)

    lesson_material.clear_runs()
    asked = lesson_material.new_run(STORY)
    check("вопросов на запуск: %d" % len(asked), len(asked) == 5, asked)
    last_q = asked[-1]
    prev_q = asked[-2]

    print("\n[1] Пятый вопрос ТОЛЬКО ЧТО задан — лишней фразы нет")
    app, session, lesson = make_app(asked, 4, answered=prev_q)
    out = app._quiz_close_if_exhausted()
    check("ничего не написали в чат", app.said == [], app.said)
    check("вопрос не переспрошен", app.calls == [], app.calls)
    check("урок НЕ закрыт", lesson.finished == 0 and lesson.credited_finished == 0,
          (lesson.finished, lesson.credited_finished))
    check("вернулось False (ждём ответ ученика)", out is False, out)

    print("\n[2] Ответ на пятый вопрос не зачли — повтор ЕСТЬ (§160 цел)")
    app, session, lesson = make_app(asked, 4, answered=last_q)
    out = app._quiz_close_if_exhausted()
    check("повтор прозвучал", bool(app.said), app.said)
    check("это тот же (пятый) вопрос",
          bool(app.said) and "One more try" in app.said[0]
          and last_q.strip("?") in app.said[0], app.said)
    check("урок пока открыт", lesson.finished == 0, lesson.finished)
    check("вернулось True (вопрос задали снова)", out is True, out)

    print("\n[3] Второй раз мимо — урок закрывается честно")
    out = app._quiz_close_if_exhausted()
    check("второй раз вопрос не переспрашиваем", len(app.said) == 1, app.said)
    check("урок закрыт", lesson.finished == 1, lesson.finished)
    check("вернулось True", out is True, out)

    print("\n[4] Вопрос, на который ученик отвечал, — не «только что заданный»")
    app, session, lesson = make_app(asked, 4, answered="Who is the king?")
    pending = app._quiz_answer_pending(session, last_q)
    check("чужой вопрос в снимке — открытый ждёт ответа", pending is True, pending)
    app2, _, _ = make_app(asked, 4, answered=last_q)
    pending2 = app2._quiz_answer_pending(session, last_q)
    check("тот же вопрос — не ждёт (можно переспросить)", pending2 is False,
          pending2)

    print("\n[5] §179: открытый вопрос — НЕ последний заданный (живой урок 3.3)")
    app, session, lesson = make_app(asked, 3, answered=asked[-1])
    # 4 из 5: зачтено всё, КРОМЕ второго вопроса (так было в живом уроке 3.3)
    app._ask_credited = set(scene_material.norm_question(q)
                            for i, q in enumerate(asked) if i != 1)
    # последняя реплика учителя — «Well done.», вопроса в ней нет
    app.chat = types.SimpleNamespace(_last_question="")
    out = app._quiz_close_if_exhausted()
    check("урок НЕ закрыт — сначала повтор открытого вопроса",
          lesson.finished == 0 and lesson.credited_finished == 0,
          (lesson.finished, lesson.credited_finished))
    check("переспрошен именно ОТКРЫТЫЙ (второй) вопрос",
          bool(app.said) and asked[1].strip("?").lower() in app.said[0].lower(),
          (asked[1], app.said))
    check("вернулось True (вопрос задан снова)", out is True, out)
    check("запомнили, что ждём ответ на этот вопрос",
          app.chat._last_question == asked[1], app.chat._last_question)

    print("\n[6] §172/§179: решает ПОСЛЕДНЯЯ реплика учителя")
    app2, _, _ = make_app(asked, 4, answered=asked[-2])
    app2.chat = types.SimpleNamespace(_last_question=asked[-1])
    check("§172 цел: вопрос прозвучал только что — ждём ответ",
          app2._quiz_answer_pending(session, asked[-1]) is True)
    app2.chat._last_question = ""
    check("§179: реплика без вопроса — не ждём, можно переспросить",
          app2._quiz_answer_pending(session, asked[-1]) is False)
    app2.chat._last_question = asked[-2]
    check("последний вопрос — другой, значит открытый не только что задан",
          app2._quiz_answer_pending(session, asked[-1]) is False)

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
