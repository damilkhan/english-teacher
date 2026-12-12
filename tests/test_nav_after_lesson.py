# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_NAV_AFTER_LESSON.PY — куда ведём после урока (§107)
# =========================================================
#   python tests\test_nav_after_lesson.py
#
# Решения ученика:
#   01.12.2026 — карта ТОЛЬКО после последнего урока блока;
#   02.12.2026 (§107) — «при окончании урока автоматически переходим в
#   следующий урок, бот объявляет название и номер; а если ученик решил
#   выйти из урока — он попадает на список уроков».
#
# Проверяем:
#   1) «последний урок блока» по плану — теперь это ПЕТЛЯ (1.7) (§111);
#   2) урок в середине блока → СРАЗУ следующий урок (1.2), а не список;
#   3) следующий урок берётся по ПЛАНУ, даже если блок пройден целиком;
#   4) последний урок блока (петля) → КАРТА с вспышкой;
#   5) ученик вышел сам (to_list) → СПИСОК уроков, без автоперехода;
#   6) план не прочитался — решает прогресс, как раньше;
#   7) _schedule_nav_after_lesson сам заполняет признак.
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
    """Заглушка окна: запоминает, что открыли — карту, список или урок."""
    opened = {"map": [], "list": [], "started": []}
    app = types.SimpleNamespace()
    app.window = FakeWindow()
    app.palette = None
    app.lesson = types.SimpleNamespace(is_active=False, current=lambda: None)
    app.progress_map = PM
    app._active_profile = lambda: (profile or {})
    app._block_lesson_states = lambda point, prof: {}
    app._show_map_with_flash = lambda pid: opened["map"].append(pid)

    def _start(lid, pid, auto=False):
        opened["started"].append((lid, pid, auto))

    app.start_lesson = _start
    app.review_vocabulary = lambda: None
    for name in ("_is_last_lesson_of_block", "_schedule_nav_after_lesson",
                 "_apply_nav_pending", "_next_lesson_of_block",
                 "_open_lesson_list"):
        setattr(app, name, types.MethodType(getattr(App, name), app))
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


# 🔴 §158: в блоке 1 теперь 15 уроков (основы влиты), и петля — НЕ 1.9.
# §162: берём номера из плана, чтобы тест не устаревал от перенумерации.
def _plan_ids(point_id="point_1"):
    from progress_map import ProgressMap
    pm = ProgressMap()
    return [(row.get("id"), str(row.get("type") or ""))
            for row in pm.lessons_of(point_id)]


PLAN = _plan_ids()
LOOP_ID = [lid for lid, kind in PLAN if kind == "loop"][-1]
WORDS_CHECK_ID = [lid for lid, kind in PLAN if kind == "words_check"][-1]
PHOTO_ID = [lid for lid, kind in PLAN if kind == "photo"][-1]
ALL_IDS = [lid for lid, _ in PLAN]


def session(lesson_id, point_id="point_1"):
    return types.SimpleNamespace(lesson_id=lesson_id, point_id=point_id)


def nav(app, lesson_id, last_of_block=None, block_done=True, to_list=False):
    app._nav_pending = {"point": "point_1", "lesson": lesson_id,
                        "block_done": block_done,
                        "last_of_block": last_of_block}
    if to_list:
        app._nav_pending["to_list"] = True
    app._apply_nav_pending()


def test_last_of_block():
    print("\n[1] «Последний урок блока» по плану (§111: последний — петля)")
    app = make_app()
    check("%s (петля) — последний" % LOOP_ID,
          app._is_last_lesson_of_block(session(LOOP_ID)) is True)
    check("%s (слова: помню) — уже НЕ последний" % WORDS_CHECK_ID,
          app._is_last_lesson_of_block(session(WORDS_CHECK_ID)) is False)
    check("%s (фото) — не последний" % PHOTO_ID,
          app._is_last_lesson_of_block(session(PHOTO_ID)) is False)
    check("неизвестный блок -> None",
          app._is_last_lesson_of_block(session("9.9", "нет_такой")) is None)


