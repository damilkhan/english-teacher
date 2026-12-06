# -*- coding: utf-8 -*-
# =========================================================
# STT_CONTEXT.PY — пост-правка распознавания по контексту урока
# =========================================================
# Зачем (жалоба ученика 01.12.2026, живые уроки 1.1 и 1.5):
#   «я произношу правильно, а он не распознаёт имена Анна и Том
#    и вставляет всякую хрень вместо них».
#   В логе: tom -> dam / dum / domo / dorm / doom, anna -> isa / anne.
#
# Подсказки Whisper (hotwords) тут УЖЕ стояли («Damil, Tom, Anna, Saying,
# Hi») и не помогли: имена короткие, а «dam», «doom» — настоящие английские
# слова, модель выбирает слово, а не имя. Поэтому второй рычаг — ПОСЛЕ
# распознавания: сравнить услышанное с контекстом урока.
#
# Правило (сформулировано учеником):
#   * слово, которое ЕСТЬ в контексте урока (имена, слова, вопрос),
#     не трогаем — только приводим к написанию урока (tom -> Tom);
#   * слово, которого в контексте НЕТ, но которое похоже на ИМЯ урока,
#     заменяем именем (dam -> Tom);
#   * частые английские слова (is, the, him, me…) НЕ трогаем НИКОГДА:
#     иначе «him» превратился бы в «Tom»;
#   * длинные слова не трогаем: там ошибка распознавания редка, а цена
#     замены высока.
# Каждая замена печатается в лог: если правило сработало зря, это видно.
# =========================================================

import re
from difflib import SequenceMatcher

VOWELS = "aeiouy"

# Слова, которые НЕ переделываем ни во что: служебные и самые частые.
# Список короткий намеренно — он защищает от «him -> Tom».
PROTECTED = frozenset("""
a an the is am are was were be been and or but not no yes do does did
i you he she it we they me him her us them my your his its our their
this that these those there here what who where when why how which
in on at of to for with from by about as so if then than too very
good bad fine ok okay hello hi hey bye goodbye thanks thank please sorry
morning evening night day today tomorrow now can could will would shall
should may might must have has had one two three four five six seven
eight nine ten red blue green black white brown yellow big small
come go say said says tell told speak talk hear listen repeat again
one's name named door open close home house work food eat drink water
""".split())


# Слова, с которых начинается предложение рассказа: это НЕ имена.
STORY_STARTERS = frozenset("""
    the a an it i he she we they this that there then next and but so now
    do does what who when where why how my your his her our their
    please thank thanks come open close look listen today
""".split())

MIN_LEN = 3          # слово короче — не трогаем
MAX_LEN = 12         # слово длиннее — не трогаем
SAME_KEY_SCORE = 0.85    # согласный скелет совпал — почти наверняка имя
RATIO_SCORE = 0.72       # простое сходство букв (anna/anne)
MIN_SCORE = 0.6          # ниже — не трогаем


def _key(word):
    """Согласный скелет слова без первого звука и без плавных r/l.

    tom -> m, dam -> m, dum -> m, doom -> m, dorm -> m, domo -> m;
    anna -> nn, anne -> nn; isa -> s (не совпало с anna — и правильно).
    Первый звук выкидываем потому, что Whisper чаще всего путает именно
    его (t -> d), а плавные — потому что «dorm» и «doom» теряют их первыми.
    """
    body = word.lower()[1:]
    return "".join(ch for ch in body if ch not in VOWELS and ch not in "rl'")


def _score(token, name):
    """Насколько услышанное похоже на имя: 1.0 — то же слово."""
    first, second = token.lower(), name.lower()
    if first == second:
        return 1.0
    diff = abs(len(first) - len(second))
    if diff > 2:
        return 0.0
    key_one, key_two = _key(first), _key(second)
    # 🔴 06.12.2026 (§140). Живой урок 3.1: ученик сказал «My name is
    # Damil» — приложение записало «damil -> Tom». Скелет слова у «damil»
    # тоже «m» (damil -> amil -> m: гласные и r/l выброшены), как у «tom»
    # и «dam». ОДНА буква в скелете — слишком слабая улика.
    # Правило: скелет из ОДНОЙ буквы верим только при почти той же длине
    # слова (dam/dum/domo/dorm/doom -> Tom, но damil -> не Tom).
    if key_one and key_one == key_two and (len(key_one) > 1 or diff <= 1):
        return SAME_KEY_SCORE
    return SequenceMatcher(None, first, second).ratio()

def tokens(text):
    """Слова текста по порядку (без знаков)."""
    return re.findall(r"[A-Za-z']+", str(text or ""))


