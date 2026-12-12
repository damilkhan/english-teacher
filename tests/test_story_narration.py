# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_STORY_NARRATION.PY — рассказ говорим САМИ (§100)
# =========================================================
#   python tests\test_story_narration.py
#
# Живой урок 1.5 (01.12.2026): модель объявила «I will tell you a short
# story» — и замолчала. Ученик выпытывал рассказ вопросами («what is the
# story?», «where is your story?»). Правило ученика: сказал «сейчас
# расскажу» — рассказывай сразу.
#
# Проверяем:
#   1) рассказ говорится из материала, сразу и с просьбой пересказа;
#   2) второй раз НЕ говорится (иначе сказка повторится на каждый ответ);
#   3) модель рассказала сама — свой текст не добавляем;
#   4) у урока нет рассказа — тишина;
#   5) _on_response склеивает объявление модели и рассказ.
# Без Tk: метод зовём на заглушке.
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

from ui.app import EnglishTeacherApp as App            # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


STORY = ["It is morning. Anna is at home.",
         "The door opens. Tom is at the door.",
         "Tom says: Hello, Anna! How are you?"]


def make_app(story=STORY):
    app = types.SimpleNamespace()
    app.teacher_name = "Verbot"
    app.messages = []
    app.add_message = lambda who, text: app.messages.append(text)
    app._lesson_payload = {"story": list(story)} if story is not None else {}
    app._story_narrated = False
    # §160: код с 07.12 спрашивает «это урок-рассказ?» через self.lesson
    # (в уроке-рассказе пересказа нет). Заглушка — урока нет вовсе.
    app.lesson = types.SimpleNamespace(current=lambda: None)
    app._story_lines = types.MethodType(App._story_lines, app)   # §103
    app._story_narration = types.MethodType(App._story_narration, app)
    return app


def test_says_story():
    print("\n[1] Рассказ говорим сами, сразу")
    app = make_app()
    text = app._story_narration("Today we will practice listening.")
    check("рассказ добавлен", bool(text), text)
    check("все три фразы на месте",
          all(line in text for line in STORY), text)
    check("есть просьба пересказать",
          "tell me this story back" in text.lower(), text)
    check("в чате подсказка про пересказ",
          bool(app.messages) and "расскажи" in app.messages[0].lower(),
          app.messages)


def test_once():
    print("\n[2] Второй раз не повторяем")
    app = make_app()
    first = app._story_narration("Listen.")
    second = app._story_narration("Good. Now tell me.")
    check("первый раз сказали", bool(first))
    check("второй раз молчим", second == "", second)


def test_model_told_itself():
    print("\n[3] Модель рассказала сама — не дублируем")
    app = make_app()
    said = ("Listen. It is morning. Anna is at home. "
            "The door opens. Tom is at the door.")
    check("свой рассказ не добавляем", app._story_narration(said) == "")
    check("флаг всё равно поднят", app._story_narrated is True)


def test_no_story():
    print("\n[4] Урока с рассказом нет — тишина")
    app = make_app(story=None)
    check("пусто", app._story_narration("Hello!") == "")
    check("в чат ничего не писали", not app.messages, app.messages)
    app2 = make_app(story=[])
    check("пустой список — тоже пусто", app2._story_narration("Hello!") == "")


class Stub(object):
    """Заглушка приложения для проверки склейки в _on_response."""

    def __init__(self, story):
        self.teacher_name = "Verbot"
        self.messages = []
        self.spoken = []
        self.add_message = lambda who, text: self.messages.append(text)
        self._lesson_payload = {"story": list(story)} if story else {}
        self._story_narrated = False
        self._reply_in_flight = False
        self._deferred_finish = None
        self._exam = None
        self.lesson = types.SimpleNamespace(
            current=lambda: types.SimpleNamespace(is_active=False))
        self._exam_session = lambda: None
        # §160: материал урока (в уроке-рассказе пересказа нет)
        self._material_of = lambda lid: None
        self._mood_plan = None
        self._jane_mark = None
        self._story_context = bool(story)
        self._mood_speech = lambda: {}
        self._start_mood_play = lambda text: None
        self.visualizer = types.SimpleNamespace(reset=lambda: None)
        self._say = lambda text, **kw: self.spoken.append(text)
        self._dispatch = lambda fn: fn()
        self._finish_speech = lambda *a, **k: None


def test_hook():
    print("\n[5] _on_response: объявление модели + рассказ → один голос")
    app = Stub(STORY)
    for name in ("_story_lines", "_story_narration", "_on_response"):
        setattr(app, name, types.MethodType(getattr(App, name), app))
    app._on_response("", "Today we will practice listening.")
    spoken = app.spoken[0] if app.spoken else ""
    check("объявление на месте",
          "practice listening" in spoken, spoken)
    check("рассказ сразу после объявления",
          all(line in spoken for line in STORY), spoken)
    check("пересказ попросили", "tell me this story back" in spoken.lower(), spoken)


def main():
    print("=" * 60)
    print("РАССКАЗ УРОКА-АУДИРОВАНИЯ (§100)")
    print("=" * 60)
    test_says_story()
    test_once()
    test_model_told_itself()
    test_no_story()
    test_hook()
    print("\n" + "=" * 60)
    if FAILED:
        print("ПРОВАЛЕНО: %d" % len(FAILED))
        for name in FAILED:
            print("  - " + name)
        return 1
    print("ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
