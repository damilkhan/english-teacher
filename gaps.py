# -*- coding: utf-8 -*-
# =========================================================
# GAPS.PY — КАРТА ПРОБЕЛОВ ученика (§46, решение 26.10.2026)
# =========================================================
# Считаем не пары «сказал → как надо» (замер: 22 пары, повторов 0 — карта
# была бы пустой), а ГРАММАТИЧЕСКИЕ ПРАВИЛА из закрытого списка RULES.
#
# Один и тот же список знают все:
#   * Аналитик — выбирает ОДНО слово и кладёт в поле "rule" каждой ошибки;
#   * gaps.py — считает по базе, сколько раз правило встречалось;
#   * Планировщик и Аналитик — получают 3 самых частых правила строкой;
#   * вкладка «Профиль» → «Статистика» — показывает таблицу ученику.
#
# Порог: правило встретилось 2+ раза = ПРОБЕЛ, 1 раз = «встречалось».
# «other» в промпт НЕ идёт (это свалка, а не правило) — только в таблицу.
# =========================================================

import difflib
import re
from collections import Counter

import config
import stats_store

try:                                   # библиотека смысловых пар (§55)
    import phrases
except Exception:                      # pragma: no cover
    phrases = None

# Закрытый список правил (модель своё придумать не может).
RULES = ("past_simple", "aux_verb", "verb_form", "word_order", "article",
         "preposition", "plural", "spelling", "word_choice", "comparison",
         "other")

# Подписи для вкладки «Профиль» (по-русски, ученик читает их).
RULE_RU = {
    "past_simple": "прошедшее время",
    "aux_verb": "do/does/did (вспомогательный глагол)",
    "verb_form": "форма глагола",
    "word_order": "порядок слов",
    "article": "артикль a/an/the",
    "preposition": "предлог in/on/at",
    "plural": "множественное число",
    "spelling": "написание",
    "word_choice": "не то слово / форма слова",
    "comparison": "сравнение: bigger / the biggest",
    "other": "прочее (без правила)",
}

# Как правило называть в промпте (английский урок — английские слова).
RULE_EN = {
    "past_simple": "past simple (verb forms in the past)",
    "aux_verb": "do/does/did and questions/negatives",
    "verb_form": "verb form (after modals, -ing/-ed)",
    "word_order": "word order",
    "article": "articles a/an/the",
    "preposition": "prepositions in/on/at",
    "plural": "plural of nouns",
    "spelling": "spelling",
    "word_choice": "word choice (wrong word or word form)",
    "comparison": "comparison (bigger / the biggest / more expensive)",
    "other": "other",
}

ARTICLES = {"a", "an", "the"}
PREPOSITIONS = {"in", "on", "at", "to", "of", "for", "with", "by", "from",
                "about", "into", "over", "under", "near", "after", "before",
                "during", "without", "between", "through", "off", "up"}
AUX_WORDS = {"do", "does", "did", "don't", "doesn't", "didn't", "not", "no",
             "am", "is", "are", "was", "were", "will", "can", "could",
             "should", "would", "have", "has", "had"}

# Частые неправильные глаголы: для ДОГАДКИ правила у старых записей
# (у них поля rule нет — модель их не размечала).
IRREGULAR_PAST = {
    "be": ("was", "were"), "begin": ("began",), "break": ("broke",),
    "bring": ("brought",), "buy": ("bought",), "catch": ("caught",),
    "choose": ("chose",), "come": ("came",), "do": ("did",),
    "drink": ("drank",), "drive": ("drove",), "eat": ("ate",),
    "fall": ("fell",), "feel": ("felt",), "find": ("found",),
    "fly": ("flew",), "forget": ("forgot",), "get": ("got",),
    "give": ("gave",), "go": ("went",), "have": ("had",),
    "hear": ("heard",), "keep": ("kept",), "know": ("knew",),
    "leave": ("left",), "lose": ("lost",), "make": ("made",),
    "meet": ("met",), "pay": ("paid",), "read": ("read",),
    "run": ("ran",), "say": ("said",), "see": ("saw",),
    "send": ("sent",), "sit": ("sat",), "sleep": ("slept",),
    "speak": ("spoke",), "spend": ("spent",), "stand": ("stood",),
    "swim": ("swam",), "take": ("took",), "teach": ("taught",),
    "tell": ("told",), "think": ("thought",), "understand": ("understood",),
    "wake": ("woke",), "wear": ("wore",), "win": ("won",),
    "write": ("wrote",),
}

