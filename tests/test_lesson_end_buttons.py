# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_LESSON_END_BUTTONS.PY - итог урока ждёт кнопку ученика
# =========================================================
#   python tests\test_lesson_end_buttons.py
#
# Решение ученика 03.12.2026: «если указывается итог урока, то мы не
# перейдём на карту, а должны выйти кнопки в чате: повтор, закрыть».
#
# Проверяем по КОДУ (окна Tk не нужно):
#   1) в _on_lesson_finished переход планируется с delay=0 (не уводит);
#   2) после итога вызываются кнопки «повторить» / «закрыть»;
#   3) «Повторить» начинает ТОТ ЖЕ урок и сбрасывает переход;
#   4) «Закрыть» применяет запомненный переход (карта / следующий урок);
#   5) кнопки не ломают стартовый ряд (после _quick_reset он снова свой).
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

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def method_body(name):
    src = open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8").read()
    start = src.find("    def %s(" % name)
    if start < 0:
        return ""
    end = src.find("\n    def ", start + 10)
    return src[start:end if end > 0 else len(src)]


class FakeApp(object):
    """Заглушка приложения: только то, что нужно этим методам."""
    _repeat_after_summary = None
    _close_after_summary = None
    _quick_set = None
    _hide_quick = None
    _quick_reset = None

    def __init__(self):
        self.buttons = []
        self.started = []
        self.applied = 0
        self._nav_pending = None
        self.lesson = types.SimpleNamespace(is_active=False)

    def _quick_set(self, buttons):
        self.buttons = list(buttons)
        return True

    def _hide_quick(self):
        pass

    def _quick_reset(self):
        pass

    def start_lesson(self, lesson_id, point_id=None, student_text="", auto=False):
        self.started.append((lesson_id, point_id))
        return True

    def _apply_nav_pending(self):
        self.applied += 1


def build():
    """Заглушка + настоящие методы из App."""
    from ui.app import EnglishTeacherApp
    app = FakeApp()
    for name in ("_lesson_end_buttons", "_repeat_after_summary",
                 "_close_after_summary"):
        setattr(app, name,
                types.MethodType(getattr(EnglishTeacherApp, name), app))
    return app


def session(lesson_id="1.7", point_id="point_1"):
    return types.SimpleNamespace(lesson_id=lesson_id, point_id=point_id)


def test_source_order():
    print("\n[1] Итог урока не уводит: переход только запоминается")
    body = method_body("_on_lesson_finished")
    check("переход планируется с delay=0", "delay=0" in body, body[:300])
    check("кнопки итога вызываются", "_lesson_end_buttons" in body, body[:300])
    check("автоматического перехода (delay=1600) нет",
          "delay=1600" not in body)
    buttons = method_body("_lesson_end_buttons")
    check("две кнопки: повторить и закрыть",
          "Повторить урок" in buttons and "Закрыть" in buttons, buttons[:400])


def test_end_buttons():
    print("\n[2] После итога в чате ждут кнопки")
    app = build()
    app._lesson_end_buttons(session())
    texts = [text for text, _fn in app.buttons]
    check("кнопка «Повторить урок» есть",
          any("Повторить" in t for t in texts), texts)
    check("кнопка «Закрыть» есть", any("Закрыть" in t for t in texts), texts)
    check("урок запомнен для повтора",
          (app._summary_repeat or {}).get("lesson") == "1.7",
          app._summary_repeat)
    check("урок сам НЕ начался", app.started == [], app.started)
    check("переход сам НЕ применился", app.applied == 0, app.applied)


def test_repeat():
    print("\n[3] «Повторить»: тот же урок заново, на карту не идём")
    app = build()
    app._nav_pending = {"point": "point_1", "lesson": "1.7"}
    app._lesson_end_buttons(session())
    app._repeat_after_summary()
    check("начался ТОТ ЖЕ урок",
          app.started == [("1.7", "point_1")], app.started)
    check("запомненный переход сброшен", app._nav_pending is None,
          app._nav_pending)
    check("на карту НЕ ушли", app.applied == 0, app.applied)
    check("метка повтора очищена", app._summary_repeat is None,
          app._summary_repeat)


def test_close():
    print("\n[4] «Закрыть»: применяется запомненный переход")
    app = build()
    app._nav_pending = {"point": "point_1", "lesson": "1.7",
                        "last_of_block": True}
    app._lesson_end_buttons(session())
    app._close_after_summary()
    check("переход применён (карта / следующий урок)",
          app.applied == 1, app.applied)
    check("урок заново НЕ начался", app.started == [], app.started)


def test_close_without_nav():
    print("\n[5] «Закрыть» без запомненного перехода ничего не ломает")
    app = build()
    app._nav_pending = None
    ok = app._close_after_summary()
    check("применять нечего — тихо", ok is False and app.applied == 0,
          (ok, app.applied))
    app2 = build()
    app2._nav_pending = {"point": "point_1", "lesson": "1.7"}
    app2.lesson = types.SimpleNamespace(is_active=True)
    ok2 = app2._close_after_summary()
    check("идёт другой урок — не мешаем", ok2 is False and app2.applied == 0,
          (ok2, app2.applied))


def main():
    print("=" * 62)
    print("ТЕСТ: итог урока ждёт кнопку «повторить / закрыть»")
    print("=" * 62)
    test_source_order()
    test_end_buttons()
    test_repeat()
    test_close()
    test_close_without_nav()
    print("\n" + "=" * 62)
    if FAILED:
        print("\u274c ПРОВАЛЕНО: %d" % len(FAILED))
        for name in FAILED:
            print("   - " + name)
        return 1
    print("\u2705 ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
