# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_DISPATCH.PY — чат-диспетчер (05.12.2026)
# =========================================================
#   python tests\test_dispatch.py      (БЕЗ окна: логика на заглушках)
#
# Решение ученика 05.12.2026: «чат — интерактивный диспетчер: понимает
# "давай начнём учиться", вопросы о прогрессе, вопросы про английский, не по
# теме — предлагает Свободное общение».
#
# Проверяем, что диспетчер:
#   1) «давай начнём учиться» → сводка (что делали / слабые места) +
#      объявление урока + ПАУЗА и кнопка, урок НЕ стартует сразу;
#   2) конец паузы (или «Начать сейчас») → урок действительно начинается;
#   3) «Позже» → урок не начат, таймер снят;
#   4) «что у меня по прогрессу» → статистика, урок не начат;
#   5) «как сказать …» → ответ справочником (ушло в модель), урок не начат;
#   6) «давай просто поговорим» → режим free;
#   7) обычная реплика («good morning») → диспетчер не вмешивается;
#   8) с диспетчером автозапуск «с любой реплики» выключен.
#
# Живые профиль и базу НЕ трогаем: gaps/profile_store заменены заглушками.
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

import config                                                  # noqa: E402
import intent_router                                           # noqa: E402
import ui.app as ui_app                                        # noqa: E402
from ui.app import EnglishTeacherApp                           # noqa: E402

# 🔴 Живые профиль и база в этом тесте НЕ читаются: подменяем источники.
# Иначе «слабые правила» и «слов в словаре» приходили бы из настоящей базы,
# и тест зависел бы от того, что ученик успел наделать.
ui_app.gaps = types.SimpleNamespace(aggregate=lambda user_id=None: [
    {"rule": "word_choice", "label": "не то слово", "count": 49, "is_gap": True},
    {"rule": "other", "label": "прочее", "count": 99, "is_gap": False},
])
ui_app.profile_store = types.SimpleNamespace(
    vocabulary_cards=lambda user_id=None: [{}] * 124)

FAILED = []

BOUND = ("_route_request", "_dispatch_learn", "_dispatch_recap", "_dispatch_weak_rules",
         "_dispatch_start_now", "_dispatch_cancel", "_dispatch_progress",
         "_dispatch_free", "_dispatch_ask", "_maybe_start_auto_lesson")


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


class FakeWindow(object):
    """after/after_cancel без Tk: таймер запоминается, но не срабатывает сам."""

    def __init__(self):
        self.jobs = {}
        self.next_id = 1
        self.cancelled = []

    def after(self, ms, callback=None):
        job = self.next_id
        self.next_id += 1
        self.jobs[job] = (ms, callback)
        return job

    def after_cancel(self, job):
        self.cancelled.append(job)
        self.jobs.pop(job, None)

    def fire(self, job):
        _ms, callback = self.jobs.pop(job)
        return callback()


class FakeProgressMap(object):
    def __init__(self, nxt="1.6"):
        self.nxt = nxt
        self._lesson_order = ["1.1"] * 833

    def next_lesson(self, profile=None):
        return self.nxt


class FakeChat(object):
    def __init__(self):
        self.mode = "lesson"

    def set_mode(self, mode):
        self.mode = mode


def build(nxt="1.6", completed=("1.1", "1.2", "1.3", "1.4", "1.5")):
    app = object.__new__(EnglishTeacherApp)
    for name in BOUND:
        setattr(app, name, types.MethodType(getattr(EnglishTeacherApp, name), app))
    app.window = FakeWindow()
    app.messages = []
    app.sent = []
    app.started = []
    app.quick_rows = []
    app.mode = "lesson"
    app.chat = FakeChat()
    app.lesson = types.SimpleNamespace(is_active=False)
    app.profile_ready = True
    app.current_user = {"id": 1, "name": "Тест"}
    app.progress_map = FakeProgressMap(nxt)
    app._auto_lesson_armed = True
    app._auto_lesson_used = False
    app._dispatch_job = None
    app._dispatch_lesson = ""
    app._free_line = ""
    app._test_tail_flag = lambda: False

    profile = {"completed_lessons": list(completed)}
    app._active_profile = lambda: profile
    app._lesson_data = lambda lid, point_id=None: (
        {"id": lid, "code": lid, "title": "Words: Learn", "type": "words"}
        if lid == "1.6" else
        {"id": lid, "code": lid, "title": "Урок %s" % lid, "type": "speaking"})
    app.add_message = lambda sender, text, **k: app.messages.append((sender, str(text)))
    app._hide_quick = lambda: None
    app._quick_set = lambda buttons: app.quick_rows.append(list(buttons)) or True
    app._quick_reset = lambda: None
    app.start_lesson = lambda lid, **k: app.started.append(lid) or True
    app._send_to_teacher = lambda text: app.sent.append(text)
    return app