# Закрытый список «не то слово»: пары РАЗНЫХ слов, которые похожи по буквам
# (догадка по difflib отнесла бы их к опечатке). §46: lay -> lie, possible -> possibly.
WORD_CHOICE_PAIRS = {
    ("lay", "lie"), ("lie", "lay"),
    ("possible", "possibly"), ("probable", "probably"),
    ("say", "tell"), ("tell", "say"),
    ("do", "make"), ("make", "do"),
    ("learn", "teach"), ("teach", "learn"),
    ("lose", "loose"), ("loose", "lose"),
    ("then", "than"), ("than", "then"),
    ("its", "it's"), ("it's", "its"),
    ("affect", "effect"), ("effect", "affect"),
    ("borrow", "lend"), ("lend", "borrow"),
}


# ---------------------------------------------------------
# Правило: нормализация и догадка
# ---------------------------------------------------------
def normalize_rule(value):
    """Любое слово модели → одно из RULES. Неизвестное → "other"."""
    key = str(value or "").strip().lower()
    key = key.replace("-", "_").replace(" ", "_")
    return key if key in RULES else "other"


def _words(text):
    """Слова латиницей в нижнем регистре (апостроф внутри слова сохраняем)."""
    return re.findall("[A-Za-z']+", str(text or "").lower())


def _diff(first, second):
    """Что убрали и что добавили (с учётом повторов)."""
    a, b = Counter(first), Counter(second)
    return list((a - b).elements()), list((b - a).elements())


def guess_rule(wrong, correct):
    """ДОГАДКА правила по паре «было → стало» (модель не спрашиваем).

    Нужна только там, где правила нет: старые записи из JSON и правки из
    описания фото. Правило от Аналитика всегда важнее этой догадки.
    """
    was, now = _words(wrong), _words(correct)
    if not was or not now or was == now:
        return "other"
    if sorted(was) == sorted(now):
        return "word_order"          # те же слова, другой порядок

    removed, added = _diff(was, now)

    # вспомогательный глагол: you not have → you don't have
    if added and set(added) <= AUX_WORDS and (not removed or set(removed) <= AUX_WORDS):
        return "aux_verb"
    # артикль добавили/убрали/заменили
    if added and set(added) <= ARTICLES and (not removed or set(removed) <= ARTICLES):
        return "article"
    if removed and not added and set(removed) <= ARTICLES:
        return "article"
    # лишнее/пропавшее "to" после модального: I must to say -> I must say
    if removed == ["to"] and not added:
        return "verb_form"

    # предлог поменяли на другой предлог
    if removed and added and set(removed) <= PREPOSITIONS and set(added) <= PREPOSITIONS:
        return "preposition"
    # предлог ПРОПАЛ вместе с лишними словами: one time in month -> once a month
    if set(removed) & PREPOSITIONS:
        return "preposition"

    if len(removed) == 1 and len(added) == 1:
        old, new = removed[0], added[0]
        if (old, new) in WORD_CHOICE_PAIRS:
            return "word_choice"     # lay -> lie: ДРУГОЕ слово, не опечатка
        # наречие вместо прилагательного: possible -> possibly (НЕ «написание»)
        if new.endswith("ly") and (new[:-2] == old or new[:-2] + "e" == old):
            return "word_choice"
        if new in IRREGULAR_PAST.get(old, ()):
            return "past_simple"
        if new == old + "ed" or (old.endswith("e") and new == old + "d"):
            return "past_simple"
        if new == old + "s" or new == old + "es" \
                or (old.endswith("y") and new == old[:-1] + "ies"):
            return "plural"
        ratio = difflib.SequenceMatcher(None, old, new).ratio()
        if ratio >= 0.8:
            return "spelling"
        return "word_choice"         # одно слово заменили другим = «не то слово»

    return "other"


