"""Материал для урока-петли (§80): фразы ПО ПРАВИЛУ, а не по уроку.

Решение ученика 15.11.2026: 4-й урок блока — не экзамен, а работа над
ошибками. Правила берутся из пробелов ученика (loop_progress.session_rules),
а фразы — из трёх мест, все написаны человеком (решение 67):

  1) `data/tasks_a2.json`  — русские фразы уроков (поле `rule`);
  2) `data/cards_a2.json`  — карточки-выборы со ссылкой на `phrase_pairs_a2.json`
     (неправильная пара «было → стало» с готовыми фразами);
  3) `data/loop_a2.json`   — фразы, написанные СПЕЦИАЛЬНО для петли;
  4) `data/lessons_<уровень>.json` — фразы уроков (у каждой есть правило и
     адрес урока, то есть БЛОК, в котором она живёт). §135.1: без этого
     источника петля второго блока повторяла вопросы первого.

Почему отдельный модуль: правило (word_choice) и его материал живут в разных
файлах, а уроку нужен один список пунктов. Здесь только сборка данных, без
окна, без модели и без базы — проверяется без Tk.
"""

import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")

# Правило 1.6 (docs/GRABLI.md, решение ученика 03.12.2026): петля карты
# уровня X берёт материал НЕ ВЫШЕ X. Пустыня A0 не должна получать present
# perfect: ученик A0 такую фразу не построит, и петля не закроется никогда.
LEVELS = ("A0", "A1", "A2", "B1", "B2", "C1", "C2")


def level_rank(value):
    """Номер уровня в лестнице A0…C2. Не разобрали -> None."""
    text = str(value or "").strip().upper()
    return LEVELS.index(text) if text in LEVELS else None


def level_files(prefix):
    """[(уровень, путь)] всех data/<prefix>_<уровень>.json, от A0 к C2.

    Уровень берём из ИМЕНИ файла: loop_a0.json -> A0. Так видно глазами,
    чей это материал, и робот «Грабли» проверяет то же самое.
    """
    try:
        names = os.listdir(DATA)
    except OSError:
        return []
    out = []
    for name in names:
        if not name.startswith(prefix + "_") or not name.endswith(".json"):
            continue
        level = name[len(prefix) + 1:-len(".json")].upper()
        if level in LEVELS:
            out.append((level, os.path.join(DATA, name)))
    out.sort(key=lambda row: LEVELS.index(row[0]))
    return out


def fits(file_level, level):
    """Годится ли материал файла для карты уровня level? (правило 1.6)

    level не задан -> годится всё (старое поведение, так зовут тесты).
    Материал ПРОЩЕ уровня — годится: повторять A0 на A2 не вредно.
    """
    want = level_rank(level)
    if want is None:
        return True
    have = level_rank(file_level)
    return have is None or have <= want

# Сколько пунктов на ОДНО правило берём в одну сессию. Меньше — петля будет
# проходить порог случайно, больше — урок не кончится за разумное время.
PER_RULE = 3

_cache = {}


def _read(path):
    """Прочитать JSON с кэшем по mtime: правишь файл — видно сразу."""
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    hit = _cache.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        print("⚠️ Материал петли не прочитался (%s): %s"
              % (os.path.basename(path), exc))
        return {}
    _cache[path] = (mtime, data)
    return data


def _item(ru, en, why, rule, source):
    return {"ru": str(ru or "").strip(), "en": str(en or "").strip(),
            "why": str(why or "").strip(), "rule": str(rule or "").strip(),
            "source": str(source or "")}


def _from_tasks(level=None):
    """Фразы уроков: {правило: [пункты]} из всех data/tasks_<уровень>.json."""
    out = {}
    for file_level, path in level_files("tasks"):
        if not fits(file_level, level):
            continue
        raw = _read(path)
        tasks = raw.get("tasks") if isinstance(raw, dict) else {}
        for lesson_id, rows in (tasks or {}).items():
            for row in (rows or ()):
                if not isinstance(row, dict):
                    continue
                item = _item(row.get("ru"), row.get("en"), row.get("why"),
                             row.get("rule"), os.path.basename(path))
                if item["ru"] and item["en"] and item["rule"]:
                    item["lesson"] = str(lesson_id)
                    item["level"] = file_level
                    out.setdefault(item["rule"], []).append(item)
    return out


