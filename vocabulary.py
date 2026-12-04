# -*- coding: utf-8 -*-
# =========================================================
# VOCABULARY.PY — карточки слов для интервального повторения
# =========================================================
# Зачем: ученик переводит ОДИНОЧНОЕ слово в экспресс-переводчике — слово
# копится САМО (без кнопок «сохранить»), и позже Джейн его спрашивает.
#
# Одно ЗНАЧЕНИЕ = одна карточка («ключ» → key / wrench → две карточки).
# Поля карточки:
#   word     — русское слово, которое переводил ученик («ключ»);
#   en       — английское значение («key»);
#   example  — пример из переводчика («Open the door with this key.»);
#   level    — ступень 0..5 (5 = выучено, больше не спрашиваем);
#   next_due — когда спросить в следующий раз («ГГГГ-ММ-ДД»);
#   theme    — тема-блок карты («city/point_1»), если слово из банка;
#   created / last_ok / hits / misses — статистика.
#
# ЛЕСТНИЦА (интервалы в INTERVALS_DAYS):
#   0 новая → 1 через 1 день → 2 через 3 дня → 3 через 7 дней →
#   4 через 21 день → 5 выучено (не спрашиваем).
#   Удачный ответ (вердикт GOOD) → +1;
#   промах («Почти»/«Попробуй») → уровень НЕ трогаем (решение 53), только
#   «спросить завтра»: одна осечка не отбрасывает слово назад.
#
# Модуль ЧИСТЫЙ: ни Tk, ни файлов, ни модели — только расчёт карточек.
# Читает и пишет их profile_store.py (рядом с ошибками в файле прогресса).
# =========================================================

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any, List, Optional, Tuple

import config

LEARNED = 5                       # с этой ступени слово «выучено»
MISS_DELAY_DAYS = 1               # промах → спросить завтра
# Индекс = уровень. 0 дней у новой карточки: её можно спросить уже сегодня.
INTERVALS_DAYS = (0, 1, 3, 7, 21, None)

HARD_MISSES = 2                   # столько промахов — слово «трудное»
SESSION_PLAN = {"theme": 3, "passed": 1, "hard": 1}   # + новые (config)

_CYR_RE = re.compile(r"[\u0400-\u04FF]")
_NUMBERING_RE = re.compile(r"^\s*(\d+[.)]|[-*\u2022])\s*")
# Чем в строке переводчика отделено значение от примера («key — пример»).
_SEPARATORS = ("\u2014", "\u2013", " - ", ":")


# ---------------------------------------------------------
# Даты (всё храним строками «ГГГГ-ММ-ДД», чтобы файл читался глазами)
# ---------------------------------------------------------
def _as_date(value=None) -> date:
    """Дата из строки/date/datetime; None или мусор → сегодня."""
    if value is None:
        return date.today()
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return date.today()
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return date.today()


def _iso(day: date) -> str:
    return day.isoformat()


def today_text() -> str:
    """Сегодняшняя дата строкой (для тестов можно передать свою)."""
    return _iso(date.today())


# ---------------------------------------------------------
# Разбор ответа переводчика
# ---------------------------------------------------------
def parse_line(line) -> Optional[Tuple[str, str]]:
    """Строка «key — Open the door with this key.» → (значение, пример).

    Возвращает None, если строку нельзя считать переводом (пусто, кириллица).
    """
    text = _NUMBERING_RE.sub("", str(line or "")).strip()
    text = text.strip('"').strip("\u201c\u201d").strip("'").strip()
    if not text or _CYR_RE.search(text):
        return None
    en, example = text, ""
    for sep in _SEPARATORS:
        if sep in text:
            left, right = text.split(sep, 1)
            left = left.strip().strip('"').strip("'").strip()
            right = right.strip().strip('"').strip("'").strip()
            if left:
                en, example = left, right
                break
    if not en or _CYR_RE.search(en):
        return None
    return en, example


