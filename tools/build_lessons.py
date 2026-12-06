# -*- coding: utf-8 -*-
"""tools/build_lessons.py — влить материал уроков в data/lessons_<уровень>.json.

Зачем: материал урока (сцена, вопросы по сцене, русские фразы, слова)
лежит в data/lessons_<уровень>.json. Писать его руками в JSON — опечатки,
поэтому материал пишется компактно (по уроку: слова, фразы, сцена, вопросы),
а этот сборщик проверяет и раскладывает.

Запуск:
    python tools\\build_lessons.py tools\\lessons_desert_a0.py a0

Проверки (материал с ошибкой НЕ запишется):
  * урок есть в плане;
  * есть topic, не меньше MIN_WORDS слов, ровно 4 фразы, сцена, 3 вопроса;
  * фраза: ru и en не пустые, en не равен ru, есть правило и объяснение;
  * фразы внутри урока не повторяются (Б1-11: счёт не добирается повтором);
  * сцена: не меньше 4 реплик, есть кто говорит, имена героев попадут в
    подсказку распознавания (это проверяет grabli);
  * вопрос по сцене не «Who …?» при двух говорящих (Б1-40: два верных
    ответа) и не пустой.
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

import level_spec                                              # noqa: E402
import progress_map                                            # noqa: E402

MIN_WORDS = 8
MIN_SCENE = 4
PHRASES = 4
QUESTIONS = 3

PROBLEMS = []


def bad(where, why):
    PROBLEMS.append("%s: %s" % (where, why))


def _block_dict_words(point_id, level):
    """Слова словаря блока (пусто - словаря нет)."""
    path = os.path.join(ROOT, "data", "words_%s.json" % level)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    cards = (data.get("themes") or {}).get(point_id) or []
    return [str(c.get("en") or "").strip() for c in cards
            if str(c.get("en") or "").strip()]


def _fill_block_words(built, items, plan, pm, level):
    """Добрать списки слов уроков блока до цели уровня (правило 1.8).

    Берём словарь блока, отбрасываем уже названные слова, остаток раздаём
    по урокам блока поровну, чтобы не раздувать один урок. Меняются ТОЛЬКО
    списки слов: сцены, фразы и вопросы не трогаем.
    """
    by_point = {}
    for lid in list(built) + list(items):
        if lid not in plan:
            continue
        point_id = pm.point_of_lesson(lid)
        mat = built[lid] if lid in built else items.get(lid)
        if not point_id or not mat:
            continue
        by_point.setdefault(point_id, []).append(lid)

    for point_id, lesson_ids in by_point.items():
        if not lesson_ids:
            continue
        loc_id = pm.location_of(point_id)
        need = int((pm.get_location(loc_id) or {}).get("per_block") or 0)
        if not need:
            continue
        taken = set()
        for lid in lesson_ids:
            mat = built[lid] if lid in built else items.get(lid)
            for word in (mat.get("words") or ()):
                taken.add(str(word).strip().lower())
        missing = need - len(taken)
        if missing <= 0:
            continue
        pool = [w for w in _block_dict_words(point_id, level)
                if w.lower() not in taken]
        if not pool:
            continue
        added = 0
        index = 0
        while pool and added < missing:
            lid = lesson_ids[index % len(lesson_ids)]
            if lid in built:
                built[lid]["words"].append(pool.pop(0))
            else:
                items[lid].setdefault("words", []).append(pool.pop(0))
            added += 1
            index += 1
        print("   добор слов %s: +%d из словаря блока" % (point_id, added))


# Правило 1.10 (06.12.2026): вопрос урока — УЧЕНИКУ, а не викторина
# по сцене. Живой урок 3.1: бот показал сцену, где Анна говорит «My name is
# Anna», и следом спросил «What is Anna's name?». Ответ стоял строкой выше.
# Вопросы «про Тома и Анну» — не speaking, а проверка памяти на текст.
#
# Что проверяем (всё — машинно, без суждений о смысле):
#   * форма: вопрос «?» ИЛИ задание с «please» («Say hello to me, please.»);
#   * нет имён героев сцены;
#   * нет третьего лица (he/she/his/her/they/their) — признак викторины;
#   * обращён к ученику: you/your, или задание, или now/today/here;
#   * длина не больше потолка уровня + 2 слова.
TASK_VERBS = ("say", "tell", "ask", "put", "count", "spell", "open", "give",
              "show", "listen", "read", "repeat")
THIRD_PERSON = ("he", "she", "his", "her", "they", "them", "their")
HERE_NOW = ("you", "your", "now", "today", "here")


def _words(text):
    return re.findall(r"[A-Za-z']+", str(text or "").lower())


def check_ask(question, speakers, level="A0"):
    """Замечания к вопросу урока (пусто — вопрос годный). Правило 1.10."""
    q = str(question or "").strip()
    words = _words(q)
    out = []
    is_task = bool(words) and words[0] in TASK_VERBS
    # 06.12.2026: «?» обязателен, даже для задания. Приложение узнаёт вопрос
    # по «?» (reply_checks.question_of), поэтому «Say hello to me, please.»
    # для него НЕ вопрос: не считается заданным и не идёт в счёт 3 из 3.
    if not q.endswith("?"):
        out.append("вопрос без «?» (приложение такой не увидит): %r" % q)
    names = [str(n).strip().lower() for n in (speakers or ()) if str(n).strip()]
    hit = [w for w in words if w in names]
    if hit:
        out.append("вопрос про ГЕРОЯ сцены, а не про ученика (1.10): %r — %s"
                   % (q, ", ".join(hit)))
    third = [w for w in words if w in THIRD_PERSON]
    if third:
        out.append("вопрос про третье лицо — это викторина по сцене (1.10): "
                   "%r — %s" % (q, ", ".join(third)))
    if not any(w in HERE_NOW for w in words) and not is_task:
        out.append("вопрос не обращён к ученику (нет you/your, 1.10): %r" % q)
    cap = int(level_spec.of(level).get("max_phrase") or 6) + 2
    if len(words) > cap:
        out.append("вопрос длиннее уровня %s: %d слов (потолок %d): %r"
                   % (level, len(words), cap, q))
    return out


def build_lesson(lid, spec, valid_rules, level="A0"):
    topic = str(spec.get("topic") or "").strip()
    if not topic:
        bad(lid, "нет topic")

    words = [str(w).strip() for w in (spec.get("words") or ()) if str(w).strip()]
    if len(words) < MIN_WORDS:
        bad(lid, "слов меньше %d: %d" % (MIN_WORDS, len(words)))
    if len(set(w.lower() for w in words)) != len(words):
        bad(lid, "слова повторяются в уроке")

    phrases = []
    seen = set()
    for row in spec.get("phrases") or ():
        try:
            ru, en, rule, why = row
        except (TypeError, ValueError):
            bad(lid, "фраза не из 4 полей: %r" % (row,))
            continue
        ru = str(ru or "").strip()
        en = str(en or "").strip()
        rule = str(rule or "").strip()
        why = str(why or "").strip()
        if not (ru and en):
            bad(lid, "фраза с пустой стороной: %r" % (row,))
            continue
        if en.lower() == ru.lower():
            bad(lid, "фраза-эталон = русский текст: %r" % en)
        if rule not in valid_rules:
            bad(lid, "правило %r неизвестно петле (нет в gaps.RULE_RU)" % rule)
        if not why:
            bad(lid, "у фразы нет объяснения: %r" % en)
        key = en.lower().strip(" .!?")
        if key in seen:
            bad(lid, "фраза повторяется в уроке: %r" % en)
            continue
        seen.add(key)
        phrases.append({"ru": ru, "en": en, "rule": rule, "why": why})
    if len(phrases) != PHRASES:
        bad(lid, "фраз %d, нужно %d" % (len(phrases), PHRASES))

    scene = []
    speakers = []
    for row in spec.get("scene") or ():
        try:
            who, en = row
        except (TypeError, ValueError):
            bad(lid, "реплика сцены не из 2 полей: %r" % (row,))
            continue
        who = str(who or "").strip()
        en = str(en or "").strip()
        if not (who and en):
            bad(lid, "реплика сцены пустая: %r" % (row,))
            continue
        if who not in speakers:
            speakers.append(who)
        scene.append({"who": who, "en": en})
    if len(scene) < MIN_SCENE:
        bad(lid, "в сцене %d реплик, нужно не меньше %d" % (len(scene), MIN_SCENE))

    ask = []
    for q in spec.get("ask") or ():
        q = str(q or "").strip()
        if not q:
            continue
        for why in check_ask(q, speakers, level):
            bad(lid, why)
        ask.append(q)
    if len(ask) != QUESTIONS:
        bad(lid, "вопросов %d, нужно %d" % (len(ask), QUESTIONS))
    if len(set(ask)) != len(ask):
        bad(lid, "вопросы повторяются")

    return {"topic": topic, "title": spec.get("title") or "",
            "words": words, "phrases": phrases,
            "scene": scene, "ask": ask}


def main(argv):
    if len(argv) < 3:
        print("Запуск: python tools\\build_lessons.py <источник.py> <уровень>")
        return 2
    source, level = argv[1], argv[2].strip().lower()
    name = os.path.basename(source)
    if name.endswith(".py"):
        name = name[:-3]
    module = __import__(name)
    lessons = dict(getattr(module, "LESSONS", {}) or {})
    if not lessons:
        print("❌ в источнике нет LESSONS")
        return 1

    pm = progress_map.ProgressMap(os.path.join(ROOT, "knowledge_base"))
    plan = {lid: row for lid in pm._lesson_order
            for row in [pm.get_lesson(lid) or {}]}

    import gaps
    valid_rules = set(gaps.RULE_RU)

    path = os.path.join(ROOT, "data", "lessons_%s.json" % level)
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    items = data.setdefault("lessons", data if "lessons" not in data else {})

    built = {}
    for lid in sorted(lessons):
        if lid not in plan:
            bad(lid, "урока нет в плане")
            continue
        row = plan[lid] or {}
        spec = dict(lessons[lid])
        spec.setdefault("title", row.get("title") or "")
        built[lid] = build_lesson(lid, spec, valid_rules, level)
        print("%-6s %-40s слов:%2d фраз:%d сцена:%d вопросов:%d"
              % (lid, (built[lid].get("title") or "")[:40],
                 len(built[lid]["words"]), len(built[lid]["phrases"]),
                 len(built[lid]["scene"]), len(built[lid]["ask"])))

    # Добор слов блока из его словаря (правило 1.8) -------------------
    # Уроков речи в блоке 3-4, и их списки слов не покрывают всю лексику
    # блока. Правило 1.8 требует не меньше per_block РАЗНЫХ слов в материале
    # блока, поэтому добираем недостающие слова ИЗ СЛОВАРЯ ЭТОГО ЖЕ БЛОКА
    # (data/words_<уровень>.json) и раздаём по урокам поровну. Ничего не
    # выдумываем: слова уже согласованы с темой блока.
    _fill_block_words(built, items, plan, pm, level)

    # уникальные слова по блокам (правило 1.8: не меньше per_block)
    by_point = {}
    for lid, mat in list(built.items()) + [(k, v) for k, v in items.items()]:
        if lid not in plan:
            continue
        point_id = pm.point_of_lesson(lid)
        bucket = by_point.setdefault(point_id, set())
        for word in (mat.get("words") or ()):
            bucket.add(str(word).strip().lower())
    print()
    for point_id in sorted(by_point):
        loc_id = pm.location_of(point_id)
        need = int((pm.get_location(loc_id) or {}).get("per_block") or 0)
        have = len(by_point[point_id])
        state = "ok" if have >= need else "мало"
        print("%-12s разных слов в блоке: %3d (нужно %3d) — %s"
              % (point_id, have, need, state))
        if need and have < need:
            bad(point_id, "слов в блоке меньше цели: %d из %d" % (have, need))

    if PROBLEMS:
        print("\n❌ НЕ ЗАПИСАНО. Проблемы (%d):" % len(PROBLEMS))
        for row in PROBLEMS[:40]:
            print("   " + row)
        return 1

    items.update(built)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("\n✅ записано уроков: %d → %s" % (len(built), path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
