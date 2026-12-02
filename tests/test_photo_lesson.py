# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_PHOTO_LESSON.PY — фото = отдельный урок блока (§107/§108)
# =========================================================
#   python tests\test_photo_lesson.py
#
# Решения ученика:
#   02.12.2026 (§107) — «фото отдельным уроком 1.6 и так во всех блоках»;
#   02.12.2026 (§108) — «давать названия уроков согласно их теме, а не от
#   балды».
#
# Живая жалоба: урок назывался «Photo: Saying Hi», а на фото — двое мужчин
# жмут руки между флагами. Связи с «Hello / Hi» нет.
# Теперь: картинка ПРИВЯЗАНА в плане (поле picture), а название описывает
# именно её и сверено глазами модели (logs/_look_all.txt).
#
# Проверяем:
#   1) в КАЖДОМ блоке есть урок типа «photo», и он последний;
#   2) у Пустыни он 1.6 … 9.7, id старых уроков не сдвинуты;
#   3) у фото-урока есть ключ картинки и название из таблицы названий;
#   4) название совпадает с тем, что на картинке (сверка по описаниям);
#   5) картинки не повторяются «по алфавиту», а разнесены по блокам;
#   6) тип «photo»: голос + текст, одно задание;
#   7) зачёт фото закрывает урок, модель не зовётся.
# Без Tk.
# =========================================================

import json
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
import picture_task                                     # noqa: E402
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


def all_blocks():
    for loc_id in PM.location_ids():
        for point in PM.points_of(loc_id):
            yield loc_id, point


# То, что ДЕЙСТВИТЕЛЬНО на картинках — описания получила сама модель
# (mmproj), logs/_probe_look_all.py. Ключевые слова названия должны реально
# встречаться в описании: иначе название врёт про картинку.
SEEN = {
    "a0/breakfast-table": "fried egg and bacon on toast on a plate",
    "a0/classroom": "bright classroom with desks, whiteboard, bookshelves",
    "a0/family-photo": "three people walk across a wooden boardwalk, trees",
    "a0/market-stall": "street market vendors display fresh produce on stalls",
    "a0/people-greeting": "two men shake hands between flags",
    "a1/autumn-park": "red tree stands in a large overcast park",
    "a1/bicycle-street": "black mountain bike parked on a stone wall, ocean",
    "a1/clothes-rack": "colorful shirts hang on a rack with a price tag",
    "a1/forest-path": "sunlight through trees onto a dirt path",
    "a1/house-outside": "two-story houses with blue and yellow facades",
    "a1/river-bridge": "a small bridge crosses a dry earthen area",
    "a2/bus-stop": "a white and blue tram waits under a station roof",
    "a2/cafe-inside": "bright modern cafe interior with wooden counter",
    "a2/city-street": "people walk under umbrellas on a wet city street",
    "a2/football-field": "football players march onto a green field",
    "a2/mountain-village": "huts surround large rocks on a dry hilly landscape",
    "a2/night-market": "night street scene with brightly lit food stalls",
    "a2/phones-shop": "a motorola smartphone and price tags are displayed",
    "a2/railway-station": "a blue and yellow train sits on tracks at a station",
    "a2/seashore": "beach with rows of blue chairs under a cloudy sky",
    "a2/store-inside": "colorful brush handles displayed on a shelf",
}

# слово из названия → должно быть в описании картинки
TITLE_MUST = {
    "breakfast": "egg",
    "classroom": "classroom",
    "family": "people",
    "market": "market",
    "fruit": "produce",
    "shake": "hands",
    "autumn": "tree",
    "bicycle": "bike",
    "shirts": "shirts",
    "path": "path",
    "houses": "houses",
    "bridge": "bridge",
    "tram": "tram",
    "cafe": "cafe",
    "street": "street",
    "players": "players",
    "huts": "huts",
    "night": "night",
    "phone": "smartphone",
    "food": "stalls",
    "stalls": "stalls",
    "train": "train",
    "chairs": "chairs",
    "brushes": "brush",
}


print("=== [1] фото-урок в КАЖДОМ блоке и он последний ===")
blocks = list(all_blocks())
no_photo = [p["id"] for _l, p in blocks
            if "photo" not in [str((r or {}).get("type"))
                               for r in PM.lessons_of(p["id"])]]
check("во всех %d блоках есть фото-урок" % len(blocks), not no_photo,
      no_photo[:5])
bad_last = [p["id"] for _l, p in blocks
            if str(PM.lessons_of(p["id"])[-1].get("type")) != "photo"]
check("фото — последний урок каждого блока", not bad_last, bad_last[:5])

print("=== [2] у Пустыни 1.6, старые id не сдвинуты ===")
desert = PM.lessons_of("point_1")
check("блок 1: … 1.5, 1.6",
      [str((r or {}).get("id")) for r in desert][-2:] == ["1.5", "1.6"],
      [str((r or {}).get("id")) for r in desert])
