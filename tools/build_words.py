# -*- coding: utf-8 -*-
"""tools/build_words.py — собрать data/words_<уровень>.json из авторского материала.

Зачем: словарь урока слов живёт в `data/words_<уровень>.json` (темы
`<point_id>` → карточки). Ручной JSON с 400 карточками — источник опечаток,
поэтому материал пишется компактно (по-русски, по-английски, фраза 1,
фраза 2), а сборщик проверяет и раскладывает.

Запуск:
    python tools\\build_words.py tools\\words_desert_a0.py a0

Правила (без них материал НЕ запишется):
  * ru / en / обе фразы не пустые;
  * каждая фраза СОДЕРЖИТ английское слово — страница слов строит из неё
    пропуск (vocabulary.gap_in), иначе карточка «без задания»;
  * в блоке нет повторов слова и нет двух карточек с ОДНОЙ основной фразой
    (та же грабля, что §132: зачёт второй карточки путался);
  * нет имён (решение 05.12.2026; «my name is» — разрешено, тема урока);
  * карточек в блоке не меньше цели уровня (по умолчанию 45).

Чужие блоки в файле НЕ трогаются: собираются только те `<point_id>`, что
описаны в источнике.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import level_spec                                            # noqa: E402

TARGET = 45          # значение по умолчанию; для уровня берётся из level_spec
NAMES = re.compile(r"\b(Anna|Tom|Damil|John|Mary|Jane|Bill|Kate|Mike|Sarah)\b")
# Карточки, которые уже лежали в файле ДО автора (первый блок Пустыни):
# при повторной сборке их не дублируем.
KEEP_FIRST = {"point_1": 20}

PROBLEMS = []


def bad(where, why):
    PROBLEMS.append("%s: %s" % (where, why))


def card(ru, en, p1, p2):
    return {"ru": ru, "en": en, "example": p1, "contexts": [p1, p2]}


def build_block(point_id, rows, seen_en=None, used_ctx=None):
    seen_en = set() if seen_en is None else seen_en
    used_ctx = set() if used_ctx is None else used_ctx
    out = []
    for row in rows:
        try:
            ru, en, p1, p2 = row
        except (TypeError, ValueError):
            bad(point_id, "строка не из 4 полей: %r" % (row,))
            continue
        ru = str(ru or "").strip()
        en = str(en or "").strip()
        p1 = str(p1 or "").strip()
        p2 = str(p2 or "").strip()
        if not (ru and en and p1 and p2):
            bad(point_id, "пустое поле у «%s»" % (ru or en or "?"))
            continue
        low = en.lower()
        if low in seen_en:
            bad(point_id, "повтор слова «%s»" % en)
            continue
        seen_en.add(low)
        for phrase in (p1, p2):
            if low not in phrase.lower():
                bad(point_id, "«%s» нет в фразе %r" % (en, phrase))
        if NAMES.search(" ".join([ru, en, p1, p2])):
            bad(point_id, "имя в карточке «%s»" % en)
        # основная фраза (её увидит ученик) не повторяется в блоке
        first, second = p1, p2
        if first.lower() in used_ctx and second.lower() not in used_ctx:
            first, second = p2, p1
        if first.lower() in used_ctx:
            bad(point_id, "фраза «%s» уже занята другой карточкой" % first)
            continue
        used_ctx.add(first.lower())
        used_ctx.add(second.lower())
        out.append(card(ru, en, first, second))
    return out


def main(argv):
    if len(argv) < 3:
        print("Запуск: python tools\\build_words.py <источник.py> <уровень> [карта]")
        return 2
    source, level = argv[1], argv[2].strip().lower()
    # Карта (локация) нужна для префикса ключа: у первой локации id урока
    # «1.1» без префикса, у остальных — «forest/point_1». Без явной карты
    # словарь A1 попал бы в ключи point_1 и уроки его не увидели (живой
    # прогон 06.12.2026: «учу: 0» на всех блоках).
    location = argv[3].strip().lower() if len(argv) > 3 else ""
    name = os.path.basename(source)
    if name.endswith(".py"):
        name = name[:-3]
    module = __import__(name)
    target = int(level_spec.of(level)["per_block"])
    print("цель уровня %s: %d карточек в блоке" % (level.upper(), target))
    path = os.path.join(ROOT, "data", "words_%s.json" % level)
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    themes = data.setdefault("themes", {})

    plan = {}
    for attr in dir(module):
        if not attr.startswith("POINT_"):
            continue
        point_id = attr.lower()
        if location and location != "desert":
            point_id = "%s/%s" % (location, point_id)
        rows = list(getattr(module, attr) or ())
        plan[point_id] = rows
    # POINT_1_MORE — доборка к уже существующему блоку
    more = getattr(module, "MORE_point_1", None)
    if more:
        plan.setdefault("point_1", [])
        plan["point_1"] = ("__more__", list(more), plan.pop("point_1", []))

    for point_id in sorted(plan):
        value = plan[point_id]
        if isinstance(value, tuple) and value and value[0] == "__more__":
            _, rows, auto = value
            base = list(themes.get(point_id) or [])[:KEEP_FIRST.get(point_id, len(auto))]
            seen = {str(c.get("en") or "").strip().lower() for c in base}
            used = set()
            for c in base:
                for ph in (c.get("contexts") or []):
                    used.add(str(ph).strip().lower())
            themes[point_id] = base + build_block(point_id, rows, seen, used)
        else:
            themes[point_id] = build_block(point_id, value)
        n = len(themes.get(point_id) or [])
        print("%-12s карточек: %d" % (point_id, n))
        if n < target:
            bad(point_id, "меньше цели: %d из %d" % (n, target))

    if PROBLEMS:
        print("\n❌ НЕ ЗАПИСАНО. Проблемы (%d):" % len(PROBLEMS))
        for row in PROBLEMS[:40]:
            print("   " + row)
        return 1

    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("\n✅ записано:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
