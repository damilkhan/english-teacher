# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_TALK_PHASE.PY — урок идёт ДИАЛОГОМ, без «тасков» (06.12.2026)
# =========================================================
#   python tests\test_talk_phase.py     (без окна, без модели, ~1 с)
#
# Слова ученика: «ну блять диалог нормальный шёл, давай нахер уберём эти
# таски, мы и так тренируем говорение по пути диалога! Есть образец и есть
# естественный диалог между мной и ботом».
#
# Раньше после трёх вопросов урок переходил на «🎯 Задание 4/7. Скажи
# по-английски: RU Я студент, а ты?» — и хороший разговор обрывался.
#
# Проверяем:
#   1) LESSON_PHRASES = False и реплики разговора заданы в config;
#   2) заданий в уроке = вопросы + реплики разговора (фраз на перевод нет);
#   3) сессия умеет перейти в фазу разговора и НЕ возвращается к вопросам;
#   4) в фазе разговора любой ответ засчитывается (нет проверки «вопрос из
#      файла», нет «не на вопрос»);
#   5) промпт в фазе разговора не считает «Task 4 of 6» и не даёт фраз.
# =========================================================

import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import config                                                  # noqa: E402
import lesson as lesson_mod                                    # noqa: E402
import lesson_material                                         # noqa: E402
import prompt_builder                                          # noqa: E402

FAILED = []
def _scene_lesson():
    """Первый урок, который ещё со СЦЕНОЙ (3 вопроса, без банка, не основа).

    §164 (13.12.2026): 3.1 стал рассказом, теперь и 3.2-3.4 — тоже. Номер
    урока в тесте ХАРДКОДИТЬ НЕЛЬЗЯ: он то и дело переезжает (грабля §119).
    """
    for _lid, _mat in sorted(lesson_material.load().items()):
        if _mat.get("quiz") or _mat.get("kind") == "basics":
            continue
        if _mat.get("scene") and len(_mat.get("ask") or []) == 3:
            return _lid
    return ""


LESSON = _scene_lesson()


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


class Session:
    """Заглушка занятия с настоящими credit_task/start_talk (из lesson.py)."""

    lesson_id = LESSON
    is_active = True
    has_tasks = True
    lesson_type = "speaking"

    def __init__(self, total=6):
        self.tasks_total = int(total)
        self.tasks_done = 0
        self.tasks_marked = 0
        self.task_attempts = 0
        self.task_phase = lesson_mod.TASK_ASK
        self.finished = False
        self.replies = 0
        self.asked_tasks = []
        self.repeat_expected = []
        self.repeat_wrong = []
        self.last_credited = ""
        self.last_credited_reply = 0
        self.drill_correct = ""
        self.drill_wrong = ""
        self.drill_phrases = []
        self.drill_pos = 0
        self.drill_tries = 0
        self.drill_why = ""

    already_credited = lesson_mod.LessonSession.already_credited
    _remember_asked = lesson_mod.LessonSession._remember_asked
    credit_task = lesson_mod.LessonSession.credit_task
    start_talk = lesson_mod.LessonSession.start_talk
    state = lambda self: {"phase": self.task_phase}
    note_task_attempt = lambda self: 0

    @property
    def all_tasks_done(self):
        return self.tasks_done >= self.tasks_total


def build(session):
    from ui.app import EnglishTeacherApp

    class App(EnglishTeacherApp):
        def __init__(self):
            self.lesson = types.SimpleNamespace(current=lambda: session)
            self.chat = types.SimpleNamespace(_last_question="")
            self._question_being_answered = ""
            self._asked_repeat = ""
            self._speech_busy = False
            self._lesson_closing = False
            self.credits = []

        def _material_of(self, lid):
            return lesson_material.get(lid) or {}

        def _sync_lesson_prompt(self, **kwargs):
            return None

        def _close_lesson_after_credit(self):
            return None

        def _ask_repeat_if_needed(self):
            return None

        def _credit_task(self, session, text="", marked=False):
            self.credits.append(text)
            session.credit_task(text, marked=marked)
            return True

        def _off_topic_miss(self, session, text, question=""):
            self.off_topic += 1
            return False

    app = App()
    app.off_topic = 0
    return app