def parse_meanings(lines) -> List[dict]:
    """Список строк переводчика → [{"en": …, "example": …}, …] без повторов."""
    out: List[dict] = []
    seen = set()
    for line in (lines or []):
        if isinstance(line, dict):
            en = str(line.get("en") or "").strip()
            example = str(line.get("example") or "").strip()
            parsed = (en, example) if en else None
        else:
            parsed = parse_line(line)
        if not parsed:
            continue
        en, example = parsed
        key = en.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append({"en": en, "example": example})
    return out


def card_key(word, en) -> str:
    """Ключ уникальности карточки: одно слово + одно значение."""
    return "%s|%s" % (str(word or "").strip().lower(),
                      str(en or "").strip().lower())


# ---------------------------------------------------------
# Карточки
# ---------------------------------------------------------
def new_card(word, en, example="", today=None) -> dict:
    """Новая карточка уровня 0 (её можно спросить уже сегодня)."""
    day = _as_date(today)
    return {
        "word": str(word or "").strip(),
        "en": str(en or "").strip(),
        "example": str(example or "").strip(),
        "level": 0,
        "created": _iso(day),
        "last_ok": None,
        "next_due": _iso(day),
        "hits": 0,
        "misses": 0,
    }


def add_meanings(cards, word, meanings, today=None, limit=None) -> List[dict]:
    """Добавить значения слова в список карточек → список НОВЫХ карточек.

    • дубликаты (то же слово + то же значение) не добавляются — поэтому
      уже выученное слово повторным переводом НЕ сбрасывается: для него
      просто нет новой карточки;
    • meanings — строки переводчика («key — пример») или готовые словари.
    """
    parsed = parse_meanings(meanings)
    existing = set()
    for card in (cards or []):
        if isinstance(card, dict):
            existing.add(card_key(card.get("word"), card.get("en")))
    added: List[dict] = []
    for item in parsed:
        en = str(item.get("en") or "").strip()
        if not en:
            continue
        key = card_key(word, en)
        if key in existing:
            continue
        cards.append(new_card(word, en, item.get("example") or "", today))
        existing.add(key)
        added.append(cards[-1])
    if added:
        trim(cards, limit)
    return added


def find_card(cards, word, en) -> Optional[dict]:
    """Карточка по паре «слово + значение» (или None)."""
    key = card_key(word, en)
    for card in (cards or []):
        if isinstance(card, dict) and card_key(card.get("word"), card.get("en")) == key:
            return card
    return None


def level_of(card) -> int:
    """Уровень карточки, приведённый к 0..5 (битые данные не ломают работу)."""
    try:
        level = int((card or {}).get("level", 0))
    except (TypeError, ValueError):
        level = 0
    return max(0, min(LEARNED, level))


def is_learned(card) -> bool:
    """Слово выучено — больше не спрашиваем."""
    return level_of(card) >= LEARNED


def interval_days(level) -> Optional[int]:
    """Сколько дней ждать до следующего вопроса (None — больше не спрашиваем)."""
    return INTERVALS_DAYS[level_of({"level": level})]


def next_due_text(level, base=None) -> Optional[str]:
    """Дата следующего вопроса для уровня (None — «выучено»)."""
    step = interval_days(level)
    if step is None:
        return None
    return _iso(_as_date(base) + timedelta(days=step))


# ---------------------------------------------------------
# Ответы ученика: лестница вверх и вниз
# ---------------------------------------------------------
def register_success(card, today=None):
    """Удачный ответ (вердикт GOOD): +1 к уровню и новая дата вопроса."""
    if not isinstance(card, dict):
        return None
    day = _as_date(today)
    level = min(LEARNED, level_of(card) + 1)
    card["level"] = level
    card["last_ok"] = _iso(day)
    card["hits"] = _int(card.get("hits")) + 1
    card["next_due"] = next_due_text(level, day)
    return card


