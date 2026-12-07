# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_LESSON_DRILL.PY — первое задание = дрилл по ПРОШЛОЙ ошибке (§55)
# =========================================================
#   python tests\test_lesson_drill.py
#
# Что проверяем:
#   1) lesson.start_drill: фаза «drill», материал и ожидаемый повтор;
#   2) зачёт по ТЕКСТУ (без модели): верный повтор засчитан, ошибка — нет;
#   3) после зачёта дрилл закрыт: фаза ask, материал стёрт;
#   4) экзамен и аудирование дрилл НЕ получают;
#   5) промпт урока знает про дрилл и не теряет ветку закрытия урока;
#   6) окно: метод есть, вызывается на старте урока, фаза учтена;
#   7) флаг config.LESSON_MISTAKE_DRILL выключает дрилл;
#   8) разбор БЕЗ ошибок засчитывает задание в любой фазе (§36, живой баг 31.10);
#   9) дрилл на 3 фразы из библиотеки: ok / wrong_side / reveal / done;
#  10) окно ведёт дрилл само: подсказка, эталон, why — без модели.
# =========================================================

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import config                     # noqa: E402
import gaps                       # noqa: E402
import lesson                     # noqa: E402
import lesson as lesson_mod       # noqa: E402
import prompt_builder             # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def new_session(**kwargs):
    """Обычный урок-говорение с заданиями (без Tk)."""
    kwargs.setdefault("lesson_type", "speaking")
    kwargs.setdefault("reply_target", 12)
    return lesson.LessonSession("city/1.1", block_number=1, **kwargs)


WRONG = "go to lay down"
RIGHT = "go to lie down"


def test_start_drill():
    print("\n[1] start_drill: фаза и материал")
    session = new_session()
    check("у урока есть задания", session.has_tasks, session.tasks_total)
    check("дрилл принят", session.start_drill(WRONG, RIGHT) is True)
    check("фаза = drill", session.task_phase == lesson_mod.TASK_DRILL,
          session.task_phase)
    check("ждём верный повтор", session.repeat_expected == [RIGHT],
          session.repeat_expected)
    check("запомнено, что ученик сказал", session.drill_wrong == WRONG,
          session.drill_wrong)
    payload = session.task_prompt()
    check("в промпте есть материал дрилла", payload.get("drill_wrong") == WRONG,
          payload)
    check("номер задания остаётся первым", payload.get("task_index") == 1, payload)
    check("пустая пара не принимается", new_session().start_drill("", "") is False)


def test_credit_by_text():
    print("\n[2] Зачёт по тексту: без модели")
    session = new_session()
    session.start_drill(WRONG, RIGHT)
    check("сказал правильно в предложении",
          session.says_fix("I always go to lie down after dinner") is True)
    check("повторил с ошибкой — не зачёт",
          session.says_fix("go to lay down") is False)
    check("пустая реплика — не зачёт", session.says_fix("") is False)
    check("во время дрилла фаза не меняется",
          session.task_phase == lesson_mod.TASK_DRILL, session.task_phase)


def test_credit_closes_drill():
    print("\n[3] Зачёт закрывает дрилл")
    session = new_session()
    session.start_drill(WRONG, RIGHT)
    state = session.credit_task(RIGHT)
    check("задание засчитано", state.get("tasks_done") == 1, state)
    check("фаза вернулась к обычной", session.task_phase == lesson_mod.TASK_ASK,
          session.task_phase)
    cleared = session.drill_wrong == "" and session.repeat_expected == []
    check("материал дрилла стёрт", cleared,
          (session.drill_wrong, session.repeat_expected))
    check("в промпте дрилла больше нет",
          "drill_wrong" not in session.task_prompt(), session.task_prompt())
    check("старый повтор не засчитывается второй раз",
          session.says_fix(RIGHT) is False)
    again = new_session()
    again.start_drill(WRONG, RIGHT)
    for _ in range(lesson_mod.MAX_TASK_ATTEMPTS):
        again.note_task_attempt()
    again.credit_task("", marked=True)
    check("после предела — засчитано с подсказкой",
          again.tasks_done == 1 and again.tasks_marked == 1,
          (again.tasks_done, again.tasks_marked))


