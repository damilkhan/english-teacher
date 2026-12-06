# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_WORD_GATE.PY — ворота карты по СЛОВАМ (06.12.2026)
# =========================================================
#   python tests\test_word_gate.py     (без окна, без модели, ~1 с)
#
# Решение ученика 05.12.2026: «если к концу карты не усвоил нужное
# количество слов — на следующую карту не пройдёт».
#
# До этой правки ворота были только по урокам: ученик закрывал 9 уроков
# блока, и карта открывалась, даже если не помнил ни одного слова.
#
# Проверяем:
#   1) пустой профиль → ворота закрыты (0 из 405, нужно 324);
#   2) 34 из 45 слов блока → блок НЕ прошёл (нужно 36);
#   3) 36 из 45 → прошёл;
#   4) ответ урока слов ПОДНИМАЕТ уровень карточки в словаре повторов
#      (иначе подтверждать нечего и ворота не открыть никогда);
#   5) прогресс карты: всё пройдено, слов мало → следующая карта ЗАКРЫТА;
#      слов достаточно → ОТКРЫТА;
#   6) профиль без словаря (старый/тестовый) ворот не касается;
#   7) блок без словаря в воротах не участвует (дырка материала не запирает).
# =========================================================

import os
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

import profile_store                                          # noqa: E402
import progress_map                                           # noqa: E402
import vocabulary                                             # noqa: E402
import word_drill                                             # noqa: E402
import word_gate                                              # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def block_words(point_id, level="A0"):
    return [str(c.get("en") or "") for c in word_drill.block_words(point_id, level)]


def profile_with(words, level=2):
    return {"vocabulary": [{"en": w, "level": level} for w in words]}


def main():
    print("=" * 62)
    print("Ворота карты по словам: 80 % подтверждённых")
    print("=" * 62)

    pm = progress_map.ProgressMap(os.path.join(ROOT, "knowledge_base"))
    words = block_words("point_1")
    print("слов в блоке point_1: %d" % len(words))

    # --- 1-3. блок
    print("\n[1-3] Порог блока")
    empty = word_gate.block_report({}, "point_1", "A0")
    check("пустой профиль: 0 слов", empty["confirmed"] == 0, empty)
    check("нужно 36 из 45", empty["need"] == 36, empty["need"])
    check("ворота закрыты", empty["passed"] is False, empty)

    r34 = word_gate.block_report(profile_with(words[:34]), "point_1", "A0")
    check("34 из 45 — НЕ прошёл (76 %)", r34["passed"] is False, r34)
    r36 = word_gate.block_report(profile_with(words[:36]), "point_1", "A0")
    check("36 из 45 — прошёл (80 %)", r36["passed"] is True, r36)

    # --- 4. урок слов двигает словарь повторов
    print("\n[4] Ответ урока слов поднимает уровень карточки")
    tmp = tempfile.mkdtemp(prefix="et_gate_")
    real_path = profile_store.progress_path
    try:
        profile_store.progress_path = lambda user_id=None: os.path.join(
            tmp, "user_1_progress.json")
        with open(profile_store.progress_path(), "w", encoding="utf-8") as fh:
            fh.write('{"vocabulary": []}')
        card1 = profile_store.register_word_lesson_answer("привет", "hi", True)
        check("карточка создана", card1 is not None, card1)
        check("после верного ответа уровень >= 1",
              card1 and int(card1.get("level") or 0) >= 1, card1)
        card2 = profile_store.register_word_lesson_answer("привет", "hi", True)
        check("второй верный ответ поднимает уровень до 2",
              card2 and int(card2.get("level") or 0) >= 2, card2)
        miss = profile_store.register_word_lesson_answer("дверь", "door", False)
        check("промах не поднимает уровень",
              miss and int(miss.get("level") or 0) == 0, miss)
    finally:
        profile_store.progress_path = real_path

    # --- 5. карта
    print("\n[5] Следующая карта: по словам")
    # lessons_of отдаёт СЛОВАРИ урока, а не id — берём поле id (промах теста
    # 06.12.2026: карта считалась непройденной и проверки были ложными)
    all_lessons = [str(row.get("id")) for p in pm.points_of("desert")
                   for row in pm.lessons_of(p["id"])]
    all_words = [w for i in range(1, 10)
                 for w in block_words("point_%d" % i) if w]
    done = {"completed_lessons": all_lessons}
    check("без словаря — как раньше (открыто)",
          pm.get_location_state("forest", done) == progress_map.UNLOCKED)
    # Вариант 2 (решение ученика 06.12.2026): порог 80 % + перенос долга,
    # и жёсткий ПОЛ 40 %: ниже пола карта закрыта.
    few = dict(done)
    few["vocabulary"] = [{"en": w, "level": 3} for w in all_words[:100]]
    check("100 слов из %d (25 %%) — ниже пола, карта ЗАКРЫТА" % len(all_words),
          pm.get_location_state("forest", few) == progress_map.LOCKED,
          pm.get_location_state("forest", few))

    half = dict(done)
    half["vocabulary"] = [{"en": w, "level": 3} for w in all_words[:200]]
    check("200 слов (49 %%) — выше пола, карта открыта С ДОЛГОМ",
          pm.get_location_state("forest", half) == progress_map.UNLOCKED,
          pm.get_location_state("forest", half))

    many = dict(done)
    many["vocabulary"] = [{"en": w, "level": 3} for w in all_words]
    check("все слова подтверждены — карта открыта без долга",
          pm.get_location_state("forest", many) == progress_map.UNLOCKED,
          pm.get_location_state("forest", many))

    # --- 5b. ПЕРЕНОС: долг поднимает порог следующей карты
    print("\n[5b] Перенос долга в следующую карту")
    gates = pm.location_gates(half)
    dead = word_gate.location_gate(half, gates, "desert")
    forest = word_gate.location_gate(half, gates, "forest")
    check("Пустыня: 49 %%, порог 80, пол 40",
          dead["required"] == 80 and dead["floor"] == 40, dead)
    check("Лес унаследовал долг (перенос > 0)", forest["carry_in"] > 0, forest)
    check("порог Леса поднят до 100 %", forest["required"] == 100, forest)
    check("пол Леса тоже поднят (60 %)", forest["floor"] == 60, forest)

    full_gates = pm.location_gates(many)
    clean = word_gate.location_gate(many, full_gates, "forest")
    check("без долга порог Леса снова 80 %",
          clean["required"] == 80 and clean["carry_in"] == 0, clean)

    # --- 7. блок без словаря не запирает
    print("\n[6] Блок без словаря в воротах не участвует")
    no_dict = word_gate.block_report({}, "river/point_1", "A1")
    check("у блока River словаря нет — ворот нет",
          no_dict["has_words"] is False and no_dict["passed"] is True, no_dict)

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
