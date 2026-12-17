# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_LISTEN_STEPS.PY — аудирование «слушаем по фразе» (§184)
# =========================================================
#   python tests\test_listen_steps.py     (без окна, без модели, ~1 с)
#
# ЖИВОЙ УРОК 3.5 (16.12.2026): голос читал ВЕСЬ рассказ, потом пересказ,
# потом 5 вопросов по деталям. Ученик: «это задание на проверку ПАМЯТИ
# получилось, а не на listening».
#
# Теперь у 9 уроков-аудирований фраза рассказа звучит ПЕРЕД своим вопросом,
# пересказа нет, вопросов — по одному на фразу + последний обо всём.
#
# Проверяем:
#   1) в данных: listen_steps, retell нет, вопросов = строк рассказа + 1,
#      готовый ответ есть на КАЖДЫЙ вопрос;
#   2) вопросы идут ПО ПОРЯДКУ (не 5 случайных);
#   3) фраза i звучит перед вопросом i (номер = сколько заданий зачтено);
#   4) в _on_response фраза встаёт ПЕРЕД вопросом учителя (не после);
#   5) полоса «послушать рассказ ещё раз» в таком уроке спрятана;
#   6) в промпте модели сказано, что рассказ читается по фразе.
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

import lesson_material                                         # noqa: E402
from ui.app import EnglishTeacherApp as App                    # noqa: E402

FAILED = []
LESSONS = ["1.11", "2.4", "3.5", "4.4", "5.5", "6.4", "7.5", "8.4", "9.5"]


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def make_app(lesson_id="3.5", done=0):
    """Заглушка приложения: настоящие методы рассказа (§184)."""
    app = types.SimpleNamespace()
    app.teacher_name = "Verbot"
    app.messages = []
    app.add_message = lambda who, text: app.messages.append(text)
    app._lesson_payload = None
    app._story_narrated = False
    app._story_retold = False

    session = types.SimpleNamespace(tasks_done=done, lesson_id=lesson_id)
    app.lesson = types.SimpleNamespace(current=lambda: session)
    app._material_of = lambda lid: lesson_material.get(lid)
    app._story_lines = types.MethodType(App._story_lines, app)
    app._listen_step_line = types.MethodType(App._listen_step_line, app)
    app._story_narration = types.MethodType(App._story_narration, app)
    mat = lesson_material.get(lesson_id) or {}
    app._lesson_payload = {
        "story": list(mat.get("story") or []),
        "quiz": bool(mat.get("quiz")),
        "listen_steps": bool(mat.get("listen_steps")),
    }
    return app


def main():
    print("=" * 62)
    print("Аудирование «слушаем по фразе» (§184)")
    print("=" * 62)

    lesson_material.load(force=True)
    lesson_material.clear_runs()

    print("\n[1] Данные девяти уроков-аудирований")
    for lid in LESSONS:
        mat = lesson_material.get(lid) or {}
        story = mat.get("story") or []
        quiz = mat.get("quiz") or []
        answers = mat.get("answers") or {}
        ok = (mat.get("listen_steps") is True and not mat.get("retell")
              and len(quiz) == len(story) + 1
              and all(q in answers for q in quiz))
        check("%s: listen_steps, без пересказа, вопросов %d (строк %d)"
              % (lid, len(quiz), len(story)), ok,
              (mat.get("listen_steps"), mat.get("retell"), len(quiz),
               len(story), [q for q in quiz if q not in answers]))

    print("\n[2] Вопросы идут ПО ПОРЯДКУ рассказа (не 5 случайных)")
    picked = lesson_material.new_run("3.5")
    mat = lesson_material.get("3.5") or {}
    check("взяты ВСЕ вопросы", len(picked) == len(mat.get("quiz") or []),
          (len(picked), len(mat.get("quiz") or [])))
    check("порядок = порядок файла", picked == list(mat.get("quiz") or []),
          picked[:3])
    check("последний вопрос — обо всём рассказе",
          "friends" in picked[-1].lower(), picked[-1])
    other = lesson_material.new_run("1.2")
    check("урок-рассказ по-прежнему берёт 5 случайных",
          len(other) == 5, len(other))

    print("\n[3] Фраза i звучит перед вопросом i")
    app = make_app("3.5", done=0)
    mat = lesson_material.get("3.5") or {}
    story = mat.get("story") or []
    check("первая фраза", app._listen_step_line() == story[0],
          app._listen_step_line())
    app2 = make_app("3.5", done=2)
    check("после двух ответов — третья фраза",
          app2._listen_step_line() == story[2], app2._listen_step_line())
    app3 = make_app("3.5", done=len(story))
    check("фразы кончились (последний вопрос обо всём) — молчим",
          app3._listen_step_line() == "", app3._listen_step_line())

    print("\n[4] Фраза встаёт ПЕРЕД вопросом учителя")
    app = make_app("3.5", done=0)
    said = app._story_narration("Good. What day is it?")
    check("фраза отдана", said == story[0], said)
    check("в чат про пересказ НЕ пишем",
          not any("перескажи" in m.lower() for m in app.messages),
          app.messages)
    app_old = make_app("3.5", done=0)
    # старый урок-аудирование: рассказа есть, флага listen_steps нет
    app_old._material_of = lambda lid: {"story": list(story)}
    old_line = app_old._story_narration("Listen.")
    check("старый урок-аудирование без флага — прежнее поведение",
          "tell me this story back" in old_line.lower(), old_line[:80])

    print("\n[5] Полоса «послушать рассказ ещё раз» спрятана")
    calls = []

    class _Bar:
        def hide(self):
            calls.append("hide")

        def show(self, n=0):
            calls.append("show")

    app = make_app("3.5", done=1)
    app.story_bar = _Bar()
    app._story_bar_sync = types.MethodType(App._story_bar_sync, app)
    app._story_bar_sync()
    check("в уроке «по фразе» полоса скрыта", calls == ["hide"], calls)

    print("\n[6] Промпт: модели сказано про чтение по фразе")
    import prompt_builder
    lesson = {"quiz": True, "listen_steps": True, "story": list(story),
              "ask": ["What day is it?"], "task_phase": "ask",
              "title": "Listening", "topic": "Listening"}
    block = prompt_builder._scene_block(lesson)
    check("про фразу в промпте сказано",
          "one line at a time" in block.lower(), block[-400:])
    plain = dict(lesson)
    plain.pop("listen_steps")
    plain_block = prompt_builder._scene_block(plain)
    check("обычный урок-рассказ — без этой строки",
          "one line at a time" not in plain_block.lower(),
          plain_block[-200:])

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО:", len(FAILED))
        for name in FAILED:
            print("  -", name)
        return 1
    print("ВСЁ ЗЕЛЁНОЕ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
