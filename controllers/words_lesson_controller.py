# -*- coding: utf-8 -*-
"""controllers.words_lesson_controller — урок слов на СТРАНИЦЕ «Слова» (05.12.2026).

Просьба ученика: уроки слов «учу» и «помню» шли ЧАТОМ — ученику это не
нравится («в формате страницы «слова» намного лучше»). Здесь переходник:
страница (ui/panels/vocab_panel.py) ждёт от контроллера несколько простых
методов, и ему всё равно, кто их даёт — обычный заход повторения
(VocabularyController) или УРОК слов (этот класс).

Что делает контроллер:
  • отдаёт странице пункты урока (session.word_items): русское слово,
    фразу с пропуском, эталон-фразу целиком;
  • проверяет ответ ТЕМ ЖЕ кодом, что и чат (translate_task.check), а на
    «похоже, но не уверен» спрашивает модель-судью через приложение
    (app._meaning_second_look) — правила §120 остаются в силе;
  • зачитывает пункт в СЕССИЮ урока (app._words_lesson_credit), чтобы
    счёт «верно N из M», порог и итог урока работали как раньше.

Модель здесь не зовётся напрямую: у контроллера нет модели, только
приложение. Поэтому же его можно проверить тестом без Tk и без сервера
(tests/test_words_page.py).
"""

from __future__ import annotations

import translate_task
import vocabulary

# Сколько промахов по одному пункту, прежде чем показать эталон и пойти
# дальше. Совпадает с lesson.MAX_TASK_ATTEMPTS (иначе урок «не кончится»).
MAX_TRIES = 3


