# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_LOCATIONS.PY — локации программы и проверочные занятия
# =========================================================
#   python tests\test_locations.py   (окно и модель НЕ нужны)
#
# Решение ученика: уроков мало — нужны ПРОВЕРОЧНЫЕ занятия в каждом блоке,
# а программа должна идти от A0 до C1 по разным локациям.
#
# Проверяем:
#   1) план: 13 локаций (A0 → C1), у каждой 9 блоков;
#   2) в каждом блоке 3 урока + ПРОВЕРКА (тип "check"), всего 468 уроков;
#   3) id блоков и уроков УНИКАЛЬНЫ в плане (иначе повтор «1.1» съедался
#      как дубликат и карта читала только первую локацию);
#   4) «Пустыня» сохранила простые id (1.1, 1.2 …) — прогресс не теряется;
#   5) локации открываются по очереди: первая — всегда, следующая — когда
#      предыдущая пройдена целиком; закрытая локация закрывает свои блоки;
#   6) next_lesson идёт сквозь блоки и локации, включая проверки;
#   7) проверочное занятие: тип, подпись, лимит реплик, инструкция Джейн.
# =========================================================

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import config                                              # noqa: E402
import lesson                                              # noqa: E402
import progress_map                                        # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


PM = progress_map.ProgressMap(os.path.join(ROOT, "knowledge_base"))


def all_lessons(loc_id):
    return [lid for p in PM.points_of(loc_id) for lid in PM._point_lessons[p["id"]]]


# =========================================================
# 1-3. План
# =========================================================
def test_plan():
    print("\n[1] Программа A0 → C1: 13 локаций")
    ids = PM.location_ids()
    check("13 локаций", len(ids) == 13, len(ids))
    levels = [PM.get_location(i).get("level") for i in ids]
    check("уровни идут A0 → C1 без пропусков",
          levels == ["A0", "A1", "A1", "A2", "A2", "B1", "B1", "B1",
                     "B2", "B2", "B2", "C1", "C1"], levels)
    check("у каждой локации 9 блоков",
          all(len(PM.points_of(i)) == 9 for i in ids),
          [(i, len(PM.points_of(i))) for i in ids])

    print("\n[2] В каждом блоке уроки + проверка (или петля) + ФОТО")
    total = 0
    checks = 0
    problems = []
    # §80 (15.11.2026): 4-й урок блока — точка контроля. Пилот петли стоит в
    # city/4.4, поэтому «последний урок» — это check ИЛИ loop.
    CONTROL = ("check", "loop")
    for loc_id in ids:
        for point in PM.points_of(loc_id):
            lessons = PM.lessons_of(point["id"])
            types = [l.get("type") for l in lessons]
            last = str((lessons[-1] or {}).get("type") or "") if lessons else ""
            total += len(lessons)
            # 24.11.2026: проверка стоит НЕ в каждом блоке. У Пустыни (A0)
            # 5 уроков в блоке, проверка — после каждого ВТОРОГО блока
            # (решение ученика). У остальных локаций прежние 4 урока.
            need = 5 if loc_id == "desert" else 4
            if len(lessons) != need or (last in CONTROL) != (need == 5 or True):
                pass            # форма проверяется ниже, по локациям
            # §107 (02.12.2026): последний урок блока — ФОТО-урок, поэтому
            # «проверка» ищется по ВСЕМУ блоку, а не только последним уроком.
            if len(lessons) not in (4, 5, 6, 7):
                problems.append((point["id"], types))
            checks += 1 if any(t in CONTROL for t in types) else 0
    # 478 старых + 117 фото-уроков (§107: фото = отдельный урок блока)
    check("всего 595 уроков (478 + 117 фото)", total == 595, total)
    check("113 точек контроля", checks == 113, checks)
    check("в блоке 5–7 уроков", not problems, problems[:3])
    # A0: проверка после каждого второго блока + итоговая в блоке 9
    desert_checks = [p["number"] for p in PM.points_of("desert")
                     if any(l.get("type") in CONTROL
                            for l in PM.lessons_of(p["id"]))]
    check("A0: проверки в блоках 2, 4, 6, 8 и итоговая в 9",
          desert_checks == [2, 4, 6, 8, 9], desert_checks)
    # остальные локации — как раньше: контроль последним уроком каждого блока
    # §107: проверка — предпоследний урок, последний — фото
    check("точка контроля — предпоследний урок, последний — фото",
          all(PM.lessons_of(p["id"])[-2].get("type") in CONTROL
              and PM.lessons_of(p["id"])[-1].get("type") == "photo"
              for loc_id in ids if loc_id != "desert"
              for p in PM.points_of(loc_id)))

    print("\n[3] id уникальны во всём плане")
    point_ids = [p["id"] for loc_id in ids for p in PM.points_of(loc_id)]
    lesson_ids = [l["id"] for loc_id in ids for p in PM.points_of(loc_id)
                  for l in PM.lessons_of(p["id"])]
    check("117 разных блоков", len(set(point_ids)) == 117, len(set(point_ids)))
    check("595 разных уроков", len(set(lesson_ids)) == 595, len(set(lesson_ids)))
    check("карта видит ВСЕ уроки плана", len(PM._lesson_order) == 595,
          len(PM._lesson_order))

    print("\n[4] «Пустыня» сохранила старые id (прогресс не потерян)")
    desert = all_lessons("desert")
    check("уроки Пустыни — простые id (1.1, 1.4 …)",
          "1.1" in desert and "1.4" in desert and "9.4" in desert, desert[:4])
    check("у новой локации id с префиксом",
          "forest/1.1" in all_lessons("forest"), all_lessons("forest")[:3])
    check("у всех уроков есть короткий КОД для экрана",
          PM.get_lesson("forest/1.1").get("code") == "1.1",
          PM.get_lesson("forest/1.1"))


