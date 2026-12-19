# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_QUICK_ACTIONS.PY — стартовая кнопка в чате
# =========================================================
#   python tests\test_quick_actions.py   (нужно окно Windows, модель не нужна)
#
# Решение ученика 27.10.2026: при запуске в чате висят кнопки
#   «🎓 Провести урок»  «📚 Слова»  «💬 Свободное общение»
# и пропадают, как только ученик что-то сделал сам.
# Потом кнопок стало меньше: «📚 Слова» убрана 05.12.2026 (§122 — есть
# вкладка «Слова»), «🎓 Провести урок» — 19.12.2026 (§203): «мы можем бота
# и так попросить его начать, сказав ему». Осталась ОДНА — «💬 Свободное
# общение».
#
# Что проверяем:
#   1) кнопка есть в окне, подписана как договорились, и она одна;
#   2) «Слова» и «Прогресс/Карта» лишнего не обещают (кнопок прогресса нет);
#   3) «Свободное общение» гасит автозапуск урока и говорит по-английски;
#   4) урок начинается ПРОСЬБОЙ СЛОВАМИ (кнопки «Провести урок» нет);
#   5) первое действие ученика убирает кнопку, «Очистить» возвращает;
#   6) «Слова» без материала НЕ открывает пустое окно (фраза голосом);
#   7) после окна слов ряд кнопок возвращается (в уроке — нет).
# =========================================================

import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import config                                               # noqa: E402
import profile_store                                        # noqa: E402
import user_manager                                         # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def build_app(tmp):
    """Приложение на временных профилях, модальные окна заглушены."""
    import stt_engine
    import tts
    from ui import first_run
    from ui.panels import boot_panel, level_test_panel

    tts.speak = lambda *a, **k: True
    stt_engine.STTEngine.preload = lambda self: None
    boot_panel.BootPanel.ask = staticmethod(lambda *a, **k: None)
    level_test_panel.LevelTestPanel.ask = staticmethod(lambda *a, **k: None)
    first_run.FirstRunForm.ask = staticmethod(lambda *a, **k: None)

    user_manager.PROFILES_DIR = tmp
    user_manager.LAST_USER_FILE = os.path.join(tmp, "last_user.txt")
    user = user_manager.create_user("Тест", "other", 20, "A1", "учёба", "🙂",
                                    complete=True)
    user_manager.set_last_user(user["id"])
    profile_store.set_active_user(user["id"])
    profile_store.ensure_profile(user["id"])

    from ui.app import EnglishTeacherApp
    app = EnglishTeacherApp()
    app.maybe_review_vocabulary = lambda: None
    app._arm_auto_lesson = lambda: False
    for _ in range(30):
        app.window.update()
        time.sleep(0.02)
    return app


def all_texts(widget, out=None):
    """Собрать все подписи виджетов (кнопки, метки)."""
    out = [] if out is None else out
    try:
        for child in widget.winfo_children():
            try:
                value = child.cget("text")
            except Exception:
                value = ""
            if value:
                out.append(str(value))
            all_texts(child, out)
    except Exception:
        pass
    return out


