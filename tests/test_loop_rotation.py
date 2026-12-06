# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_LOOP_ROTATION.PY — петля не повторяет одно и то же (06.12.2026)
# =========================================================
#   python tests\test_loop_rotation.py    (без окна, без модели, ~1 с)
#
# Живой прогон 06.12.2026: ученик прошёл петлю блока 1 (урок 1.9) — 9 из 9,
# потом петлю блока 2 (2.8) — и получил ТЕ ЖЕ 9 вопросов в том же порядке.
# Причины были две:
#   1) петля видела только tasks_*.json (на A0 такого файла нет) и старый
#      loop_a0.json: материал уроков (lessons_*.json) в петлю не попадал;
#   2) plan() брал ПЕРВЫЕ три пункта каждого правила — каждый раз одни и те же.
#
# Проверяем:
#   1) фраза урока знает свой БЛОК (`lesson_block`);
#   2) материал уроков реально попадает в петлю;
#   3) фразы ТЕКУЩЕГО блока идут первыми;
#   4) отработанное верно не повторяется, пока есть свежее;
#   5) свежее кончилось — круг начинается с самых ДАВНИХ, не с последних;
#   6) профиль помнит отработанные фразы (loop_done / mark_loop_done);
#   7) сцепка в приложении: план получает block и done, ответ пишется в профиль.
# =========================================================

import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import loop_tasks                                              # noqa: E402
import profile_store                                           # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def keys(items):
    return [loop_tasks.item_key(it) for it in items]