def register_miss(card, today=None):
    """Промах («Почти»/«Попробуй»): уровень НЕ меняем, спросить завтра.

    Решение ученика 53 (27.10.2026): промах только переносит вопрос на
    завтра (MISS_DELAY_DAYS += 1 день). Причина — осечка распознавания не
    должна отбрасывать слово назад. Уровень двигает ТОЛЬКО удачный ответ.
    """
    if not isinstance(card, dict):
        return None
    day = _as_date(today)
    card["misses"] = _int(card.get("misses")) + 1
    card["next_due"] = _iso(day + timedelta(days=MISS_DELAY_DAYS))
    return card


def _int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


# ---------------------------------------------------------
# Что спрашивать сегодня
# ---------------------------------------------------------
def _due_date(card) -> date:
    """Дата «пора спросить» из карточки (пусто/мусор → «давно пора»)."""
    text = str((card or {}).get("next_due") or "").strip()
    if not text:
        return date.min
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return date.min


def due_cards(cards, today=None, limit=None) -> List[dict]:
    """Карточки, которые пора спросить: сначала самые «просроченные».

    limit — сколько слов за один заход (по умолчанию config.VOCAB_SESSION_SIZE).
    """
    day = _as_date(today)
    pairs = []
    for card in (cards or []):
        if not isinstance(card, dict) or is_learned(card):
            continue
        if not str(card.get("en") or "").strip():
            continue
        due = _due_date(card)
        if due <= day:
            # порядок: дата → уровень → когда заведена (стабильно и понятно)
            pairs.append((due, level_of(card), str(card.get("created") or ""), card))
    pairs.sort(key=lambda item: item[:3])
    out = [item[3] for item in pairs]
    if limit is None:
        limit = session_size()
    if limit:
        out = out[:int(limit)]
    return out


def session_size() -> int:
    """Сколько слов за один заход (config.VOCAB_SESSION_SIZE)."""
    try:
        return max(1, int(getattr(config, "VOCAB_SESSION_SIZE", 5)))
    except (TypeError, ValueError):
        return 5

# ---------------------------------------------------------
# Заход по плану (решение 54): новые слова темы + корзины повтора
# ---------------------------------------------------------
# 5 новых + 5 повторов = 10 мест. Повторы делятся так: 3 из текущей темы,
# 1 из пройденных тем (освежить память), 1 из «трудных» (промахов ≥ 2).
# Пустая корзина место не теряет — его добирают другие созревшие карточки.
def plan() -> dict:
    """Сколько повторов каждой корзины (config.VOCAB_MIX, иначе SESSION_PLAN)."""
    raw = getattr(config, "VOCAB_MIX", None)
    if not isinstance(raw, dict):
        raw = SESSION_PLAN
    out = {}
    for key, default in SESSION_PLAN.items():
        try:
            out[key] = max(0, int(raw.get(key, default)))
        except (TypeError, ValueError):
            out[key] = default
    return out


def hard_misses() -> int:
    """Со скольких промахов слово считается «трудным»."""
    try:
        return max(1, int(getattr(config, "VOCAB_HARD_MISSES", HARD_MISSES)))
    except (TypeError, ValueError):
        return HARD_MISSES


def new_per_day() -> int:
    """Сколько новых слов давать за день (config.VOCAB_NEW_PER_DAY)."""
    try:
        return max(0, int(getattr(config, "VOCAB_NEW_PER_DAY", 5)))
    except (TypeError, ValueError):
        return 5


def on_demand_new() -> int:
    """Сколько НОВЫХ слов дать, когда ученик САМ попросил слова.

    Решение ученика 27.10.2026: просьба не смотрит на норму дня. Обязательный
    заход (раз в день) даёт new_per_day(), просьба — on_demand_new().
    """
    try:
        return max(0, int(getattr(config, "VOCAB_ON_DEMAND_NEW", 10)))
    except (TypeError, ValueError):
        return 10


def created_today(cards, today=None) -> int:
    """Сколько карточек ИЗ БАНКА заведено сегодня (норму не превышаем)."""
    day = _iso(_as_date(today))
    count = 0
    for card in (cards or []):
        if not isinstance(card, dict):
            continue
        if str(card.get("source") or "") != "bank":
            continue
        if str(card.get("created") or "") == day:
            count += 1
    return count