def texts(app):
    return "\n".join(text for _sender, text in app.messages)


def test_learn():
    print("\n[1] «давай начнём учиться» — сводка, объявление, пауза")
    app = build()
    ok = app._route_request("давай начнём учиться", "Вы")
    body = texts(app)
    check("реплику взял диспетчер", ok is True, ok)
    check("урок НЕ начался сразу", not app.started, app.started)
    check("сказано, что делали в прошлый раз", "В прошлый раз" in body, body)
    check("пройдено уроков посчитано", "Всего пройдено уроков: 5" in body, body)
    check("объявлен следующий урок", "Начинаем Урок 1.6" in body, body)
    # 05.12.2026: строку про таймер убрали (ученик: «это тупо») —
    check("в чате НЕТ объявления таймера", "Стартую через" not in body, body)
    check("поставлен таймер", len(app.window.jobs) == 1, app.window.jobs)
    check("показана кнопка «Начать сейчас»",
          any("Начать сейчас" in str(b) for b in app.quick_rows), app.quick_rows)
    check("урок ждёт в очереди", app._dispatch_lesson == "1.6", app._dispatch_lesson)

    print("\n[2] Пауза закончилась — урок начинается")
    job = list(app.window.jobs)[0]
    app.window.fire(job)
    check("урок начат", app.started == ["1.6"], app.started)
    check("таймер снят", app._dispatch_job is None, app._dispatch_job)


def test_start_now():
    print("\n[3] «Начать сейчас» не ждёт паузы; «Позже» урок не начинает")
    app = build()
    app._route_request("давай заниматься", "Вы")
    app._dispatch_start_now()
    check("урок начат кнопкой", app.started == ["1.6"], app.started)

    app2 = build()
    app2._route_request("начнём урок", "Вы")
    app2._dispatch_cancel()
    check("«Позже» урок не начал", not app2.started, app2.started)
    check("таймер снят", not app2.window.jobs, app2.window.jobs)
    check("обещано, как вернуться",
          "давай начнём" in texts(app2), texts(app2))


def test_progress():
    print("\n[4] «что у меня по прогрессу» — статистика, урок не начат")
    app = build()
    ok = app._route_request("что у меня по прогрессу", "Вы")
    body = texts(app)
    check("реплику взял диспетчер", ok is True, ok)
    check("урок не начат", not app.started, app.started)
    check("пройдено уроков", "Пройдено уроков: 5 из 833" in body, body)
    check("последний урок назван", "Последний:" in body and "1.5" in body, body)
    check("подсказан следующий шаг", "давай начнём" in body, body)


def test_ask():
    print("\n[5] «как сказать привет» — справочник, урок не начат")
    app = build()
    ok = app._route_request("как сказать привет по-английски", "Вы")
    check("реплику взял диспетчер", ok is True, ok)
    check("реплика ушла в модель", app.sent == ["как сказать привет по-английски"],
          app.sent)
    check("урок не начат", not app.started, app.started)
    check("автозапуск погашен", app._auto_lesson_armed is False,
          app._auto_lesson_armed)


def test_free():
    print("\n[6] «давай просто поговорим» — свободное общение")
    app = build()
    ok = app._route_request("давай просто поговорим", "Вы")
    check("реплику взял диспетчер", ok is True, ok)
    check("режим переключён на free", app.chat.mode == "free", app.chat.mode)
    check("урок не начат", not app.started, app.started)
    check("сказано, как вернуться", "продолжим" in texts(app), texts(app))


def test_plain():
    print("\n[7] Обычная реплика — диспетчер не вмешивается")
    for text in ("good morning", "I study English every day", "как дела"):
        app = build()
        ok = app._route_request(text, "Вы")
        check("«%s» — не наша" % text, ok is False, ok)
        check("«%s» — в чат ничего не писали" % text, not app.messages, app.messages)


