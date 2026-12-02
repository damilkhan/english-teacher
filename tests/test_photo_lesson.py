# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_PHOTO_LESSON.PY — фото = отдельный урок блока (§107)
# =========================================================
#   python tests\test_photo_lesson.py
#
# Решение ученика 02.12.2026: «давай задание с фото сделаем отдельным
# уроком 1.6 и так во всех блоках».
#
# Проверяем:
#   1) в КАЖДОМ блоке всех локаций есть урок типа «photo»;
#   2) у Пустыни он называется 1.6, 2.6 … 9.7 (у блока 9 шесть уроков);
#   3) фото-урок идёт ПОСЛЕДНИМ в блоке (автопереход → карта);
#   4) id существующих уроков не сдвинулись (прогресс не потерян);
#   5) тип «photo»: голос + текст, одно задание, метка «фото»;
#   6) зачёт фото закрывает урок (задание одно);
#   7) фото-урок не зовёт модель на старте (ведёт приложение).
# Без Tk.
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

import lesson as lesson_mod                             # noqa: E402
from progress_map import ProgressMap                    # noqa: E402
from ui.app import EnglishTeacherApp as App             # noqa: E402

PM = ProgressMap(os.path.join(ROOT, "knowledge_base"))

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


print("=== [1] фото-урок есть в КАЖДОМ блоке ===")
no_photo = []
for loc_id in PM.location_ids():
    for point in PM.points_of(loc_id):
        types_ = [str((row or {}).get("type") or "")
                  for row in PM.lessons_of(point["id"])]
        if "photo" not in types_:
            no_photo.append(point["id"])
check("во всех %d блоках есть фото-урок" % len(
    [p for l in PM.location_ids() for p in PM.points_of(l)]),
      not no_photo, no_photo[:5])

print("=== [2] последний урок блока — фото ===")
bad_last = [(point["id"],
             str((PM.lessons_of(point["id"])[-1] or {}).get("type")))
            for loc_id in PM.location_ids()
            for point in PM.points_of(loc_id)
            if str((PM.lessons_of(point["id"])[-1] or {}).get("type")) != "photo"]
check("фото — последний урок каждого блока", not bad_last, bad_last[:5])

print("=== [3] у Пустыни — 1.6 (как просил ученик) ===")
desert = PM.lessons_of("point_1")
ids = [str((row or {}).get("id") or "") for row in desert]
check("блок 1: … 1.5, 1.6", ids[-2:] == ["1.5", "1.6"], ids)
codes = [str((row or {}).get("code") or "") for row in desert]
check("номер на экране — 1.6", codes[-1] == "1.6", codes)
check("название с темой блока",
      "Photo" in str((desert[-1] or {}).get("title") or ""),
      (desert[-1] or {}).get("title"))
block9 = PM.lessons_of("point_9")
check("блок 9 (с проверкой): фото — 9.7",
      str((block9[-1] or {}).get("code")) == "9.7",
      [str((r or {}).get("code")) for r in block9])

print("=== [4] id старых уроков не сдвинулись ===")
old_ids = ["1.1", "1.2", "1.3", "1.4", "1.5", "2.1", "2.5", "9.6"]
missing = [i for i in old_ids if not PM.get_lesson(i)]
check("старые уроки Пустыни на месте", not missing, missing)
check("1.6 — новый урок", bool(PM.get_lesson("1.6")))
check("1.6 — тип photo",
      str((PM.get_lesson("1.6") or {}).get("type")) == "photo",
      (PM.get_lesson("1.6") or {}).get("type"))

print("=== [5] тип «photo» в движке урока ===")
check("метка типа — «фото»", lesson_mod.type_label("photo") == "фото",
      lesson_mod.type_label("photo"))
check("канал: голос и текст",
      lesson_mod.allowed_inputs("photo") == {"voice", "text"},
      lesson_mod.allowed_inputs("photo"))
check("микрофон нужен", lesson_mod.needs_microphone("photo") is True)
check("текст разрешён", lesson_mod.needs_text("photo") is True)
check("заданий ровно одно", lesson_mod.tasks_for("photo") == 1,
      lesson_mod.tasks_for("photo"))
check("это фото-урок", lesson_mod.is_photo_lesson("photo") is True)
check("speaking фото-уроком не считается",
      lesson_mod.is_photo_lesson("speaking") is False)
check("фото не считается экзаменом",
      lesson_mod.is_check_lesson("photo") is False)
check("фото не считается рассказом",
      lesson_mod.is_story_lesson("photo") is False)
check("у фото есть вступительная задача",
      bool(lesson_mod.opening_task("photo")),
      lesson_mod.opening_task("photo"))

print("=== [6] зачёт фото закрывает урок ===")


class FakeSession(object):
    def __init__(self, lesson_type="photo"):
        self.lesson_type = lesson_type
        self.is_active = True
        self.has_tasks = True
        self.tasks_done = 0
        self.tasks_marked = 0


def make_app(session):
    app = types.SimpleNamespace()
    app.lesson = types.SimpleNamespace(current=lambda: session)
    app.credited = []
    app._credit_task = lambda *_a, **_k: (app.credited.append(1), True)[1]
    app._credit_photo_lesson = types.MethodType(App._credit_photo_lesson, app)
    return app


app = make_app(FakeSession())
check("фото-урок: зачёт выдан", app._credit_photo_lesson("a classroom") is True)
check("зачёт прошёл через _credit_task", len(app.credited) == 1)

app = make_app(FakeSession(lesson_type="speaking"))
check("обычный урок фото-зачёт НЕ трогает",
      app._credit_photo_lesson("a classroom") is False)
check("и _credit_task не звался", not app.credited, app.credited)

print("=== [7] фото-урок не зовёт модель ===")
src = open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8").read()
anchor = src.find("if lesson_mod.is_photo_lesson(session.lesson_type):")
check("в _begin_lesson есть ветка фото-урока", anchor > 0)
tail = src[anchor:anchor + 400] if anchor > 0 else ""
check("ветка сразу отдаёт задание приложения",
      "_start_picture_task" in tail, tail[:120])
check("ветка не открывает диалог с моделью",
      "_open_lesson_dialog" not in tail, tail[:120])

print()
if FAILED:
    print("\u274c ПРОВАЛОВ: %d" % len(FAILED))
    for name in FAILED:
        print("   - " + name)
    sys.exit(1)
print("\u2705 Все проверки зелёные")
