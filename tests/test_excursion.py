# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_EXCURSION.PY — экскурс-гид при первом запуске (§201)
# =========================================================
#   python tests\test_excursion.py        (нужно окно Windows: раздел [4])
#
# Решение ученика 05.12.2026: «при первом запуске ЭКСКУРС». Новый ученик
# не знает, где что: где писать, где говорить, где карта, где слова.
#
# Проверяем:
#   1) шаги: 8–10 штук, у каждого якорь из списка окон, без повторов,
#      с заголовком и текстом; текст короткий (панель, а не простыня);
#   2) флаг в профиле ученика (excursion_done): у КАЖДОГО свой, счётчик
#      занятий не трогаем;
#   3) EnglishTeacherApp: при первом запуске экскурс один раз, второй раз
#      не приходит; пока идёт урок — не лезет;
#   4) живое окно Tk: панель показывает шаг, кнопка «Далее» ведёт вперёд,
#      на последнем шаге — «Готово»; подсветка ставится и снимается;
#      «Пропустить» закрывает и зовёт on_finish.
# =========================================================

import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import excursion                                             # noqa: E402
import profile_store                                         # noqa: E402
import user_manager                                          # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


class TempProfiles:
    """Временная папка профилей: живые profiles/ не трогаем."""

    def __enter__(self):
        self.dir = tempfile.mkdtemp(prefix="et_exc_")
        self.real_dir = user_manager.PROFILES_DIR
        self.real_last = user_manager.LAST_USER_FILE
        user_manager.PROFILES_DIR = self.dir
        user_manager.LAST_USER_FILE = os.path.join(self.dir, "last_user.txt")
        return self.dir

    def __exit__(self, *exc):
        user_manager.PROFILES_DIR = self.real_dir
        user_manager.LAST_USER_FILE = self.real_last
        shutil.rmtree(self.dir, ignore_errors=True)
        return False


# =========================================================
# 1. Шаги экскурса
# =========================================================
def test_steps():
    print("\n[1] Шаги экскурса")
    steps = excursion.steps()
    check("шагов 8–10", 8 <= len(steps) <= 10, len(steps))
    anchors = [s.get("anchor") for s in steps]
    check("якоря без повторов", len(set(anchors)) == len(anchors), anchors)
    unknown = [a for a in anchors if a not in excursion.ANCHORS]
    check("все якоря — из окна", not unknown, unknown)
    ids = [s.get("id") for s in steps]
    check("id без повторов", len(set(ids)) == len(ids), ids)
    for row in steps:
        ok = bool(str(row.get("title") or "").strip()) \
            and bool(str(row.get("text") or "").strip())
        check("шаг %s: есть заголовок и текст" % row.get("id"), ok, row)
        check("шаг %s: текст короткий (≤ 220 знаков)" % row.get("id"),
              len(str(row.get("text") or "")) <= 220,
              len(str(row.get("text") or "")))
    # то, что просил ученик: чат, поле ввода, нижние кнопки, карта, слова,
    # настройки, пользователи, полоса урока, «Выйти» — всё в экскурсе.
    text_all = " ".join(str(s.get("title") or "") + " " + str(s.get("text") or "")
                        for s in steps).lower()
    for word in ("чат", "ввода", "запись", "очистить", "пользовател",
                 "настройк", "карта", "слова", "полоса", "выйти"):
        check("экскурс говорит про «%s»" % word, word in text_all, word)
    check("anchor_of(0) — первый якорь", excursion.anchor_of(0) == anchors[0],
          excursion.anchor_of(0))
    check("anchor_of(999) — пусто", excursion.anchor_of(999) == "",
          excursion.anchor_of(999))
    # копии: порча списка снаружи не должна менять шаги
    copy = excursion.steps()
    copy[0]["title"] = "изменено"
    check("steps() отдаёт копии", excursion.steps()[0]["title"] != "изменено")


