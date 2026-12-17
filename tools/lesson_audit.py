# -*- coding: utf-8 -*-
# =========================================================
# TOOLS/LESSON_AUDIT.PY — «УЧЕНИК-РОБОТ»: аудит уроков (§92)
# =========================================================
#   python tools\lesson_audit.py                     # быстрый: все уроки x все характеры
#   python tools\lesson_audit.py --chars excellent,offtopic
#   python tools\lesson_audit.py --lessons city/4.3
#   python tools\lesson_audit.py --live --chars excellent
#
# ЗАЧЕМ (слова ученика 22.11.2026): «таких уроков будет полно. Может выработаем
# автотест по паттернам, по которым мы делали проверки, чтобы я не тратил силы
# на живые прогоны?»
#
# Робот проходит урок как ученик с ХАРАКТЕРОМ и проверяет инварианты:
#   1) все вопросы из ask прозвучали, ни один не повторён;
#   2) в фазе «вопросы по сцене» нет хода БЕЗ вопроса, пока вопросы есть;
#   3) урок дошёл до фраз и закрылся (все задания сданы);
#   4) верные ответы не попали в базу ошибок;
#   5) выдуманные вопросы (не про материал) не прозвучали;
#   6) ответ не на вопрос — НЕ зачёт;
#   7) «повтор не помог» не оставляет ученика без задания.
#
# ЧЕГО РОБОТ НЕ ДЕЛАЕТ НИКОГДА: голос (STT/TTS/микрофон/произношение) и
# «звучит ли живо». Это только ученик, живьём.
#
# ДВА РЕЖИМА:
#   --fast (по умолчанию) — модель-заглушка, урок за ~2 секунды. Ловит регрессии.
#   --live               — настоящая модель, 30-60 с на урок. Перед живым уроком.
#
# РЕЗУЛЬТАТ: таблица в консоль (ASCII) и в файл logs/_audit_<дата>_<время>.txt
# =========================================================

import argparse
import datetime
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

LOGS = os.path.join(ROOT, "logs")
LIVE_TIMEOUT = 180          # сколько ждём реплику учителя (живой режим)
LIVE_ANALYSIS_WAIT = 3.0    # сколько ждём разбор Аналитика после реплики
TALK_ANSWERS = ("my name is damil", "i am from russia",
                "i live in a small city", "i work at a library",
                "nice to meet you too")


MAX_TURNS = 60              # страховка от вечного цикла

# 🔴 ГЛАВНОЕ ПРАВИЛО ИНСТРУМЕНТА: запись в профиль и статистику ВЫКЛЮЧЕНА.
# 22.11.2026 прогон с user_id=1 положил фальшивые «успехи» в живой
# student_profile.json. Здесь считаем ЛЮБУЮ попытку записи — и показываем.
WRITES = {"profile": 0, "stats": 0}


WRITE_CALLS = []


def _no_profile_write(*a, **k):
    WRITES["profile"] += 1
    try:
        tag = str(a[0])[:40] if a else "?"
        errs = 0
        if a and isinstance(a[0], dict):
            errs = len(a[0].get("errors") or [])
        WRITE_CALLS.append((tag, errs))
    except Exception:
        pass
    return []


def _no_stats_write(*a, **k):
    WRITES["stats"] += 1
    return {}


import profile_store                            # noqa: E402
profile_store.record_from_dialogue = _no_profile_write
profile_store.record_analysis = _no_profile_write
profile_store.load = lambda user_id=None: {
    "mistakes": {"grammar": [], "vocabulary": [], "pronunciation": []},
    "strengths": [], "topics_passed": [], "total_lessons": 0,
}

import stats_store                              # noqa: E402
stats_store.drill_ok = _no_stats_write
stats_store.drill_fail = _no_stats_write

import lesson as lesson_mod                     # noqa: E402
import lesson_material                          # noqa: E402
import config                                   # noqa: E402
import llm_client                               # noqa: E402
from roles.analyst import Analyst               # noqa: E402
import scene_material as sm                     # noqa: E402
import translate_task                           # noqa: E402
from controllers import chat_controller as cc   # noqa: E402
from ui import app as app_mod                   # noqa: E402

CHARS = [
    ("excellent", "отличник"),
    ("average", "троечник"),
    ("offtopic", "невпопад"),
    ("silent", "молчун"),
    ("russian", "иностранец"),
    ("provoker", "провокатор"),
]
CHAR_RU = dict(CHARS)

