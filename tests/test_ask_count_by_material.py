# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_ASK_COUNT_BY_MATERIAL.PY — вопрос урока не «съедается» (06.12.2026)
# =========================================================
#   python tests\test_ask_count_by_material.py     (без окна, без модели, ~1 с)
#
# Живой урок 3.1 (logs/app.log, 16:2x). Модель спросила «What is your full
# name?» — это реплика из СЦЕНЫ, а не вопрос урока. Ученик ответил, зачёт
# поставился, и приложение решило, что вопросы пройдены:
#
#   1/7  my name is damil            -> вопрос 1 (настоящий)
#   2/7  my full name is damil       -> ВОПРОС ИЗ СЦЕНЫ, но зачёт пошёл
#   3/7  no, i'm not a student       -> вопрос 2 (настоящий)
#   ➡️ «вопросы по сцене пройдены»   -> а вопрос 3 остался без ответа,
#                                      ответ «i say hi» ПРОПАЛ
#
# Правило §141: в части «вопросы по сцене» засчитываем только ответы на
# вопросы ИЗ ФАЙЛА урока.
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

import lesson as lesson_mod                                    # noqa: E402
import lesson_material                                         # noqa: E402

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


class QuietSession:
    """Сессия-заглушка: только то, что читает _task_from_analysis."""

    lesson_id = LESSON
    is_active = True
    has_tasks = True
    task_phase = lesson_mod.TASK_ASK
    tasks_done = 1
    tasks_total = 7
    task_index = 2
    tasks_marked = 0
    task_attempts = 0
    all_tasks_done = False

    def already_credited(self, text):
        return False

    def note_task_attempt(self):
        self.task_attempts += 1
        return self.task_attempts

    def credit_task(self, text="", marked=False):
        self.tasks_done += 1
        return {"credited": True}


def build(session=None):
    """Приложение без Tk: только методы счёта вопросов."""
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

        def _credit_task(self, session, text="", marked=False):
            self.credits.append(text)
            session.credit_task(text, marked=marked)
            return True

        def lesson_bar(self):
            return None

    return App()


def main():
    print("=" * 62)
    print("Вопросы урока: выдуманный вопрос не съедает место настоящего")
    print("=" * 62)

    material = lesson_material.get(LESSON) or {}
    ask_list = [str(q) for q in (material.get("ask") or [])]
    print("\nвопросы урока %s: %s" % (LESSON, " | ".join(ask_list)))
    check("вопросов 3", len(ask_list) == 3, len(ask_list))

    app = build()

    print("\n[1] Какой вопрос «из урока»")
    for q in ask_list:
        check("признан вопросом урока: %s" % q,
              app._question_is_material(QuietSession(), q), q)
    for q in ("That is correct. What is your full name?",   # реплика СЦЕНЫ
              "What is Anna's name?",                        # вопрос про героя
              "What colour is it?"):                         # из ниоткуда
        check("НЕ признан: %s" % q,
              not app._question_is_material(QuietSession(), q), q)
    check("пустой вопрос не судим",
          app._question_is_material(QuietSession(), ""), "пусто")

    print("\n[2] Живой сценарий урока %s — ответ на выдуманный вопрос" % LESSON)
    ses = QuietSession()
    app = build(ses)
    app._question_being_answered = "That is correct. What is your full name?"
    app._last_student_text = "my full name is damil"
    got = app._task_from_analysis(
        {"ok": True, "answer_state": "correct", "errors": [],
         "question_ok": True})
    check("зачёт НЕ поставлен", got is False, got)
    check("tasks_done не вырос", ses.tasks_done == 1, ses.tasks_done)

    print("\n[3] Ответ на НАСТОЯЩИЙ вопрос — зачёт как раньше")
    ses = QuietSession()
    app = build(ses)
    app._question_being_answered = ask_list[0]
    app._last_student_text = "my name is damil"
    got = app._task_from_analysis(
        {"ok": True, "answer_state": "correct", "errors": [],
         "question_ok": True})
    check("зачёт поставлен", got is True, got)
    check("tasks_done вырос", ses.tasks_done == 2, ses.tasks_done)

    print("\n[4] Вне части «вопросы по сцене» правило не мешает")
    ses = QuietSession()
    ses.task_phase = lesson_mod.TASK_TRANSLATE
    app = build(ses)
    app._question_being_answered = "What is your full name?"
    app._last_student_text = "my name is Tom"
    got = app._task_from_analysis(
        {"ok": True, "answer_state": "correct", "errors": [],
         "question_ok": True})
    check("в фазе фраз зачёт идёт", got is True, got)

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED[:10]))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