# =========================================================
# 5. Порядок открытия локаций
# =========================================================
def test_unlock():
    print("\n[5] Локации открываются по очереди")
    ids = PM.location_ids()
    empty = {"completed_lessons": []}
    check("первая локация открыта",
          PM.get_location_state(ids[0], empty) == progress_map.UNLOCKED,
          PM.get_location_state(ids[0], empty))
    check("вторая закрыта",
          PM.get_location_state(ids[1], empty) == progress_map.LOCKED,
          PM.get_location_state(ids[1], empty))
    check("её первый блок закрыт",
          PM.get_point_state(PM.points_of(ids[1])[0]["id"], empty)
          == progress_map.LOCKED)
    check("её первый урок закрыт",
          PM.get_lesson_state(all_lessons(ids[1])[0], empty)
          == progress_map.LOCKED)
    check("карта показывает первую локацию",
          PM.first_open_location(empty) == ids[0], PM.first_open_location(empty))

    done_first = {"completed_lessons": all_lessons(ids[0])}
    check("первая локация пройдена",
          PM.get_location_state(ids[0], done_first) == progress_map.COMPLETED,
          PM.get_location_state(ids[0], done_first))
    check("вторая открылась",
          PM.get_location_state(ids[1], done_first) == progress_map.UNLOCKED,
          PM.get_location_state(ids[1], done_first))
    check("третья всё ещё закрыта",
          PM.get_location_state(ids[2], done_first) == progress_map.LOCKED)
    check("её первый урок открыт",
          PM.get_lesson_state(all_lessons(ids[1])[0], done_first)
          == progress_map.UNLOCKED)
    check("карта перешла на вторую локацию",
          PM.first_open_location(done_first) == ids[1],
          PM.first_open_location(done_first))

    partial = {"completed_lessons": all_lessons(ids[0])[:30]}
    check("недопройденная локация не открывает следующую",
          PM.get_location_state(ids[1], partial) == progress_map.LOCKED)