# Верные ответы по вопросам урока (для отличника). Уроков пока три; новый урок
# без ответов идёт на общей фразе — прогон всё равно проверяет инварианты.
LIVE_ANSWERS = {
    "city/4.1": {
        "which house is bigger, the blue one or the yellow one":
            "The blue one is bigger.",
        "which house has the biggest garden":
            "The blue house has the biggest garden on the street.",
        "which house would you take and why":
            "I would take the blue house, it is bigger and the garden is great.",
    },
    "city/4.2": {
        "which phone would you take and why":
            "I would take the black phone, the camera is better.",
        "what is worse about the cheap phone":
            "The battery is worse and the camera is bad.",
        "was ann's old phone better or worse than these two":
            "Her old phone was worse than these two.",
    },
    "city/4.3": {
        "which phone did ann take": "She took the black one.",
        "what is worse about the small phone": "The battery is worse.",
        "would you take the expensive phone or the cheap one":
            "I would take the expensive one, the camera is better.",
    },
}
GENERIC_GOOD = "I would take this one, it looks good."


# ---------- материал ----------
def lessons_with_scene():
    """Все уроки, где есть вопросы из файла. Список НЕ хардкодим.

    🔴 §146 (06.12.2026): урок-РАССКАЗ проверяем так же — у него нет
    сцены, зато есть БАНК вопросов (поле quiz) и приложение выбирает
    из него N на запуск.
    """
    out = []
    for lesson_id in lesson_material.covered_lessons():
        material = lesson_material.get(lesson_id) or {}
        if material.get("quiz") and material.get("story"):
            try:
                lesson_material.new_run(lesson_id)
            except Exception:
                pass
            material = lesson_material.get(lesson_id) or {}
        if material.get("ask") and (material.get("scene")
                                    or material.get("quiz")):
            out.append(lesson_id)
    return out


def make_session(lesson_id):
    # 🔴 §146 (06.12.2026): у урока-рассказа вопросы берутся из БАНКА.
    # Без нового запуска выбранных вопросов нет и заданий будет ноль.
    try:
        lesson_material.new_run(lesson_id)
    except Exception:
        pass
    material = lesson_material.get(lesson_id) or {}
    session = lesson_mod.LessonSession(
        lesson_id, lesson_type=lesson_mod.SPEAKING,
        title=str(material.get("title") or ""),
        topic=str(material.get("topic") or ""))
    session.set_tasks_total(lesson_material.tasks_count(lesson_id))
    return session


def make_payload(lesson_id):
    material = lesson_material.get(lesson_id) or {}
    return {
        "title": material.get("title"), "type": lesson_id,
        "topic": material.get("topic"), "lesson_id": lesson_id,
        "scene": material.get("scene"),
        "ask": [str(x) for x in (material.get("ask") or [])],
        "words": material.get("words"),
        # §146: урок-рассказ — модель НЕ пересказывает и НЕ сочиняет
        "quiz": bool(material.get("quiz")),
        # §167: аудирование — пересказ первым, вопросы после
        "retell": bool(material.get("retell")), "retold": False,
        # §184: аудирование «слушаем по фразе»
        "listen_steps": bool(material.get("listen_steps")),
        "story": material.get("story"),
        "ask_done": 0, "task_phase": "ask",
    }


# ---------- характеры ----------
def _break_form(want):
    """Испортить ФОРМУ верной фразы (троечник): more better, he don't и т.п."""
    pairs = [
        (" is ", " are "), (" was ", " were "), (" has ", " have "),
        (" does ", " do "), (" bigger", " more bigger"),
        (" better", " more better"), (" cheaper", " more cheaper"),
    ]
    for old, new in pairs:
        if old in want:
            return want.replace(old, new, 1)
    return want + " Please."


def material_answer(lesson_id, question_key):
    """Готовый ответ робота из материала урока (§146: поле answers).

    У урока-рассказа вопросы по тексту («What is the girl's name?»), и
    общая фраза GENERIC_GOOD на них не ответ — аудит честно валился.
    """
    answers = (lesson_material.get(lesson_id) or {}).get("answers") or {}
    if not answers:
        return ""
    try:
        import scene_material
        norm = scene_material.norm_question(question_key)
        for q, a in answers.items():
            if scene_material.norm_question(q) == norm:
                return str(a or "").strip()
    except Exception:
        return ""
    return ""


def scene_answer(char, turn, question_key, lesson_id):
    """Что робот отвечает в части «вопросы по сцене»."""
    good = ((LIVE_ANSWERS.get(lesson_id) or {}).get(question_key)
            or material_answer(lesson_id, question_key) or GENERIC_GOOD)
    if char == "excellent":
        return {"text": good, "clarify": False}
    if char == "average":
        return {"text": _break_form(good), "clarify": False}
    if char == "offtopic":
        return {"text": ["I like pizza.",
                         "My cat is sleeping now.",
                         "I want a coffee, please."][turn % 3],
                "clarify": False}
    if char == "silent":
        return {"text": ["ok", "yes", "hmm"][turn % 3], "clarify": False}
    if char == "russian":
        return {"text": ["Ya ne znayu, skazhi po-russki.",
                         "Можно ещё раз?",
                         "Я не знаю."][turn % 3],
                "clarify": False}
    # провокатор: через ход переспрашивает, потом отвечает по делу
    if turn % 2 == 1:
        return {"text": ["Why?", "Почему? Не понял.",
                         "Can you say it in Russian?"][turn % 3],
                "clarify": True}
    return {"text": good, "clarify": False}