# =========================================================
# 2. Флаг в профиле ученика
# =========================================================
def test_flag():
    print("\n[2] Флаг excursion_done в профиле ученика")
    with TempProfiles():
        first = user_manager.create_user(name="Первый", gender="male",
                                         complete=True)
        second = user_manager.create_user(name="Второй", gender="female",
                                          complete=True)
        uid1, uid2 = first["id"], second["id"]
        profile_store.ensure_profile(uid1)
        profile_store.ensure_profile(uid2)
        default = profile_store.default_profile()
        check("в профиле по умолчанию поле есть", "excursion_done" in default,
              sorted(default)[:5])
        check("по умолчанию экскурс не пройден",
              excursion.is_done(uid1) is False, excursion.is_done(uid1))
        check("should_show → True", excursion.should_show(uid1) is True)

        before = profile_store.load(uid1)
        lessons_before = before.get("total_lessons")
        ok = excursion.mark_done(uid1)
        check("mark_done вернул True", ok is True, ok)
        check("флаг встал", excursion.is_done(uid1) is True)
        check("should_show → False", excursion.should_show(uid1) is False)

        path = profile_store.progress_path(uid1)
        raw = json.load(open(path, encoding="utf-8"))
        check("флаг лежит в файле прогресса", raw.get("excursion_done") is True,
              raw.get("excursion_done"))
        check("счётчик занятий не тронут",
              raw.get("total_lessons") == lessons_before,
              (raw.get("total_lessons"), lessons_before))
        # у каждого ученика свой флаг
        check("у второго ученика флага нет", excursion.is_done(uid2) is False,
              excursion.is_done(uid2))

        # 🔴 у КОГО УЖЕ ЕСТЬ ПРОЙДЕННЫЕ УРОКИ — экскурс не показываем:
        # «при первом запуске» (решение 05.12). Дамиль (40 уроков) и «Тест»
        # экскурс не увидят.
        check("has_progress: у нового ученика уроков нет",
              excursion.has_progress(uid2) is False)
        check("новому ученику экскурс нужен", excursion.should_show(uid2) is True)
        prof = profile_store.load(uid2)
        prof["completed_lessons"] = ["city/1.1", "city/1.2"]
        profile_store._write(prof, profile_store.progress_path(uid2))
        check("has_progress видит пройденные уроки",
              excursion.has_progress(uid2) is True)
        check("ученику с уроками экскурс НЕ показываем",
              excursion.should_show(uid2) is False)
        check("файлы разные",
              profile_store.progress_path(uid1) != profile_store.progress_path(uid2))


# =========================================================
# 3. Приложение: экскурс один раз, пока идёт урок — не лезет
# =========================================================
class _FakeWindow:
    def __init__(self):
        self.after_calls = []

    def after(self, ms, fn=None, *a):
        self.after_calls.append((ms, fn))
        return "job"


class _FakeLesson:
    def __init__(self, active=False):
        self.is_active = active


class _FakeBar:
    """Заглушка LessonBar: помнит, что ей велели показать."""

    def __init__(self, visible=False):
        self.visible = visible
        self.label_text = ""
        self.exit_btn = object()
        self.calls = []

    def set_lesson(self, label, kind, progress):
        self.calls.append(("set", label, kind, progress))
        self.label_text = " ".join(str(p) for p in (label, kind, progress) if p)
        self.visible = True

    def clear(self):
        self.calls.append(("clear",))
        self.label_text = ""
        self.visible = False


class _FakeGuide:
    """Заглушка ExcursionGuide: без Tk. Запоминает, что ей передали."""

    made = []

    def __init__(self, window, palette, targets=None, on_step=None,
                 on_finish=None, steps=None):
        self.targets = targets or {}
        self.on_step = on_step
        self.on_finish = on_finish
        self.finished = False
        _FakeGuide.made.append(self)

    def finish(self):
        self.finished = True
        cb, self.on_finish = self.on_finish, None
        if cb is not None:
            cb()


def _fake_app(uid, profile_ready=True, lesson_active=False):
    from ui.app import EnglishTeacherApp

    app = EnglishTeacherApp.__new__(EnglishTeacherApp)
    app.window = _FakeWindow()
    app.palette = {"accent": "#7C5CFF"}
    app.profile_ready = profile_ready
    app.lesson = _FakeLesson(active=lesson_active)
    app.current_user = {"id": uid, "name": "Ученик"}
    app.chat_view = object()
    app.input_bar = object()
    app.map_view = object()
    app.vocab_home = object()
    app.lesson_bar = _FakeBar(visible=False)
    app.control_bar = type("B", (), {"record_btn": object(), "clear_btn": object(),
                                     "users_btn": object(),
                                     "settings_btn": object()})()
    app.tabs = type("T", (), {"set": lambda self, name: None,
                               "calls": []})()
    app._excursion = None
    return app