check("номер на экране — 1.6",
      str((desert[-1] or {}).get("code")) == "1.6")
block9 = PM.lessons_of("point_9")
check("блок 9 (с проверкой): фото — 9.7",
      str((block9[-1] or {}).get("code")) == "9.7",
      [str((r or {}).get("code")) for r in block9])
old = ["1.1", "1.2", "1.3", "1.4", "1.5", "2.1", "2.5", "9.6"]
check("старые уроки Пустыни на месте",
      not [i for i in old if not PM.get_lesson(i)])

print("=== [3] картинка привязана, название из таблицы ===")
catalog = picture_task.load_catalog()
no_key, bad_title, unknown = [], [], []
for _loc, point in blocks:
    photo = PM.lessons_of(point["id"])[-1]
    key = str(photo.get("picture") or "")
    title = str(photo.get("title") or "")
    if not key:
        no_key.append(photo.get("id"))
        continue
    if key not in catalog:
        unknown.append((photo.get("id"), key))
        continue
    if not title.startswith("Photo: ") or title == "Photo: " + point["block_title"]:
        bad_title.append((photo.get("id"), title))
check("у каждого фото-урока есть ключ картинки", not no_key, no_key[:5])
check("ключ есть в каталоге картинок", not unknown, unknown[:5])
check("название НЕ копирует название блока", not bad_title, bad_title[:5])
check("название начинается с «Photo: »",
      all(str((PM.lessons_of(p["id"])[-1] or {}).get("title")).startswith(
          "Photo: ") for _l, p in blocks))

print("=== [4] название не врёт про картинку ===")
liars = []
for _loc, point in blocks:
    photo = PM.lessons_of(point["id"])[-1]
    key = str(photo.get("picture") or "")
    title = str(photo.get("title") or "").lower()
    seen = SEEN.get(key, "")
    if not seen:
        continue
    words = [w.strip(":,.").lower() for w in title.replace("Photo:", "").split()]
    for word in words:
        must = TITLE_MUST.get(word)
        if must and must not in seen:
            liars.append((photo.get("id"), title, word, must, seen))
check("каждое слово названия есть на картинке", not liars, liars[:3])
check("в таблице описаний все ключи, что в плане",
      not [k for _l, p in blocks
           for k in [str((PM.lessons_of(p["id"])[-1] or {}).get("picture"))]
           if k and k not in SEEN])

print("=== [5] картинки разнесены, а не «первая по алфавиту» ===")
for loc_id in ("desert", "city", "forest"):
    keys = [str((PM.lessons_of(p["id"])[-1] or {}).get("picture") or "")
            for p in PM.points_of(loc_id)]
    check("%s: разные картинки (>= 5 из 9)" % loc_id,
          len(set(keys)) >= 5, keys)
desert_keys = [str((PM.lessons_of(p["id"])[-1] or {}).get("picture") or "")
               for p in PM.points_of("desert")]
check("в Пустыне картинки одного уровня A0",
      all(k.startswith("a0/") for k in desert_keys), desert_keys)
city_keys = [str((PM.lessons_of(p["id"])[-1] or {}).get("picture") or "")
             for p in PM.points_of("city")]
check("в городе (A2) картинки уровня A2, не A0",
      all(k.startswith("a2/") for k in city_keys), city_keys)

print("=== [6] тип «photo» в движке урока ===")
check("метка типа — «фото»", lesson_mod.type_label("photo") == "фото")
check("канал: голос и текст",
      lesson_mod.allowed_inputs("photo") == {"voice", "text"})
check("заданий ровно одно", lesson_mod.tasks_for("photo") == 1)
check("это фото-урок", lesson_mod.is_photo_lesson("photo") is True)
check("speaking фото-уроком не считается",
      lesson_mod.is_photo_lesson("speaking") is False)
check("фото не экзамен", lesson_mod.is_check_lesson("photo") is False)
check("фото не рассказ", lesson_mod.is_story_lesson("photo") is False)

print("=== [7] зачёт фото закрывает урок ===")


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
check("обычный урок фото-зачёт не трогает",
      app._credit_photo_lesson("a classroom") is False)
check("и _credit_task не звался", not app.credited, app.credited)

print("=== [8] ошибки фото идут В ИТОГ урока (§108) ===")
src = open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8").read()
start = src.find("def _apply_picture_check(")
body = src[start:src.find("\n    def ", start + 10)]
check("ошибки копятся в итог", "_note_mistakes" in body, body[-200:])
check("ошибки идут в базу профиля",
      "_remember_photo_mistakes" in body)
check("задание всё равно сдано (правки не наказывают)",
      "changes" in body and "_note_mistakes" in body)

print()
if FAILED:
    print("\u274c ПРОВАЛОВ: %d" % len(FAILED))
    for name in FAILED:
        print("   - " + name)
    sys.exit(1)
print("\u2705 Все проверки зелёные")