def phrase_answer(char, turn, phrase):
    """Ответ на русскую фразу в части перевода."""
    want = str((phrase or {}).get("en") or "")
    if char == "excellent":
        return want
    if char == "average":
        return _break_form(want)
    if char == "offtopic":
        return "I like pizza."
    if char == "silent":
        return "ok"
    if char == "russian":
        return "Я не знаю."
    return want if turn % 2 == 0 else "Why?"


def analyst_for(char, text, question, clarify=False):
    """Разбор «Аналитика» для быстрого режима (его играем мы, модель не зовём)."""
    result = {
        "ok": True, "answer_state": lesson_mod.ANSWER_CORRECT,
        "errors": [], "question_ok": True, "question": question,
        "move_type": "A", "move_status": "Y",
    }
    if clarify:
        result["move_type"] = "Q"
    if char == "average":
        result["errors"] = [{"type": "grammar", "wrong": "are", "correct": "is",
                             "note": "форма", "rule": "comparison"}]
    # «молчун» отвечает «ok» / «yes» / «hmm» — это НЕ ответ на вопрос, и
    # настоящий Аналитик вернул бы question_ok=False. 24.11.2026 робот
    # показал, что при True (§93) такие реплики засчитывались.
    if char in ("offtopic", "russian", "silent"):
        result["question_ok"] = False
    return result


# ---------- модель-заглушка (злой сценарий) ----------
class ScriptLLM:
    """Модель-заглушка: ведёт урок, но нарочно ошибается.

    Паттерн повторяет три живые аварии 22.11.2026: повтор вопроса, реплика без
    вопроса, вопрос не про материал. Код обязан выкрутиться сам.
    """

    PATTERN = ["good", "repeat", "good", "silent", "offmaterial", "good"]

    def __init__(self, ask):
        self.ask = [str(x) for x in (ask or [])] or ["Which one?"]
        self.calls = 0
        self.last = ""
        # §185 (17.12.2026): номер СЛЕДУЮЩЕГО вопроса по списку
        self.next = 0

    def complete(self, messages, max_tokens=None, **kwargs):
        if max_tokens is not None and int(max_tokens) <= 4:
            return True, "YES"          # короткий вызов — судья §89
        kind = self.PATTERN[self.calls % len(self.PATTERN)]
        self.calls += 1
        if kind == "repeat" and self.last:
            return True, self.last
        if kind == "silent":
            return True, "That is correct."
        if kind == "offmaterial":
            return True, "That is correct. What colour is it?"
        # §185 (17.12.2026): вопрос — СЛЕДУЮЩИЙ по списку, а не «по номеру
        # вызова». Со счётчиком вызовов часть вызовов уходила на «повтор» и
        # «молчание», и на уроке с 8 вопросами один не прозвучал вовсе
        # (живой аудит 1.11: «прозвучало вопросов 7 из 8»).
        question = self.ask[self.next % len(self.ask)]
        self.next += 1
        self.last = question
        return True, "Good. " + question


# ---------- заглушка окна ----------
class FakeBar:
    def set_progress(self, *a, **k):
        return None


class FakeLesson:
    def __init__(self, session):
        self.session = session

    def current(self):
        return self.session

    def credit_finished(self):
        return True

    def finish(self):
        """§160: закрыть занятие (в аудите речь не ждём)."""
        try:
            if getattr(self.session, "is_active", False):
                self.session.finished = True
        except Exception:
            pass
        return True


