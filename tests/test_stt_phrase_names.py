# -*- coding: utf-8 -*-
# =========================================================
# tests/test_stt_phrase_names.py — имена из ФРАЗЫ урока (05.12.2026)
# =========================================================
#   python tests\test_stt_phrase_names.py      (Whisper и Tk НЕ нужны)
#
# Живая жалоба ученика: «при фразе "привет, Том" микрофон засчитывал
# hi dam, хотя я даже близко D не произносил».
#
# Причина: у урока слов НЕТ материала в data/lessons_*.json. Имена брали
# только оттуда — значит из фразы «Hi, Tom!» имя Tom не попадало НИ в
# подсказку Whisper, НИ в пост-правку, и «dam» оставалось «dam».
#
# Проверяем:
#   1) имена из фразы собираются (Tom, Anna), мусор — нет;
#   2) реальные ошибки из лога правятся (dam/dom/doom -> Tom);
#   3) служебные слова НЕ превращаются в имена;
#   4) имя, которое уже есть во фразе, не трогается;
#   5) приложение берёт фразы пункта урока слов (все контексты);
#   6) подсказка Whisper начинается с имён и не длиннее лимита.
# =========================================================

import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import config                                            # noqa: E402
import lesson as lesson_mod                              # noqa: E402
import stt_context                                       # noqa: E402
import word_drill                                        # noqa: E402

PROBLEMS = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  -> %r" % (detail,)))
    if not ok:
        PROBLEMS.append(name)


CARD = {"ru": "привет", "en": "hi",
        "contexts": ["Hi, Tom!", "Hi, Anna!", "Hi! How are you?"]}


# =========================================================
# 1. Имена из фразы
# =========================================================
def test_names():
    print("\n[1] Имена из фразы урока слов")
    names = stt_context.names_in(CARD["contexts"], "My name is Anna.",
                                 "Good morning, Tom!")
    check("Tom найден", "Tom" in names, names)
    check("Anna найдена", "Anna" in names, names)
    check("«How» не считается именем", "How" not in names, names)
    check("«Are»/«You» не считаются", "Are" not in names and "You" not in names,
          names)
    check("первое слово фразы именем не становится",
          "Hi" not in names and "Good" not in names, names)
    check("пусто на пустом", stt_context.names_in("", None) == [],
          stt_context.names_in("", None))

    names, words = stt_context.collect({}, "", CARD["contexts"])
    check("collect(phrases) тоже даёт имена", "Tom" in names and "Anna" in names,
          names)
    check("слова из фраз попали в words", "how" in [w.lower() for w in words],
          words)


# =========================================================
# 2. Реальные ошибки из живого лога
# =========================================================
def test_fix():
    print("\n[2] «hi dam» -> «hi Tom» (живой лог)")
    names = ["Tom", "Anna"]
    words = ["hi", "hello", "nice", "meet"]
    for heard in ("hi dam", "hi dom", "hi doom", "hi dorm", "hi dum"):
        fixed, fixes = stt_context.fix(heard, names, words, "Hi, Tom!")
        check("%-9s -> Tom" % heard, "Tom" in fixed, (fixed, fixes))
    fixed, fixes = stt_context.fix("hi anna", names, words, "")
    check("«hi anna» -> «hi Anna» (имя есть, но строчными)", fixed == "hi Anna",
          (fixed, fixes))


# =========================================================
# 3. Служебные слова не портятся
# =========================================================
# =========================================================
# 2б. СВОЁ имя не подменяется именем из сцены (06.12.2026)
# =========================================================
def test_own_name():
    print("\n[2б] «my name is damil» — это Damil, а не Tom")
    names = ["Tom", "Anna"]
    for heard in ("my name is damil", "damil", "i am damil",
                  "my name is maxim", "my name is dimitri"):
        fixed, fixes = stt_context.fix(heard, names, [], "What is your name?")
        check("%-22s не стало Tom" % heard, "Tom" not in fixed,
              (fixed, fixes))
    for heard in ("hi dam", "hi dum", "hi domo", "hi dorm", "hi doom"):
        fixed, _fixes = stt_context.fix(heard, names, [], "Hi, Tom!")
        check("%-10s по-прежнему Tom" % heard, "Tom" in fixed, fixed)


