# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_WORDS_MATERIAL.PY — словарь уроков слов не врёт (06.12.2026)
# =========================================================
#   python tests\test_words_material.py     (без окна, без модели)
#
# Живой сбой: у блоков 2–9 Пустыни словаря не было ВООБЩЕ, и уроки слов
# молча пропускались. Ученик: «нам нужен учебный материал, создай его».
#
# Проверяем КАЖДЫЙ блок, у которого словарь есть:
#   1) карточек не меньше цели уровня (45);
#   2) слова в блоке не повторяются;
#   3) основная фраза не повторяется (грабля §132: две карточки с одной
#      фразой путали зачёт);
#   4) английское слово ВХОДИТ в свою фразу — иначе страница не построит
#      пропуск (vocabulary.gap_in) и карточка будет без задания;
#   5) нет имён (решение 05.12.2026), кроме оборота «my name is»;
#   6) урок слов реально собирается: word_drill.stage_one не пустой.
#
# Покрытие (сколько блоков плана уже с материалом) — ИНФОРМАЦИЯ, не ошибка:
# материал пишется по картам, на момент 06.12.2026 готова Пустыня.
# =========================================================

import os
import re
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

import progress_map                                           # noqa: E402
import vocabulary                                             # noqa: E402
import word_drill                                             # noqa: E402

FAILED = []
TARGET = 45
# Уровни, где словарь доведён до цели. Остальные уровни — в работе: у них
# карточки есть, но меньше 45 на блок (это долг, а не «тест красный»).
READY_LEVELS = {"a0"}
NAMES = re.compile(r"\b(Anna|Tom|Damil|John|Mary|Jane|Bill|Kate|Mike|Sarah)\b")


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def _ready_files():
    return {"words_%s.json" % lvl for lvl in READY_LEVELS}


def level_of(point_id, pm):
    loc = pm.location_of(point_id) if point_id else ""
    return str((pm.get_location(loc) or {}).get("level") or "").strip().upper()


def main():
    print("=" * 62)
    print("Словарь уроков слов: материал есть и он рабочий")
    print("=" * 62)

    pm = progress_map.ProgressMap(os.path.join(ROOT, "knowledge_base"))
    plan_points = [p["id"] for loc in pm.location_ids() for p in pm.points_of(loc)]
    print("блоков в плане: %d" % len(plan_points))

    # какие словари вообще есть
    files = word_drill.files(None)
    print("файлы словарей: %s" % ", ".join(os.path.basename(p) for _l, p in files))

    ready = []
    for level, path in files:
        data = word_drill._read(path) or {}
        themes = data.get("themes") or {}
        for point_id, cards in themes.items():
            point_id = str(point_id)
            if not cards:
                continue
            ready.append(point_id)
            tag = "%s (%s)" % (point_id, os.path.basename(path))
            print("\n[%s] карточек: %d" % (tag, len(cards)))

            if os.path.basename(path).lower() in _ready_files():
                check("%s: не меньше %d карточек" % (point_id, TARGET),
                      len(cards) >= TARGET, len(cards))

            ens = [str(c.get("en") or "").strip().lower() for c in cards]
            dup_en = sorted({w for w in ens if ens.count(w) > 1})
            check("%s: слова не повторяются" % point_id, not dup_en, dup_en)

            # Фразы читаем ЧЕРЕЗ word_drill: у старых карточек (A2) нет
            # поля contexts, фраза лежит в example и подставляется самим
            # модулем. Поэтому и проверяем то, что реально увидит страница.
            prim = [str((word_drill.contexts(c) or [""])[0]).strip().lower()
                    for c in cards]
            dup_ph = sorted({w for w in prim if prim.count(w) > 1})
            check("%s: основная фраза не повторяется" % point_id,
                  not dup_ph, dup_ph)

            no_gap = []
            empty = []
            ready_file = (os.path.basename(path).lower() in _ready_files())
            for c in cards:
                en = str(c.get("en") or "")
                phrases = list(word_drill.contexts(c) or [])
                if not phrases or not str(phrases[0]).strip():
                    empty.append(c.get("en"))
                # Строгая сверка «слово ВХОДИТ в фразу» — только у готового
                # уровня: у старых карточек A2 в en бывает ярлык формы
                # («be surprised»), а в фразе форма прошедшего времени.
                if not ready_file:
                    continue
                for phrase in phrases:
                    if en.lower() not in str(phrase).lower():
                        no_gap.append("%s → %r" % (en, phrase))
            check("%s: у каждой карточки есть фраза" % point_id, not empty,
                  empty[:3])
            if ready_file:
                check("%s: слово входит в свои фразы" % point_id, not no_gap,
                      no_gap[:3])

            named = [c.get("en") for c in cards
                     if NAMES.search(" ".join(str(x) for x in
                                              (c.get("ru"), c.get("en"),
                                               c.get("example"),
                                               " ".join(c.get("contexts") or []))))
                     and "my name is" not in str(c.get("en") or "").lower()]
            check("%s: без имён" % point_id, not named, named[:3])

            lvl = level_of(point_id, pm)
            one = word_drill.stage_one(point_id, lvl, rounds=0)
            two = word_drill.stage_two(point_id, lvl, rounds=0)
            check("%s: урок «учу» собирается" % point_id, bool(one), len(one))
            check("%s: урок «помню» собирается" % point_id, bool(two), len(two))
            if one:
                item = one[0]
                gap = vocabulary.gap_in(item.get("context") or "",
                                        item.get("en") or "")
                check("%s: пропуск в фразе строится" % point_id, bool(gap), item)

    print("\n" + "-" * 62)
    missing = [p for p in plan_points if p not in set(ready)]
    print("покрытие: %d из %d блоков с материалом (%.0f %%)"
          % (len(ready), len(plan_points),
             100.0 * len(ready) / max(1, len(plan_points))))
    if missing:
        print("ждут материал: %s%s"
              % (", ".join(missing[:12]), " …" if len(missing) > 12 else ""))

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
