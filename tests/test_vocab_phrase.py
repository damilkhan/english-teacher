# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_VOCAB_PHRASE.PY - карточка требует ФРАЗУ, а не слово
# =========================================================
#   python tests\test_vocab_phrase.py
#
# Решение ученика 04.12.2026: в повторении слов ответ — фраза ЦЕЛИКОМ
# («Open the door with this key»), а слово проверяется внутри неё. Сказал
# только слово — это не промах и не зачёт: окно просит сказать фразу.
#
# Проверяем без Tk и без базы:
#   1) phrase_target: фраза есть только если слово есть в примере;
#   2) answer_patterns: фраза вместо списка синонимов;
#   3) word_only: одно слово — не фраза;
#   4) контроллер: фраза целиком — зачёт, слово — просьба, чужая фраза — мимо;
#   5) карточка без примера живёт по-старому (эталон — слово).
# =========================================================

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import vocabulary                                         # noqa: E402
from controllers.vocabulary_controller import VocabularyController  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def card(word="ключ", en="key", example="Open the door with this key."):
    return {"word": word, "en": en, "example": example, "level": 1}


def test_target():
    print("\n[1] Фраза-эталон карточки")
    check("фраза берётся из примера",
          vocabulary.phrase_target(card())
          == "Open the door with this key.",
          vocabulary.phrase_target(card()))
    check("без примера фразы нет",
          vocabulary.phrase_target(card(example="")) == "")
    check("слова нет в примере — фразы нет",
          vocabulary.phrase_target(
              card(word="ключ", en="key",
                   example="Please close the window.")) == "",
          vocabulary.phrase_target(
              card(word="ключ", en="key", example="Please close the window.")))


def test_patterns():
    print("\n[2] Эталоны ответа")
    patterns = vocabulary.answer_patterns(card())
    check("один эталон — фраза", patterns == ["Open the door with this key."],
          patterns)
    check("фраза приветствия не превращается в синонимы",
          vocabulary.answer_patterns(
              {"word": "привет", "en": "hi", "example": ""}) != [],
          vocabulary.answer_patterns({"word": "привет", "en": "hi",
                                      "example": ""}))


def test_word_only():
    print("\n[3] Одно слово — ещё не фраза")
    check("«key» — только слово", vocabulary.word_only("key", card()) is True)
    check("«keys» — форма слова, тоже только слово",
          vocabulary.word_only("keys", card()) is True)
    check("фраза целиком — не слово",
          vocabulary.word_only("open the door with this key", card()) is False)
    check("чужое одно слово — не наше слово",
          vocabulary.word_only("window", card()) is False)
    check("пусто — не слово", vocabulary.word_only("", card()) is False)


class FakeStore(object):
    """Заглушка профиля: уровень карточки двигаем в памяти."""

    def __init__(self):
        self.cards = {}

    def update_vocabulary_card(self, word, en, success, user_id=None):
        key = vocabulary.card_key(word, en)
        level = self.cards.setdefault(key, 1)
        self.cards[key] = min(5, level + 1) if success else max(0, level - 1)
        return {"word": word, "en": en, "example": "",
                "level": self.cards[key], "created": "2026-12-04"}

    def touch_vocabulary_session(self, *a, **k):
        return True


def controller_with(cards, store=None):
    ctrl = VocabularyController(store=store or FakeStore(), user_id=None,
                                today="2026-12-04")
    ctrl.start(cards=cards)
    return ctrl


def test_controller():
    print("\n[4] Контроллер: фраза — зачёт, слово — просьба")
    ctrl = controller_with([card()])
    snap = ctrl.current()
    check("окно знает, что ответ — фраза", snap.get("say_phrase") is True, snap)
    check("фраза-цель в карточке для окна",
          snap.get("target") == "Open the door with this key.", snap)

    result = ctrl.answer("key")
    check("одно слово — status word_only",
          result.get("status") == "word_only", result.get("status"))
    check("просьба называет фразу",
          result.get("target") == "Open the door with this key.", result)

    result = ctrl.answer("open the door with this key")
    check("фраза целиком — зачёт", result.get("status") == "good",
          result.get("status"))

    ctrl2 = controller_with([card()])
    result = ctrl2.answer("please close the window")
    check("чужая фраза — не зачёт",
          result.get("status") in ("unrelated", "miss"), result.get("status"))


def test_word_card_old_way():
    print("\n[5] Карточка без примера живёт по-старому")
    ctrl = controller_with([card(word="привет", en="hi", example="")])
    snap = ctrl.current()
    check("ответ — слово", snap.get("say_phrase") is False, snap)
    result = ctrl.answer("hi")
    check("слово принимается", result.get("status") == "good",
          result.get("status"))
    ctrl2 = controller_with([card(word="привет", en="hi", example="")])
    result = ctrl2.answer("hello")
    check("синоним по-прежнему принимается",
          result.get("status") == "good", result.get("status"))


def main():
    print("=" * 62)
    print("ТЕСТ: карточка слов требует ФРАЗУ целиком (04.12.2026)")
    print("=" * 62)
    test_target()
    test_patterns()
    test_word_only()
    test_controller()
    test_word_card_old_way()
    print("\n" + "=" * 62)
    if FAILED:
        print("\u274c ПРОВАЛЕНО: %d" % len(FAILED))
        for name in FAILED:
            print("   - " + name)
        return 1
    print("\u2705 ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
