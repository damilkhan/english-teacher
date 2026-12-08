# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_LESSON_MATERIAL.PY — материал уроков на месте (06.12.2026)
# =========================================================
#   python tests\test_lesson_material.py     (без окна, без модели, ~1 с)
#
# Ученик: «нам нужен учебный материал... делаем полноценное приложение».
# У 61 урока Пустыни материала не было: урок шёл «как поведёт модель».
#
# Проверяем:
#   1) каждый урок РЕЧИ и АУДИРОВАНИЯ карты Пустыня имеет материал
#      (для уроков слов/фото/петли материал не нужен — их ведёт приложение);
#   2) у урока есть тема, слова, 4 русские фразы, сцена и 3 вопроса;
#   3) фразы внутри урока не повторяются (Б1-11);
#   4) у каждой фразы есть правило из gaps.RULE_RU и объяснение по-русски;
#   5) в блоке не меньше слов, чем требует цель уровня (правило 1.8);
#   6) английская фраза не равна русской (иначе ученику нечего переводить).
# =========================================================

import json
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

import gaps                                                    # noqa: E402
import lesson as lesson_mod                                    # noqa: E402
import progress_map                                            # noqa: E402

FAILED = []
APP_DRIVEN = {"words", "words_check", "photo", "loop"}
LOCATION = "desert"
LEVEL_FILE = "lessons_a0.json"


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def main():
    print("=" * 62)
    print("Материал уроков: сцены, вопросы, фразы")
    print("=" * 62)

    pm = progress_map.ProgressMap(os.path.join(ROOT, "knowledge_base"))
    # 🔴 §152: материал читаем из ВСЕХ data/lessons_*.json (уроки-основы
    # лежат в своём файле), а не только из a0.
    import lesson_material
    items = lesson_material.load(force=True)

    need = []
    for point in pm.points_of(LOCATION):
        for row in pm.lessons_of(point["id"]):
            lid = str(row.get("id") or "")
            kind = lesson_mod.normalize_type(row.get("type"))
            if kind in APP_DRIVEN:
                continue
            need.append((point["id"], lid, kind))

    print("уроков, которым нужен материал: %d" % len(need))
    missing = [lid for _p, lid, _k in need if lid not in items]
    check("материал есть у ВСЕХ уроков речи и аудирования", not missing, missing)

    for point_id, lid, kind in need:
        mat = items.get(lid)
        if not mat:
            continue
        tag = "%s (%s)" % (lid, kind)
        print("\n[%s]" % tag)
        check("%s: есть тема" % lid, bool(str(mat.get("topic") or "").strip()))
        words = [str(w) for w in (mat.get("words") or ())]
        check("%s: слова перечислены (≥5)" % lid, len(words) >= 5, len(words))

        phrases = mat.get("phrases") or []
        if kind == lesson_mod.LISTENING:
            # у аудирования вместо фраз — рассказ
            story = mat.get("story") or []
            check("%s: рассказ из 5+ фраз" % lid, len(story) >= 5, len(story))
        else:
            check("%s: ровно 4 фразы" % lid, len(phrases) == 4, len(phrases))
        seen = set()
        for ph in phrases:
            en = str(ph.get("en") or "").strip()
            ru = str(ph.get("ru") or "").strip()
            if not en:
                check("%s: фраза с пустым en" % lid, False, ph)
                continue
            key = en.lower().strip(" .!?")
            if key in seen:
                check("%s: повтор фразы %r" % (lid, en), False)
            seen.add(key)
            if en.lower() == ru.lower():
                check("%s: en = ru у %r" % (lid, en), False)
            rule = str(ph.get("rule") or "").strip()
            check("%s: правило известно петле (%r)" % (lid, rule),
                  rule in gaps.RULE_RU, rule)
            check("%s: есть объяснение фразы %r" % (lid, en[:20]),
                  bool(str(ph.get("why") or "").strip()))

        if kind != lesson_mod.LISTENING:
            quiz = [str(q).strip() for q in (mat.get("quiz") or ())
                    if str(q).strip()]
            if quiz:
                # 🔴 §146 (06.12.2026): урок-РАССКАЗ. Вместо сцены —
                # рассказ (его говорит приложение) и БАНК вопросов
                # по нему; за запуск берётся N случайных.
                story = mat.get("story") or []
                check("%s: рассказ из 4+ фраз" % lid, len(story) >= 4,
                      len(story))
                check("%s: банк вопросов 10+" % lid, len(quiz) >= 10,
                      len(quiz))
                no_q = [q for q in quiz if not q.endswith("?")]
                check("%s: у всех вопросов банка «?»" % lid, not no_q,
                      no_q[:3])
                same = len(set(quiz)) != len(quiz)
                check("%s: вопросов в банке без повторов" % lid,
                      not same, len(quiz) - len(set(quiz)))
            else:
                scene = mat.get("scene") or []
                check("%s: сцена из 4+ реплик" % lid, len(scene) >= 4,
                      len(scene))
                ask = [str(q) for q in (mat.get("ask") or ())
                       if str(q).strip()]
                check("%s: три вопроса по сцене" % lid, len(ask) == 3,
                      len(ask))

    print("\n[-] Слова в блоках (правило 1.8)")
    for point in pm.points_of(LOCATION):
        # §152: блок «Основы» словаря не даёт — это тренировочные уроки.
        if str(point.get("kind") or "") == "basics":
            continue
        need_n = int((pm.get_location(LOCATION) or {}).get("per_block") or 0)
        words = set()
        for row in pm.lessons_of(point["id"]):
            mat = items.get(str(row.get("id")))
            for w in ((mat or {}).get("words") or ()):
                words.add(str(w).strip().lower())
        check("%s: %d слов из %d" % (point["id"], len(words), need_n),
              len(words) >= need_n, len(words))

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED[:10]))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