def test_no_autostart():
    print("\n[8] С диспетчером автозапуск «с любой реплики» выключен")
    check("DISPATCH_ENABLED включён в config",
          getattr(config, "DISPATCH_ENABLED", False) is True,
          getattr(config, "DISPATCH_ENABLED", None))
    check("пауза старта — 6 с",
          int(getattr(config, "DISPATCH_START_DELAY_MS", 0)) == 6000,
          getattr(config, "DISPATCH_START_DELAY_MS", None))
    app = build()
    app._auto_lesson_armed = True
    ok = app._maybe_start_auto_lesson("good morning", "Вы")
    check("автозапуск вернул False", ok is False, ok)
    check("урок не начат", not app.started, app.started)


def test_names_dont_collide():
    """🔴 Живой сбой 05.12.2026: диспетчер занял имя _dispatch(fn) — мостик
    «фон → главный поток». ВСЕ колбэки из потоков упали (распознавание
    навсегда осталось «готовлю»), приложение выглядело сломанным.
    Проверяем, что имена разные и мостик по-прежнему принимает ОДИН аргумент.
    """
    import inspect
    print("\n[10] Имена методов: мостик потоков не перекрыт")
    bridge = inspect.getfullargspec(EnglishTeacherApp._dispatch).args
    router = inspect.getfullargspec(EnglishTeacherApp._route_request).args
    check("_dispatch — мостик (self, fn)", bridge == ["self", "fn"], bridge)
    check("обработчик реплики — отдельное имя",
          router[:2] == ["self", "text"], router)
    check("это разные методы",
          EnglishTeacherApp._dispatch is not EnglishTeacherApp._route_request)


def test_lesson_that_cannot_run():
    """ПРАВИЛО 06.12.2026: урок без материала не объявляем и не начинаем.

    Живое противоречие: бот писал «словарь ещё не написан, урок пропустил»,
    а полоса внизу висела «Урок 2.5 · Words: Learn · Задание 1/5». Теперь
    проверка стоит ДО создания сессии: такого урока просто не будет.
    """
    print("\n[11] Урок, который провести нечем, не объявляется")
    with open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8") as fh:
        body = fh.read()
    for name in ("_words_items_for", "_lesson_can_run", "_viable_lesson",
                 "_remember_skipped_lessons"):
        check("есть %s" % name, ("def %s(" % name) in body)

    # start_lesson проверяет материал ДО создания сессии
    start = body.find("def start_lesson(")
    begin = body.find("def _begin_lesson(", start)
    part = body[start:begin]
    check("start_lesson зовёт _lesson_can_run", "_lesson_can_run(" in part)
    check("отказ стоит ДО _begin_lesson",
          part.find("_lesson_can_run(") < part.find("_begin_lesson("),
          (part.find("_lesson_can_run("), part.find("_begin_lesson(")))

    # диспетчер объявляет только годный урок
    d0 = body.find("def _dispatch_learn(")
    d1 = body.find("def _dispatch_recap(", d0)
    dpart = body[d0:d1]
    check("диспетчер берёт урок через _viable_lesson",
          "_viable_lesson()" in dpart)
    check("диспетчер не берёт урок напрямую из next_lesson",
          "progress_map.next_lesson" not in dpart)

    # урок слов больше НЕ стартует пустым (материал проверяется до сессии)
    w0 = body.find("def _start_words_lesson(")
    w1 = body.find("def _open_words_lesson_page(", w0)
    wpart = body[w0:w1]
    check("материал берётся из ОДНОЙ функции", "_words_items_for(" in wpart)
    check("нет страшного сообщения «закрыт/пропускаю»",
          "Этот урок ещё закрыт" not in wpart)


def test_router_units():
    print("\n[9] intent_router: порядок решает спорные фразы")
    cases = [
        ("давай повторим слова", intent_router.WORDS),
        ("давай просто поговорим", intent_router.FREE),
        ("как сказать привет", intent_router.ASK_ENGLISH),
        ("что у меня по прогрессу", intent_router.PROGRESS),
        ("давай начнём учиться", intent_router.LEARN),
        ("какая сегодня погода", intent_router.UNKNOWN),
    ]
    for text, want in cases:
        got, _why = intent_router.classify(text)
        check("«%s» → %s" % (text, want), got == want, got)


def main():
    print("=" * 62)
    print("Чат-диспетчер (05.12.2026): логика без окна")
    print("=" * 62)
    test_router_units()
    test_names_dont_collide()
    test_lesson_that_cannot_run()
    test_learn()
    test_start_now()
    test_progress()
    test_ask()
    test_free()
    test_plain()
    test_no_autostart()
    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