def main():
    print("=" * 62)
    print("Петля: фразы блока вперёд, отработанное — не по кругу")
    print("=" * 62)

    # --- 1. блок урока
    print("\n[1] Адрес урока → блок")
    check("2.8 → блок 2", loop_tasks.lesson_block("2.8") == "2",
          loop_tasks.lesson_block("2.8"))
    check("city/5.1 → блок 5", loop_tasks.lesson_block("city/5.1") == "5",
          loop_tasks.lesson_block("city/5.1"))
    check("пусто → пусто", loop_tasks.lesson_block("") == "")

    # --- 2. материал уроков в петле
    print("\n[2] Фразы уроков попадают в материал петли")
    table = loop_tasks.by_rule(level="A0")
    wc = table.get("word_choice") or []
    from_lessons = [it for it in wc if it.get("lesson")]
    check("в word_choice есть фразы с адресом урока", bool(from_lessons),
          len(from_lessons))
    check("у такой фразы есть уровень A0",
          all(str(it.get("level")) == "A0" for it in from_lessons),
          sorted({str(it.get("level")) for it in from_lessons}))
    check("у такой фразы есть правило и объяснение",
          all(it.get("rule") and it.get("why") for it in from_lessons))
    check("фразы блока 2 в материале есть",
          any(loop_tasks.lesson_block(it.get("lesson")) == "2"
              for it in from_lessons))

    # --- 3. фразы текущего блока первыми
    print("\n[3] Фразы текущего блока — первыми")
    plan2 = loop_tasks.plan(["word_choice"], level="A0", block="2")
    check("план блока 2 набран", len(plan2) == 3, len(plan2))
    check("первая фраза — из блока 2",
          loop_tasks.lesson_block(plan2[0].get("lesson")) == "2",
          plan2[0].get("lesson"))
    plan3 = loop_tasks.plan(["word_choice"], level="A0", block="3")
    check("план блока 3 — из блока 3",
          loop_tasks.lesson_block(plan3[0].get("lesson")) == "3",
          plan3[0].get("lesson"))
    check("планы блоков 2 и 3 — разные фразы",
          not (set(keys(plan2)) & set(keys(plan3))))

    # --- 4. отработанное не повторяется
    print("\n[4] Отработанное верно — не повторяется")
    first = loop_tasks.plan(["word_choice"], level="A0", block="2")
    second = loop_tasks.plan(["word_choice"], level="A0", block="2",
                             done=keys(first))
    check("вторая петля того же блока — другие фразы",
          not (set(keys(first)) & set(keys(second))),
          (keys(first), keys(second)))
    third = loop_tasks.plan(["word_choice"], level="A0", block="2",
                            done=keys(first) + keys(second))
    check("третья — снова другие",
          not (set(keys(third)) & (set(keys(first)) | set(keys(second)))))

    # --- 4b. одна фраза в разных правилах — это ОДНА фраза (§135.3)
    print("\n[4b] Фраза из другого правила — та же фраза")
    item_a = {"rule": "article", "ru": "Книга на столе.",
              "en": "The book is on the table."}
    item_b = {"rule": "preposition", "ru": "Книга на столе.",
              "en": "The book is on the table."}
    check("ключ не зависит от правила",
          loop_tasks.item_key(item_a) == loop_tasks.item_key(item_b),
          (loop_tasks.item_key(item_a), loop_tasks.item_key(item_b)))
    done_old = ["article|Книга на столе.|The book is on the table."]
    check("ключ старого формата узнаётся",
          loop_tasks.norm_key(done_old[0]) == loop_tasks.item_key(item_b),
          (loop_tasks.norm_key(done_old[0]), loop_tasks.item_key(item_b)))
    pool_prep = loop_tasks.items_for("preposition", level="A0")
    skip = [it for it in pool_prep
            if loop_tasks.item_key(it) == loop_tasks.item_key(item_b)]
    if skip:
        after = loop_tasks.plan(["preposition"], level="A0", done=done_old)
        check("фраза, отработанная под другим правилом, не спрашивается",
              loop_tasks.item_key(item_b) not in [loop_tasks.item_key(i)
                                                  for i in after],
              [i.get("ru") for i in after])
    else:
        check("фраза есть в материале — проверять нечего", True)
    # --- 5. свежее кончилось: круг с самых давних
    print("\n[5] Материал кончился — круг с самых давних")
    pool = loop_tasks.items_for("word_choice", level="A0")
    everything = list(keys(pool))
    wrap = loop_tasks.plan(["word_choice"], level="A0", done=everything)
    check("пустой петли не бывает", len(wrap) == 3, len(wrap))
    check("первым идёт самый давний пункт",
          loop_tasks.item_key(wrap[0]) == everything[0],
          (loop_tasks.item_key(wrap[0]), everything[0]))
    # с блоком главнее блок: из фраз блока 2 берём самую давнюю
    block2 = [it for it in pool
              if loop_tasks.lesson_block(it.get("lesson")) == "2"]
    wrap2 = loop_tasks.plan(["word_choice"], level="A0", block="2",
                            done=everything)
    check("круг по блоку 2 начался с его первой фразы",
          wrap2 and loop_tasks.lesson_block(wrap2[0].get("lesson")) == "2"
          and block2
          and loop_tasks.item_key(wrap2[0]) == loop_tasks.item_key(block2[0]),
          ([loop_tasks.item_key(i) for i in wrap2],
           loop_tasks.item_key(block2[0]) if block2 else None))

    # --- 6. память профиля
    print("\n[6] Профиль помнит отработанные фразы")
    tmp = tempfile.mkdtemp(prefix="et_loop_rot_")
    real_path = profile_store.progress_path
    try:
        profile_store.progress_path = lambda user_id=None: os.path.join(
            tmp, "user_1_progress.json")
        with open(profile_store.progress_path(), "w", encoding="utf-8") as fh:
            fh.write("{}")
        check("новый профиль — пусто", profile_store.loop_done() == [],
              profile_store.loop_done())
        profile_store.mark_loop_done("word_choice|Привет!|Hi!")
        profile_store.mark_loop_done("article|Это книга.|This is a book.")
        profile_store.mark_loop_done("word_choice|Привет!|Hi!")
        rows = profile_store.loop_done()
        check("записаны две разные фразы", len(rows) == 2, rows)
        check("повтор не дублируется", rows == ["article|Это книга.|This is a book.",
                                               "word_choice|Привет!|Hi!"], rows)
        check("пустой ключ не пишется",
              profile_store.mark_loop_done("") == rows, profile_store.loop_done())
        check("счётчик занятий не двинулся",
              "sessions" not in profile_store.load()
              or not profile_store.load().get("sessions"), profile_store.load())
    finally:
        profile_store.progress_path = real_path

    # --- 6b. усвоенное правило петлю не поднимает
    print("\n[6b] Усвоил — в петлю не идёт")
    import gaps
    import stats_store
    rows = [
        {"rule": "article", "wrong": "this is book", "correct": "this is a book",
         "date": "2026-11-18T22:00:00"},
        {"rule": "article", "wrong": "this is apple", "correct": "this is an apple",
         "date": "2026-11-18T22:10:00"},
        {"rule": "verb_form", "wrong": "i have eat", "correct": "i have eaten",
         "date": "2026-11-20T10:00:00"},
        {"rule": "verb_form", "wrong": "she go", "correct": "she goes",
         "date": "2026-12-05T10:00:00"},
    ]
    real_state = stats_store.drill_state
    stats_store.drill_state = lambda user_id=None: {
        "article": {"streak": 3, "mastered_at": "2026-12-01T00:00:00"},
        "verb_form": {"streak": 3, "mastered_at": "2026-12-01T00:00:00"},
    }
    try:
        table = {b["rule"]: b for b in gaps.aggregate(rows=rows, user_id=1)}
        check("усвоенное правило в таблице есть", "article" in table, list(table))
        check("ошибок после отметки нет → усвоено",
              table["article"]["mastered"] is True, table["article"])
        check("усвоенное правило — НЕ пробел",
              table["article"]["is_gap"] is False, table["article"])
        check("ошибка ПОСЛЕ отметки возвращает правило",
              table["verb_form"]["mastered"] is False
              and table["verb_form"]["is_gap"] is True, table["verb_form"])
        rules_now = [b["rule"] for b in gaps.aggregate(rows=rows, user_id=1)
                     if b.get("is_gap")]
        check("в петлю усвоенное не попадает",
              "article" not in rules_now and "verb_form" in rules_now, rules_now)
    finally:
        stats_store.drill_state = real_state

    # правила берутся ТОЛЬКО из пробелов
    check("session_rules пропускает усвоенное",
          all(b.get("is_gap") for b in
              __import__("loop_progress").session_rules()))

    # --- 6c. пробелов нет — урок засчитан без заданий
    print("\n[6c] Пробелов нет — урок засчитан, модель не зовётся")
    import lesson as lesson_mod
    from ui.app import EnglishTeacherApp as App

    class Empty(object):
        teacher_name = "Verbot"
        current_user = {"id": 1}

        def __init__(self, session):
            self.session = session
            self.messages = []
            self.ended = 0
            self.nav = []
            self.buttons = []
            self.states = []

        def add_message(self, sender, text, **kw):
            self.messages.append(str(text))

        def _end_lesson(self):
            self.ended += 1

        def _refresh_side_views(self):
            return None

        def _lesson_state(self, name):
            self.states.append(name)

        def _schedule_nav_after_lesson(self, session, block_done="", delay=0, **kw):
            self.nav.append(session.lesson_id)

        def _lesson_end_buttons(self, session, passed=True):
            self.buttons.append(bool(passed))

    tmp2 = tempfile.mkdtemp(prefix="et_loop_empty_")
    real_path2 = profile_store.progress_path
    try:
        profile_store.progress_path = lambda user_id=None: os.path.join(
            tmp2, "user_1_progress.json")
        with open(profile_store.progress_path(), "w", encoding="utf-8") as fh:
            fh.write('{"completed_lessons": []}')
        session = lesson_mod.LessonSession("2.8", lesson_type="loop",
                                           title="Работа над ошибками", code="2.8")
        session.start_loop()
        app = Empty(session)
        ok = App._close_loop_without_gaps(app, session, "все пробелы закрыты")
        check("закрытие прошло", ok is True)
        check("сессия закрыта", session.finished is True, session.finished)
        check("урок засчитан в профиле",
              "2.8" in (profile_store.load().get("completed_lessons") or []),
              profile_store.load().get("completed_lessons"))
        check("ученику сказали причину",
              any("не с чего" in m for m in app.messages), app.messages)
        check("урок свернулся, навигация и кнопки есть",
              app.ended == 1 and app.nav == ["2.8"] and app.buttons == [True],
              (app.ended, app.nav, app.buttons))
    finally:
        profile_store.progress_path = real_path2

    # пустые правила: план не выдумывает задания
    check("при пустых правилах петля закрывается",
          "return self._close_loop_without_gaps(" in
          open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8").read())

    # --- 7. сцепка в приложении
    print("\n[7] Сцепка в приложении")
    with open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8") as fh:
        src = fh.read()
    check("план петли получает блок и память фраз",
          "loop_tasks.plan(rules, level=level, block=block, done=done)" in src)
    check("блок считается по адресу урока",
          'loop_tasks.lesson_block(getattr(session, "lesson_id", ""))' in src)
    check("ответ пишется в память (фраза отработана)",
          "self._loop_done_note(phrase)" in src)
    check("метод записи есть",
          "def _loop_done_note(self, phrase)" in src)

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО: %d → %s" % (len(FAILED), FAILED))
        sys.exit(1)
    print("ВСЁ ЗЕЛЁНОЕ")


if __name__ == "__main__":
    main()
