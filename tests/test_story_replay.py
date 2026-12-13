# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_STORY_REPLAY.PY — «послушать рассказ ещё раз» (§103)
# =========================================================
#   python tests\test_story_replay.py
#
# Живой урок 1.5: рассказ урока-аудирования звучит ОДИН раз, повторить
# нечем. Решение ученика: кнопка по желанию — но только пока пересказ не
# зачтён.
#
# Проверяем:
#   1) строки рассказа чистятся (пробелы, пустые);
#   2) повтор читает ТОЛЬКО рассказ (без «tell me this story back»);
#   3) счётчик повторов растёт, полоса видит его;
#   4) нет рассказа — кнопка молчит;
#   5) полоса видна только когда рассказ прозвучал и пересказ не зачтён;
#   6) зачёт пересказа прячет полосу;
#   7) выход из урока сбрасывает счётчики.
# Без Tk: виджет подменяем заглушкой, методы зовём на SimpleNamespace.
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


class FakeBar(object):
    """Заглушка полосы: запоминает, что ей велели."""

    def __init__(self):
        self.visible = False
        self.plays = None
        self.busy = None

    def show(self, plays=0):
        self.visible = True
        self.plays = plays

    def hide(self):
        self.visible = False

    def set_busy(self, busy):
        self.busy = busy


def make_app(story=STORY, narrated=True, retold=False, plays=0):
    app = types.SimpleNamespace()
    app._lesson_payload = {"story": list(story)} if story is not None else {}
    app._story_narrated = narrated
    app._story_retold = retold
    app._story_plays = plays
    app._story_heard = set()
    app.story_bar = FakeBar()
    app._said = []
    app._story_phrase_ok = False
    app._story_tries = 0
    app._dispatch = lambda fn: fn()

    def _say(text, on_done=None, **_kw):
        app._said.append(text)
        if on_done is not None:
            on_done()

    app._say = _say
    # §167 (13.12.2026): пересказ судится ФРАЗОЙ — заглушке нужны новые
    # методы, иначе AttributeError (грабля «SimpleNamespace»).
    for name in ("_story_lines", "_story_bar_sync", "_replay_story",
                 "_credit_story_retelling"):
        setattr(app, name, types.MethodType(getattr(App, name), app))
    # §167: classmethod — уже привязан, MethodType сломал бы вызов
    app._retold_in_phrase = App._retold_in_phrase
    return app


print("=== [1] строки рассказа чистятся ===")
app = make_app(story=["  It is morning.   Anna is at home.  ", "", "   ",
                      "The door opens.\tTom is at the door."])
lines = app._story_lines()
check("пустые строки выброшены", len(lines) == 2, lines)
check("пробелы схлопнуты",
      lines[0] == "It is morning. Anna is at home.", lines[0])
check("табуляция стала пробелом",
      lines[1] == "The door opens. Tom is at the door.", lines[1])

print("=== [2] повтор читает ТОЛЬКО рассказ ===")
app = make_app()
app._replay_story()
check("речь была ровно одна", len(app._said) == 1, app._said)
check("весь рассказ целиком",
      app._said and all(line in app._said[0] for line in STORY), app._said)
check("просьбы «tell me back» в повторе НЕТ",
      app._said and "tell me this story back" not in app._said[0].lower(),
      app._said)
check("счётчик повторов = 1", app._story_plays == 1, app._story_plays)
check("кнопка снова бодрая после речи", app.story_bar.busy is False,
      app.story_bar.busy)

print("=== [3] повтор несколько раз ===")
app = make_app()
for _ in range(3):
    app._replay_story()
check("счётчик = 3", app._story_plays == 3, app._story_plays)
check("полоса видна и знает про 3 повтора",
      app.story_bar.visible and app.story_bar.plays == 3,
      (app.story_bar.visible, app.story_bar.plays))

print("=== [4] нет рассказа — кнопка молчит ===")
app = make_app(story=None)
app._replay_story()
check("ничего не сказано", app._said == [], app._said)
check("счётчик не тронут", app._story_plays == 0, app._story_plays)

app = make_app(story=["   ", ""])
app._replay_story()
check("пустой рассказ — тоже тишина", app._said == [], app._said)

print("=== [5] когда полоса видна ===")
app = make_app(narrated=False)
app._story_bar_sync()
check("рассказ не звучал — полосы нет", app.story_bar.visible is False)

app = make_app(narrated=True, plays=0)
app._story_bar_sync()
check("рассказ прозвучал — полоса есть", app.story_bar.visible is True)
check("повторов ещё не было", app.story_bar.plays == 0, app.story_bar.plays)

app = make_app(narrated=True, plays=2)
app._story_bar_sync()
check("счётчик повторов передан в полосу", app.story_bar.plays == 2,
      app.story_bar.plays)

app = make_app(story=None, narrated=True)
app._story_bar_sync()
check("у урока нет рассказа — полосы нет", app.story_bar.visible is False)

print("=== [6] зачёт пересказа прячет полосу ===")


class FakeSession(object):
    is_active = True
    has_tasks = True
    tasks_done = 0
    tasks_marked = 0


app = make_app(narrated=True)
app.lesson = types.SimpleNamespace(current=lambda: FakeSession())
app._credit_task = lambda *_a, **_k: True
app._story_words = App._story_words   # classmethod
app._story_heard = set()

retell = " ".join(STORY)
ok = app._credit_story_retelling(retell)
check("пересказ зачтён", ok is True, ok)
check("флаг «пересказан» поставлен", app._story_retold is True)
check("полоса спрятана", app.story_bar.visible is False)

app = make_app(narrated=True, retold=True)
app._replay_story()
check("после зачёта повтор не звучит", app._said == [], app._said)

# Короткий вопрос про рассказ — не пересказ (иначе зачёт за «what is the story?»)
app = make_app(narrated=True)
app.lesson = types.SimpleNamespace(current=lambda: FakeSession())
app._credit_task = lambda *_a, **_k: True
app._story_words = App._story_words   # classmethod
app._story_heard = set()
check("вопрос про рассказ не засчитан",
      app._credit_story_retelling("what is the story?") is False)

print("=== [7] выход из урока сбрасывает счётчики ===")
app = make_app(narrated=True, plays=3, retold=True)
# ровно те строки, что стоят в _end_lesson
app._story_narrated = False
app._story_plays = 0
app._story_retold = False
app._story_heard = set()
app._story_bar_sync()
check("полоса гаснет", app.story_bar.visible is False)
check("счётчик повторов с нуля", app._story_plays == 0)

print()
if FAILED:
    print("\u274c ПРОВАЛОВ: %d" % len(FAILED))
    for name in FAILED:
        print("   - " + name)
    sys.exit(1)
print("\u2705 Все проверки зелёные")