# ---------------------------------------------------------
# Ярлык модели: возможен ли он для ЭТОЙ правки
# ---------------------------------------------------------
def _only(words, pool):
    """Все слова из списка входят в набор (и список не пустой)."""
    return bool(words) and set(words) <= pool


def rule_fits(rule, wrong, correct):
    """Может ли правило `rule` вообще объяснить эту правку.

    Модель называет правило уверенно, но иногда мимо: «sily → silly»
    (орфография) получила ярлык article, хотя артиклей в правке нет вовсе —
    такой ярлык физически невозможен. Пусть решает догадка, а не он.

    Правила-«свалки» (other) и порядок слов сюда не относятся: за них
    отвечает вызывающий код, для word_order структурной проверки нет.
    """
    was, now = _words(wrong), _words(correct)
    if not was or not now or was == now:
        return False
    removed, added = _diff(was, now)
    changed = len(removed) + len(added)

    if rule == "article":
        return ((not added or _only(added, ARTICLES))
                and (not removed or _only(removed, ARTICLES)))
    if rule == "aux_verb":
        return ((not added or _only(added, AUX_WORDS))
                and (not removed or _only(removed, AUX_WORDS)))
    if rule == "preposition":
        return ((not added or _only(added, PREPOSITIONS))
                and (not removed or _only(removed, PREPOSITIONS)))
    if rule == "word_order":
        return True                  # перестановку по словам не проверить
    if rule in ("spelling", "verb_form", "plural", "past_simple", "word_choice"):
        if rule == "verb_form" and removed == ["to"] and not added:
            return True              # i must to say -> I must say
        if changed > 2 or len(removed) != 1 or len(added) != 1:
            return rule == "word_choice" and changed <= 4
        old, new = removed[0], added[0]
        if rule == "spelling":
            return difflib.SequenceMatcher(None, old, new).ratio() >= 0.75
        if rule == "past_simple":
            return new in IRREGULAR_PAST.get(old, ()) or new == old + "ed" \
                or (old.endswith("e") and new == old + "d")
        if rule == "plural":
            return new.endswith("s") or old.endswith("s")
        return True                  # word_choice / verb_form — слово заменили
    return False


def pick_rule(wrong, correct, model_rule=None):
    """Итоговое правило ошибки: ярлык модели, если он возможен, иначе догадка.

    С 31.10.2026 (§55): раньше правило брали у модели как есть, и в базе
    лежало `article | sily → silly`. Адаптивный урок по такому ярлыку учил
    бы не тому, поэтому невозможный ярлык заменяется догадкой по паре слов.
    """
    rule = normalize_rule(model_rule)
    has_model = bool(str(model_rule or "").strip()) and rule != "other"
    if has_model and rule_fits(rule, wrong, correct):
        return rule
    guess = guess_rule(wrong, correct)
    if has_model:
        # догадка тоже не разобралась — оставляем слово модели как есть
        return rule if guess == "other" else guess
    return guess


# ---------------------------------------------------------
# Агрегация
# ---------------------------------------------------------
def gap_threshold():
    """Сколько раз правило должно встретиться, чтобы звать его пробелом."""
    try:
        return max(1, int(getattr(config, "GAPS_MIN_COUNT", 2)))
    except (TypeError, ValueError):
        return 2


def library_rule(wrong, correct):
    """Правило библиотеки для пары «было -> стало» (a2.lay_lie) или ''."""
    if phrases is None:
        return ""
    try:
        return phrases.rule_for_words(wrong, correct) or ""
    except Exception:
        return ""


def mastered_ids(user_id=None):
    """Правила библиотеки, которые ученик уже отработал (§55 шаг 2)."""
    try:
        return stats_store.mastered_rules(user_id)
    except Exception:
        return set()


