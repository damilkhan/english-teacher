# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_WORDS_LESSON.PY - уроки слов в приложении (04.12.2026)
# =========================================================
#   python tests\test_words_lesson.py
#
# Этап 1 «учу» — слово ВИДНО, обучение: порога нет, в пробелы не пишем.
# Этап 2 «помню» — слово СКРЫТО, как петля: порог, не сдал -> урок не зачтён.
#
# Без микрофона: ответ подаём текстом. Живые данные не трогаем.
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

import customtkinter as ctk                                   # noqa: E402
import config                                                # noqa: E402
config.STT_SAVE_AUDIO = False
import theme                                                 # noqa: E402
import lesson as lesson_mod                                  # noqa: E402
import loop_progress                                         # noqa: E402
import stats_store                                           # noqa: E402
import profile_store                                         # noqa: E402
import word_drill                                            # noqa: E402
import progress_map as pm_mod                                # noqa: E402

from ui.app import EnglishTeacherApp                          # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


class FakeLesson(object):
    def __init__(self, session):
        self.session = session

    def current(self):
        return self.session

    @property
    def is_active(self):
        return bool(self.session and self.session.is_active)

    def credit_finished(self):
        return True


class FakeStore(object):
    """Заглушки: профиль и база НЕ трогаются."""

    def __init__(self):
        self.completed = []
        self.recorded = []
        self.rounds = 0

    def record_lesson_completed(self, lesson_id, user_id=None):
        self.completed.append(lesson_id)
        return True

    def record_analysis(self, analysis, user_text, jane_response="",
                        user_id=None, count_session=True):
        self.recorded.append(user_text)
        return []

    def bump_vocab_rounds(self, user_id=None):
        self.rounds += 1
        return self.rounds


def build():
    root = ctk.CTk()
    root.withdraw()
    app = object.__new__(EnglishTeacherApp)
    app.window = root
    app.current_theme = "dark"
    app.palette = theme.palette("dark")
    app.current_user = {"id": None, "teacher_name": "Verbot"}
    for name in ("_start_words_lesson", "_words_ask", "_words_result",
                 "_after_words_credit", "_current_phrase", "_translate_reply",
                 "_translate_pass", "_translate_miss", "_translate_verdict",
                 "_translate_record", "_loop_form_miss", "_note_pain_point",
                 "_loop_pain_win", "_note_corrections"):
        setattr(app, name,
                types.MethodType(getattr(EnglishTeacherApp, name), app))
    app.messages = []
    app.said = []
    app.credited = []
    app.closed = []
    app._lesson_failed = False
    app.word_pass = 0
    app.add_message = lambda sender, text, **k: app.messages.append(str(text))
    app._say = lambda t: app.said.append(str(t))
    app._say_after_current = app._say
    app._offer_alts = lambda want: None
    app._end_lesson = lambda: app.closed.append("end")
    app._refresh_side_views = lambda: None
    app._lesson_state = lambda s: None
    app.lesson_bar = types.SimpleNamespace(set_progress=lambda x: None)
    app._active_profile = lambda: {"id": None}
    app.progress_map = pm_mod.ProgressMap()
    app._note_corrections = lambda **k: None

    def credit(session, text="", marked=False):
        app.credited.append((marked, text))
        session.credit_task(text, marked=marked)
        return True

    app._credit_task = credit
    app._close_lesson_after_credit = lambda: app.closed.append("closed")

    app.store = FakeStore()
    profile_store.record_lesson_completed = app.store.record_lesson_completed
    profile_store.record_analysis = app.store.record_analysis
    profile_store.bump_vocab_rounds = app.store.bump_vocab_rounds
    stats_store.drill_ok = lambda *a, **k: {}
    stats_store.drill_fail = lambda *a, **k: {}
    return app, root


def start(app, kind):
    session = lesson_mod.LessonSession("city/1.4", lesson_type=kind,
                                       title="Words", code="1.4",
                                       point_id="city/point_1")
    session.tasks_total = 1
    app.lesson = FakeLesson(session)
    ok = app._start_words_lesson(session)
    return session, ok