def main():
    print("=" * 60)
    print("Стартовые кнопки в чате")
    print("=" * 60)

    tmp = tempfile.mkdtemp(prefix="et_quick_")
    real_dirs = (user_manager.PROFILES_DIR, user_manager.LAST_USER_FILE,
                 profile_store.PROFILE_PATH)
    saved_new = config.VOCAB_NEW_PER_DAY
    saved_demand = config.VOCAB_ON_DEMAND_NEW
    config.VOCAB_NEW_PER_DAY = 0
    config.VOCAB_ON_DEMAND_NEW = 0
    app = None
    try:
        app = build_app(tmp)
        print("\n[1] Кнопка есть и подписана")
        texts = all_texts(app.quick_row)
        check("ряд кнопок создан", app.quick_row is not None)
        # 🔴 19.12.2026 (§203): кнопку «🎓 Провести урок» убрали — урок
        # начинается просьбой словами, с карты или сам (автозапуск).
        check("кнопки «Провести урок» больше нет",
              not any("Провести урок" in t for t in texts), texts)
        # 05.12.2026: кнопку «Слова» убрали — есть вкладка «Слова».
        check("кнопки «Слова» внизу больше нет",
              not any(t.strip().endswith("Слова") for t in texts), texts)
        check("«Свободное общение» есть",
              any("Свободное общение" in t for t in texts), texts)
        # подпись CTkButton живёт дважды (кнопка + её внутренняя метка)
        check("кнопка ровно одна", len(set(texts)) == 1, sorted(set(texts)))
        check("ряда нет на вкладках «Карта»/«Профиль»",
              app.quick_row.master is app.chat_tab, app.quick_row.master)

        print("\n[2] Лишних кнопок не обещаем")
        check("кнопки «Мой прогресс» нет",
              not any("прогресс" in t.lower() for t in all_texts(app)), [
                  t for t in all_texts(app) if "рогресс" in t])

        print("\n[3] Видны на старте")
        check("ряд на экране", bool(app.quick_row.winfo_manager()),
              app.quick_row.winfo_manager())

        print("\n[4] «Свободное общение»: урок НЕ начинается")
        started = []
        real_start = app.start_lesson
        app.start_lesson = lambda *a, **k: started.append((a, k))
        app._auto_lesson_armed = True
        said = []
        app._say = lambda text, **_kw: said.append(text) or True
        app._quick_talk()
        for _ in range(10):
            app.window.update()
        check("урок не начался", started == [], started)
        check("автозапуск погашен", app._auto_lesson_armed is False,
              app._auto_lesson_armed)
        check("бот ответил по-английски",
              bool(said) and not any("\u0400" <= ch <= "\u04ff" for ch in said[0]),
              said)
        check("кнопки убрались", not app.quick_row.winfo_manager(),
              app.quick_row.winfo_manager())

        print("\n[5] «Очистить» возвращает кнопки")
        app.clear_chat()
        for _ in range(10):
            app.window.update()
        check("ряд вернулся", bool(app.quick_row.winfo_manager()),
              app.quick_row.winfo_manager())
        check("чат снова с приветствием", len(app.chat_view.get_text()) > 0)

        print("\n[6] Урок — по просьбе словами (кнопки «Провести урок» нет)")
        started = []
        app.start_lesson = lambda lid, *a, **k: started.append(lid)
        app._auto_lesson_armed = True
        app._show_quick()
        for _ in range(5):
            app.window.update()
        check("в ряду нет кнопки «Провести урок»",
              not any("Провести урок" in t for t in all_texts(app.quick_row)),
              all_texts(app.quick_row))
        check("метода-кнопки _quick_lesson тоже нет",
              not hasattr(app, "_quick_lesson"))
        taken = app._route_request("давай начнём учиться")
        for _ in range(10):
            app.window.update()
        expect = app.progress_map.next_lesson(app._active_profile())
        check("просьба словами принята", bool(taken), taken)
        check("урок объявлен и ждёт паузы",
              str(getattr(app, "_dispatch_lesson", "") or "") == expect,
              (getattr(app, "_dispatch_lesson", None), expect))
        check("появилась кнопка «Начать сейчас»",
              any("Начать сейчас" in t for t in all_texts(app.quick_row)),
              all_texts(app.quick_row))
        check("урок ещё НЕ начался (идёт пауза)", started == [], started)
        app._dispatch_cancel()          # «Позже»: пауза снята, урок не начат
        for _ in range(10):
            app.window.update()
        check("после «Позже» урок не начался", started == [], started)

        print("\n[7] «Слова» без материала: окна НЕТ, фраза голосом")
        import vocab_lines
        from controllers.vocabulary_controller import VocabularyController
        app.start_lesson = real_start
        app._show_quick()
        app.vocab = VocabularyController(user_id=(app.current_user or {}).get("id"),
                                         cards=[])
        said = []
        app._say = lambda text, **_kw: said.append(text) or True
        app._quick_words()
        for _ in range(10):
            app.window.update()
        check("окно слов не открылось", app.vocab_panel is None, app.vocab_panel)
        check("фраза из EMPTY_LINES",
              len(said) == 1 and said[0] in vocab_lines.EMPTY_LINES, said)

        print("\n[8] Ученик начал писать сам — кнопки ушли")
        app._show_quick()
        app.input_bar.set_text("hello")
        app.send_text = app.send_text          # настоящий метод
        app.send_text()
        for _ in range(10):
            app.window.update()
        check("после своей реплики ряда нет", not app.quick_row.winfo_manager(),
              app.quick_row.winfo_manager())

        print("\n[9] После окна слов ряд вернулся (баг 09.11.2026)")
        # Раньше выйти из слов можно было только через карту: кнопки «Провести
        # урок» в чате уже не было.
        app._hide_quick()
        for _ in range(5):
            app.window.update()
        check("перед закрытием слов ряда нет", not app.quick_row.winfo_manager())
        app._vocab_finished({})
        for _ in range(10):
            app.window.update()
        check("после слов ряд вернулся", bool(app.quick_row.winfo_manager()),
              app.quick_row.winfo_manager())
        check("кнопка «Свободное общение» снова доступна",
              any("Свободное общение" in t for t in all_texts(app.quick_row)),
              all_texts(app.quick_row))

        print("\n[10] В уроке ряд НЕ возвращаем")
        app._hide_quick()
        import types
        real_lesson = app.lesson
        app.lesson = types.SimpleNamespace(is_active=True)   # идёт урок
        try:
            app._vocab_finished({})
        finally:
            app.lesson = real_lesson
        for _ in range(10):
            app.window.update()
        check("во время урока ряда нет", not app.quick_row.winfo_manager(),
              app.quick_row.winfo_manager())

        print("\n[11] Вкладка «Слова» НЕ пустая (жалоба ученика 05.12)")
        app.tabs.set("Слова")
        for _ in range(15):
            app.window.update()
        home_texts = all_texts(getattr(app, "vocab_home", app.vocab_tab))
        check("страница вкладки создана", getattr(app, "vocab_home", None) is not None)
        check("на вкладке есть надпись «Слова»",
              any("Слова" in t for t in home_texts), home_texts)
        check("страница вкладки видна (не пустое окно)",
              bool(app.vocab_home.winfo_manager()), app.vocab_home.winfo_manager())
        check("есть кнопка «Повторить слова»",
              any("Повторить" in t for t in home_texts), home_texts)
        check("счётчики посчитались (не «Загружаю…»)",
              "Загружаю" not in str(app.vocab_home_info.cget("text")),
              app.vocab_home_info.cget("text"))

        print("\n[12] Карточки заменяют страницу, потом возвращают её")
        app._vocab_home_hide()
        check("страница ушла — в вкладке карточки",
              not app.vocab_home.winfo_manager(), app.vocab_home.winfo_manager())
        app._vocab_home_show()
        check("страница вернулась",
              bool(app.vocab_home.winfo_manager()), app.vocab_home.winfo_manager())
    finally:
        try:
            if app is not None:
                app.on_closing()
        except Exception:
            pass
        user_manager.PROFILES_DIR, user_manager.LAST_USER_FILE, \
            profile_store.PROFILE_PATH = real_dirs
        config.VOCAB_NEW_PER_DAY = saved_new
        config.VOCAB_ON_DEMAND_NEW = saved_demand
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n" + "=" * 60)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED))
        return 1
    print("ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