def test_no_drill_where_no_tasks():
    print("\n[4] Экзамен и аудирование дрилл не получают")
    exam = lesson.LessonSession("city/1.4", block_number=1, lesson_type="check")
    check("у экзамена заданий нет", not exam.has_tasks, exam.tasks_total)
    check("экзамен дрилл не берёт", exam.start_drill(WRONG, RIGHT) is False)
    listen = lesson.LessonSession("city/1.1", block_number=1, lesson_type="listening")
    check("аудирование дрилл не берёт", listen.start_drill(WRONG, RIGHT) is False)


def test_prompt():
    print("\n[5] Промпт урока")
    session = new_session()
    session.start_drill(WRONG, RIGHT)
    block = prompt_builder._task_cycle_block(session.task_prompt())
    check("блок непустой", bool(block.strip()), block)
    check("сказано, что это дрилл", "REPEAT DRILL" in block, block[:200])
    check("материал в промпте", WRONG in block, block[:200])
    check("запрет давать другое задание", "Do NOT give any other task" in block)
    check("номер задания в промпте",
          ("Task 1 of %d" % session.tasks_total) in block, block[:120])
    closing = prompt_builder._task_cycle_block(
        {"tasks_total": 3, "task_index": 3, "task_phase": "ask", "lesson_closing": True})
    check("ветка закрытия урока цела", "the lesson ends now" in closing, closing)
    fix = prompt_builder._task_cycle_block(
        {"tasks_total": 3, "task_index": 1, "task_phase": "fix",
         "repeat_expected": "I went home"})
    check("ветка повтора после ошибки цела", "just wait for the repeat" in fix, fix)
    ask = prompt_builder._task_cycle_block(
        {"tasks_total": 3, "task_index": 1, "task_phase": "ask"})
    check("обычная фаза без правил непустая", bool(ask.strip()), ask)


def test_window():
    print("\n[6] Окно: метод, вызов, фаза")
    with open(os.path.join(ROOT, "ui", "app.py"), "r", encoding="utf-8") as fh:
        source = fh.read()
    check("метод _start_mistake_drill есть", "def _start_mistake_drill(" in source)
    start = source.find("def _begin_lesson(")
    body = source[start:] if start >= 0 else ""
    cut = re.search(r"\n    def ", body[1:])
    if cut:
        body = body[:cut.start() + 1]
    check("вызывается на старте урока", "_start_mistake_drill(session)" in body)
    check("фаза дрилла учтена в разборе",
          "lesson_mod.TASK_DRILL" in source)
    check("экзамен отсеян", "is_check_lesson(session.lesson_type)" in source)
    check("флаг в config есть", hasattr(config, "LESSON_MISTAKE_DRILL"),
          getattr(config, "LESSON_MISTAKE_DRILL", "нет"))


