# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_WORDS_ROTATION.PY — урок «помню» проходит ВСЕ слова блока
# =========================================================
#   python tests\test_words_rotation.py     (без окна, без модели, ~1 с)
#
# Вопрос ученика 06.12.2026: «спрашивать 20 первых или все 45?»
# Ответ: ни то, ни другое. До этой правки брались ПЕРВЫЕ 20 — слова 21–45
# не спрашивались никогда, и выучены они или нет, никто не знал.
# Теперь: слабые слова первыми + окно, которое сдвигается каждый заход,
# поэтому за ceil(N/size) заходов проходятся ВСЕ слова блока.
#
# Проверяем:
#   1) за 3 захода при 45 карточках спрошены все 45 (ни одного пропуска);
#   2) в одном заходе слова не повторяются;
#   3) в заходе ровно size своих слов (сессия не растягивается);
#   4) слабые слова идут ПЕРВЫМИ;
#   5) повтор прошлых блоков (review) не дублирует свои слова;
#   6) старый вызов без weak работает как раньше (обратная совместимость).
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

import word_drill                                            # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def ens(items):
    return [str(x.get("en") or "") for x in items]


def main():
    print("=" * 62)
    print("Урок «помню»: все слова блока за несколько заходов")
    print("=" * 62)

    total_block = len(word_drill.block_words("point_1", "A0"))
    print("слов в блоке point_1: %d" % total_block)

    # --- 1. покрытие за 3 захода
    seen = set()
    rounds = 0
    while len(seen) < total_block and rounds < 10:
        items = word_drill.stage_two("point_1", "A0", rounds=rounds, review=0)
        seen.update(e.lower() for e in ens(items))
        rounds += 1
    check("за %d захода спрошены ВСЕ %d слов" % (rounds, total_block),
          len(seen) == total_block, len(seen))
    check("заходов не больше трёх", rounds <= 3, rounds)

    # --- 2-3. один заход: без повторов, ровно size
    items = word_drill.stage_two("point_1", "A0", rounds=0, review=0)
    names = ens(items)
    check("в заходе нет повторов слов", len(names) == len(set(names)), names)
    check("своих слов ровно %d" % word_drill.STAGE_SIZE,
          len(names) == word_drill.STAGE_SIZE, len(names))

    # --- 4. слабые первыми
    weak = ["goodbye", "door"]
    items = word_drill.stage_two("point_1", "A0", rounds=0, review=0, weak=weak)
    first_two = [x.lower() for x in ens(items)[:len(weak)]]
    check("слабые слова идут первыми", set(first_two) == set(weak), first_two)
    check("слабых не больше, чем просили (дальше обычный набор)",
          len(ens(items)) == word_drill.STAGE_SIZE, len(ens(items)))

    # --- 5. повтор прошлых блоков не дублирует
    items = word_drill.stage_two("forest/point_2", "A1", rounds=0, review=10)
    names = ens(items)
    check("повтор не дублирует свои слова", len(names) == len(set(names)), names)
    check("повтор добавлен (пунктов больше своих)",
          len(names) > word_drill.STAGE_SIZE, len(names))

    # --- 6. старый вызов без weak
    items = word_drill.stage_two("point_1", "A0", rounds=1)
    check("без weak работает (обратная совместимость)", bool(items), len(items))

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