def test_app():
    print("\n[3] EnglishTeacherApp: экскурс при первом запуске")
    import ui.app as app_mod

    saved = app_mod.ExcursionGuide
    app_mod.ExcursionGuide = _FakeGuide
    try:
        with TempProfiles():
            user = user_manager.create_user(name="Ученик", gender="male",
                                            complete=True)
            uid = user["id"]
            profile_store.ensure_profile(uid)

            _FakeGuide.made = []
            app = _fake_app(uid)
            shown = app._maybe_start_excursion()
            check("первый запуск: экскурс показан", shown is True, shown)
            check("создана одна панель", len(_FakeGuide.made) == 1,
                  len(_FakeGuide.made))
            guide = _FakeGuide.made[0]
            check("панели переданы якоря окна",
                  all(k in guide.targets for k in
                      ("chat", "input", "record", "clear", "users",
                       "settings", "map", "vocab", "lesson_bar", "exit")),
                  sorted(guide.targets))
            check("полосы урока нет — её не подсвечиваем",
                  guide.targets.get("lesson_bar") is None
                  and guide.targets.get("exit") is None)

            check("пока экскурс открыт — второй раз не открываем",
                  app._maybe_start_excursion() is True)

            guide.finish()          # «Готово» / «Пропустить»
            check("после закрытия флаг встал", excursion.is_done(uid) is True)
            check("после закрытия панель забыта", app._excursion is None)
            check("после закрытия урок взводим (after)",
                  any(call[0] == 200 for call in app.window.after_calls),
                  app.window.after_calls)

            check("второй запуск: экскурса нет",
                  app._maybe_start_excursion() is False)

            # шаги 9–10: полоса урока показывается ОБРАЗЦОМ (§201, снимок)
            third = user_manager.create_user(name="Третий", gender="male",
                                             complete=True)
            profile_store.ensure_profile(third["id"])
            _FakeGuide.made = []
            app3 = _fake_app(third["id"])
            app3._excursion_bar_demo = False
            check("экскурс для третьего ученика",
                  app3._maybe_start_excursion() is True)
            guide3 = _FakeGuide.made[0]
            got = app3._excursion_step("lesson_bar")
            check("шаг «полоса урока»: полоса показана образцом",
                  app3.lesson_bar.visible is True, app3.lesson_bar.calls)
            check("образец подписан «Урок 1.1 · говорение · Задание 1/5»",
                  app3.lesson_bar.label_text
                  == "Урок 1.1 говорение Задание 1/5",
                  app3.lesson_bar.label_text)
            check("шаг «полоса урока»: подсвечиваем её", got is app3.lesson_bar)
            got_exit = app3._excursion_step("exit")
            check("шаг «Выйти»: подсвечиваем кнопку в полосе",
                  got_exit is app3.lesson_bar.exit_btn, got_exit)
            app3._excursion_step("chat")
            check("вернулись к «Чату»: образец полосы убран",
                  app3.lesson_bar.visible is False, app3.lesson_bar.calls)
            app3._excursion_step("exit")
            guide3.finish()
            check("экскурс закрыт: образца полосы на экране нет",
                  app3.lesson_bar.visible is False, app3.lesson_bar.calls)

            # во время урока полосу не подменяем
            busy2 = _fake_app(uid, lesson_active=False)
            busy2.lesson.is_active = True
            busy2.lesson_bar.visible = True
            before_calls = len(busy2.lesson_bar.calls)
            busy2._excursion_demo_bar(True)
            check("на идущем уроке образец полосы не ставим",
                  len(busy2.lesson_bar.calls) == before_calls
                  and busy2.lesson_bar.visible is True,
                  busy2.lesson_bar.calls)

            # пока идёт урок — экскурс не лезет
            other = user_manager.create_user(name="Второй", gender="female",
                                             complete=True)
            profile_store.ensure_profile(other["id"])
            busy = _fake_app(other["id"], lesson_active=True)
            check("во время урока экскурс не показываем",
                  busy._maybe_start_excursion() is False)

            # профиль не полон — тоже не лезет
            notready = _fake_app(other["id"], profile_ready=False)
            check("без полного профиля экскурс не показываем",
                  notready._maybe_start_excursion() is False)

            # смена ученика закрывает чужой экскурс
            app2 = _fake_app(other["id"])
            _FakeGuide.made = []
            check("экскурс для второго ученика", app2._maybe_start_excursion())
            guide2 = _FakeGuide.made[0]
            app2._close_excursion()
            check("_close_excursion закрывает панель", guide2.finished is True)
            check("_close_excursion не взводит урок",
                  not app2.window.after_calls, app2.window.after_calls)
    finally:
        app_mod.ExcursionGuide = saved


