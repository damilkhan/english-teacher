# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_SPEECH_ORDER.PY — ПОРЯДОК РЕПЛИК БОТА (§105)
# =========================================================
#   python tests\test_speech_order.py
#
# Правило ученика 02.12.2026: «если появляется следующее задание в уроке,
# то бот должен завершить все свои реплики до конца, и только потом стартует
# новое задание; реплики, касающиеся следующего задания, должны относиться
# к нему».
#
# Что было не так: каждая реплика уходила в свой поток, а tts.speak() в
# начале ГЛУШИТ предыдущую. Плюс `_say_after_current` ждал «пока доиграет»,
# и за это время приезжало объявление следующего задания → похвала за
# прошлое звучала ПОСЛЕ него.
#
# Проверяем:
#   1) реплики звучат строго в том порядке, в котором их поставили;
#   2) начатая реплика НЕ обрывается следующей;
#   3) _say_after_current больше не откладывает (порядок даёт очередь);
#   4) ученик взял слово → очередь сброшена, несказанное не звучит;
#   5) _speech_busy честно снимается, когда очередь пуста.
# =========================================================

import os
import queue
import sys
import threading
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import tts                                                # noqa: E402
from ui import app as app_module                           # noqa: E402
from ui.app import EnglishTeacherApp as App                # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


class Recorder(object):
    """Подмена tts.speak: запоминает, что и когда зазвучало."""

    def __init__(self, delay=0.01):
        self.spoken = []
        self.stopped = 0
        self.delay = delay
        self.lock = threading.Lock()

    def speak(self, text, **kwargs):
        with self.lock:
            self.spoken.append(text)
        time.sleep(self.delay)
        return True

    def stop(self):
        with self.lock:
            self.stopped += 1


def make_app(delay=0.01):
    """Заглушка приложения с НАСТОЯЩЕЙ очередью и настоящим рабочим потоком."""
    app = types.SimpleNamespace()
    app.current_user = {"name": "Damil", "name_latin": "Damil"}
    app._speech_q = queue.Queue()
    app._speech_busy = False
    app._dispatch = lambda fn: fn()
    app._notify_no_voice = lambda: None
    app._clear_no_voice = lambda: None
    app.enqueued_marks = []

    def _enable_replay(mark):
        app.enqueued_marks.append(mark)

    app.chat_view = types.SimpleNamespace(enable_replay=_enable_replay)
    for name in ("_say", "_speak_item", "_speech_flush",
                 "_say_after_current"):
        setattr(app, name, types.MethodType(getattr(App, name), app))
    app._speech_worker = types.MethodType(App._speech_worker, app)
    rec = Recorder(delay=delay)
    app_module.tts.speak = rec.speak
    app_module.tts.stop = rec.stop
    threading.Thread(target=app._speech_worker, daemon=True).start()
    return app, rec


def wait_empty(app, seconds=5.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if app._speech_q.empty() and not app._speech_busy:
            return True
        time.sleep(0.01)
    return False


print("=== [1] порядок: похвала, потом объявление следующего задания ===")
app, rec = make_app(delay=0.03)
app._say("Great job! Task one is done.")
app._say("Now, task two: tell me about your morning.")
ok = wait_empty(app)
check("очередь разошлась", ok)
check("сказано ровно две реплики", len(rec.spoken) == 2, rec.spoken)
check("первая — похвала за прошлое задание",
      rec.spoken and rec.spoken[0].startswith("Great job"), rec.spoken)
check("вторая — объявление следующего",
      len(rec.spoken) > 1 and rec.spoken[1].startswith("Now, task two"),
      rec.spoken)
check("ни одна реплика не заглушена (нет tts.stop)",
      rec.stopped == 0, rec.stopped)

print("=== [2] длинная реплика НЕ обрывается следующей ===")
app, rec = make_app(delay=0.08)
app._say("This is a long line that must be finished completely.")
app._say("Short next task.")
wait_empty(app)
check("обе реплики сказаны", len(rec.spoken) == 2, rec.spoken)
check("порядок сохранён",
      rec.spoken[0].startswith("This is a long") and
      rec.spoken[1].startswith("Short next"), rec.spoken)
check("глушения не было", rec.stopped == 0, rec.stopped)

print("=== [3] _say_after_current ставит в очередь, а не откладывает ===")
app, rec = make_app(delay=0.02)
app._say("Teacher reply")
app._say_after_current("Say it once more, please.", mark="msg_7")
check("в очереди два элемента", app._speech_q.qsize() == 2,
      app._speech_q.qsize())
wait_empty(app)
check("вторая реплика — просьба повторить",
      len(rec.spoken) > 1 and "Say it once more" in rec.spoken[1], rec.spoken)
check("значок 🔊 получила отложенная реплика",
      "msg_7" in app.enqueued_marks, app.enqueued_marks)

print("=== [4] ученик взял слово — очередь сброшена ===")
app, rec = make_app(delay=0.15)
app._say("First line, still playing.")
app._say("Second line, never should be heard.")
app._say("Third line, never should be heard.")
app._speech_flush("начал запись")
check("очередь пуста", app._speech_q.empty(), app._speech_q.qsize())
check("текущая речь заглушена", rec.stopped >= 1, rec.stopped)
wait_empty(app)
check("несказанное не прозвучало",
      not any(t.startswith(("Second", "Third")) for t in rec.spoken), rec.spoken)

print("=== [5] _speech_busy снимается, когда очередь пуста ===")
app, rec = make_app(delay=0.01)
app._say("One.")
check("пока озвучка идёт — флаг поднят", app._speech_busy is True)
wait_empty(app)
check("очередь разошлась — флаг снят", app._speech_busy is False)

print("=== [6] пустая реплика не занимает очередь ===")
app, rec = make_app(delay=0.01)
app._say("")
check("очередь не тронута", app._speech_q.empty(), app._speech_q.qsize())
called = []
app._say("", on_done=lambda: called.append(1))
check("on_done пустой реплики вызван сразу", called == [1], called)

print()
if FAILED:
    print("\u274c ПРОВАЛОВ: %d" % len(FAILED))
    for name in FAILED:
        print("   - " + name)
    sys.exit(1)
print("\u2705 Все проверки зелёные")
