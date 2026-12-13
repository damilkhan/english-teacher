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
    # 🔴 §167 (13.12.2026): урок «At the door» после перенумерации §158 —
    # это 1.11, а не 1.5 (в 1.5 теперь урок-основа «I have a cat»). Тест
    # искал рассказ про дверь в чужом уроке и падал ещё до правок §167.
    return list(data["lessons"]["1.11"]["story"])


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
    app._story_words = App._story_words
    # §167 (13.12.2026): пересказ судится ФРАЗОЙ, а не числом слов —
    # заглушка обязана иметь новые методы (грабля «SimpleNamespace»).
    app._retold_in_phrase = App._retold_in_phrase   # classmethod: уже привязан
    app._story_retell_hint = lambda *a, **k: None              # classmethod
    app.teacher_name = "Verbot"
    app.messages = []
    app.said = []
    app.add_message = lambda who, text: app.messages.append(text)
    app._say = lambda text, **kw: app.said.append(text)
    app._story_tries = 0
    app._story_hint_shown = False
    for name in ("_translation_off", "_retell_answer_allowed",
                 "_wants_translation", "_credit_story_retelling",
                 "_story_retell_hint"):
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
check("пересказ сдан — переводчик ВСЁ РАВНО выключен (§106)",
      app._wants_translation(REAL_RU) is False)

app = make_app(story=False)
check("у урока нет рассказа — переводчик работает",
      app._wants_translation(REAL_RU) is True)

app = make_app(active=False)
check("урок закрыт — переводчик работает",
      app._wants_translation(REAL_RU) is True)

app = make_app(has_tasks=False)
check("урок без заданий — переводчик всё равно выключен (§106: по ТИПУ)",
      app._wants_translation(REAL_RU) is False)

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

print("=== [7] ответ НЕ ПО ТЕМЕ — зачёта нет, урок не закрывается ===")
OFF_TOPIC = [
    "я не помню рассказ",
    "сегодня хорошая погода",
    "я хочу пиццу",
    "давай поговорим о другом",
    "у меня есть кот и собака",
    "я люблю футбол и музыку",
    "что ты сказал?",
    "не знаю",
    "i like pizza and football",
    "я часто хожу в спортзал",
    "моя машина сломалась вчера вечером",
]
for phrase in OFF_TOPIC:
    app = make_app()
    ok = app._credit_story_retelling(phrase)
    check("не по теме не засчитано: %s" % phrase, ok is False, ok)
    check("зачёт не выдан (%s)" % phrase[:24], not app.credited, app.credited)

app = make_app()
for phrase in OFF_TOPIC:
    app._credit_story_retelling(phrase)
check("десять левых ответов подряд — урока не закрыли",
      not app.credited and app._story_retold is False)

print("=== [8] подсказка: не по теме второй раз — объясняем, о чём говорить ===")
app = make_app()
app._credit_story_retelling("я не помню рассказ")
check("с первой попытки подсказки нет", app.messages == [], app.messages)
app._credit_story_retelling("ну не знаю")
check("со второй — подсказка в чате", len(app.messages) == 1, app.messages)
check("подсказка по-русски", "Перескажи" in (app.messages[0] if app.messages else ""),
      app.messages)
check("вопрос голосом, а не молчание",
      app.said and app.said[-1].endswith("?"), app.said)
app._credit_story_retelling("всё равно не помню")
check("подсказка НЕ повторяется каждый раз", len(app.messages) == 1,
      app.messages)

print("=== [9] после подсказки верный пересказ всё равно засчитывается ===")
app = make_app()
app._credit_story_retelling("я не помню")
app._credit_story_retelling("не знаю")
ok = app._credit_story_retelling(REAL_RU)
check("третья попытка — верная, зачёт", ok is True, ok)
check("урок закрыт по пересказу", app._story_retold is True)

print()
if FAILED:
    print("\u274c ПРОВАЛОВ: %d" % len(FAILED))
    for name in FAILED:
        print("   - " + name)
    sys.exit(1)
print("\u2705 Все проверки зелёные")