def card_for_word(item, today=None) -> dict:
    """Слово из банка (ru/en/example/theme) → новая карточка уровня 0."""
    item = item or {}
    card = new_card(item.get("ru"), item.get("en"), item.get("example") or "", today)
    card["theme"] = str(item.get("theme") or "").strip()
    card["source"] = "bank"
    return card


def pick_mix(cards, candidates=(), theme="", today=None, new_limit=None):
    """Собрать заход: повторы по корзинам, затем новые слова.

    candidates — готовые карточки из банка (порядок банка); дубликаты уже
    заведённых слов отбрасываются по паре «слово + значение».
    new_limit — сколько новых можно завести сегодня (None → new_per_day()).

    Возвращает (очередь карточек, НОВЫЕ карточки для записи в профиль).
    """
    day = _as_date(today)
    theme = str(theme or "").strip()
    existing = [c for c in (cards or [])
                if isinstance(c, dict) and not is_learned(c)
                and str(c.get("en") or "").strip()]
    known = {card_key(c.get("word"), c.get("en")) for c in existing}
    fresh = []
    for item in (candidates or []):
        if not isinstance(item, dict):
            continue
        key = card_key(item.get("word"), item.get("en"))
        if not str(item.get("en") or "").strip() or key in known:
            continue
        known.add(key)
        fresh.append(item)
    if new_limit is None:
        new_limit = new_per_day()
    fresh = fresh[:max(0, _int(new_limit))]

    due = [c for c in existing if _due_date(c) <= day]
    due.sort(key=lambda c: (_due_date(c), level_of(c), str(c.get("created") or "")))
    used = set()

    def take(bucket, count):
        out = []
        for card in bucket:
            if len(out) >= count:
                break
            key = card_key(card.get("word"), card.get("en"))
            if key in used:
                continue
            used.add(key)
            out.append(card)
        return out

    quotas = plan()
    queue = []
    queue += take([c for c in due if theme and str(c.get("theme") or "") == theme],
                  quotas["theme"])
    queue += take([c for c in due if str(c.get("theme") or "") != theme],
                  quotas["passed"])
    queue += take([c for c in due if _int(c.get("misses")) >= hard_misses()],
                  quotas["hard"])
    try:
        room = max(0, session_size() - len(fresh) - len(queue))
    except (TypeError, ValueError):
        room = 0
    if room:
        queue += take(due, room)
    out = queue + fresh
    # Окно НИКОГДА не больше захода: по просьбе ученика новых может быть 10,
    # и вместе с корзинами повторов вышло бы 15. Новые важнее повторов (они
    # уже записаны в профиль — окно обязано их показать), поэтому режем
    # повторы с конца, а новые — только если их больше размера окна.
    try:
        size = int(session_size()) or 0
    except (TypeError, ValueError):
        size = 0
    if size and len(out) > size:
        extra = len(out) - size
        queue = queue[:max(0, len(queue) - extra)]
        out = (queue + fresh)[:size]
    return out, fresh


def stats(cards, today=None) -> dict:
    """Сводка для вкладки «Профиль»: всего / к повторению / выучено."""
    cards = [c for c in (cards or []) if isinstance(c, dict)]
    learned = sum(1 for c in cards if is_learned(c))
    return {
        "total": len(cards),
        "learned": learned,
        "learning": len(cards) - learned,
        "due": len(due_cards(cards, today, limit=0)),
    }


