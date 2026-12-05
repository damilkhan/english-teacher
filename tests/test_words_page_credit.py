# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_WORDS_PAGE_CREDIT.PY — страница урока слов ЗАСЧИТЫВАЕТ урок
# =========================================================
#   python tests\test_words_page_credit.py
#
# Живой баг 05.12.2026 (§131): ученик прошёл 1.6 «Words: Learn» на странице
# 20 из 20, а 1.7 остался закрытым. Причина: в списке слов были ДВЕ карточки
# с одной и той же фразой («see you tomorrow!» и «see you tomorrow.»).
# Зачёт второй съедала защита от двойного зачёта (уже_засчитано: «тот же
# текст + та же реплика»), потому что страница НЕ увеличивала счётчик реплик.
# Урок застревал на 19 из 20: не закрывался и не засчитывался.
#
# Проверяем:
#   1) два пункта с ОДНОЙ фразой — оба зачитываются, урок доходит до конца;
#   2) зачёт со страницы считает реплику (register_reply) — иначе баг вернётся;
#   3) обычный набор без повторов тоже зачитывается целиком.
#
# Без микрофона, без модели. Живые профиль и база НЕ трогаются.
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

import customtkinter as ctk                                    # noqa: E402
import config                                                  # noqa: E402
config.STT_SAVE_AUDIO = False
import theme                                                   # noqa: E402
import lesson as lesson_mod                                    # noqa: E402
import profile_store                                           # noqa: E402
import stats_store                                             # noqa: E402

from ui.app import EnglishTeacherApp                           # noqa: E402
from controllers.words_lesson_controller import WordsLessonController  # noqa: E402

PROBLEMS = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  -> %r" % (detail,)))
    if not ok:
        PROBLEMS.append(name)
    return ok


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return fh.read()


def build_app(root):
    """Приложение-заглушка: только то, что нужно уроку слов на странице."""
    calls = {"completed": [], "rounds": 0}
    profile_store.record_lesson_completed = (
        lambda lid, uid=None: calls["completed"].append(lid) or True)
    profile_store.record_analysis = lambda *a, **k: []
    profile_store.bump_vocab_rounds = (
        lambda uid=None: calls.__setitem__("rounds", calls["rounds"] + 1))
    stats_store.drill_ok = lambda *a, **k: {}
    stats_store.drill_fail = lambda *a, **k: {}

    app = object.__new__(EnglishTeacherApp)
    app.window = root
    app.current_theme = "dark"
    app.palette = theme.palette("dark")
    app.current_user = {"id": None, "teacher_name": "Verbot"}
    for name in ("_words_result", "_words_lesson_credit"):
        setattr(app, name,
                types.MethodType(getattr(EnglishTeacherApp, name), app))
    app.calls = calls
    app.messages = []
    app.closed = []
    app._lesson_failed = False
    app.word_pass = 0
    app.add_message = lambda sender, text, **k: app.messages.append(str(text))
    app.lesson_bar = types.SimpleNamespace(set_progress=lambda x: None)
    app._close_lesson_after_credit = lambda: app.closed.append("closed")
    app._active_profile = lambda: {"id": None}
    app._translate_record = lambda *a, **k: None
    return app


class FakeLesson(object):
    def __init__(self, session):
        self.session = session

    def current(self):
        return self.session

    @property
    def is_active(self):
        return bool(self.session and self.session.is_active)


def make_session(app, items, show=True):
    session = lesson_mod.LessonSession("city/1.6", lesson_type=lesson_mod.WORDS,
                                       title="Words: Learn", code="1.6",
                                       point_id="point_1")
    session.tasks_total = 1
    app.lesson = FakeLesson(session)
    session.start_words(items, show=show)
    return session


def itemset(count=20, duplicate_at=None):
    items = [{"ru": "слово%d" % i, "en": "phrase %d" % i,
              "context": "say phrase %d now" % i, "point": 1}
             for i in range(count)]
    if duplicate_at is not None:
        first, second = duplicate_at
        items[second]["context"] = items[first]["context"]
    return items


def run_all(app, session):
    """Пройти все пункты страницы так, как это делает панель."""
    ctrl = WordsLessonController(app, session)
    guard = 0
    while ctrl.current() is not None and guard < 200:
        guard += 1
        card = ctrl.current() or {}
        result = ctrl.answer(str(card.get("target") or ""))
        if result.get("status") == "good":
            ctrl.next()
        else:
            break
    return ctrl


def test_source():
    print("\n[1] Исходник: зачёт со страницы считает реплику")
    body = read(os.path.join("ui", "app.py"))
    check("зачёт со страницы зовёт register_reply",
          "session.register_reply()" in body)
    start = body.find("def _words_lesson_credit")
    end = body.find("def _words_page_finished", start)
    part = body[start:end] if start >= 0 and end > start else ""
    check("register_reply зовётся ВНУТРИ _words_lesson_credit",
          "session.register_reply()" in part)


def test_duplicate_phrase(root):
    print("\n[2] Живой случай: две карточки с ОДНОЙ фразой")
    app = build_app(root)
    items = itemset(20, duplicate_at=(16, 17))
    session = make_session(app, items)
    run_all(app, session)
    check("зачтены ВСЕ 20 пунктов (а не 19)",
          session.tasks_done == session.tasks_total == 20,
          (session.tasks_done, session.tasks_total))
    check("урок закрылся", session.finished is True)
    check("урок засчитан приложению", "closed" in app.closed, app.closed)
    check("сказано про итог этапа",
          any("баллов не ставлю" in m for m in app.messages), app.messages[-2:])


def test_no_duplicates(root):
    print("\n[3] Обычный набор: всё зачитывается")
    app = build_app(root)
    session = make_session(app, itemset(20))
    run_all(app, session)
    check("20 из 20", session.tasks_done == 20, session.tasks_done)
    check("урок закрылся", session.finished is True)
    check("урок засчитан", "closed" in app.closed, app.closed)


def test_same_phrase_thrice(root):
    print("\n[4] Три карточки с одной фразой подряд")
    app = build_app(root)
    items = itemset(10)
    items[3]["context"] = items[4]["context"] = items[5]["context"] = "ok then"
    session = make_session(app, items)
    run_all(app, session)
    check("все 10 зачтены", session.tasks_done == 10, session.tasks_done)
    check("урок закрылся", session.finished is True)


def main():
    print("Страница урока слов засчитывает урок (§131)")
    test_source()
    root = ctk.CTk()
    root.withdraw()
    try:
        test_duplicate_phrase(root)
        test_no_duplicates(root)
        test_same_phrase_thrice(root)
    finally:
        try:
            root.destroy()
        except Exception:
            pass
    print("\n" + "=" * 60)
    if PROBLEMS:
        print("ПРОВАЛОВ: %d" % len(PROBLEMS))
        for name in PROBLEMS:
            print("  - " + name)
        return 1
    print("\u2705 ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
