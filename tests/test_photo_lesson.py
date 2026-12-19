# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_PHOTO_LESSON.PY — фото = отдельный урок блока (§107/§109)
# =========================================================
#   python tests\test_photo_lesson.py
#
# Решения ученика:
#   02.12.2026 (§107) — «фото отдельным уроком 1.6 и так во всех блоках»;
#   03.12.2026 (§109) — «не надо давать названия по содержанию фото! это
#   является подсказкой, нужно писать на английском что это за урок, то есть
#   какая это тема урока!».
#
# Поэтому: картинка ПРИВЯЗАНА в плане (поле picture), а название — ТЕМА
# блока по-английски («Photo: Saying Hi»), а не описание того, что видно на
# фото («Photo: two men shake hands») — описание было готовой подсказкой.
#
# Проверяем:
#   1) в КАЖДОМ блоке есть урок типа «photo»;
#   2) у Пустыни он 1.13 … 9.7 (§158: в блоке 1 15 уроков),
#      id уроков не сдвинуты;
#   3) у фото-урока есть ключ картинки из каталога;
#   4) название = «Photo: » + ТЕМА блока, по-английски, и не описывает фото;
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


def photo_of(point):
    """Урок-фото блока (§111: он ПЕРЕД петлёй, последняя — петля)."""
    for row in PM.lessons_of(point["id"]):
        if str((row or {}).get("type")) == "photo":
            return row
    return {}


# §109: сверять название с описанием картинки БОЛЬШЕ НЕ НАДО — название теперь
# про ТЕМУ урока, а не про фото. Описания картинок глазами модели остались в
# logs/_look_all.txt: по ним привязаны ключи (поле picture в плане).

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


print("=== [1] фото-урок в КАЖДОМ блоке, петля — последняя (§111) ===")
blocks = list(all_blocks())
no_photo = [p["id"] for _l, p in blocks
            if "photo" not in [str((r or {}).get("type"))
                               for r in PM.lessons_of(p["id"])]]
check("во всех %d блоках есть фото-урок" % len(blocks), not no_photo,
      no_photo[:5])
bad_last = [p["id"] for _l, p in blocks
            if str((PM.lessons_of(p["id"])[-1] or {}).get("type")) != "loop"]
check("петля — последний урок каждого блока", not bad_last, bad_last[:5])
# 04.12.2026: перед петлёй теперь «Слова: помню», а фото стоит перед ним.
bad_before = [p["id"] for _l, p in blocks
              if [str((r or {}).get("type")) for r in PM.lessons_of(p["id"])][-3:]
              != ["photo", "words_check", "loop"]]
check("порядок: фото -> слова: помню -> петля", not bad_before,
      bad_before[:5])
print("=== [2] у Пустыни фото 1.13, слова 1.12 и 1.14, петля 1.15 ===")
desert = PM.lessons_of("point_1")
check("блок 1: 1.12 (учу), 1.13 (фото), 1.14 (помню), 1.15 (петля)",
      [str((r or {}).get("code")) for r in desert][-4:]
      == ["1.12", "1.13", "1.14", "1.15"],
      [str((r or {}).get("code")) for r in desert])
check("номер фото на экране — 1.13",
      str(photo_of(PM.get_point("point_1")).get("code")) == "1.13",
      str(photo_of(PM.get_point("point_1")).get("code")))
check("номер петли на экране — 1.15",
      str((desert[-1] or {}).get("code")) == "1.15")
block9 = PM.lessons_of("point_9")
check("блок 9: фото — 9.7, петля — 9.9",
      [str((r or {}).get("code")) for r in block9][-3:] == ["9.7", "9.8", "9.9"],
      [str((r or {}).get("code")) for r in block9])
old = ["1.1", "1.2", "1.3", "1.4", "1.5", "2.1", "2.4", "9.5"]
check("старые уроки Пустыни на месте",
      not [i for i in old if not PM.get_lesson(i)])

print("=== [3] картинка привязана ключом ===")
catalog = picture_task.load_catalog()
no_key, unknown, bad_prefix = [], [], []
for _loc, point in blocks:
    photo = photo_of(point)
    key = str(photo.get("picture") or "")
    title = str(photo.get("title") or "")
    if not key:
        no_key.append(photo.get("id"))
        continue
    if key not in catalog:
        unknown.append((photo.get("id"), key))
    if not title.startswith("Photo: "):
        bad_prefix.append((photo.get("id"), title))
check("у каждого фото-урока есть ключ картинки", not no_key, no_key[:5])
check("ключ есть в каталоге картинок", not unknown, unknown[:5])
check("название начинается с «Photo: »", not bad_prefix, bad_prefix[:5])

print("=== [4] §109: название = ТЕМА блока, а не описание фото ===")
not_topic, cyrillic, photo_words = [], [], []
# слова, которые описывают КАРТИНКУ, а не тему урока (так было в §108)
PICTURE_WORDS = ("shake", "hands", "tram", "brush", "huts", "chairs",
                 "bacon", "egg", "bike", "shirts", "umbrellas", "flags")
for _loc, point in blocks:
    photo = photo_of(point)
    title = str(photo.get("title") or "")
    topic = str(point.get("block_title") or "")
    if title != "Photo: " + topic:
        not_topic.append((photo.get("id"), title, topic))
    if any((chr(0x410) <= ch <= chr(0x44F)) for ch in title):
        cyrillic.append((photo.get("id"), title))
    low = title.lower()
    hit = [w for w in PICTURE_WORDS if w in low]
    if hit:
        photo_words.append((photo.get("id"), title, hit))
check("название = «Photo: » + тема блока", not not_topic, not_topic[:3])
check("название по-английски (кириллицы нет)", not cyrillic, cyrillic[:3])
check("в названии НЕТ описания картинки", not photo_words, photo_words[:3])
# одинаковых названий в одной локации быть не должно: иначе не отличить
for loc_id in ("desert", "forest", "city"):
    titles = [str((photo_of(p) or {}).get("title"))
              for p in PM.points_of(loc_id)]
    check("%s: названия фото-уроков не повторяются" % loc_id,
          len(set(titles)) == len(titles), titles)

print("=== [5] картинки разнесены, а не «первая по алфавиту» ===")
for loc_id in ("desert", "city", "forest"):
    keys = [str((photo_of(p) or {}).get("picture") or "")
            for p in PM.points_of(loc_id)]
    check("%s: разные картинки (>= 5 из 9)" % loc_id,
          len(set(keys)) >= 5, keys)
desert_keys = [str((photo_of(p) or {}).get("picture") or "")
               for p in PM.points_of("desert")]
check("в Пустыне картинки одного уровня A0",
      all(k.startswith("a0/") for k in desert_keys), desert_keys)
city_keys = [str((photo_of(p) or {}).get("picture") or "")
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

print("=== [8] ошибки фото идут В ИТОГ урока (§108/§110) ===")
src = open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8").read()
start = src.find("def _apply_picture_check(")
body = src[start:src.find("\n    def ", start + 10)]
check("ошибки копятся в итог (через общий слив §110)",
      "_note_corrections" in body, body[-200:])
check("ошибки идут в базу профиля",
      "_remember_photo_mistakes" in body)
check("задание всё равно сдано (правки не наказывают)",
      "changes" in body and "_note_corrections" in body)

print()
if FAILED:
    print("\u274c ПРОВАЛОВ: %d" % len(FAILED))
    for name in FAILED:
        print("   - " + name)
    sys.exit(1)
print("\u2705 Все проверки зелёные")