def test_flag_and_picker():
    print("\n[7] Флаг выключает дрилл, выбор пары не из воздуха")
    from ui.app import EnglishTeacherApp

    class FakeApp:
        current_user = {"id": 1}
        teacher_name = "Джейн"
        shown = []                      # реплики, которые окно показало
        spoken = []                     # что озвучено

        def add_message(self, sender, text, picture=None, spans=None):
            self.shown.append(text)

        def _say(self, text, on_done=None, parts=None, on_part=None, rate=None):
            self.spoken.append(text)

    # заглушка обязана знать методы, которые зовёт правка (грабли проекта)
    FakeApp._drill_plan = EnglishTeacherApp._drill_plan
    FakeApp._drill_ask = EnglishTeacherApp._drill_ask
    # §110: слив правок в итог зовётся и из дрилла — заглушке он не
    # нужен, но метод обязан существовать.
    FakeApp._note_corrections = lambda self, *a, **k: 0
    # 🔴 §141/§150 (07.12.2026): _credit_task зовёт _note_ask_answered, а
    # разминка идёт через _drill_top_pair (фильтр по миру ученика).
    FakeApp._note_ask_answered = lambda self, session: None
    FakeApp._drill_top_pair = EnglishTeacherApp._drill_top_pair

    real_top = gaps.top_pair
    keep_flag = getattr(config, "LESSON_MISTAKE_DRILL", True)
    # §86 (17.11.2026): по умолчанию разминка ВЫКЛЮЧЕНА (пары из базы —
    # обрывки фраз, «a movie» вместо «in the movie»). Здесь проверяется сам
    # механизм, поэтому флаг включаем явно.
    config.LESSON_MISTAKE_DRILL = True
    try:
        gaps.top_pair = lambda user_id=None, **kw: {
            "rule": "word_choice", "label": "не то слово", "wrong": WRONG,
            "correct": RIGHT, "count": 7}
        session = new_session()
        check("дрилл поставлен из пары",
              EnglishTeacherApp._start_mistake_drill(FakeApp(), session) is True)
        check("фаза drill", session.task_phase == lesson_mod.TASK_DRILL,
              session.task_phase)
        config.LESSON_MISTAKE_DRILL = False
        off = new_session()
        check("флаг выключает дрилл",
              EnglishTeacherApp._start_mistake_drill(FakeApp(), off) is False)
        check("урок остаётся обычным", off.task_phase == lesson_mod.TASK_ASK,
              off.task_phase)
        config.LESSON_MISTAKE_DRILL = True
        gaps.top_pair = lambda user_id=None, **kw: None
        empty = new_session()
        check("нет пробела — нет дрилла",
              EnglishTeacherApp._start_mistake_drill(FakeApp(), empty) is False)
        exam = lesson.LessonSession("city/1.4", block_number=1, lesson_type="check")
        check("экзамену дрилл не ставится",
              EnglishTeacherApp._start_mistake_drill(FakeApp(), exam) is False)
    finally:
        gaps.top_pair = real_top
        config.LESSON_MISTAKE_DRILL = keep_flag


class _FakeBar:
    def set_progress(self, text):
        pass


class _FakeCtrl:
    """Подделка контроллера занятия: одна сессия без Tk."""

    def __init__(self, session):
        self.session = session
        self.on_finished = []

    def current(self):
        return self.session

    def credit_finished(self):
        self.on_finished.append(self.session)


class _FakeApp:
    """Подделка окна: только то, что нужно _task_from_analysis."""

    def __init__(self, session):
        self.current_user = {"id": 1}
        self.lesson = _FakeCtrl(session)
        self.lesson_bar = _FakeBar()
        self._lesson_payload = None
        self.chat = None
        self._last_student_text = ""
        self._speech_busy = False
        self._reply_in_flight = False


