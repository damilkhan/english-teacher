# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_LESSON_END_BUTTONS.PY - итог урока ждёт кнопку ученика
# =========================================================
#   python tests\test_lesson_end_buttons.py
#
# Решение ученика 03.12.2026: после итога НЕ уходим на карту сами, а показываем
# кнопки. Решение 04.12.2026: кнопка «Далее» появляется только у ЗАЧТЁННОГО
# урока — не сдал, значит путь на уровень выше не открыт.
#
#   1) в _on_lesson_finished переход планируется с delay=0 (не уводит);
#   2) кнопки после итога: «Повторить», «Далее» (если зачтён), «Закрыть»;
#   3) «Повторить» — тот же урок заново, переход сброшен;
#   4) «Далее» — следующий урок блока;
#   5) «Закрыть» — карта (прогресс);
#   6) урок НЕ зачтён — «Далее» нет.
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
    for _name in ("_lesson_end_buttons", "_repeat_after_summary",
                  "_next_after_summary", "_close_after_summary"):
        pass

    def __init__(self):
        self.buttons = []
        self.started = []
        self.maps = []
        self.next_id = "1.1"
        self._nav_pending = None
        self.lesson = types.SimpleNamespace(is_active=False)

    def _quick_set(self, buttons):
        self.buttons = list(buttons)
        return True

    def _hide_quick(self):
        pass

    def _quick_reset(self):
        pass

    def _show_map_with_flash(self, point_id):
        self.maps.append(point_id)

    def _next_lesson_of_block(self, point_id, lesson_id):
        return self.next_id

    def start_lesson(self, lesson_id, point_id=None, student_text="", auto=False):
        self.started.append((lesson_id, point_id))
        return True


def build():
    from ui.app import EnglishTeacherApp
    app = FakeApp()
    for name in ("_lesson_end_buttons", "_repeat_after_summary",
                 "_next_after_summary", "_close_after_summary"):
        setattr(app, name,
                types.MethodType(getattr(EnglishTeacherApp, name), app))
    return app


def session(lesson_id="1.7", point_id="point_1"):
    return types.SimpleNamespace(lesson_id=lesson_id, point_id=point_id)


def texts(app):
    return [text for text, _fn in app.buttons]


def test_source_order():
    print("\n[1] Итог урока не уводит: переход только запоминается")
    body = method_body("_on_lesson_finished")
    check("переход планируется с delay=0", "delay=0" in body, body[:300])
    check("кнопки итога вызываются", "_lesson_end_buttons" in body, body[:300])
    check("передаётся признак «урок зачтён»", "passed=passed" in body,
          body[:600])
    check("автоматического перехода (delay=1600) нет",
          "delay=1600" not in body)


def test_end_buttons():
    print("\n[2] Урок зачтён: три кнопки")
    app = build()
    app._lesson_end_buttons(session(), passed=True)
    t = texts(app)
    check("«Повторить урок» есть", any("Повторить" in x for x in t), t)
    check("«Далее» есть", any("Далее" in x for x in t), t)
    check("«Закрыть» есть", any("Закрыть" in x for x in t), t)
    check("урок запомнен", (app._summary_repeat or {}).get("lesson") == "1.7",
          app._summary_repeat)
    check("урок сам НЕ начался", app.started == [], app.started)
    check("на карту сам НЕ ушёл", app.maps == [], app.maps)


def test_failed_no_next():
    print("\n[3] Урок НЕ зачтён: «Далее» не появляется")
    app = build()
    app._lesson_end_buttons(session(), passed=False)
    t = texts(app)
    check("«Повторить» есть", any("Повторить" in x for x in t), t)
    check("«Закрыть» есть", any("Закрыть" in x for x in t), t)
    check("«Далее» НЕТ", not any("Далее" in x for x in t), t)


def test_repeat():
    print("\n[4] «Повторить»: тот же урок заново, на карту не идём")
    app = build()
    app._nav_pending = {"point": "point_1", "lesson": "1.7"}
    app._lesson_end_buttons(session())
    app._repeat_after_summary()
    check("начался ТОТ ЖЕ урок", app.started == [("1.7", "point_1")], app.started)
    check("запомненный переход сброшен", app._nav_pending is None, app._nav_pending)
    check("на карту НЕ ушли", app.maps == [], app.maps)


def test_next():
    print("\n[5] «Далее»: следующий урок блока")
    app = build()
    app.next_id = "2.1"
    app._lesson_end_buttons(session(), passed=True)
    app._next_after_summary()
    check("начался следующий урок", app.started == [("2.1", "point_1")], app.started)
    check("на карту НЕ ушли", app.maps == [], app.maps)
    # уроков в блоке больше нет — «Далее» ведёт на карту
    app2 = build()
    app2.next_id = ""
    app2._lesson_end_buttons(session(), passed=True)
    app2._next_after_summary()
    check("уроков нет — открылась карта", app2.maps == ["point_1"], app2.maps)


def test_close():
    print("\n[6] «Закрыть»: карта, смотреть прогресс")
    app = build()
    app._nav_pending = {"point": "point_1", "lesson": "1.7"}
    app._lesson_end_buttons(session(), passed=True)
    app._close_after_summary()
    check("открылась карта", app.maps == ["point_1"], app.maps)
    check("следующий урок НЕ начался", app.started == [], app.started)
    check("переход сброшен (никуда не уедем)", app._nav_pending is None,
          app._nav_pending)
    app2 = build()
    app2._lesson_end_buttons(session())
    app2.lesson = types.SimpleNamespace(is_active=True)
    app2._close_after_summary()
    check("идёт другой урок — не мешаем", app2.maps == [], app2.maps)


def main():
    print("=" * 62)
    print("ТЕСТ: итог урока ждёт кнопку «повторить / далее / закрыть»")
    print("=" * 62)
    test_source_order()
    test_end_buttons()
    test_failed_no_next()
    test_repeat()
    test_next()
    test_close()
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
