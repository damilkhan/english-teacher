# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_SCENE_LAST_ANSWER.PY - последний вопрос сцены не съедается (Б1-38)
# =========================================================
#   python tests\test_scene_last_answer.py
#
# 🔴 Живой лог 02.12.2026, уроки 2.2 и 2.3 (оба раза одно и то же):
#     💬 Учитель: What is the last letter of Anna's name?
#     ✅ Распознано [en]: the last letter of anna's name is a     <- ВЕРНО
#     ➡️ §86: вопросы по сцене пройдены - дальше фразы            <- ответ не оценён
#
# Причина: приложение считало «задано, сколько вопросов в файле» и уходило на
# фразы, не отдав ответ модели. Оценки не было вовсе.
#
# Теперь: пока ответ на последний вопрос НЕ в счёте - переходим только после
# разбора. Проверяем:
#   1) _scene_answer_pending: «задано 3, засчитано 2» -> ждём разбор;
#   2) _send_to_teacher: реплика уходит модели, а фразы НЕ начинаются;
#   3) разбор пришёл -> фразы начинаются (и только тогда);
#   4) промпт: модели сказано «ответ последний, не спрашивай снова»;
#   5) на фразах это правило не мешает: обычный вопрос сцены идёт как раньше.
# Без Tk и без модели.
# =========================================================

import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import prompt_builder                                     # noqa: E402
from ui.app import EnglishTeacherApp as App               # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


MATERIAL = {"ask": ["Who says hi first?", "How is Anna?", "What is the last letter?"],
            "phrases": [{"ru": "Привет!", "en": "Hi!", "rule": "word_choice"}],
            "scene": [{"who": "Tom", "en": "Hello!"}],
            "story": [], "words": [], "topic": "", "title": "", "picture": ""}


class FakeSession(object):
    def __init__(self, done=2, asked=3):
        self.lesson_id = "2.2"
        self.is_active = True
        self.has_tasks = True
        self.tasks_total = 4
        self.tasks_done = done
        self.tasks_marked = 0
        self.asked = asked
        self.replies = 0

    def credit_task(self, text="", marked=False):
        self.tasks_done += 1
        return True

    def all_tasks_done(self):
        return False

    def note_task_attempt(self):
        return 1


def make_app(session, asked=None):
    app = types.SimpleNamespace()
    app.lesson = types.SimpleNamespace(current=lambda: session,
                                       is_active=True,
                                       register_reply=lambda: None)
    app.teacher_name = "Verbot"
    app.sent = []
    app.started = []
    app.credited = []
    app.prompt = {}
    app.asked = asked if asked is not None else [3]   # сколько задано
    app._scene_answer_pending = types.MethodType(App._scene_answer_pending, app)
    app._material_of = lambda lesson_id: MATERIAL
    app._scene_asked_count = lambda s: app.asked[0]
    app._start_material_translate = (
        lambda s: (app.started.append(s.lesson_id), True)[1])
    app._exam_session = lambda: None
    app._register_lesson_reply = types.MethodType(App._register_lesson_reply, app)
    app._sync_lesson_prompt = lambda *a, **k: None
    app._credit_task_by_text = lambda text: False
    app._credit_story_retelling = lambda text: False
    app._lesson_closed_now = lambda s: False
    app._mark_lesson_closing = lambda: False
    app.chat = types.SimpleNamespace(send=lambda t: app.sent.append(t))
    app._reply_in_flight = False
    return app


def test_pending():
    print("\n[1] Кто решает, что ответ ещё не в счёте")
    app = make_app(FakeSession())
    check("задано 3, засчитано 2 -> ждём разбор",
          App._scene_answer_pending(app, app.lesson.current()) is True)
    app.asked = [3]
    check("задано 3, но засчитано 2 -> всё равно ждём",
          App._scene_answer_pending(app, app.lesson.current()) is True)
    done_app = make_app(FakeSession(done=3))
    done_app.asked = [3]
    check("всё засчитано -> переходить можно",
          App._scene_answer_pending(done_app, done_app.lesson.current()) is False)
    early = make_app(FakeSession(done=1), asked=[1])
    check("заданы не все вопросы -> не наш случай",
          App._scene_answer_pending(early, early.lesson.current()) is False)
    empty = make_app(FakeSession())
    empty._material_of = lambda lesson_id: {"ask": []}
    check("вопросов нет -> не наш случай",
          App._scene_answer_pending(empty, empty.lesson.current()) is False)


