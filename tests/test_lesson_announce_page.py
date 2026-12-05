# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_LESSON_ANNOUNCE_PAGE.PY — объявление урока на СТРАНИЦЕ
# =========================================================
#   python tests\test_lesson_announce_page.py     (нужно окно Windows)
#
# Жалоба ученика 05.12.2026: «не успеваю прочитать "🎓 Начинаем Урок 1.8"».
# Причина: объявление урока писала в ЧАТ, а через миллисекунды урок слов
# переключал вкладку на «Слова» — текст уезжал за кадр.
#
# Решение: для уроков-СТРАНИЦ (слова) полное объявление живёт на самой
# странице (подзаголовок VocabPanel), а в чат идёт короткая строка.
#
# Проверяем:
#   1) исходник: короткое объявление в чат + полное в _lesson_page_note,
#      страница получает subtitle;
#   2) живой урок 1.6 (Words: Learn): активна вкладка «Слова», подзаголовок
#      страницы содержит «Начинаем Урок 1.6», в чате — только короткая строка;
#   3) живой урок 1.8 (Words: Recall): в подзаголовке виден ПОРОГ 80 %;
#   4) подзаголовок виден на экране (не пустая строка и не спрятан).
#
# Живые профиль и база НЕ трогаются: профили — во временной папке,
# микрофон/модель не нужны (урок слов ведёт приложение).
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

import profile_store                                       # noqa: E402
import user_manager                                        # noqa: E402

PROBLEMS = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  -> %r" % (detail,)))
    if not ok:
        PROBLEMS.append(name)


def pump(app, rounds=30):
    for _ in range(rounds):
        app.window.update()
        time.sleep(0.02)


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

    tmp = tempfile.mkdtemp(prefix="et_announce_")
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
    pump(app, 30)
    return app


def test_source():
    print("\n[1] Исходник: короткое в чат, полное — на страницу")
    with open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8") as fh:
        body = fh.read()
    check("_begin_lesson распознаёт уроки слов",
          'lesson_mod.is_words_lesson(data.get("type"))' in body)
    check("полное объявление сохраняется в _lesson_page_note",
          'self._lesson_page_note = opening' in body)
    check("в чат идёт короткая строка про вкладку «Слова»",
          '— урок на вкладке «Слова».' in body)
    check("страница получает subtitle",
          'lesson_mode=True, subtitle=subtitle' in body)
    with open(os.path.join(ROOT, "ui", "panels", "vocab_panel.py"),
              encoding="utf-8") as fh:
        panel = fh.read()
    check("VocabPanel принимает subtitle",
          'subtitle=""):' in panel)
    check("подзаголовок рисуется только когда он есть",
          'if self._subtitle:' in panel)


def open_lesson(app, lesson_id):
    data = app._lesson_data(lesson_id)
    if not data:
        return None
    return app._begin_lesson(data, auto=True)


def test_learn(app):
    print("\n[2] Урок 1.6 (Words: Learn) — объявление читается на странице")
    session = open_lesson(app, "1.6")
    pump(app, 25)
    check("урок начался", session is not None)
    check("активна вкладка «Слова»", app.tabs.get() == "Слова", app.tabs.get())
    panel = getattr(app, "vocab_panel", None)
    if panel is None:
        check("страница урока открыта", False, None)
        return
    text = app.chat_view.get_text()
    check("в чате короткая строка с номером урока",
          "Урок 1.6" in text and "урок на вкладке «Слова»" in text,
          text[-200:])
    check("в чате НЕТ полного «Начинаем»", "Начинаем" not in text, text[-200:])
    sub = panel._subtitle
    check("подзаголовок страницы содержит «Начинаем Урок 1.6»",
          "Начинаем Урок 1.6" in sub, sub)
    check("подзаголовок объясняет задание (учу)",
          "Учу:" in sub and "Баллов не ставлю" in sub, sub)
    lbl = getattr(panel, "subtitle_lbl", None)
    check("подзаголовок — видимый виджет", lbl is not None
          and lbl.winfo_ismapped() and lbl.cget("text") == sub,
          (lbl is not None and getattr(lbl, "_text", None)))


def test_recall(app):
    print("\n[3] Урок 1.8 (Words: Recall) — на странице виден ПОРОГ")
    session = open_lesson(app, "1.8")
    pump(app, 25)
    check("урок начался", session is not None)
    panel = getattr(app, "vocab_panel", None)
    if panel is None:
        check("страница урока открыта", False, None)
        return
    sub = panel._subtitle
    check("подзаголовок содержит «Начинаем Урок 1.8»",
          "Начинаем Урок 1.8" in sub, sub)
    check("подзаголовок называет порог 80 %", "Порог — 80 %" in sub, sub)
    check("сказано, что слова не видно", "не видно" in sub, sub)


def close_lesson(app):
    """Закрыть урок 1.6, чтобы начать 1.8 (второй урок в том же окне).

    Окно одно: второе Tk-окно при destroy() сыплет «invalid command name»
    из pending after() — в прогоне это выглядит как ошибка, хотя уроки целы.
    """
    try:
        session = app.lesson.current()
        if session is not None:
            session.abort()
    except Exception:
        pass
    try:
        app._destroy_vocab_panel()
    except Exception:
        pass
    pump(app, 5)


def main():
    test_source()
    app = build()
    try:
        test_learn(app)
        close_lesson(app)
        test_recall(app)
    finally:
        try:
            app.window.destroy()
        except Exception:
            pass
    print("\n" + "=" * 60)
    if PROBLEMS:
        print("❌ ПРОБЛЕМЫ: %d" % len(PROBLEMS))
        for p in PROBLEMS:
            print("   - " + p)
        sys.exit(1)
    print("✅ ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")


if __name__ == "__main__":
    main()