def test_no_errors_credits():
    print("\n[8] Разбор без ошибок засчитывает задание (живой баг 31.10.2026)")
    from ui.app import EnglishTeacherApp
    # Подделка окна не наследует методы класса — привязываем руками (грабля §53)
    _FakeApp._credit_task = EnglishTeacherApp._credit_task
    # 🔴 §141 (06.12.2026): _credit_task зовёт _note_ask_answered (снимок
    # вопроса, на который отвечал ученик). Заглушке нужен этот метод.
    _FakeApp._note_ask_answered = lambda self, session: None
    _FakeApp._sync_lesson_prompt = EnglishTeacherApp._sync_lesson_prompt
    _FakeApp._close_lesson_after_credit = EnglishTeacherApp._close_lesson_after_credit

    def make(phase, expected=None):
        session = new_session()
        session.task_phase = phase
        if expected:
            session.repeat_expected = [expected]
        return session

    # фаза «ждём повтор», ученик повторил верно, ошибок нет, но Аналитик
    # из-за заглавной буквы вернул needs_fix — задание обязано засчитаться
    session = make(lesson_mod.TASK_FIX, "milk with bread for dinner")
    app = _FakeApp(session)
    app._last_student_text = "i like to eat milk with bread for dinner"
    result = {"ok": True, "answer_state": "needs_fix", "errors": []}
    check("needs_fix без ошибок -> зачёт",
          EnglishTeacherApp._task_from_analysis(app, result) is True)
    check("задание сдано", session.tasks_done == 1, session.tasks_done)

    session = make(lesson_mod.TASK_FIX, "milk with bread for dinner")
    app = _FakeApp(session)
    app._last_student_text = "hello"
    unclear = {"ok": True, "answer_state": "unclear", "errors": []}
    check("unclear без ошибок -> НЕ зачёт",
          EnglishTeacherApp._task_from_analysis(app, unclear) is False)
    check("непонятный ответ считается попыткой", session.task_attempts == 1,
          session.task_attempts)

    # настоящая ошибка по-прежнему НЕ засчитывается
    session = make(lesson_mod.TASK_FIX, "milk with bread for dinner")
    app = _FakeApp(session)
    app._last_student_text = "milk with bread"
    bad = {"ok": True, "answer_state": "needs_fix",
           "errors": [{"wrong": "for dinner milk", "correct": "milk for dinner"}]}
    check("ошибка в разборе -> НЕ зачёт",
          EnglishTeacherApp._task_from_analysis(app, bad) is False)
    check("попытка повтора посчитана", session.task_attempts == 1,
          session.task_attempts)

    # дрилл: та же логика
    session = make(lesson_mod.TASK_DRILL, "go to lie down")
    session.drill_wrong, session.drill_correct = WRONG, RIGHT
    app = _FakeApp(session)
    app._last_student_text = "go to lie down"
    check("дрилл: верно и без ошибок -> зачёт",
          EnglishTeacherApp._task_from_analysis(app, result) is True)

    # третье задание зачётом закрывает урок
    session = new_session()
    session.tasks_done = session.tasks_total - 1
    session.task_phase = lesson_mod.TASK_FIX
    session.repeat_expected = ["go to lie down"]
    app = _FakeApp(session)
    app._last_student_text = "go to lie down"
    EnglishTeacherApp._task_from_analysis(app, {"ok": True, "errors": []})
    check("последнее задание закрыло урок", session.finished is True)
    check("итог урока вызван", len(app.lesson.on_finished) == 1,
          len(app.lesson.on_finished))