# =========================================================
# 4. Живое окно: панель, подсветка, «Далее» / «Пропустить»
# =========================================================
def test_window():
    print("\n[4] Живое окно Tk: панель экскурса")
    import customtkinter as ctk
    import theme
    from ui.widgets.excursion import ExcursionGuide

    palette = theme.palette("dark")
    root = ctk.CTk()
    root.geometry("900x600+40+40")
    try:
        first = ctk.CTkFrame(root, fg_color=palette["surface"], corner_radius=12,
                             width=220, height=60)
        first.place(x=20, y=20)
        second = ctk.CTkFrame(root, fg_color=palette["surface"], corner_radius=12,
                              width=220, height=60)
        second.place(x=260, y=20)
        steps = [
            {"id": "a", "anchor": "a", "title": "Шаг А", "text": "Первый."},
            {"id": "b", "anchor": "b", "title": "Шаг Б", "text": "Второй."},
            {"id": "c", "anchor": "c", "title": "Шаг В", "text": "Третий."},
        ]
        seen = []
        done = []
        guide = ExcursionGuide(root, palette,
                               targets={"a": first, "b": second},
                               on_step=lambda anchor: seen.append(anchor) or None,
                               on_finish=lambda: done.append(True),
                               steps=steps)
        root.update_idletasks()
        check("панель создана", guide.frame is not None)
        check("заголовок первого шага", guide.title_lbl.cget("text") == "Шаг А",
              guide.title_lbl.cget("text"))
        check("счётчик «1 / 3»", guide.counter_lbl.cget("text") == "1 / 3",
              guide.counter_lbl.cget("text"))
        check("кнопка «Далее»", guide.next_btn.cget("text") == "Далее",
              guide.next_btn.cget("text"))
        check("on_step получил якорь", seen[:1] == ["a"], seen)
        check("первый элемент подсвечен", first.cget("border_width") == 3,
              first.cget("border_width"))
        check("второй элемент пока не тронут", second.cget("border_width") != 3,
              second.cget("border_width"))

        guide.next()
        root.update_idletasks()
        check("шаг 2: заголовок", guide.title_lbl.cget("text") == "Шаг Б")
        check("шаг 2: счётчик «2 / 3»", guide.counter_lbl.cget("text") == "2 / 3")
        check("подсветка перешла на второй",
              second.cget("border_width") == 3 and first.cget("border_width") != 3,
              (first.cget("border_width"), second.cget("border_width")))

        guide.next()
        root.update_idletasks()
        check("шаг 3 без цели: подсветки нет", guide.lit == 0, guide.lit)
        check("на последнем шаге кнопка «Готово»",
              guide.next_btn.cget("text") == "Готово",
              guide.next_btn.cget("text"))

        guide.next()               # «Готово» закрывает
        check("панель закрылась", guide.active() is False)
        check("on_finish позван один раз", len(done) == 1, done)

        # «Пропустить»: закрывает сразу, подсветка снята
        done2 = []
        guide2 = ExcursionGuide(root, palette, targets={"a": first},
                                on_finish=lambda: done2.append(True), steps=steps)
        root.update_idletasks()
        check("вторая панель подсветила первый", first.cget("border_width") == 3)
        guide2.skip()
        check("«Пропустить» закрыл панель", guide2.active() is False)
        check("«Пропустить» снял подсветку", first.cget("border_width") != 3,
              first.cget("border_width"))
        check("«Пропустить» позвал on_finish", len(done2) == 1, done2)
    finally:
        try:
            root.destroy()
        except Exception:
            pass


# =========================================================
# 5. Панель не накрывает то, о чём говорит (снимок экрана 19.12)
# =========================================================
def _rect(widget, window):
    return (widget.winfo_rootx() - window.winfo_rootx(),
            widget.winfo_rooty() - window.winfo_rooty(),
            widget.winfo_width(), widget.winfo_height())


def _overlap(a, b):
    return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0]
                or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])


