# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_LISTENING_NO_TRANSLATE.PY — в аудировании переводчика НЕТ (§106)
# =========================================================
#   python tests\test_listening_no_translate.py
#
# Решение ученика 02.12.2026: «Убери перевод в 1.5. Функция переводчика
# должна отключаться, чтобы можно было ввести текст на русском или
# английском. Такое правило должно работать везде, где есть такое задание
# на прослушивание и пересказ».
#
# Проверяем:
#   1) урок-аудирование: переводчик выключен на ВЕСЬ урок (и до зачёта,
#      и после него);
#   2) урок-перевод фраз — переводчик РАБОТАЕТ (правило не про него);
#   3) обычный урок (speaking/chat) — работает, как раньше;
#   4) урок закрыт — работает;
#   5) в аудировании разрешён и голос, и ТЕКСТ;
#   6) поле ввода не предлагает «💡 Перевести», когда переводчика нет.
# =========================================================

import json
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

import lesson as lesson_mod                             # noqa: E402
from ui.app import EnglishTeacherApp as App             # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


# §186 (17.12.2026): id «1.5» больше НЕ урок-аудирование. После §158 урок 1.5
# переехал в ОСНОВЫ («I have a cat»), да ещё и попал в уроки перевода фраз
# (translate_task) — перевод в нём законный, и проверка «перевода нет» падала
# на 1.5 при живом коде. Настоящие уроки-аудирования (рассказ + listen_steps):
# 1.11, 2.4, 3.5, 4.4, 5.5, 6.4, 7.5, 8.4, 9.5. Берём 1.11.
LISTEN_ID = "1.11"
with open(os.path.join(ROOT, "data", "lessons_a0.json"), encoding="utf-8") as fh:
    STORY = list(json.load(fh)["lessons"][LISTEN_ID]["story"])


class FakeSession(object):
    def __init__(self, lesson_id=LISTEN_ID, lesson_type="listening",
                 tasks_done=0, active=True, has_tasks=True):
        self.lesson_id = lesson_id
        self.lesson_type = lesson_type
        self.tasks_done = tasks_done
        self.tasks_marked = 0
        self.is_active = active
        self.has_tasks = has_tasks


def make_app(session, story=True):
    app = types.SimpleNamespace()
    app._lesson_payload = {"story": list(STORY)} if story else {}
    app.lesson = types.SimpleNamespace(current=lambda: session)
    for name in ("_translation_off", "_retell_answer_allowed",
                 "_wants_translation"):
        setattr(app, name, types.MethodType(getattr(App, name), app))
    return app


RU = "дверь открыта, том говорит привет анна"
EN = "the door is open tom says hello anna"

print("=== [1] аудирование: переводчика нет на ВЕСЬ урок ===")
app = make_app(FakeSession())
check("урок идёт, задание не сдано — перевод выключен",
      app._translation_off() is True)
check("русский текст не уходит в переводчик",
      app._wants_translation(RU) is False)
check("английский текст тоже не считается переводом",
      app._wants_translation(EN) is False)

app = make_app(FakeSession(tasks_done=1))
check("пересказ УЖЕ сдан — перевод всё равно выключен",
      app._translation_off() is True)
check("русский текст и после зачёта — ответ",
      app._wants_translation(RU) is False)

app = make_app(FakeSession(lesson_id="9.9", lesson_type="listening"))
check("другой урок-аудирование — то же правило",
      app._translation_off() is True)

print("=== [2] урок-перевод фраз: правило НЕ применяется ===")
app = make_app(FakeSession(lesson_id="1.3", lesson_type="speaking"), story=False)
check("обычный урок — переводчик работает", app._translation_off() is False)
check("русская фраза идёт в переводчик", app._wants_translation(RU) is True)

app = make_app(FakeSession(lesson_id=LISTEN_ID, lesson_type="listening"),
                story=False)
check("listening без рассказа — правило по типу всё равно работает",
      app._translation_off() is True)

print("=== [3] урок закрыт — переводчик снова обычный ===")
app = make_app(FakeSession(active=False))
check("урок закрыт — перевода не касается", app._translation_off() is False)
check("русская фраза снова просит перевод",
      app._wants_translation(RU) is True)

app = make_app(FakeSession(has_tasks=False))
check("аудирование без заданий — правило по типу работает",
      app._translation_off() is True)

print("=== [4] в аудировании разрешён и голос, и текст ===")
inputs = lesson_mod.allowed_inputs("listening")
check("голос разрешён", "voice" in inputs, inputs)
check("ТЕКСТ разрешён", "text" in inputs, inputs)
check("needs_text слушает текстовый ввод", lesson_mod.needs_text("listening") is True)
check("микрофон по-прежнему нужен",
      lesson_mod.needs_microphone("listening") is True)
check("экзамен по-прежнему только голосом",
      lesson_mod.allowed_inputs("check") == {"voice"},
      lesson_mod.allowed_inputs("check"))
check("подсказка урока не обещает перевод",
      "перевод" not in lesson_mod.locked_hint("listening").lower(),
      lesson_mod.locked_hint("listening"))
check("подсказка говорит про пересказ текстом",
      "перескаж" in lesson_mod.locked_hint("listening").lower(),
      lesson_mod.locked_hint("listening"))

print("=== [5] поле ввода: кнопка не зовёт «Перевести» ===")
from ui.widgets import input_bar as ib                 # noqa: E402

check("у поля есть выключатель перевода",
      hasattr(ib.InputBar, "set_translate_enabled"))
check("подсказка без перевода существует",
      "перескаж" in ib.NO_TRANSLATE_PLACEHOLDER.lower(),
      ib.NO_TRANSLATE_PLACEHOLDER)
check("обычная подсказка про перевод на месте",
      "перевод" in ib.PLACEHOLDER.lower(), ib.PLACEHOLDER)

print()
if FAILED:
    print("\u274c ПРОВАЛОВ: %d" % len(FAILED))
    for name in FAILED:
        print("   - " + name)
    sys.exit(1)
print("\u2705 Все проверки зелёные")