# ---------------------------------------------------------
# Слова для промпта (этап C): вплести в разговор 1-2 слова ученика
# ---------------------------------------------------------
# Джейн получает НЕБОЛЬШОЙ список слов ученика и может естественно
# использовать их в ответе или попросить ученика их употребить. Это не
# экзамен: модель сама решает, уместно ли слово в текущей теме.
def prompt_words(cards, limit=None) -> List[str]:
    """Слова для необязательного блока промпта: ["ключ — key", …].

    Берём «трудные» слова: сначала нижние уровни, потом те, где больше
    промахов, потом давно не спрашивали. Выученные (5) не берём — их
    повторять не нужно, а в разговоре они уже не тянут вниз.
    """
    if limit is None:
        try:
            import config
            limit = int(getattr(config, "VOCAB_PROMPT_LIMIT", 4))
        except Exception:
            limit = 4
    try:
        limit = max(1, int(limit))
    except (TypeError, ValueError):
        limit = 4

    prepared = []
    for card in (cards or []):
        if not isinstance(card, dict) or is_learned(card):
            continue
        word = str(card.get("word") or "").strip()
        en = str(card.get("en") or "").strip()
        if not word or not en:
            continue
        prepared.append((level_of(card), -_int(card.get("misses")), _due_date(card),
                         "%s — %s" % (word, en)))
    prepared.sort(key=lambda item: item[:3])
    return [item[3] for item in prepared[:limit]]


# ---------------------------------------------------------
# Окно повторения (этап B): задание, эталон, «сегодня уже было»
# ---------------------------------------------------------
# Задание для ученика: русское слово + английский пример с ПРОПУСКОМ
# («Open the door with this ___.»). Пропуск не выдумываем: если в примере
# нет самого слова (переводчик дал другую форму) — примера не показываем,
# честнее спросить одно слово.
_WORD_IN_TEXT_RE = re.compile(r"[A-Za-z']+")


def word_forms(en) -> List[str]:
    """Формы английского слова для поиска в примере (key → keys, keyed…)."""
    text = str(en or "").strip().lower()
    if not text:
        return []
    if " " in text:            # «look for» — ищем фразу целиком, форм не делаем
        return [text]
    forms = {text, text + "s", text + "es", text + "ed", text + "d", text + "ing"}
    if text.endswith("e"):
        forms.add(text[:-1] + "ing")
    if text.endswith("y") and len(text) > 1:
        forms.add(text[:-1] + "ies")
        forms.add(text[:-1] + "ied")
    # длинные формы первыми: «keys» должно проверяться раньше «key»
    return sorted(forms, key=len, reverse=True)


def example_with_gap(card) -> str:
    """Пример с пропуском вместо слова: «Open the door with this ___.»

    Пустая строка — если примера нет или в нём не нашлось само слово
    (тогда окно покажет только русское слово, без выдуманного пропуска).
    """
    card = card or {}
    example = str(card.get("example") or "").strip()
    if not example:
        return ""
    forms = word_forms(card.get("en"))
    if not forms:
        return ""
    low = example.lower()
    for form in forms:
        if " " in form:                       # значение из нескольких слов
            index = low.find(form)
            if index >= 0:
                return example[:index] + "___" + example[index + len(form):]
            continue
        for match in _WORD_IN_TEXT_RE.finditer(low):
            if match.group(0) == form:
                start, end = match.span()
                return example[:start] + "___" + example[end:]
    return ""


def gap_in(context, word) -> str:
    """Фраза с пропуском вместо слова: «See you ___.» (04.12.2026).

    Нужна урокам слов: ученик видит контекст, но не готовый ответ.
    Слова нет в фразе — возвращаем саму фразу (пропуск не выдумываем).
    """
    text = str(context or "").strip()
    forms = word_forms(word)
    if not text or not forms:
        return text
    low = text.lower()
    for form in forms:
        if " " in form:
            index = low.find(form)
            if index >= 0:
                return text[:index] + "___" + text[index + len(form):]
            continue
        for match in _WORD_IN_TEXT_RE.finditer(low):
            if match.group(0) == form:
                start, end = match.span()
                return text[:start] + "___" + text[end:]
    return text