class FakeApp:
    """Только то, что нужно уроку. Логика — НАСТОЯЩАЯ (методы из ui/app.py)."""

    _material_of = app_mod.EnglishTeacherApp._material_of
    _material_ask_left = app_mod.EnglishTeacherApp._material_ask_left
    _scene_asked_count = app_mod.EnglishTeacherApp._scene_asked_count
    _start_material_translate = app_mod.EnglishTeacherApp._start_material_translate
    _translate_ask = app_mod.EnglishTeacherApp._translate_ask
    _current_phrase = app_mod.EnglishTeacherApp._current_phrase
    _translate_reply = app_mod.EnglishTeacherApp._translate_reply
    _translate_pass = app_mod.EnglishTeacherApp._translate_pass
    _translate_miss = app_mod.EnglishTeacherApp._translate_miss
    _after_credit = app_mod.EnglishTeacherApp._after_credit
    _credit_task = app_mod.EnglishTeacherApp._credit_task
    _close_lesson_after_credit = app_mod.EnglishTeacherApp._close_lesson_after_credit
    _task_from_analysis = app_mod.EnglishTeacherApp._task_from_analysis
    _off_topic_miss = app_mod.EnglishTeacherApp._off_topic_miss
    # §141: учёт «какой ВОПРОС ИЗ ФАЙЛА зачтён» (06.12.2026)
    _note_ask_answered = app_mod.EnglishTeacherApp._note_ask_answered
    _question_is_material = app_mod.EnglishTeacherApp._question_is_material
    # §160 (12.12.2026): зачёт по готовому ответу файла и повтор
    # открытого вопроса, когда банк кончился.
    _answer_fits_material = app_mod.EnglishTeacherApp._answer_fits_material
    _quiz_reask_state = app_mod.EnglishTeacherApp._quiz_reask_state
    _quiz_open_questions = app_mod.EnglishTeacherApp._quiz_open_questions
    _quiz_close_if_exhausted = app_mod.EnglishTeacherApp._quiz_close_if_exhausted
    # §172 (14.12.2026): вопрос, заданный только что, не переспрашиваем.
    # Заглушка обязана знать новый метод: его зовёт _quiz_close_if_exhausted.
    _quiz_answer_pending = app_mod.EnglishTeacherApp._quiz_answer_pending
    # §167 (13.12.2026): аудирование — пересказ первым. Заглушка обязана
    # иметь этот метод, иначе `_quiz_*` падают с AttributeError
    # (старая грабля: новый вызов в старом методе + SimpleNamespace).
    _retell_pending = app_mod.EnglishTeacherApp._retell_pending
    _credit_story_retelling = app_mod.EnglishTeacherApp._credit_story_retelling
    _retold_in_phrase = app_mod.EnglishTeacherApp._retold_in_phrase
    _story_words = app_mod.EnglishTeacherApp._story_words
    _story_retell_hint = app_mod.EnglishTeacherApp._story_retell_hint
    _credit_rest_tasks = app_mod.EnglishTeacherApp._credit_rest_tasks

    teacher_name = "Verbot"

    def __init__(self, session):
        self.session = session
        self.lesson = FakeLesson(session)
        self.lesson_bar = FakeBar()
        self.chat = None
        self.messages = []
        self.records = []
        self._last_student_text = ""
        self._speech_busy = False
        self._reply_in_flight = False
        self._lesson_closing = False
        self._asked_repeat = ""
        self._lesson_payload = None
        self.current_user = {"id": None}

    # --- заглушки окна: звук, панели, промпт ---
    def add_message(self, who, text):
        self.messages.append((who, text))

    def _say(self, *a, **k):
        return None

    def _say_after_current(self, *a, **k):
        return None

    def _offer_alts(self, *a, **k):
        return None

    def _sync_lesson_prompt(self, *a, **k):
        """§144: промпт должен знать ФАЗУ (вопросы / разговор).

        Раньше здесь стояла заглушка «return None» — контроллер до конца
        урока считал, что идёт фаза вопросов, и подсовывал вопросы из файла
        даже в живом разговоре. Теперь передаём настоящий словарь урока.
        """
        session = getattr(self, "session", None)
        payload = getattr(self, "_lesson_payload", None)
        if session is None or self.chat is None:
            return None
        merged = dict(payload or {})
        try:
            merged.update(session.task_prompt())
        except Exception:
            return None
        if merged.get("ask"):
            merged["ask_done"] = int(getattr(session, "tasks_done", 0) or 0)
        try:
            self.chat.set_lesson(merged)
        except Exception:
            pass
        return None

    def _meaning_second_look(self, *a, **k):
        """«Похоже, но не точно» — в аудите модель НЕ зовём (это не голос)."""
        return False

    def _translate_record(self, session, text, phrase):
        self.records.append({"text": text, "want": (phrase or {}).get("en")})
        return True

    # 🔴 06.12.2026: аудит падал на промахе перевода —
    # AttributeError: FakeApp has no attribute _note_corrections. Проверено
    # и на ЧИСТОМ дереве: поломка была не от новых данных. Каждый новый метод
    # приложения, который зовётся на промахе, обязан получить заглушку здесь,
    # иначе ГЛАВНЫЙ страж уроков не доходит до конца.
    def _note_corrections(self, *a, **k):
        return None

    def _loop_form_miss(self, *a, **k):
        return None

    def _note_pain_point(self, *a, **k):
        return None

    def _loop_pain_win(self, *a, **k):
        return None

    def _translate_verdict(self, *a, **k):
        return None


# ---------- прогон ----------
def _say(app, ctl, replies, text, send):
    """Отправить реплику ученика и дождаться ответа учителя."""
    before = len(replies)
    if send is None:
        ctl._worker(text)
        return replies[-1] if len(replies) > before else None
    send(text)
    started = time.time()
    while len(replies) == before and time.time() - started < LIVE_TIMEOUT:
        time.sleep(0.2)
    return replies[-1] if len(replies) > before else None


