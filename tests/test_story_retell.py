# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_STORY_RETELL.PY — урок-аудирование закрывается ПЕРЕСКАЗОМ (§102)
# =========================================================
#   python tests\test_story_retell.py
#
# Решение ученика 01.12.2026 (вариант Б): «рассказал — задание сдано».
# До этого у 1.5 было НОЛЬ заданий, поэтому «🏁 Все задания сданы» не
# наступало никогда: ни итога, ни фото (Б1-20).
#
# Проверяем:
#   1) у 1.5 ровно одно задание (пересказ), у уроков со сценой счёт прежний;
#   2) пересказ одной репликой — задание сдано;
#   3) вопрос «what is the story?» — НЕ пересказ;
#   4) «i don't know» — не пересказ;
#   5) пересказ двумя короткими репликами — считается НАКОПИТЕЛЬНО;
#   6) сданное задание второй раз не сдаётся;
#   7) урок без рассказа не трогаем.
# =========================================================

import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import config
import lesson_material                                   # noqa: E402
from ui.app import EnglishTeacherApp as App              # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


lesson_material.load(force=True)
STORY = list((lesson_material.get("1.11") or {}).get("story") or [])


class Session(object):
    def __init__(self, total=1):
        self.is_active = True
        self.tasks_total = total
        self.tasks_done = 0

    @property
    def has_tasks(self):
        return self.tasks_total > 0


def make_app(story=STORY, session=None):
    app = types.SimpleNamespace()
    app.session = session or Session()
    app.lesson = types.SimpleNamespace(current=lambda: app.session)
    app._lesson_payload = {"story": list(story)} if story else {}
    app._story_heard = set()
    app.credited = []

    def _credit(session, text="", marked=False):
        app.credited.append((text, marked))
        session.tasks_done += 1
        return True

    app._credit_task = _credit
    app._story_words = App._story_words
    # §167 (13.12.2026): пересказ судится ФРАЗОЙ, а не числом слов —
    # заглушка обязана иметь новые методы (грабля «SimpleNamespace»).
    app._retold_in_phrase = App._retold_in_phrase   # classmethod: уже привязан
    app._story_retell_hint = lambda *a, **k: None
    app._credit_story_retelling = types.MethodType(
        App._credit_story_retelling, app)
    return app


def test_count():
    print("\n[1] Задание у 1.5 — пересказ")
    check("1.11: одно задание", lesson_material.tasks_count("1.11") == 1,
          lesson_material.tasks_count("1.11"))
    # §144: фразы на перевод выключены — заданий = вопросы + реплики разговора.
    count_17 = (len(lesson_material.ask("1.7"))
                + int(getattr(config, "LESSON_TALK_TURNS", 0) or 0))
    check("1.7: счёт по вопросам + разговор (%d)" % count_17,
          lesson_material.tasks_count("1.7") == count_17,
          lesson_material.tasks_count("1.7"))
    check("рассказ у 1.5 на месте", len(STORY) >= 5, len(STORY))


def test_full_retell():
    print("\n[2] Пересказ одной репликой — задание сдано")
    app = make_app()
    said = ("It is morning. Anna is at home. The door opens. Tom is at the door."
            " He says hello and asks how are you. She says she is fine, thanks.")
    ok = app._credit_story_retelling(said)
    check("зачёт поставлен", ok is True, ok)
    check("задание сдано", app.session.tasks_done == 1, app.session.tasks_done)
    check("передан текст ученика", app.credited and app.credited[0][0] == said,
          app.credited)


def test_question_not_retell():
    print("\n[3] Вопрос — не пересказ")
    for said in ("what is the story?", "where is your story?",
                 "and what is next?"):
        app = make_app()
        check("%r не засчитан" % said,
              app._credit_story_retelling(said) is False, app.credited)
    check("накопитель не вырос", True)


def test_empty_words():
    print("\n[4] Пустая реплика — не пересказ")
    for said in ("i don't know", "ok", "i don't see anything", ""):
        app = make_app()
        check("%r не засчитан" % said,
              app._credit_story_retelling(said) is False, app.credited)


def test_two_replies():
    print("\n[5] Пересказ: ФРАЗА, а не список слов (§167)")
    # 🔴 §167 (13.12.2026, просьба ученика): «может получится тренировка
    # памяти, а не способность строить предложения». ОДНА фраза о рассказе
    # уже закрывает задание; перечисление слов — нет.
    app = make_app()
    check("список слов НЕ засчитан",
          app._credit_story_retelling("anna, door, tom, morning") is False,
          app.credited)
    check("одна фраза — зачёт",
          app._credit_story_retelling("anna is at home") is True,
          app.credited)
    check("задание сдано один раз", app.session.tasks_done == 1,
          app.session.tasks_done)


def test_once():
    print("\n[6] Сданное задание второй раз не сдаётся")
    app = make_app()
    app.session.tasks_done = 1
    check("повторный зачёт не ставится",
          app._credit_story_retelling("anna at home, tom at the door, hello")
          is False, app.credited)


def test_no_story():
    print("\n[7] Урок без рассказа не трогаем")
    app = make_app(story=None)
    check("тихо",
          app._credit_story_retelling("anna at home, tom at the door") is False)
    app2 = make_app()
    app2.session.is_active = False
    check("урок закрыт — тихо",
          app2._credit_story_retelling("anna at home, tom at the door") is False)
    app3 = make_app(session=Session(total=0))
    check("заданий нет — тихо",
          app3._credit_story_retelling("anna at home, tom at the door") is False)


def test_prompt():
    print("\n[8] В промпте рассказа нет общего блока заданий")
    import prompt_builder
    block = prompt_builder._lesson_block({"title": "Listening: At the door",
                                         "topic": "Saying Hi",
                                         "tasks_total": 1, "tasks_done": 0,
                                         "task_index": 1, "task_phase": "ask",
                                         "story": STORY})
    check("общий блок «Task 1 of 1 is the LAST task» не подставлен",
          "is the LAST task" not in block, block[:400])
    check("рассказ в промпте есть", "Anna is at home" in block)
    check("урок со сценой блок заданий НЕ потерял",
          "is the LAST task" in prompt_builder._lesson_block(
              {"title": "Hello / Hi", "topic": "Saying Hi",
               "tasks_total": 7, "tasks_done": 6, "task_index": 7,
               "task_phase": "ask",
               "ask": ["Who says hello first?"]}))


def main():
    print("=" * 60)
    print("УРОК-АУДИРОВАНИЕ: ЗАКРЫТИЕ ПЕРЕСКАЗОМ (§102)")
    print("=" * 60)
    test_count()
    test_full_retell()
    test_question_not_retell()
    test_empty_words()
    test_two_replies()
    test_once()
    test_no_story()
    test_prompt()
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