def mastered_stamps(user_id=None):
    """{правило: когда отмечено «усвоено»} — §135.2 (06.12.2026).

    Отметка живёт в drill_state (три верных подряд), но aggregate её НЕ
    применял к правилам: проверял только пары библиотеки. Из-за этого
    word_choice / verb_form / article, закрытые 03–05.12, снова попадали в
    петлю каждого блока — ученик: «я их исправил, зачем опять?».

    Ключи пар («pair|…», «a2.lay_lie») сюда не идут: у них своя отметка.
    """
    try:
        state = stats_store.drill_state(user_id)
    except Exception:
        return {}
    out = {}
    for rule, item in (state or {}).items():
        stamp = str((item or {}).get("mastered_at") or "").strip()
        if not stamp or str(rule).startswith("pair|") or "." in str(rule):
            continue
        out[str(rule)] = stamp
    return out


def aggregate(rows=None, user_id=None):
    """Свести записи по правилам: [( правило, сколько, примеры, даты ), …].

    rows=None → читаем базу. Сортировка: сначала частые, внутри — по имени
    правила, чтобы таблица не «прыгала» между перерисовками.
    """
    data = stats_store.rows(user_id) if rows is None else (rows or [])
    # §55 шаг 2: отработанное правило пробелом больше не считается.
    # Если записи передали СНАРУЖИ и ученик не назван — считаем как дали
    # (отчёты и тесты видят ровно то, что положили).
    done = mastered_ids(user_id) if (rows is None or user_id is not None) else set()
    # §135.2: усвоенное правило пробелом НЕ считается — пока по нему нет
    # СВЕЖИХ ошибок (позже отметки). Новая ошибка снимает отметку сама
    # (stats_store.drill_fail), но правки из фото/урока отметку не трогают,
    # поэтому решает ВРЕМЯ последней ошибки.
    stamps = mastered_stamps(user_id) if (rows is None or user_id is not None) else {}
    pair_cache = {}          # (было, стало) → правило библиотеки (05.12.2026)
    buckets = {}
    for row in data:
        if not isinstance(row, dict):
            continue
        if done:
            key = (str(row.get("wrong") or ""), str(row.get("correct") or ""))
            # 05.12.2026: было 136 058 записей и 0,3 мс на КАЖДУЮ → 33 с
            # на перерисовке «Статистики». В базе 160 разных пар — кэш решает.
            if key in pair_cache:
                lib = pair_cache[key]
            else:
                lib = library_rule(row.get("wrong"), row.get("correct"))
                pair_cache[key] = lib
            if lib and lib in done:
                continue          # фразы этого правила уже отработаны
        rule = normalize_rule(row.get("rule"))
        bucket = buckets.get(rule)
        if bucket is None:
            bucket = buckets[rule] = {
                "rule": rule,
                "label": RULE_RU.get(rule, rule),
                "count": 0,
                "examples": [],
                "first": "",
                "last": "",
            }
        bucket["count"] += 1
        wrong = str(row.get("wrong") or "").strip()
        correct = str(row.get("correct") or "").strip()
        pair = (wrong, correct)
        if (wrong or correct) and pair not in bucket["examples"] \
                and len(bucket["examples"]) < 3:
            bucket["examples"].append(pair)
        date = str(row.get("date") or "").strip()
        if date:
            if not bucket["first"] or date < bucket["first"]:
                bucket["first"] = date
            if not bucket["last"] or date > bucket["last"]:
                bucket["last"] = date

    out = list(buckets.values())
    # «прочее» — ВСЕГДА последним: это не правило, и вверху таблицы ему не место
    out.sort(key=lambda b: (b["rule"] == "other", -b["count"], b["rule"]))
    limit = gap_threshold()
    for bucket in out:
        stamp = str(stamps.get(bucket["rule"]) or "")
        # §135.2: «усвоено» = отметка есть, а ошибок ПОСЛЕ неё нет. Такие
        # правила остаются в таблице (видно глазами), но пробелом не считаются
        # и в петлю не идут: усвоил — двигаемся дальше (решение ученика).
        bucket["mastered"] = bool(stamp) and bucket["last"] <= stamp
        # «без правила» пробелом не считается, даже если встречалось 10 раз
        bucket["is_gap"] = (bucket["count"] >= limit
                            and bucket["rule"] != "other"
                            and not bucket["mastered"])
    return out