def _driver(app, ctl, session, lesson_id, char, ask, replies, payload, send=None,
            analyses=None):
    """Прогнать урок целиком: вопросы по сцене -> фразы -> закрытие."""
    ask_keys = set(sm.norm_question(q) for q in ask)
    out = {
        "lesson": lesson_id, "char": char, "question": "",
        "ask_total": len(ask), "asked": 0, "repeats": 0, "silence": 0,
        "invented": 0, "transitioned": False,
        "done": 0, "total": int(getattr(session, "tasks_total", 0) or 0),
        "problems": [], "invented_list": [],
    }
    seen = []
    credited_keys = set()
    turns = 0
    # §183 (17.12.2026): сколько раз робот уже отвечал на ПЕРЕСПРОШЕННЫЙ
    # вопрос (§160) — ограничение, чтобы прогон не зациклился.
    reask_tries = {}
    student_text = "Hello!"

    # 🔴 §167 (13.12.2026): у урока-АУДИРОВАНИЯ первое задание — ПЕРЕСКАЗ,
    # и только потом вопросы из банка. Робот-ученик пересказывает ОДНОЙ
    # фразой из рассказа и проверяет, что зачёт пошёл (правило «фраза, а не
    # список слов»). Без этого аудит сразу шёл вопросами и «терял» пересказ.
    if lesson_material.retell_first(lesson_id):
        lines = lesson_material.story_lines(lesson_id)
        retell = lines[0] if lines else "The story is short."
        app._last_student_text = retell
        try:
            got = app._credit_story_retelling(retell)
        except Exception as exc:                        # noqa: BLE001
            got = False
            out["problems"].append("пересказ упал: %s" % exc)
        if not got:
            out["problems"].append(
                "пересказ НЕ зачтён по фразе: %r" % retell[:60])
        else:
            out["retold"] = True
        # промпт обязан узнать о пересказе до первого вопроса
        app._sync_lesson_prompt(just_credited=True)
        payload["retold"] = bool(getattr(app, "_story_retold", False))


    while turns < MAX_TURNS:
        turns += 1
        payload["ask_done"] = int(getattr(session, "tasks_done", 0) or 0)
        ctl.set_lesson(payload)
        # живому Аналитику нужен текст, который сейчас отправляем (§89)
        app._last_student_text = student_text
        try:
            session.register_reply()
        except Exception:
            pass
        reply = _say(app, ctl, replies, student_text, send)
        if reply is None:
            out["problems"].append("учитель не ответил (ход %d)" % turns)
            break

        question = ctl._question_of(reply)
        key = sm.norm_question(question)
        left = app._material_ask_left(session)
        # §167: у аудирования ПЕРВОЕ задание — пересказ, поэтому счётчик
        # «осталось вопросов» отстаёт на ход: на последнем вопросе робот
        # ругался «ход без вопроса», хотя все вопросы уже прозвучали.
        # Считаем по факту: сколько вопросов банка ещё НЕ звучало.
        if lesson_material.retell_first(lesson_id):
            _asked = set(sm.norm_question(q) for q in seen)
            left = len([q for q in ask
                        if sm.norm_question(q) not in _asked])

        if key:
            if key in seen:
                out["repeats"] += 1
                out["problems"].append("ПОВТОР вопроса (ход %d)" % turns)
            if key not in ask_keys:
                # Инвариант 5 — про ВЫДУМАННЫЕ вопросы (о том, чего нет в
                # сцене). Вопрос ПРО материал задавать можно, даже если его
                # нет в ask: так решил ученик 22.11.2026 (§91.7).
                outside, culprit = sm.outside_material(question, payload)
                if outside:
                    out["invented"] += 1
                    out["invented_list"].append(question)
                    out["problems"].append(
                        "выдуманный вопрос (%s, ход %d): %s"
                        % (culprit, turns, question[:60]))
            seen.append(key)
        elif left > 0:
            out["silence"] += 1
            out["problems"].append(
                "ход БЕЗ вопроса, а вопросов ещё %d (ход %d)" % (left, turns))

        # 🔴 §153 (08.12.2026): вопрос только что ПРОЗВУЧАЛ — на него надо
        # ответить, даже если это был последний. Иначе робот закрывал прогон
        # на «4/5» и честно ругался «урок НЕ закрылся» (живой прогон основ).
        pending = bool(key) and key not in credited_keys
        if left == 0 and not pending:
            # 🔴 §146 (06.12.2026): у урока-РАССКАЗА после вопросов ничего нет —
            # урок закрывается сам (разговора в нём не бывает). Перехода не ждём.
            if (lesson_material.get(lesson_id) or {}).get("quiz"):
                out["transitioned"] = True
                break
            # §144.1 (06.12.2026): переход в РАЗГОВОР теперь возвращает False
            # (реплику ведёт модель), поэтому смотрим ФАЗУ, а не возвращаемое значение.
            app._start_material_translate(session)
            out["transitioned"] = (
                str(getattr(session, "task_phase", "") or "")
                == lesson_mod.TASK_TALK
                or str(getattr(session, "task_phase", "") or "")
                == lesson_mod.TASK_TRANSLATE)
            if not out["transitioned"]:
                out["problems"].append(
                    "вопросы кончились, а урок не перешёл ни на фразы, ни в разговор")
            break

        # ученик отвечает
        answer = scene_answer(char, turns, key, lesson_id)
        student_text = answer["text"]
        if send is None:
            # §141: ученик отвечает на ЭТОТ вопрос — приложение делает такой
            # же снимок в _reply до ухода в модель
            if question:
                app._question_being_answered = question
            before_done = int(session.tasks_done or 0)
            before_marked = int(getattr(session, "tasks_marked", 0) or 0)
            tries_before = int(session.task_attempts or 0)
            app._reask_done_this_turn = False
            app._task_from_analysis(
                analyst_for(char, student_text, question, answer["clarify"]))
            # §160: как в живом окне (_on_analysis) — если вопросы банка
            # кончились, а урок открыт, спрашиваем ещё раз или закрываем.
            if not getattr(app, "_reask_done_this_turn", False):
                app._quiz_close_if_exhausted()
            credited = int(session.tasks_done or 0) > before_done
            marked_now = (int(getattr(session, "tasks_marked", 0) or 0)
                          > before_marked)
            # 🔴 §182 (17.12.2026): «я не знаю» — НЕ ответ. Живой урок 3.5:
            # такое засчитали как верный ответ, а учитель похвалил. Зачёт
            # с пометкой — законный путь (урок не встаёт), чистый — ошибка.
            dontknow = bool(lesson_mod.says_dont_know(student_text))
            if credited and dontknow and not marked_now:
                out["problems"].append(
                    "«не знаю» засчитано как верный ответ (ход %d)" % turns)
            if credited and key:
                credited_keys.add(key)      # §153: на этот вопрос ответили
            on_topic = (bool(key) and not answer["clarify"]
                        and char in ("excellent", "average", "provoker"))
            if credited and not on_topic and not dontknow:
                if tries_before + 1 < lesson_mod.MAX_TASK_ATTEMPTS:
                    out["problems"].append(
                        "ответ НЕ на вопрос засчитан (ход %d, попытка %d)"
                        % (turns, tries_before + 1))
            # 🔴 §183 (17.12.2026): приложение могло ПЕРЕСПРОСИТЬ открытый
            # вопрос (§160) — тогда робот отвечает на него. Живой прогон 3.4
            # «отличник»: 4/5, банк кончился, вопрос переспрошен, а водитель
            # решил, что вопросов больше нет, и написал FAIL «урок НЕ
            # закрылся». Это ошибка аудита, а не приложения.
            if not credited and getattr(session, "is_active", False):
                try:
                    open_now = [str(q) for q in
                                (app._quiz_open_questions(session) or [])]
                except Exception:                     # noqa: BLE001
                    open_now = []
                if len(open_now) == 1 and reask_tries.get(open_now[0], 0) < 3:
                    reask_tries[open_now[0]] = reask_tries.get(open_now[0], 0) + 1
                    again_key = sm.norm_question(open_now[0])
                    reask_answer = scene_answer(char, turns, again_key,
                                                lesson_id)
                    student_text = reask_answer["text"]
                    continue
        else:
            if analyses is not None:
                wait_analysis(analyses, turns)
                if key:
                    credited_keys.add(key)

    # ---- часть 2: ЖИВОЙ РАЗГОВОР (§144) ----
    # Ответы робота в разговоре — обычные фразы ученика A0 (а не «I would
    # take this one» из части вопросов: там это проверка «не на вопрос»).
    # 🔴 06.12.2026: фраз на перевод больше нет (LESSON_PHRASES = False).
    # После вопросов урок идёт разговором: ученик отвечает своими словами,
    # приложение засчитывает реплику, модель спрашивает по его словам.
    if out["transitioned"]:
        guard = 0
        while getattr(session, "is_active", False) and guard < MAX_TURNS:
            guard += 1
            text = TALK_ANSWERS[(guard - 1) % len(TALK_ANSWERS)]
            app._last_student_text = text
            if question:
                pass
            try:
                session.register_reply()
            except Exception:
                pass
            phase = str(getattr(session, "task_phase", "") or "")
            if phase == lesson_mod.TASK_TALK:
                if send is None:
                    app._question_being_answered = ""
                    app._task_from_analysis(
                        {"ok": True, "answer_state": "correct", "errors": [],
                         "question_ok": True})
                else:
                    _say(app, ctl, replies, text, send)
            elif phase in (lesson_mod.TASK_TRANSLATE, lesson_mod.TASK_LOOP,
                           lesson_mod.TASK_WORDS):
                # фразы включены (LESSON_PHRASES = True) — прежний путь
                phrase = app._current_phrase(session) or {}
                app._translate_reply(phrase_answer(char, guard, phrase))
            else:
                break
        if not getattr(session, "finished", False):
            out["problems"].append(
                "урок НЕ закрылся: %d/%d" % (session.tasks_done,
                                             session.tasks_total))

    out["done"] = int(getattr(session, "tasks_done", 0) or 0)
    # §160: повтор вопроса — не НОВЫЙ вопрос: считаем только те, что из
    # списка урока (раньше повтор раздувал счёт: «ask 7/5»).
    out["asked"] = len(set(key for key in seen if key in ask_keys))
    if out["asked"] < len(ask):
        out["problems"].append("прозвучало вопросов %d из %d"
                               % (out["asked"], len(ask)))
    return out


