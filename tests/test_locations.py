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
#   2) в каждом блоке уроки + СЛОВА + ФОТО + Words: Recall + ПЕТЛЯ;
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
    # 🔴 §158 (09.12.2026): отдельного блока «Основы» больше нет — его
    # 6 уроков влиты в блок 1 (он стал вводным, 15 уроков).
    check("у каждой локации 9 блоков",
          all(len(PM.points_of(i)) == 9 for i in ids),
          [(i, len(PM.points_of(i))) for i in ids])

    print("\n[2] В каждом блоке уроки + ФОТО + ПЕТЛЯ последней")
    total = 0
    loops = 0
    problems = []
    # §111 (03.12.2026): экзаменов больше нет — в КАЖДОМ блоке петля,
    # и она ПОСЛЕДНИЙ урок (ворота на следующий блок); фото — перед ней.
    CONTROL = ("loop",)
    for loc_id in ids:
        for point in PM.points_of(loc_id):
            lessons = PM.lessons_of(point["id"])
            types = [l.get("type") for l in lessons]
            last = str((lessons[-1] or {}).get("type") or "") if lessons else ""
            total += len(lessons)
            # 04.12.2026: в блоке ДВА урока слов — 7–9 уроков.
            # §158: вводный блок 1 — 15 уроков (6 основ + обычные).
            allowed = (7, 8, 9, 15) if point["id"] == "point_1" else (7, 8, 9)
            if len(lessons) not in allowed:
                problems.append((point["id"], types))
            loops += 1 if last in CONTROL else 0
    # 833 = 108 блоков × 7 + 4 блока × 8 + 5 блоков × 9 (уроки слов добавил
    # f3e67cb 04.12.2026). Число взято ЗАМЕРОМ плана (logs/_probe_plan_counts.py)
    # и ставится по факту кода, а не план подгоняется под тест.
    check("всего 839 уроков в плане (833 + 6 основ)", total == 833 + 6,
          total)
    check("117 петель — по одной в КАЖДОМ блоке", loops == 117, loops)
    check("нет уроков типа «check» (экзамены убраны)",
          not [p["id"] for loc_id in ids for p in PM.points_of(loc_id)
               for l in PM.lessons_of(p["id"]) if l.get("type") == "check"])
    check("в блоке 7–9 уроков", not problems, problems[:3])
    # Пустыня: петля в каждом блоке (раньше проверка была через блок)
    desert_loops = [p["number"] for p in PM.points_of("desert")
                    if any(l.get("type") in CONTROL
                           for l in PM.lessons_of(p["id"]))]
    check("A0: петля в КАЖДОМ блоке (1…9)",
          desert_loops == [1, 2, 3, 4, 5, 6, 7, 8, 9], desert_loops)
    # §111 + §123 (04.12.2026): порядок ОДИН на весь план и он другой —
    # слова (Words: Learn), ФОТО, слова со скрытыми карточками (Words:
    # Recall), петля. Фото больше НЕ предпоследний урок: между ним и петлёй
    # встал Words: Recall (решение 04.12.2026).
    def tail_types(point_id):
        ls = PM.lessons_of(point_id)
        return tuple(l.get("type") for l in ls[-4:]) if len(ls) >= 4 else ()

    bad_tail = [(p["id"], tail_types(p["id"])) for loc_id in ids
                for p in PM.points_of(loc_id)
                if tail_types(p["id"]) != ("words", "photo", "words_check", "loop")]
    check("хвост блока: слова → фото → Words: Recall → петля",
          not bad_tail, bad_tail[:3])

    print("\n[3] id уникальны во всём плане")
    point_ids = [p["id"] for loc_id in ids for p in PM.points_of(loc_id)]
    lesson_ids = [l["id"] for loc_id in ids for p in PM.points_of(loc_id)
                  for l in PM.lessons_of(p["id"])]
    check("117 блоков", len(set(point_ids)) == 117, len(set(point_ids)))
    check("839 уроков (833 + 6 основ)", len(set(lesson_ids)) == 839,
          len(set(lesson_ids)))
    check("карта видит ВСЕ уроки плана", len(PM._lesson_order) == 839,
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
    # Блок 1 Пустыни: 1.1–1.4 говорение, 1.5 аудирование, дальше хвост
    # блока (§123). Проверок типа «check» нет — их заменила петля (§111).
    check("после 3 уроков — следующий урок блока (1.3 → 1.4)",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3"]}) == "1.4")
    check("после 4 уроков — аудирование блока (1.4 → 1.5)",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4"]})
          == "1.5")
    # §123 (04.12.2026): порядок блока — речь → listening → Words: Learn →
    # ФОТО → Words: Recall → петля. В первом блоке Пустыни это
    # 1.6 слова, 1.7 фото, 1.8 recall, 1.9 петля: после фото идёт ещё
    # ОДИН урок, поэтому «фото → следующий блок» больше не бывает.
    check("после аудирования — урок слов (1.5 → 1.6)",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5"]}) == "1.6",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5"]}))
    check("после слов — фото-урок (1.6 → 1.7)",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5", "1.6"]}) == "1.7",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5", "1.6"]}))
    check("после фото — Words: Recall (1.7 → 1.8)",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7"]}) == "1.8",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7"]}))
    check("после Words: Recall — петля (1.8 → 1.9)",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "1.8"]}) == "1.9",
          PM.next_lesson({"completed_lessons": ["1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "1.8"]}))
    # 🔴 §158 (09.12.2026): в блоке 1 теперь 15 уроков (6 основ + обычные),
    # а уроки слов/фото/петля бывают без материала. Поэтому шаги «что дальше»
    # проверяем по ФАКТИЧЕСКОМУ плану блока, а не по жёстким номерам.
    block1 = [l["id"] for l in PM.lessons_of("point_1")]
    steps_ok = True
    for cut in range(len(block1)):
        expect = block1[cut]
        got = PM.next_lesson({"completed_lessons": block1[:cut]})
        if got != expect:
            steps_ok = False
            print("      шаг %d: ждали %s, получили %s" % (cut, expect, got))
            break
    check("урок за уроком по всему блоку 1 (%d уроков)" % len(block1), steps_ok)
    check("после блока 1 идёт блок 2",
          PM.next_lesson({"completed_lessons": block1}) == "2.1",
          PM.next_lesson({"completed_lessons": block1}))
    block2 = [l["id"] for l in PM.lessons_of("point_2")]
    before_b2 = block1 + block2[:3]
    check("в блоке 2 после трёх уроков — четвёртый",
          PM.next_lesson({"completed_lessons": before_b2}) == block2[3],
          PM.next_lesson({"completed_lessons": before_b2}))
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
