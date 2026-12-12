# -*- coding: utf-8 -*-
# =========================================================
# PRAISE.PY — короткая похвала без повторов (12.12.2026)
# =========================================================
# Жалоба ученика (12.12.2026, живой урок 1.2): «давай сделаем так, чтобы бот
# не повторялся, когда он мне отвечает, типа "That is correct" — можно это
# одобрительную фразу разнообразить».
#
# В логе урока 1.2 подряд шли четыре реплики, каждая начиналась одинаково:
#   That is correct. What do Mark and Nina like?
#   That is correct. What is blue?
#   That is correct. What is in the bag?
#   That is correct. Who has an orange?
#
# Почему код, а не только промпт. Правило в промпте — просьба, проверка в
# коде — гарантия (§74). Модель маленькая (gemma-4-E4B), слово «vary» в
# промпте она соблюдает через раз, а цена ошибки — та самая заезженная
# пластинка. Здесь мы НЕ сочиняем смысл: меняем ОДНУ короткую похвалу на
# другую такую же. Остальной текст реплики не трогаем.
#
# Модуль чистый: ни Tk, ни модели, ни файлов — проверяется напрямую.
# =========================================================

from __future__ import annotations

import random
import re

# ---------------------------------------------------------
# Чем хвалим. Все фразы — 1-3 слова, уровня A0: ученик должен их ПОНИМАТЬ
# на слух, а не угадывать. Порядок не важен, выбор случайный.
# ---------------------------------------------------------
PRAISES = (
    "Nice!",
    "Right!",
    "Exactly!",
    "Good job!",
    "Well done!",
    "Perfect!",
    "That's right.",
    "Great!",
    "Nice work!",
    "Very good!",
)

# ---------------------------------------------------------
# Что считаем «похвалой в начале реплики». Ключи — в нормализованном виде
# (нижний регистр, без знаков): так «That is correct.» и «that's correct!»
# попадают в одну запись.
# ---------------------------------------------------------
KNOWN_PRAISE = (
    "that is correct", "thats correct", "that is right", "thats right",
    "you are correct", "youre correct", "you are right", "youre right",
    "well done", "good job", "nice work", "very good", "good work",
    "exactly", "perfect", "correct", "right", "nice", "great", "good",
    "excellent", "awesome", "wonderful", "sure", "yes",
)

# Похвала — это НАЧАЛО реплики и не больше трёх слов до знака.
_LEAD_RE = re.compile(r"^\s*([^.!?,;:]{1,40})([.!?,;:]+)(\s*)")

# Слова, которые в нормализации не значимы.
_PUNCT_RE = re.compile(r"[^a-z0-9 ]+")


def normalize(text: str) -> str:
    """Ключ для сравнения: нижний регистр, без апострофов и знаков."""
    value = str(text or "").lower().replace("\u2019", "'")
    value = value.replace("'", "")
    value = _PUNCT_RE.sub(" ", value)
    return " ".join(value.split())


_KNOWN_NORM = set(KNOWN_PRAISE)


def is_praise(text: str) -> bool:
    """Это короткая похвала целиком («Nice!», «That's right.»)?"""
    value = str(text or "").strip()
    if not value:
        return False
    words = normalize(value).split()
    if not words or len(words) > 3:
        return False
    return normalize(value) in _KNOWN_NORM


def split_leading(text: str):
    """(похвала, остальное). Нет похвалы в начале — ("", весь текст).

    Похвалой считаем только ПЕРВЫЙ короткий кусок до точки/запятки:
    «That is correct. What is blue?» -> ("That is correct.", "What is blue?").
    «Your answer is correct, but the story says…» похвалой НЕ считаем:
    там четыре слова и есть запятая внутри — менять такое опасно.
    """
    value = str(text or "")
    match = _LEAD_RE.match(value)
    if not match:
        return "", value
    head = match.group(1).strip()
    if not head or len(head.split()) > 3:
        return "", value
    if normalize(head) not in _KNOWN_NORM:
        return "", value
    mark = match.group(2)[:1]
    return head + mark, value[match.end(0):]


class Praiser:
    """Помнит последние похвалы и не даёт повторить одну и ту же.

    Использование:
        pr = Praiser()
        pr.vary("That is correct. What is blue?")   # -> "Nice! What is blue?"

    Правило простое: похвала, которая уже звучала в последних `keep`
    репликах, заменяется на другую. Порядок взятия — случайный, но
    последняя использованная не выбирается никогда.
    """

    def __init__(self, pool=PRAISES, keep: int = 6, rng=None):
        self.pool = tuple(pool) or tuple(PRAISES)
        try:
            self.keep = max(1, int(keep))
        except (TypeError, ValueError):
            self.keep = 6
        self.rng = rng or random.Random()
        self.recent = []          # нормализованные ключи, свежие в конце
        self.last = ""            # что прозвучало последним (для проверок)

    # ---------- внутреннее ----------
    def _remember(self, praise: str) -> None:
        key = normalize(praise)
        if key:
            self.recent.append(key)
            del self.recent[:-self.keep]

    def _fresh(self, current: str = "") -> str:
        """Похвала, которой не было в последних репликах."""
        taken = set(self.recent)
        current_key = normalize(current)
        fresh = [item for item in self.pool
                 if normalize(item) not in taken
                 and normalize(item) != current_key]
        if not fresh:
            fresh = [item for item in self.pool
                     if normalize(item) != current_key] or list(self.pool)
        return self.rng.choice(fresh)

    # ---------- публичное ----------
    def vary(self, text: str) -> str:
        """Заменить заезженную похвалу. Нет похвалы — текст без изменений."""
        praise, rest = split_leading(text)
        if not praise:
            return text
        key = normalize(praise)
        if key in self.recent:
            fresh = self._fresh(praise)
            self._remember(fresh)
            self.last = fresh
            tail = rest if rest else ""
            return (fresh + (" " + tail if tail else "")).strip()
        self._remember(praise)
        self.last = praise
        return text

    def reset(self) -> None:
        """Новый урок / новый ученик — память чистая."""
        self.recent = []
        self.last = ""


if __name__ == "__main__":
    # Небольшая проверка глазами: восемь реплик подряд.
    pr = Praiser(rng=random.Random(1))
    for _ in range(8):
        print(pr.vary("That is correct. What is blue?"))