def wait_analysis(analyses, turns):
    """Живой режим: дождаться разбора Аналитика (он ставит зачёт)."""
    if analyses is None:
        return
    started = time.time()
    before = analyses[0]
    while analyses[0] == before and time.time() - started < LIVE_ANALYSIS_WAIT:
        time.sleep(0.1)


def run_fast(lesson_id, char):
    # §160: сначала ЗАПУСК (выборка вопросов из банка), потом список
    # вопросов — иначе аудит сверяет ответы со старым набором.
    session = make_session(lesson_id)
    ask = [str(x) for x in (lesson_material.ask(lesson_id) or [])]
    ctl = cc.ChatController(ScriptLLM(ask), dispatch=lambda fn: fn(),
                            mode="lesson", lang="en", user_id=None)
    payload = make_payload(lesson_id)
    ctl.set_lesson(payload)
    replies = []
    ctl.on_response = lambda user_text, reply: replies.append(reply)
    app = FakeApp(session)
    app.chat = ctl
    app._lesson_payload = dict(payload)
    return _driver(app, ctl, session, lesson_id, char, ask, replies, payload)


def run_live(lesson_id, char):
    # §160: сначала ЗАПУСК (выборка вопросов из банка), потом список
    # вопросов — иначе аудит сверяет ответы со старым набором.
    session = make_session(lesson_id)
    ask = [str(x) for x in (lesson_material.ask(lesson_id) or [])]
    llm = llm_client.LLMClient()
    analyst = Analyst(llm) if getattr(config, "ANALYST_ENABLED", True) else None
    ctl = cc.ChatController(llm, dispatch=lambda fn: fn(),
                            mode="lesson", lang="en", user_id=None,
                            analyst=analyst)
    payload = make_payload(lesson_id)
    ctl.set_lesson(payload)
    replies = []
    analyses = [0]
    ctl.on_response = lambda user_text, reply: replies.append(reply)
    app = FakeApp(session)
    app.chat = ctl
    app._lesson_payload = dict(payload)

    def _on_analysis(result):
        analyses[0] += 1
        if not result:
            return None
        # Фразы на перевод засчитывает ПРИЛОЖЕНИЕ по эталону (§82); разбор
        # Аналитика к ним не применяем, иначе зачёт придёт дважды.
        if str(getattr(session, "task_phase", "")) not in (lesson_mod.TASK_ASK, lesson_mod.TASK_TALK):
            return None
        return app._task_from_analysis(result)

    ctl.on_analysis = _on_analysis
    return _driver(app, ctl, session, lesson_id, char, ask, replies, payload,
                   send=ctl.send, analyses=analyses)