def _from_lessons(level=None):
    """Фразы уроков из data/lessons_<уровень>.json: {правило: [пункты]}.

    §135.1 (06.12.2026). Это ГЛАВНЫЙ источник петли: у каждой фразы урока
    есть правило, а у блока — свои фразы. Раньше петля смотрела только
    tasks_*.json (на A0 такого файла нет вовсе) и брала по три первых пункта
    из loop_a0.json — поэтому во ВТОРОМ блоке звучали ровно те же вопросы,
    что в первом (живой прогон 06.12, уроки 1.9 и 2.8).
    """
    out = {}
    for file_level, path in level_files("lessons"):
        if not fits(file_level, level):
            continue
        raw = _read(path)
        lessons = raw.get("lessons") if isinstance(raw, dict) else {}
        for lesson_id, lesson in (lessons or {}).items():
            if not isinstance(lesson, dict):
                continue
            for row in (lesson.get("phrases") or ()):
                if not isinstance(row, dict):
                    continue
                item = _item(row.get("ru"), row.get("en"), row.get("why"),
                             row.get("rule"), os.path.basename(path))
                if item["ru"] and item["en"] and item["rule"]:
                    item["lesson"] = str(lesson_id)
                    item["level"] = file_level
                    out.setdefault(item["rule"], []).append(item)
    return out


def _from_library(level=None):
    """Фразы библиотеки пар: {правило Аналитика: [пункты]}.

    Правило берём с КАРТОЧКИ (`cards_a2.json`): она связывает библиотечную
    пару (`a2.lay_lie`) с правилом Аналитика (`word_choice`). Пару без
    карточки не берём иначе в пробелы попало бы «a2.lay_lie», а правило
    петли считает закрытый список (§80).

    Пары ищем в файле ТОГО ЖЕ уровня, что и карточки: cards_a1.json ->
    phrase_pairs_a1.json. Нет файла пар — просто нет пунктов.
    """
    out = {}
    for file_level, cards_path in level_files("cards"):
        if not fits(file_level, level):
            continue
        cards = _read(cards_path)
        cards = cards.get("cards") if isinstance(cards, dict) else {}
        pairs_path = os.path.join(
            DATA, "phrase_pairs_%s.json" % file_level.lower())
        pairs = _read(pairs_path)
        pairs = pairs.get("rules") if isinstance(pairs, dict) else {}
        for card_id, card in (cards or {}).items():
            if not isinstance(card, dict):
                continue
            if str(card.get("kind") or "") != "choice":
                continue
            rule = str(card.get("rule") or "").strip()
            library = (pairs or {}).get(card_id) or {}
            for phrase in (library.get("phrases") or ()):
                if not isinstance(phrase, dict):
                    continue
                item = _item(phrase.get("ru"), phrase.get("en"),
                             phrase.get("why"), rule,
                             os.path.basename(pairs_path))
                if item["ru"] and item["en"]:
                    item["level"] = file_level
                    out.setdefault(rule, []).append(item)
    return out