def collect(material=None, question="", phrases=()):
    """Контекст урока: (имена в написании урока, остальные слова).

    material — словарь материала (scene/ask/story/words), как он лежит
    в data/lessons_a0.json. question — вопрос, который прозвучал сейчас.
    phrases — фразы, которые урок ЖДЁТ прямо сейчас (05.12.2026):
    эталон-фраза пункта урока слов («Hi, Tom!») или пример карточки.
    У урока слов материала в data/lessons_*.json НЕТ, поэтому без этого
    параметра имена из его фраз не собирались вовсе.
    """
    material = material if isinstance(material, dict) else {}
    names, words = [], []

    def _add(bucket, item):
        text = " ".join(str(item or "").split())
        if not text or len(text) > 24:
            return
        if text.lower() not in [x.lower() for x in bucket]:
            bucket.append(text)

    for row in (material.get("scene") or ()):
        if isinstance(row, dict):
            _add(names, row.get("who"))
    for source in list(material.get("ask") or ()) + [question]:
        parts = str(source or "").split()
        for index, part in enumerate(parts):
            word = "".join(ch for ch in part if ch.isalpha() or ch == "'")
            if (index > 0 and len(word) >= 3 and word[:1].isupper()
                    and word.lower() not in ("english", "russian")):
                _add(names, word)
    # имена есть и в РАССКАЗЕ урока-аудирования: у 1.5 ни сцены, ни
    # вопросов нет, а Том и Анна названы только там.
    for row in (material.get("story") or ()):
        for part in str(row or "").split():
            word = "".join(ch for ch in part if ch.isalpha() or ch == "'")
            if (len(word) >= 3 and word[:1].isupper()
                    and word.lower() not in PROTECTED
                    and word.lower() not in STORY_STARTERS):
                _add(names, word)
    # 05.12.2026: имена из ФРАЗ (урок слов, карточка повторения).
    for source in (phrases or ()):
        for index, part in enumerate(str(source or "").split()):
            word = "".join(ch for ch in part if ch.isalpha() or ch == "'")
            if (index > 0 and len(word) >= 3 and word[:1].isupper()
                    and word.lower() not in PROTECTED
                    and word.lower() not in STORY_STARTERS):
                _add(names, word)
    for source in (material.get("words") or ()):
        for word in str(source or "").split():
            _add(words, "".join(ch for ch in word if ch.isalpha() or ch == "'"))
    for source in (list(material.get("story") or ()) + [question]
                   + list(phrases or ())):
        for word in str(source or "").split():
            clean = "".join(ch for ch in word if ch.isalpha() or ch == "'")
            if len(clean) > 2:
                _add(words, clean)
    return names, words


def names_in(*texts):
    """Имена из готовых фраз (без материала урока): ['Tom', 'Anna'].

    Нужно для подсказки распознаванию ДО того, как текст услышан: у урока
    слов и у карточки повторения есть только сама фраза.
    """
    out = []
    flat = []
    for item in texts:
        if isinstance(item, (list, tuple)):
            flat.extend(item)
        else:
            flat.append(item)
    for source in flat:
        for index, part in enumerate(str(source or "").split()):
            word = "".join(ch for ch in part if ch.isalpha() or ch == "'")
            if (index > 0 and len(word) >= 3 and word[:1].isupper()
                    and word.lower() not in PROTECTED
                    and word.lower() not in STORY_STARTERS
                    and word not in out):
                out.append(word)
    return out


def fix(text, names=(), words=(), question=""):
    """Поправить распознанное по контексту урока.

    Возвращает (новый_текст, [(было, стало), ...]). Пустой список правок —
    текст не тронут, байт в байт как пришёл от модели.
    """
    value = str(text or "")
    if not value.strip():
        return value, []
    name_list = [str(n).strip() for n in names if str(n).strip()]
    if not name_list:
        return value, []
    known = set(str(w).lower() for w in words if str(w).strip())
    known.update(str(w).lower() for w in name_list)
    for extra in tokens(question):
        known.add(extra.lower())
    canonical = {str(n).lower(): str(n) for n in name_list}

    fixes = []

    def _replace(match):
        word = match.group(0)
        low = word.lower()
        # сокращения (i'm, it's, don't) не трогаем: это форма, а не имя.
        # Живой прогон правила 01.12.2026: без этой строки 'i'm dom'
        # превращалось в 'Tom Tom'.
        if "'" in word:
            return word
        if len(low) < MIN_LEN or len(low) > MAX_LEN:
            return word
        if low in canonical:                    # имя, но с маленькой буквы
            right = canonical[low]
            if right != word:
                fixes.append((word, right))
            return right
        if low in PROTECTED or low in known:     # слово урока / служебное
            return word
        best, best_score, tie = "", 0.0, False
        for name in name_list:
            score = _score(word, name)
            if score > best_score + 1e-9:
                best, best_score, tie = name, score, False
            elif abs(score - best_score) < 1e-9:
                tie = True
        if not best or tie or best_score < MIN_SCORE:
            return word
        fixes.append((word, best))
        return best

    result = re.sub(r"[A-Za-z']+", _replace, value)
    return result, fixes