def test_protected():
    print("\n[3] Служебные слова не превращаются в имена")
    names = ["Tom", "Anna"]
    for text in ("hi, how are you", "the door is open", "how are you today",
                 "i am fine thanks", "i'm fine"):
        fixed, fixes = stt_context.fix(text, names, [], "")
        check("%-22s не тронуто" % text, fixed == text, (fixed, fixes))

    fixed, fixes = stt_context.fix("hi tom", names, [], "")
    check("«hi tom» -> «hi Tom» (строчная -> имя урока)", fixed == "hi Tom",
          (fixed, fixes))


# =========================================================
# 4. Приложение: откуда берутся фразы
# =========================================================
def build():
    """Приложение без Tk: только методы, которые нам нужны."""
    from ui.app import EnglishTeacherApp
    app = object.__new__(EnglishTeacherApp)
    app.vocab_panel = None
    app.words_page_ctrl = None
    app.chat = types.SimpleNamespace(_last_question="")
    app.current_user = {"name": "Дамиль", "name_latin": "Damil"}
    app._picture = None

    session = lesson_mod.LessonSession("city/1.4",
                                       lesson_type=lesson_mod.WORDS_CHECK,
                                       title="Words: Recall", code="1.4",
                                       point_id="city/point_1")
    session.tasks_total = 1
    session.start_words([dict(CARD, context="Hi, Tom!", show=False)],
                        show=False)
    app.lesson = types.SimpleNamespace(current=lambda: session,
                                       is_active=True)
    for name in ("_words_page_card", "_waiting_phrases", "_phrase_stt_names",
                 "_vocab_stt_card", "_stt_hotwords", "_fix_stt_by_context",
                 "_lesson_stt_words", "_material_stt_names"):
        setattr(app, name, types.MethodType(
            getattr(EnglishTeacherApp, name), app))
    app._material_of = lambda lesson_id: {}
    app._scene_stt_words = lambda: []
    app._picture_stt_words = lambda: []
    app._my_stt_words = lambda: []
    return app, session


def test_app_source():
    print("\n[4] Приложение: фразы урока слов доходят до распознавания")
    app, session = build()
    phrases = app._waiting_phrases()
    check("фразы пункта урока собраны", "Hi, Tom!" in phrases, phrases)
    check("все контексты карточки, а не только один",
          "Hi, Anna!" in phrases and "Hi! How are you?" in phrases, phrases)
    check("имена из них извлечены", app._phrase_stt_names() == ["Tom", "Anna"],
          app._phrase_stt_names())

    hot = app._stt_hotwords()
    words = [x.strip() for x in hot.split(",")]
    check("подсказка начинается с имени ученика", words[0] == "Дамиль",
          words[:3])
    check("имена из фразы идут РАНЬШЕ остальных слов",
          words.index("Tom") < words.index("Words"), words)
    check("служебные слова из фразы не размывают подсказку",
          "How" not in words and "are" not in words and "you" not in words,
          words)
    limit = getattr(config, "STT_HOTWORDS_MAX", 0)
    check("подсказка не длиннее лимита (%s слов)" % limit,
          not limit or len(hot.split()) <= limit + 12, len(hot.split()))

    fixed = app._fix_stt_by_context("hi dam")
    check("пост-правка сработала и в уроке слов", "Tom" in fixed, fixed)


