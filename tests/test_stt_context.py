# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_STT_CONTEXT.PY — пост-правка распознавания по контексту
# =========================================================
#   python tests\test_stt_context.py     (модель Whisper НЕ нужна)
#
# Жалоба ученика 01.12.2026: «я произношу правильно, а он не распознаёт
# имена Анна и Том и вставляет всякую хрень». В логе живых уроков 1.1 и
# 1.5: tom -> dam / dum / domo / dorm / doom, anna -> isa / anne.
#
# Проверяем ПРАВИЛО, а не модель:
#   1) имена из сцены, вопросов и рассказа собираются;
#   2) реальные ошибки из лога исправляются;
#   3) служебные слова НЕ превращаются в имена (him, me, the);
#   4) имя с маленькой буквы просто пишется как в уроке (tom -> Tom);
#   5) нет имён в контексте — текст не тронут байт в байт;
#   6) сокращения (i'm, it's) не трогаем.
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

import stt_context                                     # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


L11 = {"scene": [{"who": "Tom", "en": "Hello!"},
                 {"who": "Anna", "en": "Hi!"}],
       "ask": ["Who says hello first?", "Does Anna say hello or goodbye?",
               "What is the man's name?"],
       "words": ["hello", "hi", "I am", "my name is"]}

L15 = {"story": ["It is morning. Anna is at home.",
                 "The door opens. Tom is at the door.",
                 "Tom says: Hello, Anna! How are you?"],
       "ask": [],
       "words": ["door", "hello", "how are you", "fine", "thanks"]}


def fix11(text, question="Who says hello first?"):
    names, words = stt_context.collect(L11, question)
    return stt_context.fix(text, names, words, question)


def fix15(text):
    names, words = stt_context.collect(L15)
    return stt_context.fix(text, names, words)


def test_collect():
    print("\n[1] Имена из контекста урока")
    names, words = stt_context.collect(L11, "Who says hello first?")
    check("имена из сцены", names == ["Tom", "Anna"], names)
    check("слова урока в контексте", "hello" in [w.lower() for w in words], words)
    names15, _ = stt_context.collect(L15)
    check("имена из РАССКАЗА (у 1.5 нет сцены)",
          sorted(names15) == ["Anna", "Tom"], names15)
    check("без материала — пусто",
          stt_context.collect(None) == ([], []), stt_context.collect(None))


def test_real_errors():
    print("\n[2] Настоящие ошибки из лога 01.12.2026")
    cases = [("dam", "Tom"), ("dum", "Tom"), ("domo says hello and",
                                           "Tom says hello and"),
             ("dorm says hello and how are you?",
              "Tom says hello and how are you?"),
             ("doom says hello and how are you?",
              "Tom says hello and how are you?"),
             ("dam is at the door, he says hello to anna.",
              "Tom is at the door, he says hello to Anna."),
             ("tom says, hello anna", "Tom says, hello Anna"),
             ("tom is at the door. he says hello to anne.",
              "Tom is at the door. he says hello to Anna.")]
    for said, want in cases:
        fixed, fixes = fix11(said)
        check("%r -> %r" % (said, want), fixed == want, (fixed, fixes))
    for said in ("dam says hello and how are you?",
                 "dorm says hello and how are you?"):
        fixed, _ = fix15(said)
        check("1.5: %r -> Tom" % said, fixed.startswith("Tom"), fixed)


def test_protected():
    print("\n[3] Служебные слова в имена НЕ превращаем")
    for said in ("him", "me", "they are here", "it is the door",
                 "i am fine thanks", "how are you", "the man is here"):
        fixed, fixes = fix11(said)
        check("%r не тронуто" % said, fixed == said, (fixed, fixes))


def test_capital():
    print("\n[4] Имя с маленькой буквы — пишем как в уроке")
    fixed, fixes = fix11("tom said hello")
    check("tom -> Tom", fixed == "Tom said hello", fixed)
    check("правка записана в список", fixes == [("tom", "Tom")], fixes)


def test_no_names():
    print("\n[5] Нет имён в контексте — текст не тронут")
    names, words = stt_context.collect({"words": ["door"]})
    fixed, fixes = stt_context.fix("dam", names, words)
    check("dam остался dam", fixed == "dam" and not fixes, (fixed, fixes))
    fixed, fixes = stt_context.fix("", ["Tom"], [])
    check("пустой текст", fixed == "" and not fixes, (fixed, fixes))


def test_apostrophe():
    print("\n[6] Сокращения не трогаем")
    fixed, fixes = fix11("i'm dom")
    check("i'm остаётся i'm", fixed.startswith("i'm"), fixed)
    check("dom -> Tom", fixed == "i'm Tom", (fixed, fixes))
    fixed, fixes = fix11("it's tom")
    check("it's не тронуто", fixed.startswith("it's"), fixed)


def main():
    print("=" * 60)
    print("ПОСТ-ПРАВКА РАСПОЗНАВАНИЯ ПО КОНТЕКСТУ УРОКА")
    print("=" * 60)
    test_collect()
    test_real_errors()
    test_protected()
    test_capital()
    test_no_names()
    test_apostrophe()
    print("\n" + "=" * 60)
    if FAILED:
        print("ПРОВАЛЕНО: %d" % len(FAILED))
        for name in FAILED:
            print("  - " + name)
        return 1
    print("ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