def phrase_target(card) -> str:
    """Фраза, которую ученик должен сказать ЦЕЛИКОМ (решение 04.12.2026).

    Раньше карточка требовала ОДНО слово: «Open the door with this ___» →
    «key». Это проверяло словарь, но не говорение, а цель проекта — фразы.
    Теперь эталон — весь пример с недостающим словом на месте:

        Открой дверь этим ключом  ->  Open the door with this key.

    Ученик говорит ФРАЗУ, а слово проверяется внутри неё, где оно и живёт.
    Примера нет (или слова в нём не нашлось) -> пусто: тогда эталон — само
    слово, как раньше. Выдумывать фразу код не станет (решение 67).
    """
    card = card or {}
    example = str(card.get("example") or "").strip()
    en = str(card.get("en") or "").strip()
    if not example or not en:
        return ""
    # слово должно быть В примере — иначе это не фраза про это слово
    if not example_with_gap(card):
        return ""
    return example


def word_only(text, card) -> bool:
    """Ученик сказал только СЛОВО, а не фразу? (нужна подсказка, не зачёт)

    Решение 04.12.2026: ответ — фраза целиком. Произнёс одно слово — это не
    промах и не зачёт: окно просто напоминает сказать фразу.
    """
    card = card or {}
    heard = _plain(text)
    if not heard:
        return False
    if " " in heard:
        return False                       # два слова и больше — уже фраза
    en = _plain(card.get("en"))
    if not en:
        return False
    if heard == en or heard in word_forms(card.get("en")):
        return True
    # сказал одно слово, и оно не из фразы вовсе — тоже не фраза
    return False

def answer_patterns(card) -> List[str]:
    """Все фразы, которые считаются верным ответом (04.12.2026).

    Фраза целиком — ГЛАВНЫЙ эталон. Синонимы добавляются только когда фразы
    нет (слово без примера): внутри фразы синоним слова («key» → «door key»)
    сломал бы саму фразу.
    """
    card = card or {}
    phrase = phrase_target(card)
    if phrase:
        return [phrase]
    out = list(reference_texts(card))
    return out

def reference_texts(card) -> List[str]:
    """Что ученик может произнести: пример и само слово.

    Сверяем с ОБОИМИ: «key» и «Open the door with this key.» — оба правильные
    ответы. Если примером сверять только фразу, короткий ответ «key» выглядел
    бы как «сказал своё» и вердикт не показался бы.
    """
    card = card or {}
    out: List[str] = []
    example = str(card.get("example") or "").strip()
    en = str(card.get("en") or "").strip()
    if example:
        out.append(example)
    if en and en.lower() not in [text.lower() for text in out]:
        out.append(en)
    return out




# ---------------------------------------------------------
# Синонимы: любые равнозначные английские ответы — верные
# ---------------------------------------------------------
# Решение ученика 24.10.2026: на карточку «привет» правильны и «Hey», и
# «Hi», и «Hello». Раньше сверка была буквальная, и живой ответ «hello»
# считался «сказал своё» (замерено: Hey ← hello = unrelated, 0.045).
#
# Таблица ЗАКРЫТАЯ и ручная — принципиально: синонимы даёт человек, а не
# модель (иначе программа начнёт принимать что попало и «выучит» неверное).
# Слева — русское слово карточки, справа — равнозначные английские ответы.
# Американский вариант первым; британские формы намеренно не добавляем.
SYNONYM_GROUPS = (
    ("привет", ("hi", "hello", "hey")),
    ("здравствуй", ("hello", "hi")),
    ("здравствуйте", ("hello", "hi")),
    ("пока", ("bye", "goodbye", "see you", "later")),
    ("до свидания", ("goodbye", "bye", "see you")),
    ("спасибо", ("thanks", "thank you")),
    ("извините", ("sorry", "excuse me")),
    ("прости", ("sorry", "excuse me")),
    ("да", ("yes", "yeah", "yep", "sure")),
    ("нет", ("no", "nope")),
    ("хорошо", ("okay", "ok", "all right", "fine")),
    ("конечно", ("of course", "sure", "certainly")),
    ("как дела", ("how are you", "how's it going", "how are you doing")),
    ("как ты", ("how are you", "how's it going")),
    ("я не понимаю", ("i don't understand", "i don't get it")),
    ("я не знаю", ("i don't know", "i have no idea")),
    ("я устал", ("i'm tired", "i am tired")),
    ("я голоден", ("i'm hungry", "i am hungry")),
    ("доброе утро", ("good morning", "morning")),
    ("добрый день", ("good afternoon", "good day")),
    ("добрый вечер", ("good evening",)),
    ("спокойной ночи", ("good night", "night")),
    ("мама", ("mom", "mommy", "mother")),
    ("папа", ("dad", "daddy", "father")),
    ("ребёнок", ("kid", "child")),
    ("дети", ("kids", "children")),
    ("дом", ("house", "home")),
    ("квартира", ("apartment",)),
    ("машина", ("car", "automobile")),
    ("магазин", ("store", "shop")),
    ("фильм", ("movie", "film")),
    ("отпуск", ("vacation", "holiday")),
    ("работа", ("work", "job")),
    ("деньги", ("money", "cash")),
    ("туалет", ("bathroom", "restroom")),
    ("лифт", ("elevator",)),
    ("большой", ("big", "large")),
    ("маленький", ("small", "little")),
    ("быстрый", ("fast", "quick")),
    ("красивый", ("beautiful", "pretty", "nice")),
    ("начинать", ("start", "begin")),
    ("заканчивать", ("finish", "end")),
    ("разговаривать", ("talk", "speak")),
    ("смотреть", ("watch", "look")),
    ("слушать", ("listen",)),
    ("есть", ("eat", "have")),
)