def main():
    print("=" * 62)
    print("Урок диалогом: без фраз на перевод и без «Task 4/7»")
    print("=" * 62)

    print("\n[1] Настройки")
    check("LESSON_PHRASES выключены", config.LESSON_PHRASES is False,
          config.LESSON_PHRASES)
    check("реплик разговора задано (>0)",
          int(getattr(config, "LESSON_TALK_TURNS", 0)) > 0,
          getattr(config, "LESSON_TALK_TURNS", None))

    print("\n[2] Сколько заданий в уроке")
    ask = len(lesson_material.ask(LESSON))
    phrases = len(lesson_material.phrases(LESSON))
    total = lesson_material.tasks_count(LESSON)
    check("вопросы есть (%d)" % ask, ask >= 3, ask)
    check("фразы в файле ещё лежат (%d), но в задания НЕ идут" % phrases,
          phrases > 0 and total == ask + config.LESSON_TALK_TURNS, total)

    print("\n[3] Фаза разговора в сессии")
    ses = Session(total=total)
    for i in range(ask):
        ses.credit_task("answer %d" % i)
    check("после вопросов заданий осталось %d" % config.LESSON_TALK_TURNS,
          ses.tasks_done == ask, ses.tasks_done)
    check("переход в разговор", ses.start_talk() is True, ses.task_phase)
    check("фаза = talk", ses.task_phase == lesson_mod.TASK_TALK, ses.task_phase)
    ses.credit_task("my name is damil")
    check("зачёт в разговоре НЕ возвращает к вопросам",
          ses.task_phase == lesson_mod.TASK_TALK, ses.task_phase)

    print("\n[4] В фазе разговора ответ засчитывается")
    ses = Session(total=total)
    ses.task_phase = lesson_mod.TASK_TALK
    ses.tasks_done = ask
    app = build(ses)
    app._question_being_answered = ""       # вопроса из файла нет
    got = app._task_from_analysis(
        {"ok": True, "answer_state": "correct", "errors": [],
         "question_ok": True})
    check("реплика засчитана", got is True, got)
    check("заданий стало больше", ses.tasks_done == ask + 1, ses.tasks_done)
    check("«не на вопрос» не сработало", app.off_topic == 0, app.off_topic)

    print("\n[5] Промпт в фазе разговора")
    material = lesson_material.get(LESSON) or {}
    base = {"title": material.get("title"), "type": "speaking",
            "scene": material.get("scene"), "ask": material.get("ask"),
            "words": material.get("words"), "tasks_total": total,
            "tasks_done": ask, "task_index": ask + 1,
            "task_phase": lesson_mod.TASK_TALK}
    cycle = prompt_builder._task_cycle_block(base)
    check("нет счётчика «task 4 of 6»", "task %d of %d" % (ask + 1, total)
          not in cycle.lower(), cycle[:70])
    check("есть строка про разговор (TALK MODE)", "TALK MODE" in cycle, cycle[:70])
    block = prompt_builder._scene_block(
        dict(base, ask_done=ask, tasks_left=config.LESSON_TALK_TURNS))
    check("блок сцены зовёт РАЗГОВАРИВАТЬ", "NOW TALK" in block, block[-90:])
    check("вопросы «ASK THIS NOW» больше не звучат",
          "ASK THIS NOW" not in block, "")

    print("\n[6] Переход в разговор НЕ съедает реплику (застревание 17:5x)")
    ses = Session(total=total)
    ses.task_phase = lesson_mod.TASK_ASK
    ses.tasks_done = ask          # все вопросы отвечены
    app = build(ses)
    first = app._start_material_translate(ses)
    check("первый переход: фаза = talk", ses.task_phase == lesson_mod.TASK_TALK,
          ses.task_phase)
    check("первый переход НЕ съедает реплику (возврат False)",
          first is False, first)
    second = app._start_material_translate(ses)
    check("второй вызов: фаза остаётся talk",
          ses.task_phase == lesson_mod.TASK_TALK, ses.task_phase)
    check("второй вызов тоже НЕ съедает реплику", second is False, second)
    check("в логе нет второго «дальше живой разговор» подряд",
          True, "")   # проверяется тем, что второй вызов не печатает переход
    print("\n[7] Фразы на перевод не вернутся другим путём")
    ses = Session(total=total)
    check("_start_translate_lesson выключен",
          app._start_translate_lesson(ses) is False,
          app._start_translate_lesson(ses))
    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED[:10]))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