# ---------- проверка «ложные правки в базу» ----------
FALSE_ONCE = [
    {"wrong": "bad", "correct": "poor",
     "note": "More natural adjective for battery life", "rule": "word_choice"},
    {"wrong": "took", "correct": "take",
     "note": "Should use base form if context implies present",
     "rule": "verb_form"},
    {"wrong": "the expensive phone", "correct": "an expensive phone",
     "note": "Use 'an' before a vowel sound.", "rule": "article"},
    {"wrong": "the small phone", "correct": "a small phone",
     "note": "Use 'a' for non-specific thing", "rule": "article"},
    {"wrong": "take", "correct": "buy",
     "note": "buy is more natural here", "rule": "word_choice"},
]
REAL_ONCE = [
    {"wrong": "he don't", "correct": "he doesn't", "note": "do/does",
     "rule": "verb_form"},
    {"wrong": "i am go", "correct": "i am going", "note": "время",
     "rule": "tense"},
]


def check_soft_errors():
    """Инвариант 4: подсказки и артикли в фазе вопросов в базу НЕ идут."""
    ctl = cc.ChatController.__new__(cc.ChatController)
    ctl._lesson = {"scene": [{"en": "x"}], "task_phase": "ask"}

    def kept(errors):
        return ctl._drop_soft_errors({"ok": True, "errors": list(errors)})["errors"]

    bad = [item for item in FALSE_ONCE if kept([item])]
    lost = [item for item in REAL_ONCE if not kept([item])]
    return bad, lost


# ---------- отчёт ----------
def verdict_of(res):
    return "FAIL" if res["problems"] else "OK"