def _plain(text) -> str:
    """Текст для сравнения: нижний регистр, только буквы, цифры, пробелы."""
    low = str(text or "").lower()
    for bad in ("\u2019", "\u0060", "\u00b4"):
        low = low.replace(bad, "'")
    out = []
    for ch in low:
        out.append(ch if (ch.isalnum() or ch == "'" or ch == " ") else " ")
    return " ".join("".join(out).split())


def same_text(left, right) -> bool:
    """Одинаковый ли текст (без регистра, знаков препинания, лишних пробелов)."""
    return _plain(left) == _plain(right)


def alternatives(card) -> List[str]:
    """Другие равнозначные английские ответы на карточку (синонимы).

    Группу ищем по русскому слову карточки ИЛИ по её английскому значению —
    поэтому старое слово «привет → Hey» тоже принимает «hi» и «hello», хотя
    таблицу завели позже. Своё собственное значение в список не попадает.
    """
    card = card or {}
    ru = _plain(card.get("word"))
    en = _plain(card.get("en"))
    if not en:
        return []
    out: List[str] = []
    for russian, english in SYNONYM_GROUPS:
        plain_ru = _plain(russian)
        plain_en = [_plain(item) for item in english]
        if ru != plain_ru and en not in plain_en:
            continue
        for item, plain in zip(english, plain_en):
            if plain == en or plain in out:
                continue
            out.append(item)
    return out

def session_today(value, today=None) -> bool:
    """Был ли заход повторения уже сегодня (дата из поля профиля).

    Мусор и пустое значение → False: лучше спросить лишний раз, чем молча
    потерять повторение из-за испорченного поля.
    """
    text = str(value or "").strip()
    if not text:
        return False
    try:
        day = datetime.fromisoformat(text).date()
    except ValueError:
        return False
    return day == _as_date(today)


# ---------------------------------------------------------
# Служебное
# ---------------------------------------------------------
def trim(cards, limit=None) -> list:
    """Ограничить число карточек (защита от бесконечного роста файла).

    Первыми уходят ВЫУЧЕННЫЕ (старые), слова в учёбе остаются.
    """
    limit = _int(limit) or _int(getattr(config, "VOCAB_MAX_CARDS", 500)) or 500
    if len(cards) <= limit:
        return cards
    order = sorted(cards, key=lambda c: (1 if is_learned(c) else 0,
                                         str((c or {}).get("created") or "")))
    cards[:] = order[:limit]
    return cards
