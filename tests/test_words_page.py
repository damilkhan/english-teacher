# -*- coding: utf-8 -*-
# =========================================================
# tests/test_words_page.py — урок слов СТРАНИЦЕЙ (05.12.2026)
# =========================================================
# Запуск:  python tests\test_words_page.py
#
# Что проверяем (без Tk, без модели, без базы):
#   1) страница получает правильную карточку: русское слово, фраза с
#      пропуском, эталон целиком; этап «помню» слово НЕ показывает;
#   2) верный ответ = зачёт, счёт «верно N из M» растёт;
#   3) промах НЕ зачитывается, пока есть попытки, а после третьей —
#      зачитывается (иначе урок встанет), и эталон показывается;
#   4) подсказка и «Позже» — промах, а не зачёт;
#   5) отложенный вердикт модели: good / miss / «промолчал» (§120-B);
#   6) исходники: страница умеет «🤔 проверяю…», «Дальше» после промаха,
#      приложение открывает урок во вкладке «Слова» и оставляет чат запасным.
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

import lesson as lesson_mod                                  # noqa: E402
import translate_task                                        # noqa: E402
from controllers.words_lesson_controller import WordsLessonController  # noqa: E402

PROBLEMS = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  -> %r" % (detail,)))
    if not ok:
        PROBLEMS.append(name)


class FakeApp(object):
    """Приложение-заглушка: зачёт пишем в свой список, база не трогается."""

    def __init__(self):
        self.credits = []
        self.asked = []          # вопросы к модели-судье

    def _words_lesson_credit(self, session, ok, text="", item=None,
                             revealed=False):
        self.credits.append((bool(ok), str(text), (item or {}).get("en"),
                             bool(revealed)))
        if ok:
            session.word_correct = int(getattr(session, "word_correct", 0) or 0) + 1
        session.credit_task(str(text or ""), marked=not ok)
        return True

    def _meaning_second_look(self, said, want, on_verdict):
        """Заглушка судьи: запомнили вопрос и НЕ зовём модель."""
        self.asked.append((str(said), str(want)))
        return False             # «запустить не удалось» -> сразу решает код


ITEMS = [
    {"ru": "привет", "en": "hi", "context": "Hi, Anna!",
     "show": False, "point": "city/point_1"},
    {"ru": "здравствуйте", "en": "hello",
     "context": "Hello! Nice to meet you.", "show": False,
     "point": "city/point_1"},
    {"ru": "меня зовут", "en": "my name is", "context": "My name is Tom.",
     "show": False, "point": "city/point_1"},
]


def make_session(show=False, items=None):
    session = lesson_mod.LessonSession("city/1.4", lesson_type=lesson_mod.WORDS_CHECK,
                                       title="Words: Recall", code="1.4",
                                       point_id="city/point_1")
    session.tasks_total = 1
    session.start_words(items or [dict(it) for it in ITEMS], show=show)
    return session


def make(show=False, items=None):
    app = FakeApp()
    session = make_session(show=show, items=items)
    return app, session, WordsLessonController(app, session)


# =========================================================
# 1. Карточка для страницы
# =========================================================
def test_card():
    print("\n[1] Что видит страница")
    app, session, ctrl = make(show=False)
    card = ctrl.current()
    check("русское слово на месте", card["word"] == "привет", card)
    check("эталон — фраза ЦЕЛИКОМ", card["target"] == "Hi, Anna!", card)
    check("в пропуске есть ___", "___" in card["gap"], card["gap"])
    check("этап «помню»: английское слово СКРЫТО",
          card["show_word"] is False, card)
    check("счётчик: 1 из 3", (ctrl.position, ctrl.total) == (1, 3),
          (ctrl.position, ctrl.total))

    app, session, ctrl = make(show=True)
    card = ctrl.current()
    check("этап «учу»: английское слово ВИДНО", card["show_word"] is True, card)


# =========================================================
# 2. Верный ответ
# =========================================================
def test_good():
    print("\n[2] Верный ответ: зачёт и счёт")
    app, session, ctrl = make()
    verdict = translate_task.check("Hi, Anna!", "Hi, Anna!")
    check("код считает эталон верным", verdict == translate_task.OK, verdict)
    result = ctrl.answer("Hi, Anna!")
    check("ответ засчитан", result["status"] == "good", result)
    check("в урок ушёл зачёт (без пометки)",
          app.credits and app.credits[-1][0] is True and app.credits[-1][3] is False,
          app.credits)
    check("счётчик верных в сессии вырос", session.word_correct == 1,
          session.word_correct)
    check("пункт в сессии зачтён", session.tasks_done == 1, session.tasks_done)
    check("в итоге страницы 1 верный", ctrl.summary()["good"] == 1,
          ctrl.summary())


