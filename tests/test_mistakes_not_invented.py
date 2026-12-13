# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_MISTAKES_NOT_INVENTED.PY — верный ответ не даёт «Ошибок: 3» (06.12.2026)
# =========================================================
#   python tests\test_mistakes_not_invented.py     (без окна, без модели, ~1 с)
#
# Живой урок 3.1 (logs/app.log, 17:1x). Ученик ВЕРНО ответил на все три
# вопроса, а итог урока сказал «📝 Ошибок: 3»:
#
#   student -> learner          (в логе: «🧹 Подсказки/артикли в базу не пишем»)
#   i'm worker                  (артикль)
#   i say hello -> hello        (подсказка «звучит лучше»)
#
# Причина: `ChatController._record()` чистил разбор у СЕБЯ (локальная
# переменная), а `_finish()` отдавал приложению ОРИГИНАЛ. Итог считал ровно
# то, что база отказалась принимать.
#
# Проверяем:
#   1) подсказка («more natural») не доходит ни до базы, ни до итога;
#   2) артикль в фазе «вопросы по сцене» — тоже;
#   3) настоящая ошибка (слово/форма) остаётся;
#   4) в кодe _finish разбор чистится ДО записи и ДО показа.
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
from controllers.chat_controller import ChatController         # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def controller(phase=lesson_mod.TASK_ASK):
    """Контроллер без модели и без сети: только чистка разбора."""
    ctl = object.__new__(ChatController)
    ctl._lesson = {"scene": [{"en": "My name is Tom."}],
                   "ask": ["What is your name?"],
                   "task_phase": phase,
                   "words": ["student", "name", "my name is"]}
    return ctl


def analysis(errors):
    return {"ok": True, "answer_state": "correct",
            "question_ok": True, "errors": list(errors),
            "move_type": "answer"}


def main():
    print("=" * 62)
    print("Верный ответ не должен давать «Ошибок: 3» в итоге урока")
    print("=" * 62)

    soft = {"wrong": "student", "correct": "learner", "rule": "word_choice",
            "note": "More natural word here"}
    article = {"wrong": "i'm worker", "correct": "I am a worker",
               "rule": "article", "note": "add an article"}
    hint = {"wrong": "i say hello", "correct": "hello", "rule": "word_order",
            "note": "sounds better in this context"}

    print("\n[1] Подсказки и артикли в фазе «вопросы по сцене»")
    ctl = controller()
    got = ctl._clean_analysis(analysis([soft, article, hint]))
    print("   (в логе: «🧹 В базу и в итог не пишем подсказки/форму»)")
    check("итог получит 0 ошибок", not (got.get("errors") or []),
          got.get("errors"))
    check("разбор остался разбором (ok=True)", bool(got.get("ok")), got.get("ok"))

    print("\n[2] Вне фазы вопросов артикль уже не выкидывается")
    ctl = controller(phase=lesson_mod.TASK_TRANSLATE)
    got = ctl._clean_analysis(analysis([article]))
    check("артикль в фазе фраз остаётся ошибкой",
          len(got.get("errors") or []) == 1, got.get("errors"))
    ctl = controller(phase=lesson_mod.TASK_TRANSLATE)
    got = ctl._clean_analysis(analysis([soft, hint]))
    check("подсказки выкидываются всегда",
          not (got.get("errors") or []), got.get("errors"))

    print("\n[3] Настоящая ошибка остаётся")
    real = {"wrong": "I is a student", "correct": "I am a student",
            "rule": "verb_form", "note": "wrong form of be"}
    real2 = {"wrong": "he don't like it", "correct": "he doesn't like it",
             "rule": "verb_form", "note": "third person -s"}
    ctl = controller(phase=lesson_mod.TASK_TRANSLATE)
    got = ctl._clean_analysis(analysis([real]))
    check("verb_form осталась", len(got.get("errors") or []) == 1,
          got.get("errors"))
    got = controller(phase=lesson_mod.TASK_TRANSLATE)._clean_analysis(
        analysis([real2]))
    check("he don't -> he doesn't осталась",
          len(got.get("errors") or []) == 1, got.get("errors"))

    print("\n[3б] Настоящая ошибка в фазе сцены остаётся")
    ctl = controller()          # фаза «вопросы по сцене»
    got = ctl._clean_analysis(analysis([real]))
    check("verb_form про слова урока осталась",
          len(got.get("errors") or []) == 1, got.get("errors"))
    invent = {"wrong": "worker", "correct": "a worker",
              "rule": "word_choice", "note": "Needs an article."}
    got = ctl._clean_analysis(analysis([invent]))
    check("правка словом НЕ из урока выкинута",
          not (got.get("errors") or []), got.get("errors"))

    print("\n[4] Сцепка в коде: чистка идёт ДО записи и ДО показа")
    src = open(os.path.join(ROOT, "controllers", "chat_controller.py"),
               encoding="utf-8").read()
    # §163: в чистку теперь передаётся РЕПЛИКА ученика (чтобы отличить
    # правку от спора с рассказом) — ожидание обновлено по факту кода.
    call = "analysis = self._clean_analysis(analysis, user_text)"
    check("_finish чистит разбор", call in src, "")
    i_clean = src.find(call)
    i_record = src.find("notes = self._record(user_text, response, analysis)")
    i_emit = src.find("self._emit(self.on_analysis, analysis)")
    check("чистка стоит раньше записи", 0 <= i_clean < i_record,
          (i_clean, i_record))
    check("чистка стоит раньше показа", 0 <= i_clean < i_emit, (i_clean, i_emit))
    check("_record больше не чистит у себя",
          "analysis = self._drop_soft_errors(analysis)" not in
          src[src.find("def _record"):src.find("def _finish")], "")

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED[:10]))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