def test_send_keeps_answer():
    print("\n[2] Ответ на последний вопрос ИДЁТ модели, фразы не начинаются")
    session = FakeSession()
    app = make_app(session)
    App._send_to_teacher(app, "the last letter of anna's name is a")
    check("реплика ушла учителю (есть кому оценить)", app.sent,
          app.sent)
    check("фразы НЕ начались раньше разбора", not app.started, app.started)
    check("переход запланирован", app._phrases_after_answer is True)
    check("в промпт уйдёт признак «ответ последний»",
          app._scene_answer_in is True, app._scene_answer_in)


def test_resume_after_analysis():
    print("\n[3] Разбор пришёл -> фразы начинаются")
    session = FakeSession()
    app = make_app(session)
    App._send_to_teacher(app, "the last letter of anna's name is a")
    app._wait_for_speech = lambda action: action()
    app._resume_phrases_after_scene = types.MethodType(
        App._resume_phrases_after_scene, app)
    still_waiting = App._resume_phrases_after_scene(app)
    check("разбор без зачёта -> ещё ждём", still_waiting is False)
    check("фразы не начались", not app.started, app.started)

    session.tasks_done = 3          # Аналитик засчитал последний ответ
    ok = App._resume_phrases_after_scene(app)
    check("зачёт есть -> фразы начались", ok is True and app.started,
          (ok, app.started))
    check("флаг снят", app._phrases_after_answer is False)
    check("признак ответа снят", app._scene_answer_in is False)
    again = App._resume_phrases_after_scene(app)
    check("дважды не переходит", again is False)


def test_prompt_no_question():
    print("\n[4] Промпт: «ответ последний, вопроса не задавай»")
    lesson = {"ask": ["A?", "B?", "C?"], "ask_done": 3,
              "scene": [{"who": "Tom", "en": "Hello!"}],
              "scene_answer_in": True}
    text = prompt_builder._scene_block(lesson)
    check("модели сказано про последний ответ",
          "LAST situation question" in text, text[-260:])
    check("запрет спрашивать", "do NOT ask any question" in text,
          text[-260:])
    plain = prompt_builder._scene_block(
        {"ask": ["A?", "B?", "C?"], "ask_done": 1,
         "scene": [{"who": "Tom", "en": "Hello!"}]})
    check("без признака поведение прежнее",
          "ASK THIS NOW" in plain and "LAST situation question" not in plain,
          plain[-200:])


def test_other_questions_unaffected():
    print("\n[5] Обычный (не последний) вопрос сцены идёт как раньше")
    session = FakeSession(done=1)
    app = make_app(session, asked=[2])
    # остались ещё вопросы: как настоящий _start_material_translate, говорим «нет»
    app._start_material_translate = lambda s: False
    App._send_to_teacher(app, "tom")
    check("переход на фразы не запланирован",
          getattr(app, "_phrases_after_answer", False) is False)
    check("в промпт признак не ушёл",
          getattr(app, "_scene_answer_in", False) is False)
    check("реплика ушла модели", app.sent, app.sent)


def main():
    print("=" * 62)
    print("Б1-38: ПОСЛЕДНИЙ ВОПРОС СЦЕНЫ НЕ СЪЕДАЕТСЯ")
    print("=" * 62)
    test_pending()
    test_send_keeps_answer()
    test_resume_after_analysis()
    test_prompt_no_question()
    test_other_questions_unaffected()
    print("\n" + "=" * 62)
    if FAILED:
        print("\u274c ПРОВАЛЕНО: %d" % len(FAILED))
        for name in FAILED:
            print("   - " + name)
        return 1
    print("\u2705 ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
