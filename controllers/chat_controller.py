# -*- coding: utf-8 -*-
# =========================================================
# CHAT_CONTROLLER.PY — оркестрация диалога с Джейн
# =========================================================
# Что переехало сюда из gui.py:
#   ask_jane, _process_input, _get_response, _display_response,
#   сборка промпта, чистка тегов, история диалога, запись в профиль.
#
# Вариант B: контроллер знает user_id активного ученика и все обращения
# к прогрессу (load / record_from_dialogue) делает С ЯВНЫМ user_id.
# Так прогресс каждого ученика лежит в своём файле, а контроллер не
# зависит от «глобального» активного пользователя.
#
# GUI теперь знает только это:
#   chat.set_user(user_id)
#   chat.send("текст")  →  колбэки on_message / on_status / on_busy / on_response
#
# Все колбэки вызываются в ГЛАВНОМ потоке (dispatch = window.after),
# потому что Tk не потокобезопасен.
# =========================================================

import logging
import re
import threading
import time
from datetime import datetime

import config
import cloud_chat
import gaps
import llm_client
import profile_store
import exam as exam_mod
import lesson as lesson_mod
import lesson_material
import praise
import progress_map
import prompt_builder
import reply_checks
import scene_material
import vocabulary
import rag
import user_manager

_log = logging.getLogger(__name__)


# §70 (11.11.2026): «не проси то же самое второй раз». Если в реплике модели
# повторяется уже сданное задание — одна повторная просьба дать ДРУГОЕ.
# §71 (11.11.2026): тот же вопрос второй раз. Живой случай: «do you need a
# receipt for this purchase?» → «no, thanks» → «next, do you need a receipt
# for your blue jacket, or not?». Ответ уже дан — повторяться нельзя.
SAME_QUESTION_NOTE = ("\nNOTE: the student has just ANSWERED the question you"
                     " asked. Do NOT ask it again, not even in other words or"
                     " with \"or not?\". Accept the answer in one short line"
                     " and move the conversation one step forward: build on what"
                     " the student just said.")


NEW_TASK_NOTE = ("\nNOTE: you have just repeated a task the student has already"
                 " done this lesson. Do NOT repeat it again: give a DIFFERENT"
                 " small task on the same topic, one short line, then wait.")


