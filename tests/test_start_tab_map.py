# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_START_TAB_MAP.PY — приложение стартует с «Карты» (05.12.2026)
# =========================================================
#   python tests\test_start_tab_map.py     (нужно окно Windows)
#
# Решение ученика 05.12.2026: «давай сразу карта пусть будет».
# Раньше стартовала первая добавленная вкладка — «Чат»: ученик видел поле
# ввода и не понимал, где он в программе.
#
# Проверяем:
#   1) в коде вызов стоит ПОСЛЕ _ui_ready (иначе _on_tab_changed молчит
#      и карта остаётся «спящей»);
#   2) после сборки активна вкладка «Карта», чат спрятан;
#   3) карта РЕАЛЬНО нарисована (на холсте есть точки) и пульсирует;
#   4) робот на карте не дёргается (idle — только на «Чате»);
#   5) за 300 мс карту не «забывает» отложенный _grid_forget_all_tabs;
#   6) переход в «Чат» работает: чат виден, карта спит, приветствие на месте.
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

    tmp = tempfile.mkdtemp(prefix="et_startmap_")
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
    pump(app, 40)
    return app


def test_source():
    print("\n[1] Исходник: старт с «Карты» — после _ui_ready")
    with open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8") as fh:
        body = fh.read()
    check('в коде есть self.tabs.set("Карта") после сборки',
          'self.tabs.set("Карта")' in body)
    i_ready = body.find("self._ui_ready = True")
    i_set = body.find('self.tabs.set("Карта")')
    check("_ui_ready включён РАНЬШЕ, чем set()",
          0 <= i_ready < i_set, (i_ready, i_set))


def test_live(app):
    print("\n[2] Живое окно: что ученик видит сразу после запуска")
    check("активная вкладка — «Карта»", app.tabs.get() == "Карта", app.tabs.get())
    check("вкладка «Карта» на экране", app.map_tab.winfo_ismapped(),
          app.map_tab.winfo_manager())
    check("чат спрятан", not app.chat_view.winfo_ismapped(),
          app.chat_view.winfo_manager())

    print("\n[3] Карта нарисована и живёт")
    canvas = getattr(app.map_view, "canvas", None)
    items = len(canvas.find_all()) if canvas is not None else 0
    check("на холсте карты есть точки", items > 5, items)
    check("карта помечена активной", getattr(app.map_view, "_active", None) is True,
          getattr(app.map_view, "_active", None))
    check("состояния точек посчитаны",
          bool(getattr(app.map_view, "_states", {})), getattr(app.map_view, "_states", None))

    print("\n[4] Робот на карте спит")
    anim = getattr(getattr(app, "character", None), "animating", None)
    check("idle-анимация остановлена на карте", not anim, anim)

    print("\n[5] Гонка §126: карту не забывает отложенный вызов")
    pump(app, 20)                     # > 100 мс: after(100, _grid_forget_all_tabs)
    check("карта всё ещё на экране", app.map_tab.winfo_ismapped(),
          app.map_tab.winfo_manager())
    check("активная вкладка не сменилась", app.tabs.get() == "Карта", app.tabs.get())

    print("\n[6] Возврат в чат — как кликом ученика")
    app.tabs.set("Чат")
    pump(app, 20)
    check("чат на экране", app.chat_view.winfo_ismapped(),
          app.chat_view.winfo_manager())
    check("карта спит", getattr(app.map_view, "_active", None) is False,
          getattr(app.map_view, "_active", None))
    check("приветствие на месте", len(app.chat_view.get_text().strip()) > 0,
          repr(app.chat_view.get_text()[:40]))
    # 🔴 05.12.2026 (живой сбой: «чат пустой, пока не напишу сам»): чат собран
    # на СКРЫТОЙ вкладке, прокрутка оставалась сдвинутой вниз, и приветствие
    # уезжало за верхний край. После показа вкладки она обязана стоять сверху.
    app.chat_view.on_shown()
    pump(app, 20)
    first, _last = app.chat_view.canvas.yview()
    check("чат после показа прокручен к началу", first == 0.0, (first, _last))
    check("приветствие целиком в видимой части",
          app.chat_view.list_frame.winfo_reqheight()
          <= max(1, app.chat_view.canvas.winfo_height()),
          (app.chat_view.list_frame.winfo_reqheight(),
           app.chat_view.canvas.winfo_height()))


def main():
    test_source()
    app = build()
    try:
        test_live(app)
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
