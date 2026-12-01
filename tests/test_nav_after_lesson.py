# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_NAV_AFTER_LESSON.PY — куда ведём после урока (§98)
# =========================================================
#   python tests\test_nav_after_lesson.py
#
# Решение ученика 01.12.2026 (живой урок 1.1):
#   «когда все уроки в блоке пройдены и я решил пройти урок КРОМЕ
#    последнего — на карту переводить НЕ должно, должен быть список
#    уроков; карта — только после ПОСЛЕДНЕГО урока блока».
#
# Проверяем:
#   1) «последний урок блока» считается по ПЛАНУ (1.5 — последний);
#   2) урок в середине блока (1.1), даже при полностью пройденном
#      блоке в профиле, открывает СПИСОК уроков, а не карту;
#   3) последний урок блока открывает карту;
#   4) план не прочитался (None) — решает прогресс, как раньше;
#   5) _schedule_nav_after_lesson сам заполняет признак.
# Без Tk: методы App зовём на заглушке.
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

from progress_map import ProgressMap                       # noqa: E402
import ui.app as app_mod                                  # noqa: E402

App = app_mod.EnglishTeacherApp
PM = ProgressMap(os.path.join(ROOT, "knowledge_base"))

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


class FakeWindow(object):
    def __init__(self):
        self.after_calls = []

    def after(self, ms, fn):
        self.after_calls.append((ms, fn))


def make_app(profile=None):
    """Заглушка окна: запоминает, что открыли — карту или список."""
    opened = {"map": [], "list": [], "started": []}
    app = types.SimpleNamespace()
    app.window = FakeWindow()
    app.palette = None
    app.lesson = types.SimpleNamespace(is_active=False, current=lambda: None)
    app.progress_map = PM
    app._active_profile = lambda: (profile or {})
    app._block_lesson_states = lambda point, prof: {}
    app._show_map_with_flash = lambda pid: opened["map"].append(pid)
    app.start_lesson = lambda lid, pid: opened["started"].append((lid, pid))
    app.review_vocabulary = lambda: None
    app._is_last_lesson_of_block = types.MethodType(
        App._is_last_lesson_of_block, app)
    app._schedule_nav_after_lesson = types.MethodType(
        App._schedule_nav_after_lesson, app)
    app._apply_nav_pending = types.MethodType(App._apply_nav_pending, app)
    app.opened = opened
    return app


class FakePanel(object):
    calls = []

    @staticmethod
    def ask(*args, **kwargs):
        FakePanel.calls.append(kwargs.get("flash"))
        return None


def install_panel():
    app_mod.BlockPanel = FakePanel
    FakePanel.calls = []


def session(lesson_id, point_id="point_1"):
    return types.SimpleNamespace(lesson_id=lesson_id, point_id=point_id)


def nav(app, lesson_id, last_of_block, block_done=True):
    app._nav_pending = {"point": "point_1", "lesson": lesson_id,
                        "block_done": block_done,
                        "last_of_block": last_of_block}
    app._apply_nav_pending()


def test_last_of_block():
    print("\n[1] «Последний урок блока» по плану")
    app = make_app()
    check("1.1 — не последний",
          app._is_last_lesson_of_block(session("1.1")) is False)
    check("1.4 — не последний",
          app._is_last_lesson_of_block(session("1.4")) is False)
    check("1.5 — последний",
          app._is_last_lesson_of_block(session("1.5")) is True)
    check("неизвестный блок -> None",
          app._is_last_lesson_of_block(session("9.9", "нет_такой")) is None)


def test_middle_lesson_opens_list():
    print("\n[2] Урок в середине блока -> СПИСОК уроков (живой баг 01.12)")
    install_panel()
    # профиль: блок 1 пройден ЦЕЛИКОМ (так было у ученика 01.12)
    profile = {"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5"]}
    app = make_app(profile)
    nav(app, "1.1", last_of_block=False)
    check("карта НЕ открывалась", not app.opened["map"], app.opened["map"])
    check("список уроков открылся", FakePanel.calls == ["1.1"],
          FakePanel.calls)
    check("вспышка — на строке этого урока", FakePanel.calls == ["1.1"],
          FakePanel.calls)


def test_last_lesson_opens_map():
    print("\n[3] Последний урок блока -> КАРТА")
    install_panel()
    profile = {"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5"]}
    app = make_app(profile)
    nav(app, "1.5", last_of_block=True)
    check("карта открылась", app.opened["map"] == ["point_1"],
          app.opened["map"])
    check("список уроков не открывался", not FakePanel.calls, FakePanel.calls)


def test_unknown_plan_falls_back():
    print("\n[4] Признак не определился -> решает прогресс (как раньше)")
    install_panel()
    profile = {"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5"]}
    app = make_app(profile)
    nav(app, "1.1", last_of_block=None)
    check("блок пройден по прогрессу -> карта",
          app.opened["map"] == ["point_1"], app.opened["map"])
    empty = make_app({})
    nav(empty, "1.1", last_of_block=None)
    check("блок не пройден -> список уроков",
          not empty.opened["map"], empty.opened["map"])


def test_schedule_fills_flag():
    print("\n[5] _schedule_nav_after_lesson сам считает признак")
    app = make_app()
    ok = app._schedule_nav_after_lesson(session("1.1"), "", delay=0)
    check("переход запланирован", ok is True, ok)
    check("признак = False для 1.1",
          app._nav_pending.get("last_of_block") is False, app._nav_pending)
    app2 = make_app()
    app2._schedule_nav_after_lesson(session("1.5"), "", delay=0)
    check("признак = True для 1.5",
          app2._nav_pending.get("last_of_block") is True, app2._nav_pending)


def main():
    print("=" * 60)
    print("ПЕРЕХОД ПОСЛЕ УРОКА (§98 + решение 01.12.2026)")
    print("=" * 60)
    test_last_of_block()
    test_middle_lesson_opens_list()
    test_last_lesson_opens_map()
    test_unknown_plan_falls_back()
    test_schedule_fills_flag()
    print("\n" + "=" * 60)
    if FAILED:
        print("ПРОВАЛЕНО: %d" % len(FAILED))
        for name in FAILED:
            print("  - " + name)
        return 1
    print("ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