# =========================================================
# 5. Вне урока: обычное повторение слов
# =========================================================
def test_vocab_repeat():
    print("\n[5] Обычное повторение: правка работает и без урока")
    app, _session = build()
    app.lesson = types.SimpleNamespace(current=lambda: None, is_active=False)
    app.words_page_ctrl = None
    app.vocab_panel = types.SimpleNamespace()
    app.vocab = types.SimpleNamespace(
        current=lambda: {"word": "привет", "en": "hi",
                         "example": "Hi, Tom!", "target": "Hi, Tom!",
                         "gap": "___, Tom!", "say_phrase": True})
    fixed = app._fix_stt_by_context("hi dam")
    check("в повторении «dam» тоже -> Tom", "Tom" in fixed, fixed)
    check("фразы берутся из карточки повторения",
          "Hi, Tom!" in app._waiting_phrases(), app._waiting_phrases())


# =========================================================
# 6. Пункт урока несёт все контексты
# =========================================================
def test_word_drill_contexts():
    print("\n[6] Пункт word_drill несёт ВСЕ фразы карточки")
    one = word_drill.stage_one("point_1", "A0")
    check("пунктов этапа 1 есть", bool(one), len(one))
    first = one[0]
    check("у пункта есть contexts", isinstance(first.get("contexts"), list),
          first.get("contexts"))
    # 05.12.2026: из фраз point_1 имена УБРАНЫ по просьбе ученика (§130),
    # поэтому «имена во всех фразах» больше не ждём. Важно другое: слово,
    # которое само про имя, имена сохраняет, а обычные фразы их не несут.
    named = [w for w in word_drill.stage_one("point_1", "A0")
             if any("Anna" in ctx for ctx in (w.get("contexts") or []))]
    check("слово про имя («меня зовут») имена сохранило", bool(named),
          [w.get("en") for w in word_drill.stage_one("point_1", "A0")][:6])
    # границы слова обязательны: «Tomorrow is Monday» содержит «Tom» буквами,
    # но именем не является.
    import re as _re
    _name = _re.compile(r"\b(Tom|Anna)\b")
    check("в обычных фразах имён нет",
          not any(_name.search(ctx)
                  for w in word_drill.stage_one("point_1", "A0")
                  if w.get("en") != "my name is"
                  for ctx in (w.get("contexts") or [])),
          first["contexts"])
    two = word_drill.stage_two("point_1", "A0")
    check("этап 2 тоже с contexts", isinstance(two[0].get("contexts"), list),
          two[0].get("contexts"))


def test_any_phrase():
    print("\n[7] Любая фраза карточки — верный ответ")
    from controllers.words_lesson_controller import WordsLessonController
    item = dict(CARD, context="Hi, Anna!", show=False, point="point_1")
    session = lesson_mod.LessonSession("city/1.4",
                                       lesson_type=lesson_mod.WORDS_CHECK,
                                       title="Words: Recall", code="1.4",
                                       point_id="city/point_1")
    session.tasks_total = 1
    session.start_words([item], show=False)
    app = types.SimpleNamespace(
        credits=[],
        _words_lesson_credit=lambda s, ok, text="", item=None, revealed=False:
            app.credits.append((ok, text)) or True,
        _meaning_second_look=lambda said, want, cb: False)
    ctrl = WordsLessonController(app, session)
    check("на экране эталон — «Hi, Anna!»", ctrl.current()["target"] == "Hi, Anna!",
          ctrl.current()["target"])
    result = ctrl.answer("Hi, Tom!")
    check("«Hi, Tom!» (другая фраза урока) — зачёт", result["status"] == "good",
          result)
    check("в зачёте эталон — та фраза, что совпала",
          "Tom" in str(app.credits[-1][1]), app.credits)
    other = ctrl.answer("I like tea very much")
    check("чужая фраза по-прежнему не зачёт", other["status"] != "good", other)


def main():
    print("Проверка имён из фразы урока (STT, 05.12.2026)")
    test_names()
    test_fix()
    test_protected()
    test_own_name()
    test_app_source()
    test_vocab_repeat()
    test_word_drill_contexts()
    test_any_phrase()
    print("\n" + "=" * 60)
    if PROBLEMS:
        print("ПРОВАЛОВ: %d" % len(PROBLEMS))
        for name in PROBLEMS:
            print("  - " + name)
        return 1
    print("✅ ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
