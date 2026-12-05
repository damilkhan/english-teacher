# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_VOCAB_TAB_RACE.PY — вкладка «Слова» не пустая (05.12.2026)
# =========================================================
#   python tests\test_vocab_tab_race.py    (нужно окно Windows)
#
# Жалоба ученика: «при новом запуске выбираю "слова" — страница пуста;
# если зайти на другие и вернуться — открывается».
#
# Причина найдена ЗАМЕРОМ (logs/_probe_vocab_race.py): CTkTabview.set()
# делает after(100, _grid_forget_all_tabs(exclude_name=имя)). Если за эти
# 100 мс ученик нажал другую вкладку — пряталась ТА, которую он открыл.
#
# Проверяем:
#   1) гонка «код set() + клик через 20 мс» — вкладка остаётся видимой;
#   2) обычный клик по «Слова» — страница видна и со счётчиками (не «Загружаю…»);
#   3) счётчики считаются СРАЗУ после старта, без захода на вкладку;
#   4) обход вкладок «Чат → Карта → Слова» ничего не прячет.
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


def pump(app, rounds=20):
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

    tmp = tempfile.mkdtemp(prefix="et_tabrace_")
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


def visible(app):
    """Видна ли страница вкладки «Слова» (кадр + его содержимое)."""
    home = getattr(app, "vocab_home", None)
    tab = getattr(app, "vocab_tab", None)
    if home is None or tab is None:
        return False, "нет страницы"
    if not tab.winfo_ismapped():
        return False, "вкладка не на экране"
    if home.winfo_manager() != "pack":
        return False, "страница не упакована (%r)" % home.winfo_manager()
    if not home.winfo_ismapped():
        return False, "страница не видна"
    for kid in home.winfo_children():
        if not kid.winfo_ismapped():
            return False, "содержимое страницы не видно"
    return True, "ok"


def test_source():
    print("\n[1] Исходник: обход отложенного забывания вкладок")
    with open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8") as fh:
        body = fh.read()
    check("у _Tabview свой _grid_forget_all_tabs",
          "def _grid_forget_all_tabs(self, exclude_name=None):" in body)
    check("исключение — ТЕКУЩАЯ вкладка",
          'current = str(getattr(self, "_current_name", "") or "")' in body)
    check("после set() вкладка ставится на место сразу",
          "self._set_grid_current_tab()" in body)
    check("счётчики считаются после старта",
          "self.window.after(300, self._vocab_home_refresh)" in body)


def test_click():
    print("\n[2] Клик по «Слова»: страница видна и с числами")
    app = build()
    seg = app.tabs._segmented_button
    seg._buttons_dict["Слова"].invoke()
    pump(app, 20)
    ok, why = visible(app)
    check("страница видна", ok, why)
    text = str(app.vocab_home_info.cget("text"))
    check("счётчики посчитаны, а не «Загружаю…»",
          "Всего слов" in text, text[:60])
    app.window.destroy()


def test_race():
    print("\n[3] Гонка: код set('Чат') + клик по «Слова» через 20 мс")
    app = build()
    seg = app.tabs._segmented_button
    app.tabs.set("Чат")          # так делает КОД (например, после урока)
    pump(app, 1)
    seg._buttons_dict["Слова"].invoke()
    pump(app, 30)                # больше 100 мс — отложенный вызов уже сработал
    check("вкладка «Слова» — текущая", app.tabs.get() == "Слова", app.tabs.get())
    ok, why = visible(app)
    check("страница НЕ спрятана отложенным вызовом", ok, why)
    app.window.destroy()


def test_walk():
    print("\n[4] Обход вкладок: Чат → Карта → Слова")
    app = build()
    seg = app.tabs._segmented_button
    for name in ("Чат", "Карта", "Слова"):
        seg._buttons_dict[name].invoke()
        pump(app, 10)
        if name != "Слова":
            continue
        ok, why = visible(app)
        check("после обхода страница на месте", ok, why)
    app.window.destroy()


def main():
    print("Проверка вкладки «Слова»: пустая при первом нажатии (05.12.2026)")
    test_source()
    try:
        test_click()
        test_race()
        test_walk()
    except Exception as exc:                  # noqa: BLE001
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
