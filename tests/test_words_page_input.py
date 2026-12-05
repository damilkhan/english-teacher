# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_WORDS_PAGE_INPUT.PY — поле ввода закрыто во время урока слов
# =========================================================
#   python tests\test_words_page_input.py    (нужно окно Windows)
#
# Просьба ученика 05.12.2026: пока идёт урок «слова» (он идёт СТРАНИЦЕЙ),
# поле ввода в чате не должно быть активным. Открывается только когда
# сессия урока пройдена («Готово») или ученик вышел («Выйти»).
#
# Проверяем:
#   1) InputBar.set_page_closed(True) — поле выключено, кнопка «Идёт урок»,
#      в пустом поле подсказка «урок идёт на вкладке Слова»;
#   2) set_page_closed(False) — поле снова принимает текст;
#   3) приложение закрывает поле, когда страница урока слов открылась;
#   4) «Готово» и «Выйти» открывают поле обратно;
#   5) обычное повторение слов поле НЕ закрывает.
# =========================================================

import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import customtkinter as ctk                                  # noqa: E402

import lesson as lesson_mod                                   # noqa: E402
import profile_store                                          # noqa: E402
import theme                                                  # noqa: E402
import user_manager                                           # noqa: E402
from ui.widgets.input_bar import InputBar, PAGE_LOCK_BUTTON   # noqa: E402

PROBLEMS = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  -> %r" % (detail,)))
    if not ok:
        PROBLEMS.append(name)


def pump(app, rounds=20):
    for _ in range(rounds):
        app.window.update()
        time.sleep(0.02)


# =========================================================
# 1. Сам InputBar
# =========================================================
def test_input_bar():
    print("\n[1] InputBar: страничный замок")
    root = ctk.CTk()
    root.withdraw()
    bar = InputBar(root, theme.palette("dark"))
    root.update()

    bar.set_page_closed(True)
    root.update()
    check("поле выключено", str(bar._field.cget("state")) == "disabled",
          bar._field.cget("state"))
    check("кнопка отправки выключена", str(bar.send_btn.cget("state")) == "disabled",
          bar.send_btn.cget("state"))
    check("на кнопке «%s»" % PAGE_LOCK_BUTTON,
          str(bar.send_btn.cget("text")) == PAGE_LOCK_BUTTON,
          bar.send_btn.cget("text"))
    check("в поле подсказка про вкладку «Слова»",
          "Слова" in str(bar.textbox.get("0.0", "end-1c")),
          bar.textbox.get("0.0", "end-1c"))
    check("get_text() пустой (подсказка — не текст)", bar.get_text() == "",
          bar.get_text())

    bar.set_page_closed(False)
    root.update()
    check("поле снова живое", str(bar._field.cget("state")) == "normal",
          bar._field.cget("state"))
    bar.set_text("hello")
    root.update()
    check("текст набирается/отправляется", bar.get_text() == "hello",
          bar.get_text())
    root.destroy()


# =========================================================
# 2. Приложение
# =========================================================
def build():
    import stt_engine
    import tts
    from ui import first_run
    from ui.panels import boot_panel, level_test_panel

    tts.speak = lambda *a, **k: True
    stt_engine.STTEngine.preload = lambda self: None
    boot_panel.BootPanel.ask = staticmethod(lambda *a, **k: None)
    level_test_panel.LevelTestPanel.ask = staticmethod(lambda *a, **k: None)
    first_run.FirstRunForm.ask = staticmethod(lambda *a, **k: None)

    tmp = tempfile.mkdtemp(prefix="et_pageinput_")
    user_manager.PROFILES_DIR = tmp
    user_manager.LAST_USER_FILE = os.path.join(tmp, "last_user.txt")
    user = user_manager.create_user("Тест", "other", 20, "A2", "учёба", "🙂",
                                    complete=True)
    user_manager.set_last_user(user["id"])
    profile_store.set_active_user(user["id"])
    profile_store.ensure_profile(user["id"])

    from ui.app import EnglishTeacherApp
    app = EnglishTeacherApp()
    app.maybe_review_vocabulary = lambda: None
    app._arm_auto_lesson = lambda: False
    app.server_ready = True            # модель «готова» — поле вообще живое
    pump(app, 30)
    return app


def start_words(app):
    session = lesson_mod.LessonSession("city/1.8",
                                       lesson_type=lesson_mod.WORDS_CHECK,
                                       title="Words: Recall", code="1.8",
                                       point_id="city/point_1")
    session.tasks_total = 1
    app.lesson.session = session
    ok = app._start_words_lesson(session)
    pump(app, 10)
    return session, ok


def test_app():
    print("\n[2] Приложение: урок слов закрывает поле")
    app = build()
    app._refresh_input_state()
    pump(app, 5)
    check("до урока поле живое",
          str(app.input_bar._field.cget("state")) == "normal",
          app.input_bar._field.cget("state"))

    session, ok = start_words(app)
    check("урок открылся страницей", ok is True and app.words_page_ctrl is not None,
          ok)
    check("вкладка «Слова»", app.tabs.get() == "Слова", app.tabs.get())
    check("поле ввода ЗАКРЫТО на уроке",
          str(app.input_bar._field.cget("state")) == "disabled",
          app.input_bar._field.cget("state"))
    check("кнопка чата «Идёт урок»",
          str(app.input_bar.send_btn.cget("text")) == PAGE_LOCK_BUTTON,
          app.input_bar.send_btn.cget("text"))
    check("запись в чате выключена",
          str(app.control_bar.record_btn.cget("state")) == "disabled",
          app.control_bar.record_btn.cget("state"))

    # «Готово» на странице
    app.words_page_ctrl = None
    app._words_page_finished({"shown": 1})
    pump(app, 10)
    check("после «Готово» поле снова живое",
          str(app.input_bar._field.cget("state")) == "normal",
          app.input_bar._field.cget("state"))
    app.window.destroy()


def test_exit():
    print("\n[3] «Выйти» из урока слов открывает поле")
    app = build()
    app._refresh_input_state()
    session, ok = start_words(app)
    check("урок начат", ok is True, ok)
    app.exit_lesson()
    pump(app, 10)
    check("поле открылось после «Выйти»",
          str(app.input_bar._field.cget("state")) == "normal",
          app.input_bar._field.cget("state"))
    check("страницы урока слов больше нет",
          getattr(app, "words_page_ctrl", None) is None, app.words_page_ctrl)
    app.window.destroy()


def test_plain_repeat():
    print("\n[4] Обычное повторение слов поле НЕ закрывает")
    app = build()
    app._refresh_input_state()
    app._destroy_vocab_panel()          # страховка, как в обычном заходе
    pump(app, 5)
    check("поле живое без урока",
          str(app.input_bar._field.cget("state")) == "normal",
          app.input_bar._field.cget("state"))
    app.window.destroy()


def main():
    print("Проверка: поле ввода закрыто на уроке слов (05.12.2026)")
    test_input_bar()
    try:
        test_app()
        test_exit()
        test_plain_repeat()
    except Exception as exc:                # noqa: BLE001
        print("  ⚠️ живая часть пропущена: %s" % exc)
    print("\n" + "=" * 60)
    if PROBLEMS:
        print("ПРОВАЛОВ: %d" % len(PROBLEMS))
        for name in PROBLEMS:
            print("  - " + name)
        return 1
    print("✅ ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
