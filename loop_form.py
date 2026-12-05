# -*- coding: utf-8 -*-
"""Судья ФОРМЫ в петле (правило 1.7, docs/GRABLI.md).

Зачем: петля лечит ФОРМУ, а модель-судья (MEANING_PROMPT) по замеру прощает
грамматику — «грамматическая ошибка никогда не DIFFERENT». Живой урок
03.12.2026: на «have you ever fly?» (нужно flown) модель сказала SAME, и пункт
засчитался. То есть петля проверяла смысл вместо формы.

Решение — БЕЗ догадок: материал сам называет ключ формы.

    {"ru": "Ты когда-нибудь летал на самолёте?",
     "en": "Have you ever flown on a plane?",
     "rule": "verb_form",
     "key": ["flown"],       # в ответе ОБЯЗАНА быть эта форма
     "absent": ["fly"]}      # а этой быть НЕ должно

key/absent пишет человек вместе с фразой. Ключа нет -> судья формы молчит
(NONE) и работает прежняя проверка через модель: выдумывать форму из воздуха
код не станет.

Без Tk, без модели, без базы — проверяется тестом.
"""

import re

OK = "ok"          # форма сходится
FORM = "form"      # форма другая — пункт НЕ засчитываем
NONE = "none"      # сказать нечего, решает прежняя проверка

# Стяжки разворачиваем: i've = i have, doesn't = does not.
CONTRACTIONS = (
    ("won't", "will not"),
    ("can't", "can not"),
    ("n't", " not"),
    ("'re", " are"),
    ("'ve", " have"),
    ("'ll", " will"),
    ("'m", " am"),
    ("'s", " is"),
    ("'d", " would"),
)


# §121: ключ бывает СЛУЖЕБНЫЙ и СЛОВЕСНЫЙ. Служебный (артикль, помощник,
# форма be) — это грамматика: «an» вместо «a» или пропавшее did ошибкой
# было и будет, поэтому отсутствие служебного ключа даёт FORM.
# Словесный ключ (eaten, flown) — это ВЫБОР ФОРМЫ. Натуральная замена
# («we never ate anything like that» вместо «We have never eaten...») —
# живая речь, и решать там должна модель, а не список слов.
FUNCTION_KEYS = frozenset((
    "a", "an", "the", "do", "does", "did", "have", "has", "had",
    "am", "is", "are", "was", "were", "be", "been", "will", "would",
    "can", "could", "may", "might", "must", "shall", "should",
    "not", "no", "never", "any", "some",
))


def words(text):
    """Слова реплики строчными, стяжки развёрнуты."""
    low = str(text or "").lower().replace("\u2019", "'")
    for short, full in CONTRACTIONS:
        low = low.replace(short, full)
    return re.findall(r"[a-z]+", low)


def has(word, tokens):
    """Есть ли слово (уже с развёрнутыми стяжками) среди слов ответа."""
    word = str(word or "").strip().lower()
    if not word:
        return False
    return word in tokens


def check(text, want=None, key=None, absent=None):
    """Сходится ли ФОРМА ответа с ключом пункта.

    text — что сказал ученик, want — эталон (для подсказки, не для сверки),
    key — обязательные формы, absent — запрещённые. Возвращает OK/FORM/NONE.

    Сверяем ТОЛЬКО то, что назвал материал. Синонимы, порядок слов и
    «остальное» здесь не судятся: иначе судья формы начнёт врать так же,
    как прежний судья смысла.
    """
    keys = [str(k) for k in (key or ()) if str(k).strip()]
    bans = [str(a) for a in (absent or ()) if str(a).strip()]
    if not keys and not bans:
        return NONE
    tokens = words(text)
    if not tokens:
        return NONE
    # §121 (05.12.2026, решение ученика): ГРУБОЕ видно всегда, а выбор формы
    # (past simple вместо present perfect) — не приговор.
    # Живой пример: «we never ate anything like that» вместо «We have never
    # eaten anything like this» — так говорят носители, смысл и форма в норме.
    # Раньше ключ eaten отсутствовал -> сразу FORM, то есть верный разговорный
    # вариант назывался ошибкой. Теперь так:
    #   * запрещённое слово в ответе -> FORM (это грубая ошибка:
    #     «have you ever fly», «what did you bought»);
    #   * ключ не найден, а запрещённых слов НЕТ -> NONE: решает прежняя
    #     проверка (модель-судья смысла), она грамматику не наказывает;
    #   * ключ найден -> OK.
    for word in bans:
        if has(word, tokens):
            return FORM
    for word in keys:
        if word in FUNCTION_KEYS and not has(word, tokens):
            return FORM          # грамматика: «an» вместо «a», нет did
    for word in keys:
        if word not in FUNCTION_KEYS and not has(word, tokens):
            return NONE          # выбор формы: решает модель смысла
    return OK


def hint(want, key=None):
    """Короткая подсказка ученику: что именно не так с формой."""
    keys = [str(k) for k in (key or ()) if str(k).strip()]
    want = str(want or "").strip()
    if keys:
        return ("\u274c Форма другая: нужно \u00ab%s\u00bb. Скажи фразу ещё "
                "раз: %s" % (", ".join(keys), want))
    return "\u274c Форма другая. Скажи ещё раз: %s" % want