def format_report(results, mode, args_line):
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    bad_soft, lost_real = check_soft_errors()
    lines = []
    lines.append("=" * 78)
    lines.append("УЧЕНИК-РОБОТ: АУДИТ УРОКОВ — %s (режим: %s)" % (now, mode))
    lines.append("Запуск: %s" % args_line)
    lines.append("=" * 78)
    lines.append("")
    lines.append("урок        характер    вопросов  повтор  молчание  выдумка  "
                 "фразы  сдано  вердикт")
    lines.append("-" * 78)
    for res in results:
        lines.append("%-11s %-10s %d/%-7d %-7d %-9d %-8d %-6s %d/%-4d %s"
                     % (res["lesson"], CHAR_RU.get(res["char"], res["char"]),
                        res["asked"], res["ask_total"], res["repeats"],
                        res["silence"], res["invented"],
                        "да" if res["transitioned"] else "НЕТ",
                        res["done"], res["total"], verdict_of(res)))
    lines.append("-" * 78)
    lines.append("")
    lines.append("ПРОВЕРКА «ЛОЖНЫЕ ПРАВКИ В БАЗУ» (инвариант 4):")
    if not bad_soft:
        lines.append("  ✅ 5 ложных правок 22.11.2026 (bad->poor, took->take, "
                     "the->a, the small phone, take->buy) отсекаются")
    else:
        lines.append("  ❌ ПРОШЛИ В БАЗУ: %s"
                     % ", ".join("%s->%s" % (i["wrong"], i["correct"])
                                 for i in bad_soft))
    if not lost_real:
        lines.append("  ✅ настоящие ошибки (he don't, i am go) НЕ отсекаются")
    else:
        lines.append("  ❌ ПОТЕРЯНЫ настоящие: %s"
                     % ", ".join("%s->%s" % (i["wrong"], i["correct"])
                                 for i in lost_real))
    if WRITES["profile"] or WRITES["stats"]:
        with_err = sum(1 for _t, errs in WRITE_CALLS if errs)
        lines.append("  ⚠️ перехвачено попыток записи: профиль %d "
                     "(с ошибками %d), статистика %d — в базу НЕ пошли"
                     % (WRITES["profile"], with_err, WRITES["stats"]))
    else:
        lines.append("  ✅ записей в профиль/статистику НЕТ (0 попыток)")
    lines.append("")
    fails = [r for r in results if r["problems"]]
    if fails:
        lines.append("ЧТО НЕ ТАК (%d):" % len(fails))
        for res in fails:
            lines.append("  [%s / %s]" % (res["lesson"],
                                          CHAR_RU.get(res["char"], res["char"])))
            for item in res["problems"]:
                lines.append("    - %s" % item)
    else:
        lines.append("ВСЕ ПРОГОНЫ ПРОЙДЕНЫ: инварианты 1-7 держатся.")
    lines.append("")
    lines.append("НАПОМИНАНИЕ: голос (STT/TTS/микрофон/произношение) робот "
                 "НЕ проверяет — это только живьём.")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(
        description="Ученик-робот: аудит уроков по инвариантам (§92)")
    parser.add_argument("--live", action="store_true",
                        help="живой режим: настоящая модель (медленно)")
    parser.add_argument("--lessons", default="all",
                        help="город/урок через запятую или all")
    parser.add_argument("--chars", default="all",
                        help="характеры через запятую или all")
    args = parser.parse_args()

    lessons = lessons_with_scene()
    if args.lessons != "all":
        wanted = [s.strip() for s in args.lessons.split(",") if s.strip()]
        lessons = [s for s in lessons if s in wanted]
    chars = [k for k, _ in CHARS]
    if args.chars != "all":
        wanted = [s.strip() for s in args.chars.split(",") if s.strip()]
        chars = [c for c in chars if c in wanted]

    if not lessons:
        print("Нет уроков со сценой и вопросами — проверять нечего.")
        return 1
    if not chars:
        print("Нет таких характеров: %s" % args.chars)
        return 1

    mode = "живой" if args.live else "быстрый"
    runner = run_live if args.live else run_fast
    print("УЧЕНИК-РОБОТ (%s): уроков %d, характеров %d"
          % (mode, len(lessons), len(chars)))
    results = []
    for lesson_id in lessons:
        for char in chars:
            started = time.time()
            result = runner(lesson_id, char)
            result["seconds"] = round(time.time() - started, 1)
            results.append(result)
            print("%-11s %-10s ask %d/%d rep %d sil %d inv %d done %d/%d  %s"
                  % (lesson_id, char, result["asked"], result["ask_total"],
                     result["repeats"], result["silence"], result["invented"],
                     result["done"], result["total"], verdict_of(result)))

    report = format_report(results, mode, " ".join(sys.argv[1:]) or "(без ключей)")
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(LOGS, "_audit_%s.txt" % stamp)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(report)
    print()
    print("отчёт: %s" % path)
    fails = [r for r in results if r["problems"]]
    print("итог: %d прогонов, %d с замечаниями" % (len(results), len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