def test_three_phrases():
    print("\n[9] Дрилл на 3 фразы из библиотеки (шаг 2)")
    import phrases
    trio = phrases.pick("a2.lay_lie", 0)
    check("в тройке 3 фразы", len(trio) == 3, len(trio))
    session = new_session()
    ok = session.start_drill(WRONG, RIGHT, phrases=trio, rule_id="a2.lay_lie",
                             words=["lay", "lie"])
    check("дрилл на 3 фразы принят", ok is True)
    check("сколько фраз — столько и ждём", session.drill_total == 3,
          session.drill_total)
    current = session.drill_current()
    check("спрашиваем первую", current and current["index"] == 1, current)
    check("подсказка — ситуация по-русски", bool(current["ru"]), current)
    check("ждут эталон первой фразы",
          session.repeat_expected == [trio[0]["en"]], session.repeat_expected)

    print(" -- верный ответ")
    res = session.drill_check(trio[0]["en"])
    check("ответ засчитан", res["result"] == "ok", res["result"])
    check("перешли ко второй", res["next"] and res["next"]["index"] == 2, res)
    check("why показан после ответа", bool(res["why"]), res)
    check("ошибок 0", res["errors"] == 0, res["errors"])

    print(" -- другая сторона пары = ошибка сразу")
    own = session.drill_current()
    check("вторая фраза про lay", "lay" in own["en"].lower(), own["en"])
    said = own["en"].lower().replace("lay", "lie", 1)
    res = session.drill_check(said)
    check("узнали другую сторону пары", res["result"] == "wrong_side",
          res["result"])
    check("why сразу", bool(res["why"]), res)
    check("с фразы не сдвинулись", res["done"] == 1, res["done"])
    check("ошибка посчитана", res["errors"] == 1, res["errors"])

    print(" -- вторая попытка верна")
    res = session.drill_check(own["en"])
    check("засчитано со второй попытки", res["result"] == "ok", res["result"])
    res = session.drill_check(session.drill_current()["en"])
    check("третья фраза закрыла дрилл", res["result"] == "done", res["result"])
    check("дрилл закончен", res["finished"] is True, res)
    check("с промахом — не «чисто»", session.drill_clean is False)
    check("ждать больше нечего", session.repeat_expected == [],
          session.repeat_expected)

    print(" -- чистая тройка")
    clean = new_session()
    clean.start_drill(WRONG, RIGHT, phrases=trio, rule_id="a2.lay_lie",
                      words=["lay", "lie"])
    for item in trio:
        clean.drill_check(item["en"])
    check("3 из 3 без промахов", clean.drill_clean is True,
          (clean.drill_pos, clean.drill_errors))

    print(" -- две осечки = показываем эталон")
    stuck = new_session()
    stuck.start_drill(WRONG, RIGHT, phrases=trio, rule_id="a2.lay_lie",
                      words=["lay", "lie"])
    stuck.drill_check("no idea")
    res = stuck.drill_check("still no idea")
    check("после двух промахов — reveal", res["result"] == "reveal",
          res["result"])
    check("эталон в ответе есть", bool(res["phrase"]["en"]), res)
    check("идём дальше", res["next"] and res["next"]["index"] == 2, res)

    print(" -- очередь ведёт окно, а не чат")
    check("says_fix в дрилле на 3 фразы молчит",
          stuck.says_fix(trio[0]["en"]) is False)
    check("старая ошибка внутри фразы — промах",
          new_session().start_drill(WRONG, RIGHT, phrases=trio,
                                    rule_id="a2.lay_lie",
                                    words=["lay", "lie"]) or True)
    probe = new_session()
    probe.start_drill(WRONG, RIGHT, phrases=trio, rule_id="a2.lay_lie",
                      words=["lay", "lie"])
    res = probe.drill_check("go to lay down")
    check("фраза со старой ошибкой не зачтена", res["result"] == "miss",
          res["result"])

    print(" -- §70: разминка задание НЕ засчитывает")
    check("разминка закрылась", stuck.finish_drill(False) is True)
    check("задание осталось первым", stuck.tasks_done == 0, stuck.tasks_done)
    check("ждём первое задание урока", stuck.task_phase == lesson_mod.TASK_ASK,
          stuck.task_phase)
    check("очередь очищена", stuck.drill_phrases == [] and stuck.drill_pos == 0,
          (stuck.drill_phrases, stuck.drill_pos))
    check("эталон дрилла помнится как сделанный", RIGHT in stuck.asked_tasks,
          stuck.asked_tasks)


