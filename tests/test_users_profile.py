# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_USERS_PROFILE.PY - профиль ученика по клику на ИМЯ
# =========================================================
#   python tests\test_users_profile.py   (нужно окно Windows)
#
# Решение ученика 05.12.2026: вкладку «Профиль» сверху убрать, сведения об
# ученике открывать в «Пользователях» по клику на его имя. При наведении на
# имя тон фона меняется (видно, что можно нажать).
#
# Что проверяем:
#   1) вкладки «Профиль» больше нет;
#   2) у имени в строке есть ховер (фон меняется и возвращается);
#   3) клик по имени открывает профиль и НЕ переключает активного ученика;
#   4) «К списку» возвращает список;
#   5) сводка собирается по ДАННЫМ ЭТОГО ученика (уровень из профиля).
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
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def build_app(tmp):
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
    first = user_manager.create_user("Дамиль", "male", 39, "A2",
                                     "саморазвитие", "\U0001F433", complete=True)
    second = user_manager.create_user("Аня", "female", 25, "B1",
                                      "работа", "\U0001F98A", complete=True)
    user_manager.set_last_user(first["id"])
    profile_store.set_active_user(first["id"])
    profile_store.ensure_profile(first["id"])

    from ui.app import EnglishTeacherApp
    app = EnglishTeacherApp()
    app.maybe_review_vocabulary = lambda: None
    app._arm_auto_lesson = lambda: False
    for _ in range(30):
        app.window.update()
        time.sleep(0.02)
    return app, first, second


def find_name_labels(panel):
    """Все подписи с именем в списке (по ним кликаем и наводим)."""
    out = []
    for row in getattr(panel, "_rows", []):
        stack = [row]
        while stack:
            widget = stack.pop()
            try:
                stack.extend(widget.winfo_children())
            except Exception:
                pass
            if isinstance(widget, type(row)) and widget.__class__.__name__ == "CTkFrame":
                continue
            if str(widget.__class__.__name__) != "CTkLabel":
                continue
            try:
                text = str(widget.cget("text"))
                cursor = str(widget.cget("cursor"))
            except Exception:
                continue
            if text and cursor == "hand2":
                out.append((text, widget))
    return out


def main():
    print("=" * 62)
    print("ПРОФИЛЬ УЧЕНИКА ПО КЛИКУ НА ИМЯ")
    print("=" * 62)
    tmp = tempfile.mkdtemp(prefix="et_prof_")
    real_dirs = (user_manager.PROFILES_DIR, user_manager.LAST_USER_FILE,
                 profile_store.PROFILE_PATH)
    app = None
    try:
        app, first, second = build_app(tmp)

        print("\n[1] Вкладки «Профиль» больше нет")
        tabs = []
        try:
            tabs = [str(v) for v in app.tabs._segmented_button.cget("values")]
        except Exception as exc:
            print("   (вкладки не прочитались: %s)" % exc)
        check("вкладка «Профиль» не создана",
              not hasattr(app, "profile_tab") or app.profile_tab is None,
              getattr(app, "profile_tab", "нет атрибута"))
        check("«Чат» и «Карта» на месте",
              "Чат" in tabs and "Карта" in tabs, tabs)

        print("\n[2] Профиль живёт в панели «Пользователи»")
        app.open_users_panel()
        for _ in range(10):
            app.window.update()
        panel = app.users_panel
        check("профиль сначала закрыт", panel.profile_open is False)
        check("рамка профиля создана", panel.profile_box is not None)
        check("профиль НЕ видно без клика",
              not panel.profile_visible(), panel.profile_visible())

        print("\n[3] Имя в строке — кликабельное, с ховером")
        names = find_name_labels(panel)
        check("имя найдено и оно кликабельное (hand2)", bool(names), names)
        label = names[0][1]
        before = str(label.cget("fg_color"))
        panel._name_hover(label, True)
        hovered = str(label.cget("fg_color"))
        panel._name_hover(label, False)
        after = str(label.cget("fg_color"))
        check("при наведении фон меняется", hovered != before, (before, hovered))
        check("без наведения фон прозрачный", after != hovered, (hovered, after))

        print("\n[4] Клик по имени открывает профиль ЭТОГО ученика")
        active_before = (app.current_user or {}).get("id")
        target = None
        for row_user in user_manager.list_users():
            if str(row_user.get("name")) == names[-1][0]:
                target = row_user
        if target is None:
            target = user_manager.list_users()[0]
        label = [w for t, w in names if t == str(target.get("name"))]
        label = label[0] if label else names[-1][1]
        # CTkLabel.bind вешает обработчик на внутренний canvas, поэтому клик
        # генерируем именно по нему (так же, как это делает настоящая мышь).
        try:
            label._canvas.event_generate("<Button-1>")
        except Exception:
            label.event_generate("<Button-1>")
        for _ in range(15):
            app.window.update()
        check("страница профиля открыта", panel.profile_open is True,
              panel.profile_open)
        check("профиль видно", panel.profile_visible(), panel.profile_visible())
        container = getattr(panel.list_frame, "_parent_frame", panel.list_frame)
        check("список скрыт", not container.winfo_manager(),
              container.winfo_manager())
        check("активный ученик НЕ переключился",
              (app.current_user or {}).get("id") == active_before,
              ((app.current_user or {}).get("id"), active_before))

        print("\n[5] Сводка собрана по данным этого ученика")
        texts = []
        stack = [panel.profile_box]
        while stack:
            widget = stack.pop()
            try:
                stack.extend(widget.winfo_children())
            except Exception:
                pass
            try:
                value = str(widget.cget("text"))
            except Exception:
                value = ""
            if value:
                texts.append(value)
        joined = " ".join(texts)
        check("в сводке есть имя ученика",
              str(target.get("name")) in joined, texts[:6])
        check("в сводке есть его уровень",
              user_manager.level_label(target.get("level")) in joined,
              (user_manager.level_label(target.get("level")), texts[:8]))
        check("в сводке есть рассказ про слова/уроки",
              any(word in joined for word in ("Слов", "Занятий", "Ошибки")),
              texts[:10])

        print("\n[6] «К списку» возвращает список")
        panel.close_profile()
        for _ in range(10):
            app.window.update()
        check("страница профиля закрыта", panel.profile_open is False)
        container = getattr(panel.list_frame, "_parent_frame", panel.list_frame)
        check("список снова виден", bool(container.winfo_manager()),
              container.winfo_manager())
        check("профиль больше не видно", not panel.profile_visible())
    finally:
        try:
            if app is not None:
                app.on_closing()
        except Exception:
            pass
        user_manager.PROFILES_DIR, user_manager.LAST_USER_FILE, \
            profile_store.PROFILE_PATH = real_dirs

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