def answer_all(app, session, right=True, limit=200):
    guard = 0
    while session.is_active and guard < limit:
        guard += 1
        item = session.word_current()
        if item is None:
            break
        text = ((item.get("context") or item["en"]) if right
                else "i like tea very much")
        session.register_reply()      # в живом уроке это делает приложение
        if not app._translate_reply(text):
            break
    return guard


def test_stage_one(root):
    print("\n[1] Этап 1 «учу»: слово видно, порога нет")
    app, root = build()
    session, ok = start(app, lesson_mod.WORDS)
    check("урок запустился", ok is True, ok)
    check("порог НЕ ставится", app.word_pass == 0, app.word_pass)
    check("слово ВИДНО в сообщении",
          any("· meet" in m for m in app.messages), app.messages[:2])
    check("фраза дана с пропуском",
          any("___" in m for m in app.messages), app.messages[:2])
    answer_all(app, session, right=True)
    check("спрошены все слова",
          session.tasks_done == session.tasks_total == 20,
          (session.tasks_done, session.tasks_total))
    check("урок закрыт", "closed" in app.closed, app.closed)
    check("этап 1 НЕ помечен провалом", app._lesson_failed is False,
          app._lesson_failed)
    check("сказано, что баллов нет",
          any("баллов не ставлю" in m for m in app.messages), app.messages[-2:])
    check("счётчик заходов сдвинут", app.store.rounds == 1, app.store.rounds)
    root.destroy()


def test_stage_two_pass(root):
    print("\n[2] Этап 2 «помню»: слово скрыто, порог 80")
    app, root = build()
    session, ok = start(app, lesson_mod.WORDS_CHECK)
    check("урок запустился", ok is True, ok)
    check("порог 80 объявлен", app.word_pass == 80, app.word_pass)
    check("слова НЕ видно", not any("· meet" in m for m in app.messages),
          app.messages[:2])
    check("русское слово видно", any("встречаться" in m for m in app.messages),
          app.messages[:2])
    answer_all(app, session, right=True)
    check("10 из 20 не хватило бы — тут все верные",
          session.word_correct >= 16, session.word_correct)
    check("сказано, что сдано",
          any("Слова сданы" in m for m in app.messages), app.messages[-2:])
    check("урок НЕ помечен провалом", app._lesson_failed is False,
          app._lesson_failed)
    root.destroy()


def test_stage_two_fail(root):
    print("\n[3] Этап 2 не сдан: урок НЕ зачтён, «Далее» не появится")
    app, root = build()
    session, ok = start(app, lesson_mod.WORDS_CHECK)
    # все промахи: каждый пункт засчитается с пометкой после MAX попыток
    answer_all(app, session, right=False)
    check("верных меньше порога", session.word_correct < 16,
          session.word_correct)
    check("сказано, что НЕ сдано",
          any("Слова не сданы" in m for m in app.messages), app.messages[-2:])
    check("урок помечен провалом", app._lesson_failed is True, app._lesson_failed)
    root.destroy()


def test_learning_no_mistakes(root):
    print("\n[4] Обучение не пишет промахи в базу")
    app, root = build()
    session, ok = start(app, lesson_mod.WORDS)
    item = session.word_current()
    # три промаха -> эталон показан, задание засчитано с пометкой
    for _ in range(lesson_mod.MAX_TASK_ATTEMPTS):
        if session.word_current() is None:
            break
        session.register_reply()
        app._translate_reply("i like tea very much")
    check("в пробелы НЕ записано (этап 1)",
          not any("i like tea very much" in str(x) for x in app.store.recorded),
          app.store.recorded[:3])
    root.destroy()


