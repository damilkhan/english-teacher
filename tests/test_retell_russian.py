# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_RETELL_RUSSIAN.PY — пересказ ПО-РУССКИ (§104)
# =========================================================
#   python tests\test_retell_russian.py
#
# Живой урок 1.5 (02.12.2026). Ученик начал пересказывать рассказ
# по-русски — так разрешено (§102: «по-английски или по-русски»). Что
# случилось:
#   1) русская реплика ушла в ПЕРЕВОДЧИК вместо урока (в логе нет ни
#      «🎧 Пересказ», ни ответа учителя);
#   2) перевод вышел неверным: «том» (Tom) стал «book» — том книжный;
#   3) зачёт пересказа сравнивал ученика с АНГЛИЙСКИМИ словами рассказа,
#      поэтому русский пересказ не мог засчитаться НИКОГДА.
#
# Проверяем:
#   1) в уроке-пересказе русская речь НЕ уходит в переводчик;
#   2) вне урока и после зачёта — уходит, как раньше;
#   3) русский пересказ засчитывается (на реальной фразе из лога);
#   4) русский ВОПРОС про рассказ зачётом не считается;
#   5) английский пересказ продолжает работать.
# Без Tk: методы зовём на заглушке.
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

import story_ru                                        # noqa: E402
from ui.app import EnglishTeacherApp as App            # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def load_story():
    path = os.path.join(ROOT, "data", "lessons_a0.json")
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return list(data["lessons"]["1.5"]["story"])


STORY = load_story()

# РЕАЛЬНАЯ реплика ученика из logs/app.log (02.12.2026, урок 1.5)
REAL_RU = ("дверь была открыта в дверях стоял том. том сказал, привет ани, "
           "ана ответила ему, привет. они спросили друг от друга, как дела? "
           "ана сказала ему, чтобы он зашел.")


class FakeSession(object):
    def __init__(self, tasks_done=0, has_tasks=True, active=True):
        self.is_active = active
        self.has_tasks = has_tasks
        self.tasks_done = tasks_done
        self.tasks_marked = 0


def make_app(tasks_done=0, story=True, active=True, has_tasks=True):
    app = types.SimpleNamespace()
    app._lesson_payload = {"story": list(STORY)} if story else {}
    app._story_heard = set()
    app._story_retold = False
    app._story_plays = 0
    app.credited = []
    session = FakeSession(tasks_done=tasks_done, has_tasks=has_tasks,
                          active=active)
    app.lesson = types.SimpleNamespace(current=lambda: session)
    app._credit_task = lambda *_a, **_k: (app.credited.append(1), True)[1]
    app._story_words = App._story_words              # classmethod
    for name in ("_retell_answer_allowed", "_wants_translation",
                 "_credit_story_retelling"):
        setattr(app, name, types.MethodType(getattr(App, name), app))
    return app


print("=== [1] словарь story_ru ===")
check("русский текст узнаётся", story_ru.has_cyrillic(REAL_RU))
check("английский — нет", not story_ru.has_cyrillic("tom said hello"))
named = story_ru.matched(REAL_RU)
check("из реального пересказа узнаны Tom, Anna, door, hello",
      {"tom", "anna", "door", "hello"} <= named, sorted(named))
check("пустая болтовня ничего не даёт",
      not story_ru.matched("ну не знаю, вроде бы что-то было"))

print("=== [2] в уроке-пересказе русская речь = ОТВЕТ ===")
app = make_app()
check("пересказ ещё не сдан — ответ разрешён", app._retell_answer_allowed())
check("переводчик не включается", app._wants_translation(REAL_RU) is False)

app = make_app(tasks_done=1)
check("пересказ сдан — переводчик снова работает",
      app._wants_translation(REAL_RU) is True)

app = make_app(story=False)
check("у урока нет рассказа — переводчик работает",
      app._wants_translation(REAL_RU) is True)

app = make_app(active=False)
check("урок закрыт — переводчик работает",
      app._wants_translation(REAL_RU) is True)

app = make_app(has_tasks=False)
check("урок без заданий — переводчик работает",
      app._wants_translation(REAL_RU) is True)

print("=== [3] русский пересказ ЗАСЧИТЫВАЕТСЯ ===")
app = make_app()
ok = app._credit_story_retelling(REAL_RU)
check("реальная фраза из лога засчитана", ok is True, ok)
check("зачёт выдан один раз", len(app.credited) == 1, app.credited)
check("слова пересказа накопились", len(app._story_heard) >= 4,
      sorted(app._story_heard))

print("=== [4] русский ВОПРОС про рассказ — не пересказ ===")
app = make_app()
ok = app._credit_story_retelling("что за рассказ?")
check("вопрос не засчитан", ok is False, ok)
check("зачёт не выдан", not app.credited, app.credited)

app = make_app()
ok = app._credit_story_retelling("а что там было?")
check("второй вопрос тоже не засчитан", ok is False)

print("=== [5] английский пересказ работает как раньше ===")
app = make_app()
ok = app._credit_story_retelling("it is morning anna is at home the door opens")
check("английский пересказ засчитан", ok is True, ok)

app = make_app()
app._story_heard = set()
ok = app._credit_story_retelling("hello")
check("одно слово мало", ok is False, ok)

print("=== [6] накопление: русский + английский вместе ===")
app = make_app()
first = app._credit_story_retelling("там была дверь и том")
second = app._credit_story_retelling("anna said hello")
check("первая реплика ещё не зачёт", first is False, first)
check("вторая добирает до нужного", second is True, second)

print()
if FAILED:
    print("\u274c ПРОВАЛОВ: %d" % len(FAILED))
    for name in FAILED:
        print("   - " + name)
    sys.exit(1)
print("\u2705 Все проверки зелёные")