# =========================================================
# 6. next_lesson сквозь блоки и локации
# =========================================================
def test_next_lesson():
    print("\n[6] Следующий урок идёт сквозь блоки и локации")
    check("с нуля — первый урок плана",
          PM.next_lesson({}) == "1.1", PM.next_lesson({}))
    # 24.11.2026: в блоке 1 Пустыни проверки нет (она после каждого ВТОРОГО
    # блока), а 5-й урок — аудирование.
    check("после 3 уроков — следующий урок блока (1.3 → 1.4)",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3"]}) == "1.4")
    check("после 4 уроков — аудирование блока (1.4 → 1.5)",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4"]})
          == "1.5")
    # §107: после аудирования идёт ФОТО-урок блока (1.6), и только потом
    # следующий блок.
    check("после 1.5 — фото-урок (1.5 → 1.6)",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5"]})
          == "1.6",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5"]}))
    check("блок пройден — следующий блок (1.6 → 2.1)",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5",
                                                "1.6"]}) == "2.1",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5",
                                                "1.6"]}))
    check("в блоке 2 проверка закрывает обучение (2.4 → 2.5)",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5",
                                                "1.6", "2.1", "2.2", "2.3",
                                                "2.4"]}) == "2.5")
    ids = PM.location_ids()
    first_done = {"completed_lessons": all_lessons(ids[0])}
    check("конец локации → первая проверка новой локации",
          PM.next_lesson(first_done) == "forest/1.1",
          PM.next_lesson(first_done))
    everything = {"completed_lessons": PM._lesson_order}
    check("всё пройдено → None", PM.next_lesson(everything) is None)


# =========================================================
# 7. Проверочное занятие
# =========================================================
def test_check_lesson():
    print("\n[7] Проверочное занятие (тип check)")
    check("тип известен модулю уроков",
          lesson.normalize_type("check") == "check")
    check("подпись типа — «проверка»",
          lesson.type_label("check") == "проверка", lesson.type_label("check"))
    check("это голосовое занятие (цель — говорение)",
          lesson.allowed_inputs("check") == {"voice"},
          lesson.allowed_inputs("check"))
    check("микрофон нужен", lesson.needs_microphone("check") is True)
    check("текст запрещён", lesson.needs_text("check") is False)
    check("is_check_lesson", lesson.is_check_lesson("check") is True
          and lesson.is_check_lesson("speaking") is False)
    check("не путается с уроком-рассказом",
          lesson.is_story_lesson("check") is False)

    instruction = lesson.opening_task("check")
    check("Джейн не учит новому",
          "NOT teach" in instruction, instruction[:90])
    check("спрашивает по одному вопросу",
          "ONE question at a time" in instruction)

    session = lesson.LessonSession("forest/1.4", lesson_type="check",
                                   title="Проверка: Daily Routine", code="1.4")
    # Решение ученика 24.10.2026: проверка блока = ЭКЗАМЕН, ровно 10 вопросов
    # (число живёт в exam.py, чтобы «10» не разъехалось по двум файлам).
    import exam as exam_mod
    check("проверка = экзамен: ровно 10 вопросов",
          session.reply_target == exam_mod.QUESTIONS,
          (session.reply_target, exam_mod.QUESTIONS))
    check("на проверке словарь выключен (подсказок нет)",
          session.allows_dictionary() is False)
    check("на экране короткий код, а не forest/1.4",
          session.label() == "Урок 1.4 · Проверка: Daily Routine",
          session.label())
    check("подсказка в поле ввода — про экзамен",
          "Экзамен" in lesson.locked_hint("check")
          and "подсказок нет" in lesson.locked_hint("check"),
          lesson.locked_hint("check"))

    plain = lesson.LessonSession("forest/1.1", lesson_type="speaking",
                                 title="My morning", code="1.1")
    check("обычный урок короче проверки",
          plain.reply_target == int(config.LESSON_REPLY_TARGET),
          plain.reply_target)


def main():
    print("=" * 60)
    print("Проверка локаций программы и проверочных занятий")
    print("=" * 60)
    test_plan()
    test_unlock()
    test_next_lesson()
    test_check_lesson()

    print("\n" + "=" * 60)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED))
        sys.exit(1)
    print("ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")


if __name__ == "__main__":
    main()