def test_no_words(root):
    print("\n[5] У блока нет слов — урок НЕ начинается вовсе (правило 06.12.2026)")

    # Живой сбой 05.12.2026: бот писал «словарь ещё не написан, урок пропустил»,
    # а полоса урока висела «Урок 2.5 · Задание 1/5». Решение ученика:
    # урок, который провести нечем, НЕ объявляем и НЕ начинаем.
    # Поэтому _start_words_lesson для пустого блока просто отказывается
    # (False), а решение принимает start_lesson ДО создания сессии.
    app, root = build()
    # Блок берём ТОТ, У КОТОРОГО СЛОВАРЯ НЕТ. Раньше здесь стоял
    # point_9 Пустыни — но 06.12.2026 словарь всей Пустыни написан, и урок
    # законно начался (тест устарел, код прав). Сейчас без словаря —
    # Речная долина (river).
    session = lesson_mod.LessonSession("river/1.6", lesson_type=lesson_mod.WORDS,
                                       title="Words: Learn", code="1.6",
                                       point_id="river/point_1")
    app.lesson = FakeLesson(session)
    ok = app._start_words_lesson(session)
    check("урок НЕ пошёл в модель (вернул False)", ok is False, ok)
    check("в чат ничего не писали", not app.messages, app.messages[-2:])
    check("урок не засчитан молча", not app.store.completed,
          app.store.completed)
    root.destroy()


def test_close_window():
    print("\n[6] Закрытие окна не виснет (живой баг 04–05.12.2026)")
    app = types.SimpleNamespace()
    stops = []
    app.monitor = types.SimpleNamespace(stop=lambda: stops.append("monitor"))
    app.dispatcher = types.SimpleNamespace(stop=lambda: stops.append("disp"))
    app.glossary_controller = types.SimpleNamespace(stop=lambda: stops.append("gloss"))
    app.recorder = types.SimpleNamespace(is_recording=False, stop=lambda: None)
    app.character = None
    app.window = types.SimpleNamespace(
        destroy=lambda: stops.append("destroy"),
        withdraw=lambda: stops.append("withdraw"))
    app.vocab_panel = types.SimpleNamespace(
        destroy=lambda: stops.append("panel_destroy"))
    exited = {}
    real_exit = os._exit
    os._exit = lambda code: exited.setdefault("code", code)
    try:
        EnglishTeacherApp.on_closing(app)
        ok, err = True, ""
    except Exception as exc:
        ok, err = False, "%s: %s" % (type(exc).__name__, exc)
    finally:
        os._exit = real_exit
    check("on_closing отработал без исключения", ok, err)
    check("окно спрятано ПЕРВЫМ (не «висит» на экране)",
          stops[:1] == ["withdraw"], stops)
    check("панель слов уничтожена", "panel_destroy" in stops, stops)
    check("окно уничтожено", "destroy" in stops, stops)
    check("жёсткий выход (не остаёмся в памяти)",
          exited.get("code") == 0, exited)


def test_panel_is_embedded():
    print("\n[7] «Слова» — ВКЛАДКА, а не модальное окно")
    src = open(os.path.join(ROOT, "ui", "panels", "vocab_panel.py"),
               encoding="utf-8").read()
    check("панель — CTkFrame, а не Toplevel",
          "class VocabPanel(ctk.CTkFrame)" in src,
          src[src.find("class VocabPanel"):][:80])
    check("grab_set( НЕ вызывается нигде",
          "grab_set(" not in src, "нашлось")
    check("нет оконного заголовка", "self.title(" not in src)
    check("нет привязки к крестику окна",
          "WM_DELETE_WINDOW" not in src)
    app_src = open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8").read()
    check("вкладка «Слова» добавлена",
          'self.tabs.add("Слова")' in app_src)
    check("панель строится внутри вкладки",
          "VocabPanel(\n                self.vocab_tab" in app_src or
          "self.vocab_tab, self.palette, self.vocab" in app_src)
    check("после захода возвращаемся в чат",
          'self.tabs.set("Чат")' in app_src)


def main():
    print("=" * 62)
    print("ТЕСТ: уроки слов в приложении (этап «учу» и «помню»)")
    print("=" * 62)
    root = ctk.CTk()
    root.withdraw()
    root.destroy()
    test_stage_one(root)
    test_stage_two_pass(root)
    test_stage_two_fail(root)
    test_learning_no_mistakes(root)
    test_no_words(root)
    test_close_window()
    test_panel_is_embedded()
    print("\n" + "=" * 62)
    if FAILED:
        print("\u274c ПРОВАЛЕНО: %d" % len(FAILED))
        for name in FAILED:
            print("   - " + name)
        return 1
    print("\u2705 ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