def _from_loop_file(level=None):
    """Фразы, написанные специально для петли: {правило: [пункты]}."""
    out = {}
    for file_level, path in level_files("loop"):
        if not fits(file_level, level):
            continue
        raw = _read(path)
        rules = raw.get("rules") if isinstance(raw, dict) else {}
        for rule, rows in (rules or {}).items():
            for row in (rows or ()):
                if not isinstance(row, dict):
                    continue
                item = _item(row.get("ru"), row.get("en"), row.get("why"),
                             rule, os.path.basename(path))
                if item["ru"] and item["en"]:
                    item["level"] = file_level
                    # «ловушка» (правило 1.7): та же конструкция, другие слова
                    # «ключ формы» (правило 1.7): что обязано быть в ответе
                    key = [str(k).strip() for k in (row.get("key") or ())
                           if str(k).strip()]
                    absent = [str(a).strip() for a in (row.get("absent") or ())
                              if str(a).strip()]
                    if key:
                        item["key"] = key
                    if absent:
                        item["absent"] = absent
                    trap = row.get("trap") or {}
                    if isinstance(trap, dict) and trap.get("ru") and trap.get("en"):
                        item["trap"] = {"ru": str(trap.get("ru")).strip(),
                                        "en": str(trap.get("en")).strip()}
                    out.setdefault(str(rule), []).append(item)
    return out


def by_rule(level=None):
    """{правило: [пункты]} — весь материал петли для карты уровня level."""
    out = {}
    for part in (_from_tasks(level), _from_library(level),
                 _from_loop_file(level), _from_lessons(level)):
        for rule, items in part.items():
            bucket = out.setdefault(rule, [])
            seen = {(it["ru"], it["en"]) for it in bucket}
            for item in items:
                if (item["ru"], item["en"]) not in seen:
                    bucket.append(item)
                    seen.add((item["ru"], item["en"]))
    return out


def items_for(rule, level=None):
    """Все пункты одного правила (пустой список — материала нет)."""
    return list(by_rule(level).get(str(rule or ""), []))


def has_material(rule, level=None):
    """Есть ли чем отрабатывать это правило в петле на этой карте."""
    return bool(items_for(rule, level))


def lesson_block(lesson):
    """Номер блока урока: '2.8' -> '2', 'city/5.1' -> '5'. Нет урока -> ''."""
    text = str(lesson or "").strip()
    if not text:
        return ""
    return text.split("/")[-1].split(".")[0].strip()


def item_key(item):
    """Ключ пункта для памяти «эту фразу уже спрашивали» (ФРАЗА, без правила).

    §135.3 (06.12.2026). Раньше ключ был «правило|рус|англ», и одна и та же
    фраза приходила из разных источников с РАЗНЫМ правилом: «Книга на столе.»
    в петле 1.9 была `article` (из урока), а в плане блока 3 — `preposition`
    (из loop_a0.json). Ученик сказал её верно, а петля спрашивала снова:
    ключ не совпал. Правило — свойство МАТЕРИАЛА, а память — про фразу.
    """
    item = item or {}
    return "%s|%s" % (str(item.get("ru") or "").strip(),
                      str(item.get("en") or "").strip())


def norm_key(key):
    """Старый ключ «правило|рус|англ» → новый «рус|англ» (память совместима).

    В профиле лежат ключи, записанные до §135.3. Переписывать профиль не
    нужно: сверяем по хвосту — «фраза» есть в любом формате.
    """
    parts = str(key or "").split("|")
    if len(parts) >= 3:
        return "|".join(parts[-2:])
    return "|".join(parts)


def block_number(value):
    """Номер блока числом: '3' -> 3, 'city/2.1' -> 2. Не число -> None."""
    try:
        return int(str(value or "").strip())
    except (TypeError, ValueError):
        return None


def not_ahead(items, block=None):
    """Убрать фразы БУДУЩИХ блоков: петля блока 3 не спрашивает материал 5-го.

    §135.4 (06.12.2026). Замер на A0: у правила `preposition` в блоках 1–2
    нет своих фраз, и в петлю попадали «Чашка на столе.» / «Часы на стене.»
    из урока 5.3 — то, чего ученик ещё не проходил. Фразы без адреса
    (общий loop_a0.json) остаются: это материал любого блока.
    """
    want = block_number(block)
    if want is None:
        return list(items or ())
    out = []
    for item in (items or ()):
        num = block_number(lesson_block((item or {}).get("lesson")))
        if num is None or num <= want:
            out.append(item)
    return out