def top_pair(user_id=None, rows=None, min_words=2, max_words=8,
             lessons=None):
    """Самая частая ПОДТВЕРЖДЁННАЯ пара «было -> стало» для дрилла (§55).

    Возвращает {"rule", "label", "wrong", "correct", "count"} или None.

    Почему так осторожно:
      * «прочее» не берём — там свалка, учить по ней нечему;
      * правило должно быть ПРОБЕЛОМ (>= GAPS_MIN_COUNT повторов), иначе
        первый же случайный промах стал бы первым заданием урока;
      * пара должна быть фразой (2..8 слов): повторить «went» вместо «go»
        ученик сможет, но это дрилл на одно слово, а не на речь.
    """
    data = stats_store.rows(user_id) if rows is None else (rows or [])
    # 🔴 §150 (07.12.2026). Ученик: «в упражнении «слова» слова и фразы
    # со старых дриллов, уровень выше, чем я прохожу сейчас». Разминка
    # брала ЛЮБУЮ старую ошибку, в том числе из материала города (A2).
    # Теперь передаём уроки ТЕКУЩЕГО мира: чужие в разминку не идут.
    # Записи без урока (свободный разговор) — тоже: их уровень не проверить,
    # а материал там бывал выше A0.
    if lessons is not None:
        allowed = set(str(x) for x in lessons)
        data = [row for row in data
                if str((row or {}).get("lesson") or "").strip() in allowed]

    counts = {}                  # правило -> сколько раз встретилось
    pairs = {}                   # правило -> [(слов, дата, было, стало)]
    for row in data:
        if not isinstance(row, dict):
            continue
        rule = normalize_rule(row.get("rule"))
        counts[rule] = counts.get(rule, 0) + 1
        wrong = str(row.get("wrong") or "").strip()
        correct = str(row.get("correct") or "").strip()
        if not wrong or not correct:
            continue
        # Мусор в базе (09.11.2026): пустая сторона, не-английский текст и
        # «ответ не по теме» — это не пробел языка. Старые записи чистим
        # ЗДЕСЬ, при чтении: саму базу не трогаем.
        try:
            from roles import analyst as _analyst
            if _analyst.is_junk_pair(wrong, correct):
                continue
            if _analyst.is_off_topic(row.get("note")):
                continue
        except Exception:
            pass                 # аналитик недоступен — считаем как есть
        size = len(_words(correct))
        if size < min_words or size > max_words:
            continue
        pairs.setdefault(rule, []).append((size, str(row.get("date") or ""),
                                           wrong, correct))

    limit = gap_threshold()
    # §55 шаг 2: отработанные правила в дрилл больше не предлагаем.
    # Записи пришли СНАРУЖИ и ученик не назван → живую базу не читаем
    # (так же считает aggregate): тесты и отчёты видят ровно данное.
    done_ids = mastered_ids(user_id) if (rows is None or user_id is not None) else set()
    # §85 (16.11.2026): фразу ученик сказал ВЕРНО → в разминку не берём.
    # Раньше сюда попадала только отметка правила библиотеки, а у пары без
    # правила её не было вовсе: «want to see -> would like to see» шла первой
    # на каждом запуске, шесть раз подряд (жалоба ученика 16.11.2026).
    done_pairs = (stats_store.pairs_done(user_id)
                  if (rows is None or user_id is not None) else set())
    # Сама ПАРА тоже считается (живой экзамен 09.11.2026): правило word_choice
    # набрало 20 записей, а внутри него была одна случайная фраза «hamburger ->
    # a cold drink or a hot drink» — она и уходила в дрилл только потому, что
    # оказалась САМОЙ ДЛИННОЙ. Теперь решает повторяемость пары.
    pair_counts = {}
    for rule, items in pairs.items():
        for size, date, wrong, correct in items:
            key = (wrong.lower(), correct.lower())
            seen_count, _s, _d, w, c = pair_counts.get(
                key, (0, size, date, wrong, correct))
            pair_counts[key] = (seen_count + 1, size, _d, w, c)
    ranking = []                 # (повторов пары, повторов правила, длина)
    for rule, items in pairs.items():
        if rule == "other" or counts.get(rule, 0) < limit:
            continue
        for size, date, wrong, correct in items:
            key = (wrong.lower(), correct.lower())
            seen_count = pair_counts.get(key, (0,))[0]
            if done_pairs and stats_store.pair_key(wrong, correct) in done_pairs:
                continue         # эту фразу ученик уже сказал верно
            lib = library_rule(wrong, correct)
            if lib and lib in done_ids:
                continue         # эту пару ученик уже отработал
            ranking.append((seen_count, counts.get(rule, 0), size, date,
                            rule, wrong, correct))
    if not ranking:
        return None
    # сначала пара, которая ПОВТОРЯЛАСЬ; при равенстве — правило, где больше
    # записей; потом фраза подлиннее (ближе к живой речи); потом свежая
    seen, rule_total, _size, _date, rule, wrong, correct = sorted(
        ranking, key=lambda it: (-it[0], -it[1], -it[2], it[3]))[0]
    return {"rule": rule, "label": RULE_RU.get(rule, rule), "wrong": wrong,
            "correct": correct, "count": rule_total, "pair_count": seen}