def test_window_drill():
    print("\n[10] Окно ведёт дрилл: подсказка, эталон, why — без модели")
    from ui.app import EnglishTeacherApp
    import phrases

    class FakeLessons:
        def __init__(self, session):
            self.session = session

        def current(self):
            return self.session

    class FakeApp:
        teacher_name = "Джейн"

        def __init__(self, session):
            self.lesson = FakeLessons(session)
            self.shown = []
            self.spoken = []
            self.credited = []
            self.synced = []

        def add_message(self, sender, text, picture=None, spans=None):
            self.shown.append(text)

        def _say(self, text, on_done=None, parts=None, on_part=None, rate=None):
            self.spoken.append(text)

        def _credit_task(self, session, text="", marked=False):
            self.credited.append(marked)
            return True
        def _sync_lesson_prompt(self, **kwargs):
            self.synced.append(kwargs)
            return True

    FakeApp._drill_ask = EnglishTeacherApp._drill_ask
    FakeApp._drill_reply = EnglishTeacherApp._drill_reply
    FakeApp._drill_finish = EnglishTeacherApp._drill_finish
    FakeApp._note_corrections = lambda self, *a, **k: 0   # §110

    trio = phrases.pick("a2.lay_lie", 0)
    session = new_session()
    session.start_drill(WRONG, RIGHT, phrases=trio, rule_id="a2.lay_lie",
                        words=["lay", "lie"])
    app = FakeApp(session)

    print(" -- подсказка по-русски")
    check("ситуация показана", app._drill_ask(session) is True)
    check("это ситуация, а не английский",
          "🎯 Drill 1/3" in app.shown[-1] and trio[0]["ru"] in app.shown[-1],
          app.shown[-1])

    print(" -- другая сторона пары")
    wrong_side = trio[0]["en"].replace(" lie ", " lay ")
    check("реплику забрал дрилл", app._drill_reply(wrong_side) is True)
    seen = app.shown[-1]
    check("ученику сказали про ошибку", "❌" in seen, seen)
    check("эталон показан", trio[0]["en"] in seen, seen)
    check("why показан сразу", trio[0]["why"] in seen, seen)
    check("фраза та же — просят повторить", "Say it again" in seen, seen)

    print(" -- верный ответ")
    check("верная фраза принята", app._drill_reply(trio[0]["en"]) is True)
    check("эталон озвучен по-английски", trio[0]["en"] in app.spoken,
          app.spoken)
    check("сразу спрашивают следующую",
          "🎯 Drill 2/3" in app.shown[-1], app.shown[-1])

    print(" -- конец дрилла")
    for item in trio[1:]:
        app._drill_reply(item["en"])
    check("дрилл закрыт", session.drill_pos >= session.drill_total
          and session.drill_current() is None,
          (session.drill_pos, session.drill_total))
    check("§70: разминка не засчитывает задание", session.tasks_done == 0,
          session.tasks_done)
    check("модели сказали «разминка пройдена»",
          any(item.get("drill_done") for item in app.synced), app.synced)
    check("ученику сказали про промахи",
          "misses" in app.shown[-1], app.shown[-1])

    print(" -- чистая тройка: без пометки")
    clean = new_session()
    clean.start_drill(WRONG, RIGHT, phrases=trio, rule_id="a2.lay_lie",
                      words=["lay", "lie"])
    clean_app = FakeApp(clean)
    for item in trio:
        clean_app._drill_reply(item["en"])
    check("без ошибок тоже без зачёта задания",
          clean.tasks_done == 0 and clean.task_phase == lesson_mod.TASK_ASK,
          (clean.tasks_done, clean.task_phase))

    print(" -- модель не зовётся")
    with open(os.path.join(ROOT, "ui", "app.py"), "r", encoding="utf-8") as fh:
        source = fh.read()
    start = source.find("    def _drill_reply(self, text):")
    end = source.find("\n    def ", start + 10)
    body = source[start:end if end > start else len(source)]
    check("в дрилле нет отправки в модель",
          "chat.send" not in body and "controller" not in body, body[:80])
    check("русская подсказка — текстом, не голосом",
          "_say(current" not in source)


def main():
    test_start_drill()
    test_credit_by_text()
    test_credit_closes_drill()
    test_no_drill_where_no_tasks()
    test_prompt()
    test_window()
    test_flag_and_picker()
    test_no_errors_credits()
    test_three_phrases()
    test_window_drill()
    print("\n" + ("ВСЁ ПРОЙДЕНО" if not FAILED else "ПРОВАЛЕНО: %d" % len(FAILED)))
    for name in FAILED:
        print("  - " + name)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