def order_items(items, block=None, done=()):
    """Порядок пунктов: фразы ТЕКУЩЕГО блока первыми, отработанные — в конец.

    §135.1 (06.12.2026): петля — работа над ОШИБКАМИ, а не повтор одного и
    того же набора. Фразы блока, в котором идёт урок, идут первыми (правило
    то же, слова знакомые), а те, что ученик уже сказал верно (done — ключи
    item_key в порядке «сначала старое»), уходят в конец.

    Свежих не осталось — начинаем круг заново, но с САМЫХ ДАВНИХ: последняя
    петля не повторяется сразу после себя. Пустой петли не бывает.
    """
    want = str(block or "").strip()
    keys = [norm_key(k) for k in (done or ())]
    when = {key: index for index, key in enumerate(keys)}
    fresh, used = [], []
    for index, item in enumerate(items or ()):
        same = 0 if (want and lesson_block(item.get("lesson")) == want) else 1
        key = norm_key(item_key(item))
        if key in when:
            used.append(((same, when[key], index), item))
        else:
            fresh.append(((same, index), item))
    if fresh:
        fresh.sort(key=lambda row: row[0])
        return [row[1] for row in fresh]
    used.sort(key=lambda row: row[0])
    return [row[1] for row in used]


def plan(rules, per_rule=PER_RULE, level=None, block=None, done=None):
    """План сессии: пункты по правилам, ПЕРЕМЕШАННЫЕ между правилами.

    Перемешиваем не для красоты: если идти правилами подряд, ученик три раза
    подряд делает одно и то же и подсказывает себе ответ. Порядок при этом
    устойчивый (не random), иначе проверять и повторять урок нельзя.

    block — блок текущего урока: его фразы идут первыми.
    done — ключи уже отработанных верно фраз (item_key): пока в материале
    есть свежие, они не повторяются (§135.1).

    Правило без материала просто пропускается — но это видно в логе и в
    отчёте, выдумывать фразы код не станет.
    """
    buckets = []
    for rule in (rules or ()):
        take = max(1, int(per_rule or PER_RULE))
        pool = not_ahead(items_for(rule, level), block)
        items = order_items(pool, block, done)[:take]
        if items:
            buckets.append((str(rule), items))
    if not buckets:
        return []
    out = []
    step = 0
    while True:
        added = False
        for rule, items in buckets:
            if step < len(items):
                out.append(items[step])
                added = True
        if not added:
            break
        step += 1
    return out


def missing(rules, level=None):
    """Правила, для которых материала нет (показать ученику честно)."""
    return [str(r) for r in (rules or ()) if not has_material(r, level)]



def trap_items(points, level=None, exclude=()):
    """Ловушки по болевым точкам: та же конструкция ДРУГИМИ словами.

    Правило 1.7: ученик сказал «have you ever fly» вместо «have you ever
    flown» — точку запомнили. Даже когда оригинал сказан верно, петля
    возвращается к конструкции на новом слове («Have you ever eaten real
    pizza?»). points — открытые точки ([{"key": "flown", "rule": ...}]).

    Для каждой точки берём ОДИН пункт материала: то же правило, ключ формы
    пересекается с точкой, фразы ещё нет в плане. Ничего не нашли — ловушки
    нет: выдумывать фразы код не станет (решение 67).
    """
    out = []
    seen = {str((it or {}).get("en") or "").strip().lower()
            for it in (exclude or ())}
    table = by_rule(level)
    for point in (points or ()):
        keys = {k for k in str(point.get("key") or "").split("+") if k}
        rule = str(point.get("rule") or "")
        if not keys:
            continue
        for item in table.get(rule, []):
            have = {str(k).lower() for k in (item.get("key") or [])}
            if not (have & keys):
                continue
            en = str(item.get("en") or "").strip().lower()
            if en in seen:
                continue
            trap = dict(item)
            trap["trap"] = True
            trap["pain"] = str(point.get("key"))
            out.append(trap)
            seen.add(en)
            break               # на одну точку — одна ловушка
    return out