# =========================================================
# 3. Промах и предельное число попыток
# =========================================================
def test_miss():
    print("\n[3] Промах: не зачёт, после третьей — зачёт с пометкой")
    app, session, ctrl = make()
    first = ctrl.answer("I like tea very much")
    check("первый промах: пробуй ещё", first["status"] == "miss"
          and first["can_next"] is False, first)
    check("в урок НИЧЕГО не ушло", not app.credits, app.credits)
    ctrl.answer("I like tea very much")
    third = ctrl.answer("I like tea very much")
    check("третья попытка: можно дальше", third.get("can_next") is True, third)
    check("эталон показан", third.get("reveal") is True, third)
    check("промах зачтён с пометкой",
          app.credits and app.credits[-1][0] is False and app.credits[-1][3] is True,
          app.credits)
    check("верных не прибавилось", session.word_correct == 0, session.word_correct)


# =========================================================
# 4. Подсказка и «Позже»
# =========================================================
def test_hint_and_skip():
    print("\n[4] Подсказка и «Позже» — это промах")
    app, session, ctrl = make()
    hint = ctrl.reveal()
    check("подсказка отдаёт эталон", hint["status"] == "hint"
          and hint["target"] == "Hi, Anna!", hint)
    check("подсказка зачтена промахом",
          app.credits and app.credits[-1][0] is False, app.credits)

    app2, session2, ctrl2 = make()
    skipped = ctrl2.skip()
    check("«Позже» двигает пункт", skipped is not None, skipped)
    check("«Позже» — тоже промах", app2.credits and app2.credits[-1][0] is False,
          app2.credits)
    check("отложенных 1", ctrl2.summary()["skipped"] == 1, ctrl2.summary())


# =========================================================
# 5. Отложенный вердикт модели
# =========================================================
def test_model_verdict():
    print("\n[5] Судья смысла: good / miss / промолчал")
    app, session, ctrl = make()
    seen = []
    ctrl.bind(lambda status, result=None: seen.append((status, result)))
    # 1) судья молчал — попытку НЕ считаем (правило §120-B)
    ctrl._verdict(None)
    check("промолчал — статус unclear", seen and seen[-1][0] == "unclear", seen)
    check("промолчал — зачёта нет", not app.credits, app.credits)
    # 2) судья сказал «тот же смысл» — зачёт
    ctrl._heard = "hi anna"
    ctrl._verdict(True)
    check("судья подтвердил — зачёт", seen[-1][0] == "good", seen[-1])
    check("и в урок ушёл верный", app.credits[-1][0] is True, app.credits[-1])
    # 3) судья сказал «не тот смысл» — промах
    ctrl.next()
    ctrl._heard = "i like tea"
    ctrl._verdict(False)
    check("судья отклонил — промах", seen[-1][0] == "miss", seen[-1])


# =========================================================
# 6. Исходники
# =========================================================
def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return fh.read()


def test_sources():
    print("\n[6] Исходники: страница и подключение к приложению")
    panel = read(os.path.join("ui", "panels", "vocab_panel.py"))
    check("заголовок страницы задаётся параметром",
          'title="📚 Повторение слов"' in panel, "нет параметра title")
    check("этап «помню» не показывает английское слово",
          'card.get("show_word", True)' in panel)
    check("есть отложенный вердикт модели", "def apply_verdict(" in panel)
    check("есть «🤔 проверяю…»", '"pending"' in panel)
    check("после промаха можно «Дальше»", 'result.get("can_next")' in panel)

    app_src = read(os.path.join("ui", "app.py"))
    check("приложение открывает урок страницей",
          "def _open_words_lesson_page(self, session):" in app_src)
    start = app_src.find("def _start_words_lesson(self, session):")
    chunk = app_src[start:start + 4200] if start >= 0 else ""
    check("страница пробуется ПЕРВОЙ", "self._open_words_lesson_page(session)" in chunk,
          chunk[:80])
    check("чат остался запасным путём", "self._words_ask(session)" in chunk,
          "запасной путь пропал")
    check("счёт ведёт приложение", "def _words_lesson_credit(" in app_src)
    check("напечатанный текст идёт на страницу",
          '_page.accept_text(text)' in app_src)
    check("переход по карте ждёт закрытия страницы",
          'getattr(self, "words_page_ctrl", None) is not None' in app_src)
    ctrl = read(os.path.join("controllers", "words_lesson_controller.py"))
    check("контроллер зовёт судью смысла", "_meaning_second_look" in ctrl)
    check("контроллер не пишет в базу сам", "profile_store" not in ctrl)


def main():
    print("Проверка урока слов СТРАНИЦЕЙ (05.12.2026)")
    test_card()
    test_good()
    test_miss()
    test_hint_and_skip()
    test_model_verdict()
    test_sources()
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