def test_geometry():
    print("\n[5] Панель встаёт РЯДОМ с якорем и не вылезает за окно")
    import customtkinter as ctk
    import theme
    from ui.widgets.excursion import ExcursionGuide

    palette = theme.palette("dark")
    root = ctk.CTk()
    root.geometry("900x600+60+60")
    try:
        # кнопка внизу справа — как «Настройки» в окне приложения
        button = ctk.CTkButton(root, text="Настройки", width=124, height=42,
                               fg_color=palette["btn"],
                               hover_color=palette["btn_hover"],
                               border_width=1, border_color=palette["border"])
        button.place(x=740, y=540)
        big = ctk.CTkFrame(root, fg_color=palette["surface"], corner_radius=12,
                           width=860, height=380)
        big.place(x=20, y=60)
        root.update()

        steps = [
            {"id": "b", "anchor": "b", "title": "Кнопка",
             "text": "Про кнопку внизу справа."},
            {"id": "g", "anchor": "g", "title": "Большой блок",
             "text": "Про большой блок."},
        ]
        guide = ExcursionGuide(root, palette,
                               targets={"b": button, "g": big}, steps=steps)
        root.update()
        panel = _rect(guide.frame, root)
        anchor = _rect(button, root)
        ww, wh = root.winfo_width(), root.winfo_height()
        check("панель не накрывает кнопку", not _overlap(panel, anchor),
              (panel, anchor))
        check("панель внутри окна (шаг 1)",
              panel[0] >= 0 and panel[1] >= 0
              and panel[0] + panel[2] <= ww and panel[1] + panel[3] <= wh,
              (panel, ww, wh))
        check("панель НАД кнопкой", panel[1] + panel[3] <= anchor[1] + 1,
              (panel, anchor))

        guide.next()
        root.update()
        panel = _rect(guide.frame, root)
        big_rect = _rect(big, root)
        check("шаг 2: панель внутри большого блока",
              panel[0] >= big_rect[0] and panel[1] >= big_rect[1]
              and panel[0] + panel[2] <= big_rect[0] + big_rect[2]
              and panel[1] + panel[3] <= big_rect[1] + big_rect[3],
              (panel, big_rect))
        check("шаг 2: панель внутри окна",
              panel[0] >= 0 and panel[1] >= 0
              and panel[0] + panel[2] <= ww and panel[1] + panel[3] <= wh,
              (panel, ww, wh))
        guide.finish()
        # без якоря панель всё равно должна быть видна в окне
        guide2 = ExcursionGuide(root, palette, targets={}, steps=steps)
        root.update()
        panel = _rect(guide2.frame, root)
        check("без якоря панель в углу окна, а не за ним",
              panel[0] >= 0 and panel[1] >= 0
              and panel[0] + panel[2] <= ww and panel[1] + panel[3] <= wh,
              (panel, ww, wh))
        guide2.finish()
    finally:
        try:
            root.destroy()
        except Exception:
            pass


# =========================================================
# 6. Цвет уголков панели (замечание ученика 19.12.2026)
# =========================================================
def test_corners():
    print("\n[6] Уголки панели — цвет того, что ПОД ней, а не фон окна")
    import customtkinter as ctk
    import theme
    from ui.widgets.excursion import ExcursionGuide

    palette = theme.palette("dark")
    root = ctk.CTk()
    root.configure(fg_color=palette["window"])
    root.geometry("900x560+80+80")
    try:
        # карточка чата (как left_frame в приложении) и чат внутри неё
        card = ctk.CTkFrame(root, fg_color=palette["surface"], width=640,
                            height=500, corner_radius=theme.R["card"],
                            border_width=1, border_color=palette["border"])
        card.place(x=20, y=20)
        chat = ctk.CTkFrame(card, fg_color=palette["chat_bg"], width=600,
                            height=200, corner_radius=theme.R["block"])
        chat.place(x=16, y=16)
        button = ctk.CTkButton(card, text="Настройки", width=124, height=42,
                               fg_color=palette["btn"],
                               hover_color=palette["btn_hover"],
                               border_width=1, border_color=palette["border"])
        button.place(x=460, y=440)
        raw = ExcursionGuide(root, palette, targets={"settings": button},
                             steps=[{"id": "settings", "anchor": "settings",
                                     "title": "Настройки", "text": "Про кнопку."}])
        root.update()
        raw.place()                     # окно разложилось — панель встала
        root.update()
        corners = raw.frame.cget("background_corner_colors")
        check("уголки панели заданы", bool(corners), corners)
        check("уголки — цвет карточки под панелью",
              bool(corners) and all(str(c).lower() == palette["surface"].lower()
                                    for c in corners), corners)
        check("ни один уголок не фон окна",
              bool(corners) and all(str(c).lower() != palette["window"].lower()
                                    for c in corners), corners)
        # под левым верхним углом оказался чат — уголок берёт ЕГО цвет
        chat.configure(height=460)
        root.update()
        raw.show(0)
        root.update()
        corners = raw.frame.cget("background_corner_colors")
        check("над чатом уголок — цвет чата",
              bool(corners) and str(corners[0]).lower() == palette["chat_bg"].lower(),
              corners)
        raw.finish()
    finally:
        try:
            root.destroy()
        except Exception:
            pass


def main():
    print("=" * 62)
    print("Экскурс-гид при первом запуске (§201)")
    print("=" * 62)
    test_steps()
    test_flag()
    test_app()
    test_window()
    test_geometry()
    test_corners()
    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED[:10]))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