class ChatController:
    def __init__(self, llm, dispatch=None, mode="lesson", lang="en", user_id=None,
                 analyst=None, planner=None, llm_free=None, free_prompt=None):
        self.llm = llm
        # Облачный клиент ТОЛЬКО для «Свободного общения» (05.12.2026).
        # None — развилка выключена, всё идёт локально, как раньше.
        self.llm_free = llm_free
        self.free_prompt = free_prompt or ""
        self._dispatch = dispatch or (lambda fn: fn())
        self.mode = mode
        self.current_lang = lang
        self.user_id = user_id
        # Имя преподавателя у ЭТОГО ученика (поле профиля teacher_name, пусто →
        # config.TEACHER_NAME). Обновляется при смене ученика и на каждом
        # запросе: имя видно и в чате (подпись реплики), и в промпте.
        self.teacher = user_manager.teacher_name(user_manager.get_user(user_id))
        self.history = []
        self.busy = False
        self._last_question = ""
        # §91.8 (22.11.2026): какие вопросы по сцене уже ЗАДАВАЛИ. По этому
        # списку выбирается следующий вопрос урока — счётчик ask_done
        # отстаёт на один ход и заставлял бота повторять вопрос.
        self._scene_asked = []
        self._scene_ask_key = ""

        # роль-Аналитик (необязательна): разбирает реплики ПОСЛЕ ответа Учителя
        self.analyst = analyst

        # RAG (необязателен): методические заметки в промпт Учителя (режим урока)
        self.rag = None
        if config.RAG_ENABLED:
            try:
                self.rag = rag.RAG()
            except Exception as exc:
                print(f"⚠️ RAG недоступен: {exc}")

        # роль-Планировщик (необязательна): план урока в промпт Учителя.
        # План строится ОДИН раз за сессию В ФОНЕ (после первого ответа),
        # чтобы НЕ задерживать текст ответа: сам вызов модели небыстрый.
        self.planner = planner
        self._plan_text = ""
        self._plan_started = False

        # идущее ЗАНЯТИЕ по карте (lesson.py): {"title","type","topic"} или None.
        # В промпт подмешивается отдельным блоком (prompt_builder._lesson_block).
        self._lesson = None
        # ЭКЗАМЕН: сколько вопросов блока уже задано (None — не экзамен или
        # счёт ещё не начался). Число уходит в промпт: иначе модель не знает,
        # какой вопрос по счёту задаёт, и закрывает экзамен раньше времени
        # (живой прогон 25.10.2026 — закрыла на 8-м ответе из 10).
        self._exam_asked = None
        # True, пока Джейн отвечает на служебную реплику-затравку в начале
        # занятия: её нельзя считать ответом ученика (ни разбор, ни прогресс).
        self._opening = False

        # --- колбэки, которые выставляет интерфейс ---
        self.on_message = None    # (sender, text)      — добавить сообщение в чат
        self.on_status = None     # (text, color_key)   — статус-бейдж
        self.on_busy = None       # (busy: bool)        — блокировка кнопки отправки
        self.on_response = None   # (user_text, reply)  — удачный ответ (TTS и пр.)
        self.on_analysis = None   # (result: dict)      — разбор от Аналитика (или None)
        self.on_plan = None       # (plan_text: str)    — план урока построен (или "")

    # -----------------------------------------------------
    # Публичный интерфейс
    # -----------------------------------------------------
    def set_user(self, user_id):
        """Переключить ученика: история диалога у каждого своя, поэтому чистим."""
        self.user_id = user_id
        self.teacher = user_manager.teacher_name(user_manager.get_user(user_id))
        self.history = []
        self._reset_plan()
        profile_store.set_active_user(user_id)

    def set_mode(self, mode):
        self.mode = mode

    def set_language(self, lang):
        self.current_lang = lang

    def set_exam_asked(self, asked=None):
        """Сколько вопросов экзамена уже задано (None — счётчик не нужен)."""
        if asked is None:
            self._exam_asked = None
            return
        try:
            self._exam_asked = max(0, int(asked))
        except (TypeError, ValueError):
            self._exam_asked = None

    def set_lesson(self, lesson=None):
        """Задать идущее занятие (словарь {"title","type","topic","exam"} или None).

        С 26.10.2026 (§36) в словаре могут быть поля заданий: tasks_total,
        tasks_done, task_index, task_phase, repeat_expected, task_done_now —
        их читает prompt_builder._task_cycle_block и Аналитик (repeat_expected).

        Только влияет на промпт Учителя: логика занятия живёт в app.py и
        lesson.py, контроллер остаётся «переговорщиком» с моделью.
        """
        self._lesson = dict(lesson) if isinstance(lesson, dict) else (
            {"title": str(lesson)} if lesson else None)

    def begin_lesson(self, lesson=None, student_text=""):
        """Джейн начинает занятие ПЕРВОЙ (служебная реплика, не ответ ученика).

        Ученик только что открыл урок и ещё не сказал ни слова — без этого
        он не знал бы, что делать. Затравка НЕ попадает ни в разбор Аналитика,
        ни в прогресс, ни в историю диалога (см. _opening).

        student_text — первая реплика ученика (когда Джейн начинает урок САМА,
        ученик уже поздоровался). Тогда просим модель сначала ответить на неё,
        а потом перейти к уроку, — иначе приветствие ученика потеряется.
        Пустая строка (по умолчанию) оставляет прежнюю затравку байт-в-байт.
        """
        if self.busy:
            return False
        if lesson is not None:
            self.set_lesson(lesson)
        title = (self._lesson or {}).get("title") or "the lesson"
        said = str(student_text or "").strip()
        intro = ""
        if said:
            # ЖАЛОБА УЧЕНИКА 25.10.2026: он сказал «hello», а преподаватель
            # попросил поздороваться ещё раз — потому что первое задание урока
            # «Hello / Hi» и есть приветствие. Теперь приветствие ученика
            # считается сделанным: реагируем и идём ДАЛЬШЕ по уроку.
            intro = (" The student has just said: \"%s\" — answer that briefly "
                     "first, then move on to the lesson. The greeting is already "
                     "done: do NOT ask the student to greet you again and do NOT "
                     "ask them to repeat a greeting word."
                     % said.replace('"', "'")[:200])
        self._opening = True
        return self.send(
            "[START OF LESSON] Topic: %s. Greet the student warmly in English "
            "and give the FIRST small task of this lesson (one thing at a time).%s"
            % (title, intro))

    def continue_lesson(self):
        """Продолжить урок СЛУЖЕБНЫМ ходом: «задание сдано, дай следующее».

        Нужен после дрилла (§64, 10.11.2026): задание проверило приложение,
        реплика ученика в модель не уходила, и урок молча стоял на 2 из 3.
        Ход не считается репликой ученика: ни разбора, ни прогресса, ни
        истории диалога — как у затравки begin_lesson.
        """
        if self.busy:
            return False
        self._opening = True
        return self.send(
            "[LESSON CONTINUES] The warm-up repeat is done — it is not one of the"
            " tasks. Praise it in three or four words and give the FIRST small"
            " task of this lesson right now, in English only. One thing at a time.")

    def clear_history(self):
        self.history = []
        self._lesson = None
        self._last_question = ""     # §71: новый диалог — вопросов ещё нет
        self._scene_asked = []       # §91.8: новые уроки — вопросы не заданы
        self._scene_ask_key = ""
        self._opening = False
        self._exam_asked = None
        self._reset_plan()

    def _reset_plan(self):
        """Сбросить план урока: новый ученик/новая сессия → новый план."""
        self._plan_text = ""
        self._plan_started = False
        self._dispatch(lambda: self._emit(self.on_plan, ""))

    def send(self, user_text):
        """Отправляет реплику и асинхронно получает ответ."""
        if self.busy:
            return False
        self.busy = True
        self._emit(self.on_busy, True)
        self._emit(self.on_status, "● %s думает..." % self.teacher, "warn")
        threading.Thread(target=self._worker, args=(user_text,), daemon=True).start()
        return True

    # -----------------------------------------------------
    # Внутреннее
    # -----------------------------------------------------
    def _worker(self, user_text):
        """Фоновый поток: сеть не должна морозить окно.

        Обычный порядок: сначала Учитель (его ответ показываем сразу), затем
        Аналитик. Сбой Аналитика не мешает ответу Учителя.

        ИСКЛЮЧЕНИЕ (§87, 17.11.2026): в части «вопросы по сцене» разбор идёт
        ПЕРВЫМ. Живой урок city/4.2: ученик ошибся, учитель похвалил и задал
        следующий вопрос, и только через пару секунд приложение добавило
        «Say it once more» — два пузыря на одну ошибку. Учитель не может
        поправить то, о чём ещё не знает, поэтому сначала разбор, потом его
        результат уходит в промпт, и повтор просит САМА модель.
        """
        self.last_prechecked = False
        pre, used = self._precheck(user_text)
        check = self._prepare_check(user_text, pre if used else None)
        ok, payload = self._request(user_text, check=check)
        if not ok:
            self._dispatch(lambda: self._finish_error(payload))
            return
        # ответ Учителя — в окно сразу
        self._dispatch(lambda: self._show_reply(user_text, payload))
        if used and pre is not None:
            # разбор уже посчитан ДО ответа: второй раз модель не гоняем
            analysis = dict(pre)
            analysis.pop("said", None)      # служебное поле, в базу не пишем
        else:
            # Разбор — это ВТОРОЙ запрос к модели (10-12 с на этом железе).
            # Поле ввода освобождаем ДО него: иначе ученик ждёт разбор, чтобы
            # сказать следующую фразу, хотя ответ уже прозвучал.
            self.busy = False
            self._emit(self.on_busy, False)
            analysis = self._safe_analyze(user_text, payload)
        self._dispatch(lambda: self._finish(user_text, payload, analysis))

    def _student_level(self, user=None):
        """§174: уровень ученика — ПО КАРТЕ (локация, где он сейчас).

        Раньше в промпт шёл уровень из вводного теста (у ученика 22.10.2026 —
        A2), и Джейн говорила с ним как с A2, хотя он 46 дней идёт по Пустыне
        (A0). Теперь главный — уровень карты. Карты/профиля нет — уровень из
        профиля ученика (как было).
        """
        try:
            user = (user if user is not None
                    else (user_manager.get_user(self.user_id) or {}))
            level = progress_map.student_level(
                profile_store.load(self.user_id), user)
            if level:
                return level
        except Exception as exc:                 # noqa: BLE001
            _log.debug("уровень по карте не посчитан: %s", exc)
        return str((user or {}).get("level") or "").strip().upper()

    def _student_names(self):
        """Имена активного ученика (русское и латинское) — для чистки «Damil,»."""
        try:
            user = user_manager.get_user(self.user_id) or {}
        except Exception:
            return ()
        names = []
        for key in ("name", "name_latin"):
            value = str(user.get(key) or "").strip()
            if value and value not in names:
                names.append(value)
        return tuple(names)

    def _vary_praise(self, text):
        """§160 (12.12.2026): одна и та же похвала не звучит дважды подряд.

        Ученик: «бот повторяется, типа That is correct — разнообразь».
        В живом уроке 1.2 четыре реплики подряд начинались с «That is
        correct.». Меняем ТОЛЬКО короткую похвалу в начале реплики:
        смысл и остальной текст не трогаем.
        """
        try:
            pr = getattr(self, "_praiser", None)
            if pr is None:
                # Ленивое создание: тесты делают контроллер через
                # __new__ и __init__ не зовут — метод обязан работать.
                import praise as praise_mod
                pr = praise_mod.Praiser()
                self._praiser = pr
            return pr.vary(text)
        except Exception as exc:                   # noqa: BLE001
            _log.debug("похвала не разнообразилась: %s", exc)
            return text

    def _request(self, user_text, check=None):
        """Сборка промпта → запрос к модели → чистка ответа."""
        # Язык ответа выбирает САМА модель (мягкая политика в промпте). Здесь
        # лишь обновляем подсказку по ТЕКУЩЕЙ реплике и НЕ «залипаем»: раньше
        # одного русского вопроса хватало, чтобы Джейн отвечала по-русски до
        # конца сессии — даже на английские реплики.
        lang = "ru" if _is_russian(user_text) else "en"
        self.current_lang = lang

        # прогресс ИМЕННО этого ученика
        # уровень ученика учитывается при сборке промпта (A1..C1)
        # личность ученика (имя/пол) — чтобы Джейн знала имя и НЕ путала
        # грамматический род ученика со своим (женским)
        user = user_manager.get_user(self.user_id) or {}
        self.teacher = user_manager.teacher_name(user)   # имя из профиля
        level = self._student_level(user)        # §174: уровень ПО КАРТЕ
        # 05.12.2026: цель/интересы из профиля тоже идут в промпт. Раньше их
        # не было вовсе — ученик заполнял поле, а модель о нём не знала.
        student = {"name": user.get("name"),
                   "name_latin": user.get("name_latin"),
                   "gender": user.get("gender"),
                   "goal": user.get("goal")}
        # методические заметки (RAG) и план урока (Планировщик) — только урок
        context = self._rag_context(user_text) if self.mode == "lesson" else ""
        # план читаем БЕЗ ожидания: если он ещё строится — отвечаем без него
        plan_text = self._plan_text if self.mode == "lesson" else ""
        lesson_block = self._lesson if self.mode == "lesson" else None
        # ЭКЗАМЕН (проверка блока): отдельный блок промпта «ровно 10 вопросов,
        # не учить, не подсказывать». Без флага промпт прежний байт-в-байт.
        exam_mode = bool((lesson_block or {}).get("exam"))
        # слова ученика (этап C): 1-2 из них Джейн может вплести в разговор
        words = self._prompt_words()
        # «сейчас» и «не повторяйся» — так Джейн знает дату/время и не задаёт
        # один и тот же вопрос про завтрак при каждом знакомстве
        # Промпт собираем ДВУМЯ частями: постоянная уходит в system (её сервер
        # кэширует), меняющаяся (время, задание, RAG-заметки, слова) - в хвост
        # перед репликой ученика. Иначе кэш промахивался на каждой фразе и
        # промпт на 2800 токенов читался заново: 13-22 с ожидания (04.11.2026).
        parts = prompt_builder.build_prompt_parts(
            self.mode, profile_store.load(self.user_id), lang,
            level=level, student=student, context=context, plan=plan_text,
            lesson=lesson_block, now=datetime.now(), variety=True,
            english_only=bool(getattr(config, "ENGLISH_ONLY", False)),
            american=bool(getattr(config, "AMERICAN_ENGLISH", True)),
            words=words, teacher=self.teacher,
            exam=exam_mode, exam_questions=(exam_mod.QUESTIONS if exam_mode else None),
            hesitation=True,
            word_forms=True,          # lie/lay и прочие слова с двумя значениями
            logic=True,               # вопрос должен иметь смысл (26.10.2026)
            identity=True,            # «ты преподаватель, а не модель» (§142)
            exam_asked=(self._exam_asked if exam_mode else None),   # повтор — не ошибка
            check=check,          # §87: разбор уже есть — он идёт в промпт
            # Облачная болтовня (05.12.2026): промпт преподавателя из
            # cloud_chat. Локальный путь получает None — промпт байт-в-байт.
            free_teacher=(self._free_prompt_for_student()
                           if self.uses_cloud() else None))
        system_prompt, tail = parts["stable"], parts["dynamic"]

        # §181 (16.12.2026): при ENGLISH_ONLY язык реплики ученика на ответ
        # НЕ влияет — политика одна, только английский (§176). Раньше здесь
        # печаталось «РУССКИЙ» на русскую реплику, и лог выглядел так, будто
        # правило §176 не работает (живой урок 3.5, пересказ по-русски).
        if bool(getattr(config, "ENGLISH_ONLY", False)):
            print("📤 Язык ответа: ENGLISH (ENGLISH_ONLY)")
        else:
            print(f"📤 Язык ответа: {'РУССКИЙ' if lang == 'ru' else 'ENGLISH'}")

        ok, raw = self._ask_model(system_prompt, user_text, tail=tail)
        if not ok and llm_client.is_context_error(raw):
            # Запрос не влез в память модели. Сервер сам ничего не обрезает —
            # повторяем с КОРОТКОЙ историей (и, если надо, без RAG), чтобы
            # ученик получил ответ, а не бессмысленную заглушку.
            print("✂️ Не влезло в память модели → повторяю с короткой историей")
            system_prompt = prompt_builder.build_system_prompt(
                self.mode, profile_store.load(self.user_id), lang,
                level=level, student=student,
                context="" if getattr(config, "CONTEXT_RETRY_RAG", True) else context,
                plan=plan_text,
                lesson=lesson_block, now=datetime.now(), variety=True,
                english_only=bool(getattr(config, "ENGLISH_ONLY", False)),
                american=bool(getattr(config, "AMERICAN_ENGLISH", True)),
                words=words, teacher=self.teacher,
            exam=exam_mode, exam_questions=(exam_mod.QUESTIONS if exam_mode else None),
            hesitation=True,
            word_forms=True,          # lie/lay и прочие слова с двумя значениями
            logic=True,               # вопрос должен иметь смысл (26.10.2026)
            exam_asked=(self._exam_asked if exam_mode else None))   # повтор — не ошибка
            # §75: на аварийном пути промпт тоже проходит финишер — иначе
            # повтор уходил БЕЗ правила STYLE и С «используй эмодзи».
            system_prompt = prompt_builder.finish_system_prompt(system_prompt)
            # §87: блок проверки на аварийном пути ставим в ХВОСТ — так он
            # остаётся там же, где и в обычном промпте (ближе к реплике).
            ok, raw = self._ask_model(system_prompt, user_text,
                                      tail=prompt_builder._check_block(check),
                                      short_history=True)
        if not ok:
            return False, self._explain(raw)

        cleaned = prompt_builder.clean_response(raw)
        if not cleaned:
            cleaned = prompt_builder.fallback_response(lang)
        # 🔴 05.12.2026: обращение по имени убираем в КОДЕ (просьба ученика,
        # правило в промпте модель соблюдала плохо: имя было в 52 репликах
        # из 87). Снимаем «Hi, Damil!» / «Отлично, Дамиль!», но не трогаем
        # «My name is Damil» — это тема урока, а не обращение.
        cleaned = prompt_builder.strip_name_call(cleaned, self._student_names())
        # 🔴 06.12.2026 (§142): живой урок 3.1 — «I am Gemma 4, a large
        # language model. What is your full name?» Ученик видит ПРЕПОДАВАТЕЛЯ,
        # а не модель. Правило в промпте — первый замок, это второй.
        cleaned = prompt_builder.strip_ai_confession(cleaned)
        # …и заглушки «[your name]»: бот писал «Say, Hi, my name is [your name].»
        cleaned = prompt_builder.strip_placeholders(cleaned)
        # §157: «You said "three pets," but the story says …» — придирка
        # к формулировке на верном ответе (мой прогон basics/0.5).
        cleaned = prompt_builder.strip_story_nitpick(cleaned)
        # 🔴 §160 (12.12.2026): похвала без повторов. Ученик: «бот
        # повторяется, типа That is correct — разнообразь». Модель
        # маленькая и правило соблюдает через раз, поэтому меняем
        # ОДНУ короткую похвалу в начале реплики кодом.
        cleaned = self._vary_praise(cleaned)
        if not str(cleaned or "").strip():
            cleaned = prompt_builder.fallback_response(lang)
        # §39: на последнем задании (или при закрытии урока) модель любит
        # дописывать вопрос после похвалы — отрезаем его, чтобы после
        # ВЕРНОГО ответа бот не задавал новый вопрос.
        lesson = self._lesson or {}
        if isinstance(lesson, dict):
            try:
                total = int(lesson.get("tasks_total") or 0)
                index = int(lesson.get("task_index") or 0)
            except (TypeError, ValueError):
                total = index = 0
            phase = str(lesson.get("task_phase") or "").strip().lower()
            if (lesson.get("lesson_closing") or phase == "done"
                    or (total > 0 and index >= total and phase == "ask")):
                cleaned = prompt_builder.strip_trailing_question(cleaned)
        # §74 (шаг 2 плана §72): ПАКЕТ ПРОВЕРОК ответа в одном месте.
        # Правило в промпте — просьба, проверка в коде — гарантия. Проверки
        # общие для уроков И сцен: контекст передаёт вызывающая сторона.
        # Один повторный запрос на все найденные нарушения сразу: гонять
        # модель по кругу за каждую мелочь — это +1,5 с ожидания ученику.
        ctx = reply_checks.build_context(self._lesson, self._last_question, lang)
        problems = reply_checks.check(cleaned, ctx)
        if problems:
            print("🔁 Проверки ответа: %s" % ", ".join(reply_checks.names(problems)))
            ok2, raw2 = self._ask_model(system_prompt, user_text,
                                        tail=tail + reply_checks.note(problems))
            if ok2:
                again = prompt_builder.clean_response(raw2)
                left = reply_checks.check(again, ctx) if again else ["empty"]
                if again and not left:
                    cleaned = again
                else:
                    # §76: если модель всё равно спрашивает ТО ЖЕ, код
                    # отрезает вопрос — ученик не должен слышать его второй
                    # раз. Живой урок 11.11.2026: «повтор не помог» и вопрос
                    # звучал снова.
                    trimmed_used = False
                    if "same_question" in left:
                        trimmed = prompt_builder.strip_trailing_question(again)
                        if trimmed and trimmed.strip():
                            cleaned = trimmed
                            trimmed_used = True
                    # §85 (16.11.2026): раньше сравнивались ПЕРВЫЙ ответ и
                    # повтор, и лог писал «вопрос отрезан», хотя ничего не
                    # резалось (живой урок city/4.1). Теперь по флагу.
                    print("⚠️ Повтор не помог (%s) — %s"
                          % (", ".join(reply_checks.names(left)),
                             "вопрос отрезан" if trimmed_used
                             else "оставляю ответ как есть"))
            else:
                print("⚠️ Повторный запрос не удался — оставляю ответ как есть")
        # §91.7: в фазе «вопросы по сцене» вопрос вне материала заменяем
        # вопросом из файла урока — иначе урок спрашивает о том, чего нет.
        cleaned = self._keep_question_in_material(cleaned)
        # §91.8: последний засов — повтор вопроса не выпускаем в чат никогда,
        # кто бы его ни сочинил (модель, правка §91.7, повторный запрос).
        cleaned = self._final_question_guard(cleaned)
        self._last_question = self._question_of(cleaned)
        return True, cleaned

    @staticmethod
    def _question_of(text):
        """Вопрос из реплики — логика в reply_checks (§74: один источник)."""
        return reply_checks.question_of(text)

    def _asks_same_question(self, text):
        """Этот вопрос ученик уже слышал? (§71; логика в reply_checks)."""
        ctx = reply_checks.build_context(None, self._last_question,
                                         self.current_lang)
        return "same_question" in reply_checks.check(text, ctx)

    def _free_prompt_for_student(self):
        """Промпт болтовни под УРОВЕНЬ ученика (правило 05.12.2026).

        Уровень берём из профиля на КАЖДОМ запросе: ученик может перепройти
        тест, и беседа должна это заметить.
        """
        base = self.free_prompt
        if not base:
            return ""
        try:
            user = user_manager.get_user(self.user_id) or {}
            level = str(self._student_level(user) or "").strip().upper()
            if "{" in base:
                import cloud_chat
                return cloud_chat.free_prompt(level)
        except Exception as exc:
            _log.debug("уровень для промпта беседы: %s", exc)
        return base

    def uses_cloud(self):
        """Идёт ли этот ответ в ОБЛАКО (только свободное общение).

        Урок, петля, слова идут локально всегда: занятие не должно зависеть
        от интернета и от чужого счёта (решение ученика 05.12.2026).
        """
        return bool(self.llm_free is not None and self.mode == "free"
                    and self.free_prompt)

    def set_free_client(self, client, prompt=""):
        """Включить/выключить облачную болтовню на ходу (после настроек)."""
        self.llm_free = client
        self.free_prompt = prompt or ""

    def _ask_model(self, system_prompt, user_text, short_history=False, tail=""):
        """Один вызов Учителя: промпт + история + реплика ученика.

        short_history=True — оставить только последние строки истории
        (config.CONTEXT_RETRY_LINES): так делаем повтор, если запрос не
        влез в память модели.
        """
        history = self.history
        if short_history:
            keep = max(0, int(getattr(config, "CONTEXT_RETRY_LINES", 2) or 0))
            history = self.history[-keep:] if keep else []
        messages = prompt_builder.build_messages(system_prompt, history, user_text,
                                                tail=tail)
        cloud = self.uses_cloud()
        client = self.llm_free if cloud else self.llm
        if cloud:
            ok, raw = client.complete(
                messages,
                max_tokens=int(getattr(config, "CLOUD_CHAT_MAX_TOKENS", 400)),
                temperature=float(getattr(config, "CLOUD_CHAT_TEMPERATURE", 0.7)),
                timeout=float(getattr(config, "CLOUD_CHAT_TIMEOUT", 45)),
            )
            # Счётчик расхода: токены берём из ответа провайдера.
            try:
                cloud_chat.record_usage(getattr(client, "last_usage", None))
            except Exception as exc:
                _log.debug("счётчик облака: %s", exc)
            return ok, raw
        return client.complete(
            messages,
            max_tokens=config.LLM_CHAT_MAX_TOKENS,
            temperature=0.5,
            stop=["<|thought|>", "<end_of_turn>"],
        )

    @staticmethod
    def _explain(raw):
        """Причина сбоя понятными словами (было: безликое «Error: 400»).

        Повтор с короткой историей не помог — значит, запрос не влезает в
        память модели сам по себе. Ученику нужно знать, что делать.
        """
        if llm_client.is_context_error(raw):
            return ("⚠️ Ответ не уместился в память модели даже с короткой "
                    "историей. Скажи короткую фразу или начни урок с карты — "
                    "история диалога сбросится.")
        return raw

    def _prompt_words(self):
        """Слова ученика для необязательного блока промпта (этап C).

        Пусто, если система слов выключена, этап C выключен или слов нет —
        тогда промпт остаётся прежним. Ошибка чтения профиля не должна
        ломать ответ: молча отвечаем без блока.
        """
        if not getattr(config, "VOCAB_ENABLED", True):
            return []
        if not getattr(config, "VOCAB_IN_PROMPT", True):
            return []
        try:
            cards = profile_store.vocabulary_cards(self.user_id)
            return vocabulary.prompt_words(
                cards, limit=getattr(config, "VOCAB_PROMPT_LIMIT", 4))
        except Exception as exc:
            print("⚠️ Слова для промпта не прочитаны: %s" % exc)
            return []

    def _gaps_block(self, for_analyst=False):
        """Карта пробелов (§46): строка «частые проблемы» для ролей Джейн.

        Планировщику — 1 раз на урок (выбрать тему под пробел).
        Аналитику — по умолчанию НЕТ: замер 26.10.2026 на 5 ВЕРНЫХ текстах дал
        1 ложную правку из 25 вызовов, а правило ученика — «хоть одна ложная,
        строку убрать». Включается флагом GAPS_IN_ANALYST.
        Пусто → промпт остаётся прежним байт-в-байт. Никогда не бросает.
        """
        if not getattr(config, "GAPS_ENABLED", True):
            return ""
        flag = "GAPS_IN_ANALYST" if for_analyst else "GAPS_IN_PLANNER"
        if not getattr(config, flag, not for_analyst):
            return ""
        try:
            return gaps.prompt_block(self.user_id)
        except Exception as exc:
            print("Карта пробелов не собрана: %s" % exc)
            return ""

    def _ensure_plan_async(self):
        """Построить план урока В ФОНЕ (не блокируя ответ Учителя).

        Планировщик — тяжёлый вызов модели (несколько секунд), поэтому
        запускаем его ОТДЕЛЬНЫМ потоком ПОСЛЕ первого ответа, пока ученик
        читает. План появится к следующей реплике. Строится один раз.
        """
        if self.planner is None or self._plan_started or self._plan_text:
            return
        self._plan_started = True
        threading.Thread(target=self._build_plan_bg, daemon=True).start()

    def _build_plan_bg(self):
        """Фон: собрать план урока и запомнить текст. Сбой не критичен."""
        try:
            user = user_manager.get_user(self.user_id) or {}
            context = self._rag_context("lesson design task cycle feedback scaffolding")
            plan = self.planner.plan(profile_store.load(self.user_id),
                                     level=self._student_level(user),
                                     mode="lesson",
                                     context=context,
                                     gaps_line=self._gaps_block())
            self._plan_text = self.planner.format_plan(plan)
            if self._plan_text:
                self._dispatch(lambda: self._emit(self.on_plan, self._plan_text))
        except Exception as exc:
            print(f"⚠️ Планировщик недоступен: {exc}")
            self._plan_text = ""

    def _rag_context(self, query):
        """Методический контекст (RAG) для промпта Учителя.

        Пусто, если RAG выключен/недоступен или ничего не нашлось — тогда
        промпт не меняется. Сбой RAG не должен мешать ответу Учителя.
        """
        if self.rag is None:
            return ""
        try:
            return self.rag.build_context(query, top_k=config.RAG_TOP_K)
        except Exception as exc:
            print(f"⚠️ RAG: контекст не собран ({exc})")
            return ""

    def _prepare_check(self, user_text, pre):
        """Что показать Учителю как ФАКТ перед этой репликой (§87-§90).

        Возвращает словарь для блока промпта или None. Заодно ставит
        self.last_prechecked: True — тогда приложение своё «скажи ещё раз»
        не добавляет (второй пузырь на одну ошибку, жалоба 17.11.2026).

        Отдельным методом — чтобы правило было ПРОВЕРЯЕМЫМ тестом, а не
        строчкой посреди фонового потока (§90, живой урок 21.11.2026).
        """
        self.last_prechecked = False
        if not isinstance(pre, dict):
            return None
        check = pre
        errors = [e for e in (check.get("errors") or ()) if isinstance(e, dict)]
        # §85/§81: уточняющий вопрос ученика — не ответ. Требовать повтор
        # на вопрос «а что значит…» нельзя: сначала надо на него ответить.
        move = str(check.get("move_type") or "").strip().upper()
        state = str(check.get("answer_state") or "").strip().lower()
        useful = bool(errors) and move != "Q" and state != "unclear"
        check = check if useful else None
        self.last_prechecked = useful
        # §87.4 (18.11.2026): задание уже ЗАСЧИТАНО по тексту (вариант В).
        # Тогда блок CORRECTION FIRST спорил с «дай следующее»: модель просила
        # повторить ПРИНЯТОЕ (живой урок city/4.2, сразу после зачёта 1/9,
        # в логе «повтор уже сданного задания»). Править нечего:
        # ответ принят, урок идёт дальше.
        if check is not None and bool((self._lesson or {}).get("task_done_now")):
            print("§87.4: задание засчитано — блок правки не отправляю")
            check = None
            self.last_prechecked = True    # и своё «скажи ещё раз» не нужно
        # §90 (21.11.2026): В ЧАСТИ «ВОПРОСЫ ПО СЦЕНЕ» ФОРМА НЕ ПРАВИТСЯ.
        # Решение ученика (вариант Б): «не править форму в фазе вопросов по
        # сцене вообще, разбор — в конце урока». Живой урок: ученик верно
        # ответил «ann, took the black phone.», Аналитик выдумал ошибку
        # «took -> take» (замер: 7 ложных на 15 ВЕРНЫХ фраз), и блок
        # CORRECTION FIRST велел учителю показать правку и попросить
        # повторить. В chat это было вдвойне неверно: §77 велит там молчать.
        # Цена решения: ученик может сказать не то слово и всё равно получить
        # зачёт — ошибка уходит в базу и в разбор в конце урока.
        # LESSON_ASK_PHASE_SILENT=False возвращает прежнее поведение (§87).
        payload = self._lesson if isinstance(self._lesson, dict) else {}
        asking = (bool(payload.get("ask"))
                  and str(payload.get("task_phase") or "").strip().lower() == "ask")
        if (check is not None and asking
                and getattr(config, "LESSON_ASK_PHASE_SILENT", True)):
            # §90.1 (21.11.2026): ФОРМУ не правим, а СЛОВО — надо.
            # «poor» вместо «bad», «incheap» вместо «cheap» — это нехватка
            # слова, а не правило. Молча прощать нельзя: ученик услышит
            # верное слово в реплике учителя (без «скажи ещё раз»), а само
            # слово уйдёт в СЛОВАРЬ, а не в пробелы по грамматике.
            misses = lesson_mod.word_misses(check.get("errors"), self._lesson)
            if misses:
                print("🔤 §90.1: промах по СЛОВУ: %s (в словарь)"
                      % ", ".join("%s -> %s" % (m["wrong"], m["correct"])
                                  for m in misses))
                check = {"said": user_text, "errors": [], "words": misses}
            else:
                print("🔇 §90: вопросы по сцене — форму не правлю "
                      "(разбор в конце урока)")
                check = None
            self.last_prechecked = True    # и своё «скажи ещё раз» не нужно
        # §89 (19.11.2026): ответ НЕ НА ВОПРОС — блок нужен и БЕЗ ошибок:
        # иначе учитель похвалит ответ не по делу и пойдёт дальше. Вопрос
        # переспрашивает он САМ, в этой же реплике (второго пузыря нет).
        # §90 (21.11.2026): вопрос кладём в разбор ВСЕГДА, когда ответ не по
        # нему — даже если правка уже есть. Иначе в speaking-уроке с ошибкой
        # модель получала CORRECTION FIRST («повтори фразу») вместо «ты не
        # ответил на вопрос». Приоритет решает _check_block (§89).
        if (pre.get("question_ok") is False
                and not bool((self._lesson or {}).get("task_done_now"))
                # 🔴 §144: в фазе РАЗГОВОРА «не на вопрос» нет — вопроса из
                # файла не существует, ученик говорит своими словами.
                and str((self._lesson or {}).get("task_phase") or "").strip().lower()
                != lesson_mod.TASK_TALK):
            check = dict(check or {})
            check["question"] = pre.get("question")
            check["question_ok"] = False
            check.setdefault("said", user_text)
            check.setdefault("errors", [])
            self.last_prechecked = True
        # §182 (17.12.2026): «я не знаю» — сильнее любой правки: он не
        # ответил. Блок промпта велит учителю сказать ответ и идти дальше.
        if pre.get("dontknow"):
            check = {"said": user_text, "errors": [],
                     "question": pre.get("question") or "",
                     "dontknow": True}
            self.last_prechecked = True
        return check

    def _show_reply(self, user_text, response):
        """Главный поток: показать ответ Учителя как можно раньше."""
        # §90: реплику печатаем в лог. 21.11.2026 ученик спросил «почему бот
        # просит повторить, если я сказал верно» — и ответить было НЕЛЬЗЯ:
        # add_message в лог не пишет, текста реплики нигде не оставалось.
        print("💬 Учитель: %s" % str(response or "").replace("\n", " ")[:220])
        self._emit(self.on_message, self.teacher, response)
        self._emit(self.on_response, user_text, response)

    def _finish_error(self, payload):
        """Главный поток: ошибка Учителя.

        Учитель всегда «отвечает» ученику — пусть и сообщением об ошибке;
        Аналитик в этом случае не запускается вовсе.
        """
        self.busy = False
        self._emit(self.on_busy, False)
        self._emit(self.on_message, self.teacher, f"[Ошибка] {payload}")
        self._emit(self.on_status, "● Ошибка", "err")

    def _precheck(self, user_text):
        """§87: разбор ДО ответа учителя — только в части «вопросы по сцене».

        Возвращает (разбор, был_ли_разбор). Разбор может быть и без ошибок:
        тогда учитель отвечает как обычно, но второй раз модель не гоняем.

        Почему не везде: разбор — это лишнее ожидание (модель, ~3-6 с).
        Берём только там, где правка по ходу и так разрешена и где она
        ломалась живьём: урок с готовой сценой, фаза «вопросы». Сцены,
        chat-уроки, экзамен и фразы на перевод идут прежним порядком.
        """
        if self._opening or self.mode != "lesson":
            return None, False
        lesson = self._lesson if isinstance(self._lesson, dict) else {}
        if not lesson.get("ask"):                  # урока со сценой нет
            return None, False
        if str(lesson.get("task_phase") or "").strip().lower() != "ask":
            return None, False
        started = time.monotonic()
        analysis = self._safe_analyze(user_text, "")
        if not analysis or not analysis.get("ok"):
            return None, False
        print("⏱ §87: разбор до ответа учителя — %.1f с"
              % (time.monotonic() - started))
        # §89 (19.11.2026): ОТВЕТ ПО СМЫСЛУ ВОПРОСА. Решение ученика
        # 18.11.2026: «задание без проверки смысла — бессмысленное задание».
        # Словами это не сверить, поэтому спрашиваем модель — но только ЗДЕСЬ:
        # в части «вопросы по сцене», где иначе засчитывалась любая реплика.
        data = dict(analysis)
        data["said"] = str(user_text or "")
        # §182 (17.12.2026): «я не знаю» — не ответ. Судью (§89) не зовём, а
        # учителю отдаём факт: сказать правильный ответ и идти дальше.
        try:
            dontknow = bool(lesson_mod.says_dont_know(user_text))
        except Exception:                            # noqa: BLE001
            dontknow = False
        if dontknow:
            data["dontknow"] = True
            data["question"] = self._asked_question(lesson) or ""
            print("🤷 §182: ученик сказал «не знаю» — ответ говорит учитель, "
                  "судью не зовём")
            return data, True
        data.update(self._question_check(user_text, lesson, data))
        return data, True

    def _question_check(self, user_text, lesson, analysis):
        """§89: ответил ли ученик на ЗАДАННЫЙ вопрос. Пусто — проверить нельзя.

        Словами это не сверить: «Which phone did Ann take?» и «the small phone
        has a bad battery» не совпадают ни одним значимым словом. Поэтому
        спрашиваем модель — короткий промпт (§88: 0,17-0,41 с).

        Молча не проверяем, а СПРАШИВАЕМ: живой урок city/4.3 засчитал 1/9 за
        ответ не на тот вопрос, и ученик увидел «сделано», не сделав ничего.
        """
        if not getattr(config, "LESSON_QUESTION_CHECK", True):
            return {}
        # §97.1 (30.11.2026): короткий ответ ТОЖЕ проверяем. На A0 верный
        # ответ — одно слово («tom», «three», «morning»), а старая защита §76
        # требовала ДВА и возвращала пустой question_ok: вопрос не проверялся
        # вовсе, и верный ответ получал «Не ответ по заданию».
        if not lesson_mod.answer_needs_check(user_text):
            return {}          # «ok», «hmm» — это не ответ по заданию
        if str(analysis.get("move_type") or "").strip().upper() == "Q":
            return {}          # уточняющий вопрос ученика — не ответ (§81/§85)
        question = self._asked_question(lesson)
        if not question:
            return {}
        verdict = self._ask_yes_no(prompt_builder.QUESTION_PROMPT, question,
                                  user_text)
        if verdict is None:
            return {}          # модель не ответила — урок из-за этого не держим
        print("❓ §89: ответ на вопрос %r -> %s"
              % (question, "да" if verdict else "НЕТ"))
        return {"question": question, "question_ok": verdict}

    # ---------------- §91.8: вопрос не повторяем -------------------------
    def _ask_signature(self, lesson):
        """Отпечаток списка ask: сменился — значит это ДРУГОЙ урок."""
        try:
            return "|".join(str(x).strip() for x in (lesson.get("ask") or ()))
        except Exception:
            return ""

    def _final_question_guard(self, reply):
        """В фазе вопросов по сцене реплика ВСЕГДА несёт годный вопрос.

        История живых уроков 22.11.2026 — две аварии подряд, обе мои:
          1) 21:07 — повтор: правка §91.7 подставила вопрос файла по
             `ask_done`, а он отстаёт на ход, и вопрос прозвучал дважды;
          2) 22:02 — МОЛЧАНИЕ: повтор отрезал старый механизм §76
             («Повтор не помог (повтор вопроса) — вопрос отрезан»), после
             чего вопрос не задавал никто, и урок ЗАСТРЯЛ.

        Поэтому здесь не «отрезать и забыть», а ЗАМЕНИТЬ: если вопрос
        повторён, задан не по материалу или его нет вовсе — берём следующий
        НЕзаданный вопрос урока. Молчания не будет, пока такие есть; когда
        их нет, приложение переходит на фразы (§91.9).
        """
        lesson = self._lesson if isinstance(self._lesson, dict) else {}
        # 🔴 §153 (08.12.2026): у урока-РАССКАЗА сцены нет, но вопросы есть.
        # Раньше здесь стояла проверка на scene — и для урока-рассказа страж
        # повтора НЕ РАБОТАЛ: «Who is a girl?» звучал дважды.
        if not lesson.get("ask") or not (lesson.get("scene")
                                        or lesson.get("quiz")):
            return reply          # не урок с вопросами
        # Только фаза «вопросы по сцене». В fix/drill учитель по делу просит
        # повторить — там повтор вопроса сторожить нечем (и не нужно).
        phase = str(lesson.get("task_phase") or "").strip().lower()
        if phase != lesson_mod.TASK_ASK:
            return reply
        asked = list(getattr(self, "_scene_asked", []) or [])
        previous = str(getattr(self, "_last_question", "") or "").strip()
        question = self._question_of(reply)
        if question:
            norm = scene_material.norm_question(question)
            if previous and norm == scene_material.norm_question(previous):
                print("🛡️ Вопрос повторён (%s) — отрезаю, похвалу оставляю"
                      % question[:60])
                reply = scene_material.without_question(reply)
                question = ""
            else:
                self._remember_scene_question(question, lesson)
                return reply
        # Вопроса нет (его не было или он отрезан) — ставим следующий по плану.
        own = scene_material.pick_unasked(lesson, asked, previous)
        if not own and asked:
            # §92 (23.11.2026, ученик-робот city/4.2): зачёт может ОБОГНАТЬ
            # реально заданные вопросы — модель ответила без вопроса, а
            # Аналитик засчитал задание. Тогда `ask_done` говорит «всё
            # спрошено», и вопрос урока терялся НАВСЕГДА (робот: 2 из 3).
            # Когда список заданных есть, он точнее счётчика: снимаем нижнюю
            # границу ask_done и ищем по списку.
            fresh = dict(lesson)
            fresh["ask_done"] = 0
            own = scene_material.pick_unasked(fresh, asked, previous)
        if not own:
            return reply          # новых вопросов нет: дальше фразы (§91.9)
        print("🛡️ Вопроса нет — беру следующий вопрос урока: %s" % own)
        self._remember_scene_question(own, lesson)
        body = str(reply or "").strip()
        # Обрывок отрезанного вопроса не должен остаться в тексте: живой
        # прогон 22.11.2026 дал «What is worse about the small phone Would you
        # take…» — склейку без знака. Если в теле уже стоит вопрос из файла
        # (без «?» его не отличить иначе), тело выбрасываем целиком.
        if body:
            names = set(scene_material.norm_question(item)
                        for item in (lesson.get("ask") or ()))
            if scene_material.norm_question(body) in names:
                body = ""
            elif not body.endswith((".", "!", "?", ",")):
                body += "."
        return (body + " " + own) if body else own

    def asked_scene_count(self, lesson_id=""):
        """Сколько вопросов по сцене РЕАЛЬНО прозвучало в этом уроке.

        Нужно приложению: по этому числу оно решает, что вопросы по сцене
        позади и пора переходить на фразы. Считать по `tasks_done` нельзя —
        зачёт опаздывает на ход, и урок 22.11.2026 застрял без вопросов.

        Считаем только вопросы ИЗ ФАЙЛА урока: живой уточняющий вопрос модели
        не должен двигать урок вперёд.
        """
        lesson = self._lesson if isinstance(self._lesson, dict) else {}
        ask = [str(item) for item in (lesson.get("ask") or ())]
        if not ask:
            return 0
        have = set(scene_material.norm_question(x)
                   for x in (getattr(self, "_scene_asked", []) or []))
        return sum(1 for item in ask
                   if scene_material.norm_question(item) in have)

    def _remember_scene_question(self, text, lesson=None):
        """Запомнить вопрос по сцене как ЗАДАННЫЙ (для выбора следующего).

        Список сбрасывается сам, когда меняется набор ask урока: новый урок —
        чистый список, ничего вручную звать не нужно.
        """
        lesson = lesson if isinstance(lesson, dict) else (
            self._lesson if isinstance(self._lesson, dict) else {})
        key = self._ask_signature(lesson)
        try:
            done = int(lesson.get("ask_done") or 0)
        except (TypeError, ValueError):
            done = 0
        total = len(lesson.get("ask") or ())
        restart = (done == 0 and total
                   and len(getattr(self, "_scene_asked", []) or []) >= total)
        if key != getattr(self, "_scene_ask_key", "") or restart:
            # другой урок ИЛИ тот же урок начали заново (ask_done снова 0,
            # а все вопросы уже прозвучали) — список заданных чистый
            self._scene_asked = []
            self._scene_ask_key = key
        question = str(text or "").strip()
        if not question:
            return
        asked = list(getattr(self, "_scene_asked", []) or [])
        norm = scene_material.norm_question(question)
        if norm and all(scene_material.norm_question(x) != norm for x in asked):
            asked.append(question)
        self._scene_asked = asked[-12:]

    def _keep_question_in_material(self, reply):
        """§91.7: в фазе «вопросы по сцене» спрашиваем только ПРО материал.

        Живой урок city/4.3: модель спросила «What color was the other phone?»
        — цвета второй трубки в сцене нет (есть только «I will take the black
        one»). Ученик ответил на выдуманный вопрос, и урок стал бессмысленным.
        §91.2 спасает от «ответ не на вопрос», но не от пустой сцены.

        Решение ученика 22.11.2026: режем ТОЛЬКО вопрос ВНЕ материала. Вопрос
        про материал остаётся живым, даже если его нет в списке ask урока.
        Выключатель: config.LESSON_ASK_MATERIAL_ONLY.
        """
        if not getattr(config, "LESSON_ASK_MATERIAL_ONLY", True):
            return reply
        lesson = self._lesson if isinstance(self._lesson, dict) else {}
        # §158: без материала (нет ни сцены, ни банка) — не трогаем,
        # как и было: иначе чат-урок и фазы без вопросов правились.
        if not lesson.get("ask") or not (lesson.get("scene")
                                        or lesson.get("quiz")):
            return reply
        phase = str(lesson.get("task_phase") or "").strip().lower()
        if phase != lesson_mod.TASK_ASK:
            return reply          # ждём исправление/повтор — там свои правила
        question = self._question_of(reply)
        if not question:
            # 🔴 §146.3 (07.12.2026): урок-РАССКАЗ. Модель иногда просто
            # хвалит («That is correct.») и НЕ задаёт следующий вопрос —
            # в живом прогоне робота урок вставал на ходе без вопроса.
            # Спрашиваем сами: вопрос из выбранных на этот запуск.
            if lesson.get("quiz") and not lesson.get("scene_answer_in"):
                own = scene_material.pick_unasked(
                    lesson, getattr(self, "_scene_asked", []),
                    getattr(self, "_last_question", ""))
                if own:
                    print("🛡️ Модель не спросила — беру вопрос урока: %s" % own)
                    return ((reply + " " + own).strip() if reply.strip()
                            else own)
            return reply
        if lesson.get("quiz"):
            # 🔴 §146 (06.12.2026): урок-РАССКАЗ. Вопросов ровно столько,
            # сколько выбрано из банка. Живой урок 3.1: модель спросила
            # «What is your full name?» (реплику из сцены) — приложение такой
            # вопрос не засчитывало, ход и зачёт ученика ПРОПАДАЛИ. Теперь
            # любой вопрос не из списка заменяем вопросом из файла.
            norm = scene_material.norm_question(question)
            bad = not any(scene_material.norm_question(q) == norm
                          for q in (lesson.get("ask") or ()))
            # 🔴 §153 (08.12.2026, живой урок basics/1): «Who is a girl?»
            # прозвучал ДВА раза подряд. Вопрос из файла, но уже задан —
            # это тоже повтор, меняем на следующий незаданный.
            if not bad:
                asked = [scene_material.norm_question(x)
                         for x in (getattr(self, "_scene_asked", []) or ())]
                bad = norm in asked      # повтор всегда переделываем
            culprit = question if bad else ""
        else:
            bad, culprit = scene_material.outside_material(question, lesson)
        if not bad:
            return reply
        head = scene_material.without_question(reply)
        # 🔴 22.11.2026 (живой урок): здесь стоял `next_question(lesson)`, а он
        # берёт ask[ask_done]. ask_done = число ЗАСЧИТАННЫХ заданий и отстаёт
        # на один ход: ученик ответил на вопрос 3, ask_done было 2 — код
        # подставлял ТОТ ЖЕ вопрос, и бот его ПОВТОРЯЛ. Теперь только НЕ
        # заданные вопросы; повтор запрещён и по вчерашнему вопросу (avoid).
        own = scene_material.pick_unasked(
            lesson, getattr(self, "_scene_asked", []),
            getattr(self, "_last_question", ""))
        print("🛡️ Вопрос не по материалу (%s) — беру вопрос урока: %s"
              % (culprit, own or "-"))
        if not own:
            # Новых вопросов файла нет, а вопрос модели — ВНЕ материала (иначе
            # мы бы сюда не попали). Такой не выпускаем: ученик ответит про
            # то, чего в сцене нет, и урок снова станет бессмысленным.
            # Застревания тут нет: приложение само видит, что вопросы по
            # сцене пройдены, и переходит на фразы (§91.9).
            print("🛡️ Новых вопросов нет — вопрос не задаю")
            return head or reply
        return own if not head else head + " " + own

    def _asked_question(self, lesson):
        """Вопрос, на который ученик должен был ответить.

        🔴 22.11.2026: сначала — вопрос, который учитель РЕАЛЬНО задал в своей
        последней реплике (`_last_question`), и только потом — вопрос из файла
        урока (поле ask). Живой урок city/4.3: учитель спросил «What color was
        the other phone?», а проверка сравнивала ответ с ТРЕТЬИМ вопросом файла
        (`ask_done` = число засчитанных заданий, а в фазе вопросов оно почти не
        двигалось) — верный ответ на заданный вопрос получал «🚫 не на вопрос».
        Файл урока нужен как запасной путь: учитель мог не задать вопроса.
        """
        said = str(getattr(self, "_last_question", "") or "").strip()
        if said and getattr(config, "LESSON_ASK_LAST_QUESTION", True):
            return said
        ask = [str(item).strip() for item in (lesson.get("ask") or ()) if str(item).strip()]
        try:
            done = int(lesson.get("ask_done") or 0)
        except (TypeError, ValueError):
            done = 0
        if 0 <= done < len(ask) and ask[done]:
            return ask[done]
        return said

    def _ask_yes_no(self, system_prompt, question, said):
        """Один короткий вопрос модели: True/False/None. Никогда не бросает."""
        llm = getattr(self, "llm", None)
        if llm is None:
            return None
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user",
             "content": 'Question: "%s"\nAnswer: "%s"' % (question, said)},
        ]
        try:
            ok, raw = llm.complete(messages, max_tokens=4, temperature=0.0,
                                   timeout=20)
        except Exception as exc:
            print("⚠️ Проверка ответа по вопросу сбилась: %s" % exc)
            return None
        if not ok:
            print("⚠️ Модель не проверила ответ по вопросу: %s" % raw)
            return None
        return prompt_builder.yes_no_verdict(raw)

    def _safe_analyze(self, user_text, reply):
        """Разбор реплики Аналитиком. Любая проблема → None (без исключений)."""
        if self._opening:            # служебная затравка — это не ответ ученика
            return None
        if self.analyst is None or self.mode != "lesson":
            return None
        try:
            level = self._student_level()     # §174: уровень по карте
            # §36: что преподаватель попросил повторить — без этого Аналитик
            # не отличит верный повтор от новой ошибки (вариант Б).
            expected = str((self._lesson or {}).get("repeat_expected") or "")
            return self.analyst.analyze(user_text, teacher_reply=reply,
                                        mode=self.mode, level=level,
                                        expected=expected,
                                        gaps_line=self._gaps_block(for_analyst=True))
        except Exception as exc:
            print(f"⚠️ Аналитик недоступен: {exc}")
            return None

    def _only_target_errors(self, analysis):
        """§62: в фазе «ждём повтор» в базу ошибок идёт ТОЛЬКО целевая правка.

        Живой урок 2.3 (07.11.2026): дрилл был на «advise me», а в базу попали
        «to people», «for dinner», «it's -> It is» — посторонние ошибки той же
        реплики. База пробелов раздулась, и следующее занятие снова начиналось
        с того же «advise» — ученик видел один и тот же вопрос уроками подряд.

        Посторонние ошибки не теряем совсем: их поймает обычная фаза задания.
        """
        lesson = self._lesson if isinstance(self._lesson, dict) else {}
        phase = str(lesson.get("task_phase") or "").strip().lower()
        if phase not in ("fix", "drill"):
            return analysis
        target = str(lesson.get("repeat_expected") or "")
        words = set(re.findall(r"[a-z']+", target.lower()))
        if not words:
            return analysis
        errors = analysis.get("errors") or []
        keep = []
        for item in errors:
            if not isinstance(item, dict):
                continue
            # правка упоминает слово из целевой фразы — она про задание
            said = set(re.findall(r"[a-z']+",
                                  str(item.get("wrong") or "").lower()))
            fix = set(re.findall(r"[a-z']+",
                                 str(item.get("correct") or "").lower()))
            if (said | fix) & words:
                keep.append(item)
        if len(keep) == len(errors):
            return analysis
        print("🎯 Посторонние ошибки в фазе повтора не в базу: %d -> %d"
              % (len(errors), len(keep)))
        data = dict(analysis)
        data["errors"] = keep
        return data

    def _with_origin(self, analysis):
        """Отметить, ОТКУДА пришла ошибка: экзамен или обычный урок (§55).

        record_analysis умеет писать source/lesson, но поля никто не заполнял:
        у всех 27 записей стояло source=chat, lesson=''. Из-за этого нельзя
        было сказать «на экзамене по такому-то уроку сломал вот это».
        """
        data = dict(analysis or {})
        lesson = self._lesson if isinstance(self._lesson, dict) else {}
        if not data.get("exam") and lesson.get("exam"):
            data["exam"] = True
        if not str(data.get("lesson") or "").strip():
            data["lesson"] = str(lesson.get("lesson_id") or "")
        return data

    # Подсказки, а не ошибки: если в пояснении Аналитика есть такие слова, он
    # предлагает «как лучше», а не исправляет ошибку. Живой урок 22.11.2026:
    # «bad -> poor, More natural adjective» и «took -> take, if context
    # implies present tense» — ученик сказал ВЕРНО, а запись ушла в базу, и
    # следующее занятие дриллило несуществующую ошибку.
    SOFT_NOTES = ("more natural", "if context", "would be better",
                  "sounds better", "sounds more", "optional", "you could",
                  "может быть", "лучше звучит", "более естественно")

    @staticmethod
    def _correction_in_material(item, lesson):
        """Правка опирается на материал урока? (§143)

        Ученик на A0 говорит простыми словами, а материал урока — короткий
        список слов блока. Если исправление вводит слово, которого урок не
        учил («worker», «learner», «hello» в уроке 3.1), это не ошибка
        ученика, а выдумка Аналитика: живые «worker -> a worker» и
        «hi -> hello» ушли в базу и в итог на верных ответах.
        """
        known = lesson_mod.lesson_words(lesson) if lesson else set()
        if not known:
            return True          # материала нет — судить не по чему
        text = str((item or {}).get("correct") or "").lower()
        words = [w for w in re.findall(r"[a-z']+", text) if len(w) > 1]
        return any(w in known for w in words)

    def _said_matches_material(self, item, said=""):
        """Реплика ученика дословно из урока — правку не пишем (§163).

        Живой урок 1.4: «Sam has the phone» — точно как в рассказе. Любая
        правка внутри такого предложения спорит с уроком.
        """
        lesson = self._lesson if isinstance(self._lesson, dict) else {}
        lesson_id = str(lesson.get("lesson_id") or "")
        if not lesson_id or not str(said or "").strip():
            return False
        try:
            return bool(lesson_material.said_matches_material(
                lesson_id, said, item.get("wrong")))
        except Exception as exc:                   # noqa: BLE001
            _log.debug("сверка реплики с рассказом: %s", exc)
            return False

    def _contradicts_material(self, item):
        """Правка противоречит рассказу урока? (§163, живой урок 1.4).

        Ученик верно ответил «Sam has the phone» (так в рассказе), а
        Аналитик предложил «the phone -> a phone». В базу это писать
        нельзя: следующее занятие дриллило бы несуществующую ошибку.
        """
        lesson = self._lesson if isinstance(self._lesson, dict) else {}
        lesson_id = str(lesson.get("lesson_id") or "")
        if not lesson_id:
            return False
        try:
            return bool(lesson_material.contradicts_material(
                lesson_id, item.get("wrong"), item.get("correct")))
        except Exception as exc:                   # noqa: BLE001
            _log.debug("сверка правки с рассказом: %s", exc)
            return False

    def _drop_soft_errors(self, analysis, said=""):
        """Убрать из разбора ПОДСКАЗКИ и всю ФОРМУ в фазе вопросов по сцене (§143)."""
        # said — реплика ученика (§163): нужна, чтобы отличить правку от
        # спора с материалом урока.
        errors = list((analysis or {}).get("errors") or [])
        if not errors:
            return analysis
        lesson = self._lesson if isinstance(self._lesson, dict) else {}
        phase = str(lesson.get("task_phase") or "").strip().lower()
        scene_ask = bool(lesson.get("scene")) and phase == lesson_mod.TASK_ASK
        # §163: урок-РАССКАЗ — та же фаза вопросов, но без сцены.
        quiz_ask = bool(lesson.get("quiz")) and phase == lesson_mod.TASK_ASK
        keep = []
        dropped = []
        for item in errors:
            if not isinstance(item, dict):
                continue
            note = str(item.get("note") or "").lower()
            rule = str(item.get("rule") or "").strip().lower()
            if any(word in note for word in self.SOFT_NOTES):
                dropped.append(item)      # подсказка, а не ошибка
                continue
            if scene_ask:
                # 🔴 §188 (19.12.2026): у уроков СО СЦЕНОЙ (1.7–1.10, 2.1–2.3)
                # сторож §163 молчал — сверять было не с чем (рассказа нет).
                # Теперь сверяем СО СЦЕНОЙ: реплика ученика дословно из сцены
                # → правка спорит с уроком, а не с учеником. Сцена — образец
                # речи урока (§138), тот же смысл, что и рассказ.
                if (self._contradicts_material(item)
                        or self._said_matches_material(item, said)):
                    dropped.append(item)
                    continue
                # §90: в части «вопросы по сцене» форму НЕ правим — значит и
                # ошибкой её писать некуда. 🔴 06.12.2026 (§143): ученик
                # верно ответил на все вопросы, а в базу и в итог ушли
                # «worker -> a worker», «hi -> hello», «student -> learner».
                # Аналитик придумывает правку, когда правки НЕТ.
                # Оставляем только промах по СЛОВУ: его проверяет строгий
                # is_word_miss (слово правки обязано быть в материале урока),
                # и он же лечится словарём, а не правилом (§90.1).
                # В фазе вопросов ошибку оставляем, только если она
                # ОПИРАЕТСЯ НА МАТЕРИАЛ урока:
                #   * промах по СЛОВУ (строгий is_word_miss), или
                #   * правило не про выбор слова (verb_form, word_order,
                #     preposition, aux_verb, plural) — такое не выдумаешь,
                #   * или в исправлении есть слово, которое урок УЧИЛ.
                # «worker -> a worker», «hi -> hello», «student -> learner»
                # таких слов в уроке 3.1 не было — это фантазии Аналитика
                # (§143). А «he don't -> he doesn't» остаётся: это форма.
                rule = str(item.get("rule") or "").strip().lower()
                # артикль в фазе сцены — ОТДЕЛЬНЫЙ случай (§90, 22.11.2026):
                # «the expensive phone» — ТА САМАЯ трубка из сцены, менять её
                # на «an» нельзя, а Аналитик всё равно придумывает правку.
                structured = rule not in ("word_choice", "spelling", "",
                                          "article", "determiner")
                if (lesson_mod.word_misses([item], lesson)
                        or self._correction_in_material(item, lesson)
                        or structured):
                    keep.append(item)
                else:
                    dropped.append(item)
                continue
            # 🔴 §163 (12.12.2026, живой урок 1.4): у урока-РАССКАЗА
            # сцены нет, поэтому защита §90 выше не включается, и выдумки
            # Аналитика шли прямо в базу. Не пишем правку, которая
            # спорит с материалом урока: «the phone -> a phone», когда
            # ученик ответил дословно как в рассказе («Sam has the
            # phone»).
            # Привязки к ФАЗЕ нет нарочно: правка дословной фразы
            # урока неверна в любой фазе и на любой карте. Если
            # материала с рассказом нет, оба сторожа молчат.
            if (self._contradicts_material(item)
                    or self._said_matches_material(item, said)):
                dropped.append(item)
                continue
            keep.append(item)
        if len(keep) == len(errors):
            return analysis
        print("🧹 В базу и в итог не пишем подсказки/форму: %d -> %d (%s)"
              % (len(errors), len(keep),
                 ", ".join("%s->%s" % (d.get("wrong"), d.get("correct"))
                           for d in dropped[:3])))
        data = dict(analysis)
        data["errors"] = keep
        return data

    def _clean_analysis(self, analysis, said=""):
        """Разбор, готовый И для базы, И для итога урока (§143).

        🔴 06.12.2026, живой урок 3.1. Ученик ВЕРНО ответил на все вопросы, а
        в итоге урока появилось «📝 Ошибок: 3»: student->learner,
        i-m-worker (артикль), i-say-hello->hello. Это подсказки и артикли —
        ровно то, что `_drop_soft_errors()` в базу НЕ пишет (в логе «🧹
        Подсказки/артикли в базу не пишем: 1 -> 0»).

        Причина: `_record()` чистил разбор у СЕБЯ (локальная переменная), а
        `_finish()` отдавал приложению ОРИГИНАЛ. Итог считал то, что база
        отказалась принимать. Теперь чистка одна и общая: и в базу, и в
        итог идёт ОДИН разбор.
        """
        if not (analysis and analysis.get("ok")):
            return analysis
        try:
            analysis = self._only_target_errors(analysis)
            analysis = self._drop_soft_errors(analysis, said)
            # §90.1: промах по СЛОВУ пишем как vocabulary — его лечит
            # словарь, а не правило (иначе он идёт в пробелы по грамматике).
            analysis = lesson_mod.mark_word_misses(analysis, self._lesson)
        except Exception as exc:
            print(f"⚠️ Чистка разбора не удалась: {exc}")
        return analysis

    def _record(self, user_text, response, analysis):
        """Прогресс: есть разбор Аналитика → структурно, иначе — прежняя эвристика."""
        if analysis and analysis.get("ok"):
            try:
                return profile_store.record_analysis(
                    self._with_origin(analysis), user_text, response, self.user_id)
            except Exception as exc:
                print(f"⚠️ Запись разбора не удалась: {exc}")
        return profile_store.record_from_dialogue(user_text, response, self.user_id)

    def _finish(self, user_text, response, analysis):
        """Главный поток: запись прогресса, история, статус, снятие «занят»."""
        self.busy = False
        self._emit(self.on_busy, False)

        # Разбор пишем в профиль, но служебные заметки в чат НЕ показываем:
        # ученику не нужны строки вида «📝 *Разбор: A/P · ошибок 3*» между
        # репликами Джейн. Хочешь вывести — подпишись на on_analysis.
        opening = self._opening
        self._opening = False
        if opening:
            # начало занятия: ни разбора, ни прогресса, ни «грязной» истории
            self._emit(self.on_analysis, None)
            self.history.append(f"Assistant: {response}")
            if len(self.history) > 10:
                self.history = self.history[-8:]
            self._emit(self.on_status, "● Готов", "ok")
            return

        # §143 (06.12.2026): чистка разбора ОДНА — и для базы, и для ИТОГА.
        # Раньше _record чистил разбор у себя, а итог получал оригинал и
        # считал подсказки ошибками: верные ответы давали «Ошибок: 3».
        analysis = self._clean_analysis(analysis, user_text)
        notes = self._record(user_text, response, analysis)
        if notes:
            _log.debug("прогресс: %s", notes)
        self._emit(self.on_analysis, analysis)

        self.history.append(f"Student: {user_text}")
        self.history.append(f"Assistant: {response}")
        if len(self.history) > 10:
            self.history = self.history[-8:]

        # план урока строим В ФОНЕ (после ответа) — чтобы не тормозить текст
        if self.mode == "lesson":
            self._ensure_plan_async()

        self._emit(self.on_status, "● Готов", "ok")

    @staticmethod
    def _emit(callback, *args):
        if callback is None:
            return
        try:
            callback(*args)
        except Exception as exc:
            print(f"⚠️ Ошибка в колбэке чата: {exc}")


_RUSSIAN_CHARS = set("абвгдеёжзийклмнопрстуфхцчшщъыьэюя")


def _is_russian(text):
    return any(c in _RUSSIAN_CHARS for c in (text or "").lower())