class WordsLessonController:
    """Урок слов, который идёт на вкладке «Слова», а не в чате."""

    def __init__(self, app, session):
        self.app = app
        self.session = session
        self.listener = None          # страница: apply_verdict(status, result)
        items = list(getattr(session, "word_items", None) or [])
        self._index = 0 if items else -1
        self._tries = 0               # промахи по ТЕКУЩЕМУ пункту
        self._heard = ""              # что ученик сказал (для судьи)
        self._stats = {"shown": len(items), "good": 0, "miss": 0,
                       "skipped": 0, "new": 0}

    # -----------------------------------------------------
    # Что видит страница
    # -----------------------------------------------------
    @property
    def total(self):
        return max(1, len(self._items()))

    @property
    def position(self):
        """Номер текущего пункта (1..N)."""
        return min(self._index + 1, self.total)

    def _items(self):
        return list(getattr(self.session, "word_items", None) or [])

    def item(self):
        """Пункт урока (сырой словарь из word_drill) или None."""
        items = self._items()
        if 0 <= self._index < len(items):
            return items[self._index]
        return None

    def current(self):
        """Карточка для страницы (снимок, как у VocabularyController)."""
        item = self.item()
        if item is None:
            return None
        ru = str(item.get("ru") or "")
        en = str(item.get("en") or "")
        context = str(item.get("context") or "")
        gap = ""
        try:
            gap = vocabulary.gap_in(context, en) or context
        except Exception:
            gap = context
        return {
            "word": ru,
            "en": en,
            "example": context,
            "gap": gap,
            "target": context or en,
            "say_phrase": bool(context),
            # Этап 1 «учу» — слово видно; этап 2 «помню» — только по-русски.
            "show_word": bool(getattr(self.session, "word_show", True)),
            "level": 0,               # уровни карточек урок не трогает
            "point": item.get("point"),
        }

    # -----------------------------------------------------
    # Ответы
    # -----------------------------------------------------
    def _targets(self, item):
        """Все верные фразы ЭТОГО пункта (05.12.2026).

        Живая жалоба ученика: «я говорю то, что я говорю». В карточке
        «привет» лежат три фразы — «Hi, Tom!», «Hi, Anna!», «Hi! How are
        you?». На экране одна (сегодняшняя), но назвать имя из другой —
        тоже верно: этот Tom из того же урока, а не из воздуха. Раньше
        сверка шла с ОДНИМ эталоном, и «Hi, Tom!» на «Hi, Anna!» уходило
        в промах. Порядок: сегодняшняя фраза первой.
        """
        out = []
        values = ([item.get("context")] + list(item.get("contexts") or ())
                  + [item.get("example"), item.get("en")])
        for value in values:
            text = str(value or "").strip()
            if text and text.lower() not in [x.lower() for x in out]:
                out.append(text)
        return out

    def answer(self, text):
        """Ответ ученика: good | miss | russian | empty | pending | no_card."""
        item = self.item()
        if item is None:
            return {"status": "no_card"}
        heard = str(text or "").strip()
        if not heard:
            return {"status": "empty"}
        targets = self._targets(item)
        want = targets[0] if targets else ""
        if _only_russian(heard):
            return {"status": "russian", "heard": heard, "en": want}
        # Совпало с ЛЮБОЙ верной фразой пункта — зачёт (05.12.2026).
        for target in targets:
            if translate_task.check(heard, target) == translate_task.OK:
                return self._good(heard, target)
        # Ни одна фраза не совпала целиком. Сказал по-русски — это просьба
        # о переводе, а не ответ.
        if translate_task.check(heard, want) == translate_task.NO:
            return {"status": "russian", "heard": heard, "en": want}
        # Код не уверен — спрашиваем модель (§120). Пока она думает, страница
        # показывает «🤔 проверяю…», ответ придёт в apply_verdict.
        self._heard = heard
        if self._ask_model(heard, want):
            return {"status": "pending", "heard": heard}
        return self._miss(heard, want)

    def reveal(self):
        """💡 Подсказка: показать эталон и засчитать промах."""
        item = self.item()
        if item is None:
            return {"status": "no_card"}
        want = str(item.get("context") or item.get("en") or "")
        self._miss(heard="", want=want, give_up=True)
        return {"status": "hint", "target": want,
                "en": str(item.get("en") or ""),
                "example": str(item.get("context") or ""),
                "level_from": 0, "level_to": 0, "changed": False}

    def skip(self):
        """«Позже» в уроке = пропустить пункт: это промах, не зачёт."""
        item = self.item()
        if item is None:
            return None
        want = str(item.get("context") or item.get("en") or "")
        self._stats["skipped"] += 1
        self._tries = 0
        self._credit(ok=False, text="", item=item, revealed=True)
        self._stats["miss"] += 1
        return {"status": "skip", "target": want}

    def next(self):
        """Следующий пункт. True — есть ещё, False — пункты кончились."""
        if self._index + 1 < len(self._items()):
            self._index += 1
            self._tries = 0
            return True
        self._index = len(self._items())
        return False

    def summary(self):
        return dict(self._stats)

    # -----------------------------------------------------
    # Внутреннее
    # -----------------------------------------------------
    def bind(self, listener):
        """Подключить страницу: она получит отложенный вердикт модели."""
        self.listener = listener
        return True

    def _good(self, heard, want):
        self._stats["good"] += 1
        self._tries = 0
        self._credit(ok=True, text=heard, item=self.item())
        return {"status": "good", "heard": heard, "target": want,
                "en": want, "say_phrase": True,
                "level_from": 0, "level_to": 0, "changed": False,
                "learned": False}

    def _miss(self, heard, want, give_up=False):
        """Промах: до MAX_TRIES — пробуй ещё; потом эталон и «дальше»."""
        self._tries += 1
        if give_up:
            self._tries = MAX_TRIES
        elif self._tries < MAX_TRIES:
            return {"status": "miss", "heard": heard, "target": want,
                    "en": want, "say_phrase": True, "can_next": False,
                    "tries": self._tries}
        # попытки кончились — засчитываем промах, чтобы урок шёл дальше
        self._stats["miss"] += 1
        self._tries = 0
        self._credit(ok=False, text=heard, item=self.item(), revealed=True)
        return {"status": "miss", "heard": heard, "target": want, "en": want,
                "say_phrase": True, "can_next": True, "reveal": True,
                "tries": MAX_TRIES, "message": ""}

    def _credit(self, ok, text="", item=None, revealed=False):
        """Зачесть пункт в сессию урока (счёт, порог, итог — там)."""
        app = self.app
        if app is None:
            return False
        try:
            return app._words_lesson_credit(self.session, ok, text or "",
                                            item=item or {}, revealed=revealed)
        except Exception as exc:                       # noqa: BLE001
            print("⚠️ Пункт урока слов не зачтён: %s" % exc)
            return False

    def _ask_model(self, heard, want):
        """Спросить модель «тот же смысл?» — в фоне, страница не мерзнет."""
        app = self.app
        if app is None or not hasattr(app, "_meaning_second_look"):
            return False
        try:
            return bool(app._meaning_second_look(heard, want, self._verdict))
        except Exception as exc:                       # noqa: BLE001
            print("⚠️ Судья смысла не запустился: %s" % exc)
            return False

    def _verdict(self, same):
        """Пришёл ответ модели (главный поток через dispatch)."""
        item = self.item()
        if item is None:
            return
        want = str(item.get("context") or item.get("en") or "")
        if same is None:
            # §120-B: судья промолчал — это НЕ промах; попытку не считаем
            result = {"status": "unclear", "target": want}
        elif same:
            result = self._good(self._heard, want)
        else:
            result = self._miss(self._heard, want)
        if self.listener is not None:
            try:
                self.listener(result.get("status"), result)
            except Exception as exc:                   # noqa: BLE001
                print("⚠️ Страница слов не приняла вердикт: %s" % exc)


def _only_russian(text):
    """В реплике нет ни одной английской буквы (значит, сказано по-русски)."""
    value = str(text or "")
    return (any("а" <= ch.lower() <= "я" or ch.lower() == "ё" for ch in value)
            and not any(ch.isascii() and ch.isalpha() for ch in value))