def _example_text(pairs, limit=1):
    """Одна-две пары «было → стало» строкой для промпта."""
    parts = []
    for wrong, correct in pairs[:limit]:
        if wrong and correct:
            parts.append('"%s" -> "%s"' % (wrong, correct))
        elif wrong:
            parts.append('"%s"' % wrong)
    return "; ".join(parts)


def prompt_block(user_id=None, limit=None, rows=None):
    """Строка «частые проблемы» для Планировщика И Аналитика (английский).

    Пусто, если пробелов нет или блок выключен в config. «other» не отдаём.
    Формулировка осторожная: список — это СПРАВКА, а не список того, что
    надо найти (иначе модель начинает выдумывать ошибки, §35/§45).
    """
    if not getattr(config, "GAPS_IN_PROMPT", True):
        return ""
    try:
        limit = int(limit or getattr(config, "GAPS_PROMPT_LIMIT", 3))
    except (TypeError, ValueError):
        limit = 3
    items = [b for b in aggregate(rows=rows, user_id=user_id)
             if b["rule"] != "other" and b["is_gap"]]
    if not items:
        return ""
    lines = ["- %s: %d times%s" % (RULE_EN.get(b["rule"], b["rule"]), b["count"],
                                   (" (e.g. %s)" % _example_text(b["examples"]))
                                   if b["examples"] else "")
             for b in items[:max(1, limit)]]
    return ("STUDENT'S RECURRING PROBLEMS on record (statistics only, not a to-do list; do NOT\n"
            "hunt for them):\n"
            + "\n".join(lines) + "\n"
            "Correct ONLY real mistakes in this message. Never invent a mistake\n"
            "to match this list; a correct sentence stays correct.")


def table_rows(user_id=None, limit=10, rows=None):
    """Строки для таблицы «Профиль → Статистика»: [( правило, раз, примеры )]."""
    out = []
    for bucket in aggregate(rows=rows, user_id=user_id):
        examples = []
        for wrong, correct in bucket["examples"]:
            if wrong and correct:
                examples.append("%s → %s" % (wrong, correct))
            elif wrong:
                examples.append(wrong)
            if len(examples) >= 2:
                break
        out.append({
            "rule": bucket["rule"],
            "label": bucket["label"],
            "count": bucket["count"],
            "examples": "; ".join(examples),
            "gap": bucket["is_gap"],
        })
        if limit and len(out) >= limit:
            break
    return out