def test_next_lesson_by_plan():
    print("\n[2] Следующий урок берётся по ПЛАНУ")
    app = make_app()
    check("после 1.1 идёт 1.2",
          app._next_lesson_of_block("point_1", "1.1") == "1.2",
          app._next_lesson_of_block("point_1", "1.1"))
    check("после 1.5 идёт 1.6 (фото)",
          app._next_lesson_of_block("point_1", "1.5") == "1.6",
          app._next_lesson_of_block("point_1", "1.5"))
    check("после 1.7 (фото) идёт 1.8 (слова: помню)",
          app._next_lesson_of_block("point_1", "1.7") == "1.8")
    check("неизвестный урок — пусто",
          app._next_lesson_of_block("point_1", "9.9") == "")


def test_middle_lesson_starts_next():
    print("\n[3] Урок в середине блока -> СРАЗУ следующий урок")
    install_panel()
    # профиль: блок 1 будто пройден целиком — не должно влиять
    profile = {"completed_lessons": list(ALL_IDS)}
    app = make_app(profile)
    nav(app, "1.1", last_of_block=False)
    check("карта НЕ открывалась", not app.opened["map"], app.opened["map"])
    check("список уроков НЕ открывался", not FakePanel.calls, FakePanel.calls)
    check("начался 1.2 автоматически",
          app.opened["started"] == [("1.2", "point_1", True)],
          app.opened["started"])


def test_last_lesson_opens_map():
    print("\n[4] Последний урок блока (петля) -> КАРТА")
    install_panel()
    profile = {"completed_lessons": list(ALL_IDS)}
    app = make_app(profile)
    nav(app, LOOP_ID, last_of_block=True)
    check("карта открылась", app.opened["map"] == ["point_1"],
          app.opened["map"])
    check("урок сам не начинался", not app.opened["started"],
          app.opened["started"])
    check("список уроков не открывался", not FakePanel.calls, FakePanel.calls)


def test_exit_opens_list():
    print("\n[5] Ученик ВЫШЕЛ сам -> список уроков, без автоперехода")
    install_panel()
    profile = {"completed_lessons": ["1.1"]}
    app = make_app(profile)
    nav(app, "1.1", last_of_block=False, to_list=True)
    check("список уроков открылся", FakePanel.calls == ["1.1"],
          FakePanel.calls)
    check("следующий урок НЕ начался", not app.opened["started"],
          app.opened["started"])
    check("карта не открывалась", not app.opened["map"], app.opened["map"])


def test_unknown_plan_falls_back():
    print("\n[6] Признак не определился -> решает прогресс (как раньше)")
    install_panel()
    profile = {"completed_lessons": list(ALL_IDS)}
    app = make_app(profile)
    nav(app, LOOP_ID, last_of_block=None)
    check("блок пройден по прогрессу -> карта",
          app.opened["map"] == ["point_1"], app.opened["map"])
    empty = make_app({})
    nav(empty, "1.1", last_of_block=None)
    check("блок не пройден -> следующий урок 1.2",
          empty.opened["started"] == [("1.2", "point_1", True)],
          empty.opened["started"])


def test_schedule_fills_flag():
    print("\n[7] _schedule_nav_after_lesson сам считает признак")
    app = make_app()
    ok = app._schedule_nav_after_lesson(session("1.1"), "", delay=0)
    check("переход запланирован", ok is True, ok)
    check("признак = False для 1.1",
          app._nav_pending.get("last_of_block") is False, app._nav_pending)
    app2 = make_app()
    app2._schedule_nav_after_lesson(session(LOOP_ID), "", delay=0)
    check("признак = True для %s (петля)" % LOOP_ID,
          app2._nav_pending.get("last_of_block") is True, app2._nav_pending)


def main():
    print("=" * 60)
    print("ПЕРЕХОД ПОСЛЕ УРОКА (§98 + §99 + §107)")
    print("=" * 60)
    test_last_of_block()
    test_next_lesson_by_plan()
    test_middle_lesson_starts_next()
    test_last_lesson_opens_map()
    test_exit_opens_list()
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
