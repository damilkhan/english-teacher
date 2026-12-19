# -*- coding: utf-8 -*-
# =========================================================
# UI/APP.PY — сборка окна English Teacher
# =========================================================
# Здесь только «клей»: создать виджеты, связать их с контроллерами,
# обновить интерфейс. Логика — в controllers/ и модулях верхнего уровня.
#
# Многопользовательский режим (вариант B):
#   • при первом запуске (профилей нет) — форма FirstRunForm;
#   • при повторном — сразу грузится последний активный профиль;
#   • кнопка «👥 Пользователи» открывает правую панель UsersPanel;
#   • прогресс обучения у каждого ученика свой (profile_store + user_id).
#
# Раскладка после редизайна:
#   фон окна — вертикальный градиент (рисуется на tk.Canvas полосками);
#   карточки («левая колонка» и правая панель) лежат на нём с отступами,
#   поэтому градиент виден по краям и в зазоре между колонками;
#   сверху карточки — градиентная шапка с заголовком и бейджем статуса.
#
# Раскладка делается через place(), потому что pack не умеет «парящие»
# карточки на градиенте. Размеры пересчитываются в _layout().
# =========================================================

import os
import sys
import queue
import re
import threading
import time
import tkinter as tk

import customtkinter as ctk

import audio_vad
import cards
import character
import commands
import cloud_chat
import config
import exam as exam_mod
import excursion
import gaps
import glossary
import intent_router
from controllers.glossary_controller import GlossaryController
import lesson as lesson_mod
import lesson_summary

# §162 (12.12.2026): облачко над роботом показывает, ЧТО идёт за процесс.
# Ученик должен видеть, что программа не висит: «думаю», «пишу итог»,
# «готовлю урок». Тексты короткие и английские — язык цели проекта.
BUBBLE_THINKING = "Wait, I'm thinking..."
BUBBLE_SUMMARY = "One moment, I'm writing your results..."
BUBBLE_LESSON = "Wait, I'm getting the lesson ready..."
BUBBLE_WAKE = "Wait, I'm waking up..."
BUBBLE_EARS = "Wait, I'm getting ready to listen..."
# Сколько секунд облачко живёт без подтверждения (страховка от зависания).
BUBBLE_MAX_SECONDS = 40.0


def _progress_show(app, text=BUBBLE_THINKING, seconds=BUBBLE_MAX_SECONDS):
    """Показать облачко «чем занят робот» (§162).

    Функция МОДУЛЯ, а не метод: заглушки в тестах собирают приложение как
    SimpleNamespace и привязывают только нужные методы. Обращение через
    self к новому методу роняло бы такие тесты (AttributeError).
    """
    fn = getattr(app, "_bubble", None)
    if fn is None:
        return False
    try:
        return bool(fn(text, seconds))
    except Exception as exc:                       # noqa: BLE001
        print("⚠️ Облачко не показалось: %s" % exc)
        return False


def _progress_hide(app, only=None):
    """Убрать облачко (тоже без падений на заглушках) — §162."""
    fn = getattr(app, "_bubble_off", None)
    if fn is None:
        return False
    try:
        return bool(fn(only))
    except Exception as exc:                       # noqa: BLE001
        print("⚠️ Облачко не убралось: %s" % exc)
        return False
import loop_form
import loop_progress
import loop_tasks
import model_registry
import photo_check
import phrases
import picture_task
import profile_store
import ru_text
import stats_store
import progress_map
import reactions
import server_manager
import translate
import word_gate
import word_drill
import translate_task
import lesson_material
import settings_store
import sfx
import stt_context
import story_ru
import stt_engine
import theme
import tts
import user_manager
import vocabulary
import vocab_lines
from controllers.chat_controller import ChatController
from controllers.dispatcher import Dispatcher
from controllers.lesson_controller import LessonController
from controllers.server_waiter import ServerWaiter
from controllers.level_test_controller import LevelTestController
from controllers.recording_controller import RecordingController
from controllers.server_monitor import ServerMonitor
from controllers.vocabulary_controller import VocabularyController
from controllers.words_lesson_controller import WordsLessonController
from llm_client import LLMClient
from roles.analyst import Analyst
from roles.planner import Planner
from ui import fonts as ui_fonts
from ui import gradient
from ui.first_run import FirstRunForm
from ui.panels.block_panel import BlockPanel, VOCAB_RESULT
from ui.panels.boot_panel import BootPanel
from ui.panels.level_test_panel import LevelTestPanel
from ui.panels.settings_panel import SettingsPanel
from ui.panels.users_panel import UsersPanel
from ui.panels.vocab_panel import VocabPanel
from ui.widgets.chat_view import ChatView
from ui.widgets.excursion import ExcursionGuide
from ui.widgets.control_bar import ControlBar
from ui.widgets.info_bar import InfoBar
from ui.widgets.input_bar import InputBar
from ui.widgets.hint_bar import HintBar
from ui.widgets.story_bar import StoryBar
from ui.widgets.chip_builder import ChipBuilder
from ui.widgets.lesson_bar import LessonBar
from ui.widgets.map_view import MapView
from ui.widgets.visualizer import AudioVisualizer

# --- состояние сервера → текст и цвет бейджа ---
STATUS_TEXT = {
    "ready": "● Готов",
    "loading": "● Модель загружается…",
    "offline": "● Сервер не запущен",
}
STATUS_COLOR = {"ready": "ok", "loading": "warn", "offline": "err"}

# Пока в фоне грузится модель распознавания (Whisper) — отдельный статус,
# иначе бейдж показывал «Готов», хотя микрофон ещё не готов работать.
STT_LOADING_TEXT = "● Готовлю распознавание…"

SETUP_HINT = ("✋ Чтобы начать, заполни профиль: имя и пол. "
              "Нажми «👥 Пользователи», затем ✏️ у активного профиля.")
LEVEL_TEST_NOTE = "🎯 Уровень определён: %s. Подстрою уроки под него."
NOT_READY_LOADING = "⏳ Модель ещё загружается — подожди несколько секунд и попробуй снова."
NOT_READY_OFFLINE = "❌ LLM-сервер не отвечает. Подробности в logs\\llama-server.log"
LOCKED_TEXT_NOTE = ("🎤 На этом уроке говори в микрофон: английское сообщение не "
                    "отправляется. Не помнишь слово — напиши его по-русски и нажми "
                    "«💡 Перевести».")
BLOCK_LOCKED_NOTE = "🔒 Этот блок ещё закрыт — сначала пройди предыдущий."

LESSON_LOCKED_NOTE = "🔒 Этот урок ещё закрыт — начни с открытого."

EXAM_NO_HINT_NOTE = ("🎯 Идёт экзамен: подсказок нет. Скажи ответ вслух — "
                     "слово по-русски здесь не подскажу.")
ALL_LESSONS_NOTE = ("🎉 Вся карта «Пустыня» пройдена! Дальше — свободное общение: "
                   "говорим на любые темы.")

HERO_HEIGHT = 92
PANEL_WIDTH = 400     # ширина правой панели: даже длинное «Имя Фамилия» видно целиком
TITLE_POS = (22, 17)        # заголовок шапки (x, y) внутри шапки
SUBTITLE_POS = (24, 50)     # подпись под заголовком
BADGE_MARGIN = 18           # отступ пилюли от правого края шапки
TITLE_EMOJI = "🎙️"
TITLE_TEXT = "ИИ-ПРЕПОДАВАТЕЛЬ"
# Заголовок окна и подпись шапки собираются из НАЗВАНИЯ приложения
# (config.APP_NAME) и имени преподавателя у активного ученика (поле профиля
# teacher_name, пусто → config.TEACHER_NAME). Раньше здесь были зашиты
# «English Teacher — Jane» и «Джейн · локальный преподаватель».


def window_title(teacher_name=""):
    """Заголовок окна: «Verbot — ИИ-преподаватель английского» (или с именем).

    Если имя преподавателя совпадает с названием приложения (обычный случай,
    имя по умолчанию), второй раз его не пишем: «Verbot — Verbot» выглядит
    как ошибка.
    """
    app = str(getattr(config, "APP_NAME", "Verbot") or "Verbot").strip() or "Verbot"
    teacher = str(teacher_name or "").strip() or app
    if teacher.lower() == app.lower():
        return "%s — ИИ-преподаватель английского" % app
    return "%s — %s" % (app, teacher)


def subtitle_text(teacher_name=""):
    """Подпись шапки, пока имени ученика нет: «Verbot · локальный преподаватель…»."""
    teacher = str(teacher_name or "").strip() or str(
        getattr(config, "TEACHER_NAME", "Verbot") or "Verbot").strip() or "Verbot"
    return "%s · локальный преподаватель английского" % teacher
INITIAL_STATUS = ("● Проверяю сервер…", "muted")
CHARACTER_WIDTH = 300        # ширина робота по умолчанию, px (см. config.ROBOT_WIDTH)
ROBOT_GAP = 12              # воздух между роботом и блоком ввода/кнопок
REDRAW_DELAY_MS = 90

# Подписи разбора Аналитика для тонкой строки «учительского» вида.
MOVE_TYPE_RU = {"Q": "вопрос", "A": "ответ", "S": "реплика", "F": "отклик", "O": "прочее"}
MOVE_STATUS_RU = {"A": "✔ принято", "P": "⚠ доработать"}

# Подписи ошибок для вкладки «Профиль».
MISTAKE_WORD = {"grammar": "грамматика", "vocabulary": "лексика",
                "pronunciation": "произношение"}


def profile_summary(user, profile, map_progress=(0, 0), location_title=""):
    """Строки сводки для вкладки «Профиль»: [(заголовок, значение), …].

    Чистая функция (без Tk) — её удобно проверять тестами и пересобирать
    при смене ученика/темы, не трогая логику окна.

    location_title — название локации, где ученик сейчас (раньше здесь
    жёстко стояла «Пустыня», и в городе профиль тоже писал «Пустыня»).
    """
    user = user or {}
    profile = profile or {}
    out = []

    name = str(user.get("name") or "").strip() or "Ученик"
    avatar = user_manager.display_avatar(user.get("avatar"))
    out.append(("Ученик", "%s %s" % (avatar, name)))
    # §174: уровень — ПО КАРТЕ (где ученик сейчас), тест — запасной путь.
    level = user.get("level")
    try:
        level = progress_map.student_level(profile, user) or level
    except Exception:                        # noqa: BLE001
        pass
    out.append(("Уровень", user_manager.level_label(level)))
    try:
        done, total = int(map_progress[0]), int(map_progress[1])
    except Exception:
        done, total = 0, 0
    map_title = str(location_title or "").strip() or "Пустыня"
    out.append(("Карта «%s»" % map_title,
                "пройдено блоков: %d из %d" % (done, total)))
    out.append(("Занятий с %s" % user_manager.teacher_name(user),
                str(profile.get("total_lessons", 0))))

    mistakes = profile.get("mistakes") or {}
    counts = []
    for key in ("grammar", "vocabulary", "pronunciation"):
        items = mistakes.get(key) or []
        if items:
            counts.append("%s %d" % (MISTAKE_WORD.get(key, key), len(items)))
    out.append(("Ошибки", " · ".join(counts) if counts else "пока нет"))

    weak = profile.get("weak_topics") or []
    topics = [str(w.get("topic")) for w in weak if isinstance(w, dict) and w.get("topic")]
    if topics:
        out.append(("Слабые темы", ", ".join(topics[:5])))

    vocab = [card for card in (profile.get("vocabulary") or [])
             if isinstance(card, dict)]
    if vocab:
        known = vocabulary.stats(vocab)
        out.append(("Слова", "всего %d · к повторению %d · выучено %d"
                    % (known["total"], known["due"], known["learned"])))

    strengths = profile.get("strengths") or []
    if strengths:
        out.append(("Сильные стороны", "удачных реплик: %d" % len(strengths)))

    recent = []
    for key in ("grammar", "vocabulary", "pronunciation"):
        for item in (mistakes.get(key) or [])[-5:]:
            if not isinstance(item, dict):
                continue
            wrong = str(item.get("wrong") or "").strip()
            correct = str(item.get("correct") or "").strip()
            if wrong and correct:
                recent.append("%s → %s" % (wrong, correct))
    if recent:
        out.append(("Последние ошибки", "\n".join(recent[-5:])))
    return out


# Просьба рассказать историю/сказку — включает «режим рассказа» (в конце
# Джейн закрывает глаза на пару секунд). Ищем и по-русски, и по-английски.
import re as _re

_STORY_RE = _re.compile(r"\b(story|stories|tale|fairytale|fairy\s*tale|"
                         r"сказк|истори|расскаж|поведа)", _re.IGNORECASE)


# Просьба «давай слова / повторим слова» — открыть окно слов, а НЕ урок.
# Нужны ОБА признака: тема (слова/карточки) И действие (учить/повторить).
# Иначе одно слово «слово» в поле ввода уходило бы в окно вместо перевода.
_WORDS_TOPIC_RE = _re.compile(r"\b(words?|vocabulary|word\s*cards?)\b|слов|лексик|"
                              r"карточк", _re.IGNORECASE)
_WORDS_ACTION_RE = _re.compile(r"\b(learn|repeat|study|practice|practise|review|revise|"
                               r"quiz|test)\w*\b|let's|lets|"
                               r"повтор|уч(и|им|ить)|тренир|занима|давай|"
                               r"покаж|начн", _re.IGNORECASE)


def _asks_for_words(text):
    """Просит ли ученик позаниматься словами («давай повторим слова»)."""
    value = str(text or "")
    if not value.strip():
        return False
    return bool(_WORDS_TOPIC_RE.search(value) and _WORDS_ACTION_RE.search(value))


# §65 (10.11.2026): проверка СМЫСЛА моделью. Решение ученика 109 — не
# придираться к словам. Спрашиваем только в момент промаха и только когда
# старую ошибку в реплике нет: модель не должна оправдать промах.
# §77 (12.11.2026): замер на 86 парах x 3 прогона (tools/eval_meaning.py).
# Старый промпт (просто «другие слова — нормально») давал 91,5 %, но резал
# ЛОМАНУЮ речь: 5 из 12 верных по смыслу реплик получали «повтори»
# («how much cost?», «I have headache», «it too expensive»). Это прямо вредит
# ученику A2: он и так говорит с ошибками, а его просят повторить верное.
# Новый промпт разделяет два шага: сначала «что человек ИМЕЛ В ВИДУ»
# (грамматику игнорируем), потом сравнение. Точность 96,3 %, ложных SAME
# (главная опасность: похвалить за неверный смысл) — НОЛЬ, время 0,17 с.
# Вариант «ошибки не меняют смысл» одной строкой дал ложные SAME — отброшен.
MEANING_PROMPT = (
    "You compare two English sentences said by an A2 learner of American"
    " English. The target is the correct textbook sentence. The student speaks"
    " aloud and makes mistakes.\n"
    "Step 1: guess what the student MEANT, ignoring grammar, missing small"
    " words, wrong tense or word order.\n"
    "Step 2: answer SAME if that meaning matches the target, DIFFERENT if it"
    " does not.\n"
    "A grammar mistake alone is never DIFFERENT. Only a different thing, person,"
    " place, time, opposite meaning or a different question is DIFFERENT.\n"
    "Answer only SAME or DIFFERENT, nothing else.")


def _meaning_verdict(raw):
    """Ответ модели одним словом: True — тот же смысл, False — нет, None — не понять."""
    text = str(raw or "").strip().upper()
    if not text:
        return None
    if "DIFFERENT" in text or text.startswith("NO"):
        return False
    if "SAME" in text or text.startswith("YES"):
        return True
    return None


def _mark_pair_done(wrong, correct, user=None):
    """Фраза сказана ВЕРНО — в разминку её больше не берём (§85).

    Решение ученика 16.11.2026: «если я повторил правильно — оно больше не
    должно появляться». Раньше отметка ставилась только по правилу
    библиотеки, а у пары без правила её не было вовсе: одна и та же фраза
    шла первой на каждом запуске (6 раз подряд в логе).
    """
    if not str(correct or "").strip():
        return False
    try:
        import stats_store
        state = stats_store.pair_mastered(wrong, correct,
                                         (user or {}).get("id"))
    except Exception as exc:
        print("⚠️ Отметка разминки не записалась: %s" % exc)
        return False
    if state:
        print("🏅 Фраза отработана: %r -> %r (больше не спрашиваем)"
              % (str(wrong or ""), str(correct or "")))
        return True
    return False


def _said_old_error(wrong, text):
    """Звучит ли СТАРАЯ ошибка в реплике? Тогда модель не зовём (§65)."""
    try:
        old = lesson_mod._flat(wrong)
        said = lesson_mod._flat(text)
    except Exception:
        return False
    if not old:
        return False
    if old in said:
        return True
    # стяжки: «I wanna see» — это всё ещё старая ошибка «want to see»
    try:
        return bool(lesson_mod.same_meaning(text, wrong))
    except Exception:
        return False


def _asks_for_story(text):
    """Просит ли ученик рассказать историю/сказку."""
    return bool(_STORY_RE.search(str(text or "")))

class _Tabview(ctk.CTkTabview):
    """CTkTabview, который зовёт command и при ПРОГРАММНОМ set().

    Штатный CTkTabview дёргает command только по клику мыши (значение
    передаётся с флагом from_button_callback). Из-за этого переключение
    вкладки кодом (tabs.set("Карта")) не будило карту. Здесь мы просто
    дублируем вызов command после смены вкладки.

    🔴 05.12.2026 (живой баг «вкладка Слова пустая при первом нажатии»):
    CTkTabview.set() делает ещё и
        self.after(100, lambda: self._grid_forget_all_tabs(exclude_name=name))
    то есть через 100 МС прячет все вкладки, кроме выбранной ТОГДА.
    Если ученик за эти 100 мс успел нажать другую вкладку, спрячется
    ровно та, которую он открыл: пустая вкладка до следующего клика.
    Замер: logs/_probe_vocab_race.py — кадр «Слова» manager='',
    картинка пустая, возврат лечит. Лечение ниже: отложенное забывание
    всегда исключает ТЕКУЩУЮ вкладку, а не устаревшую.
    """

    def set(self, name):
        super().set(name)
        # Сразу ставим текущую вкладку на место: до отложенного вызова
        # CTk вкладка должна быть видна ВСЕГДА.
        try:
            self._set_grid_current_tab()
        except Exception:
            pass
        command = getattr(self, "_command", None)
        if command is not None:
            try:
                command(name)
            except Exception:
                pass

    def _grid_forget_all_tabs(self, exclude_name=None):
        """Спрятать все вкладки, КРОМЕ ТЕКУЩЕЙ (а не кроме устаревшей).

        CTk зовёт этот метод с задержкой 100 мс и передаёт имя, выбранное
        в момент set(). К этому времени ученик мог переключить вкладку
        сам — и пряталась та, что он открыл (живой баг 05.12.2026).
        Берём текущую вкладку из состояния, а переданное имя — только
        если текущей почему-то нет.
        """
        current = str(getattr(self, "_current_name", "") or "")
        return super()._grid_forget_all_tabs(
            exclude_name=current or exclude_name)


class EnglishTeacherApp:
    def __init__(self):
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        # Шрифт чата подключаем ДО создания окна: Tk читает список семейств
        # один раз, и шрифт, добавленный позже, может остаться невидимым.
        # Режим FR_PRIVATE — только для нашего процесса, в систему не ставим.
        try:
            ui_fonts.register_font(getattr(config, "CHAT_FONT_FILE", ""))
        except Exception as exc:
            print("ℹ️ Шрифт чата не подключён: %s" % exc)

        self.current_theme = config.DEFAULT_THEME
        self.palette = theme.palette(self.current_theme)
        self.mode = config.DEFAULT_MODE
        self.current_model_id = settings_store.get_selected_model_id()
        self.current_lang = "en"
        self._jane_mark = None     # метка последней реплики Джейн (для повтора)
        # метка ВСТУПИТЕЛЬНОЙ реплики: по ней после теста уровня ЗАМЕНЯЕТСЯ
        # строка «уровень пока не определён» (второй реплики не появляется)
        self._greeting_mark = None
        self.panel_visible = False
        self.active_panel = None      # "settings" | "users" | None
        self.busy = False
        self._speech_busy = False    # идёт озвучка: модель на перевод не зовём
        # §105 (02.12.2026): ОДНА очередь реплик бота. Раньше каждая реплика
        # озвучивалась своим потоком, и tts.speak() в начале ГЛУШИЛ
        # предыдущую — отсюда «объявил новое задание, а потом похвалил за
        # прошлое» и обрывы на полуслове. Теперь всё говорится ПО ОЧЕРЕДИ:
        # сначала до конца то, что относилось к прошлому заданию, потом новое.
        self._speech_q = queue.Queue()
        threading.Thread(target=self._speech_worker, daemon=True).start()
        # §41: состояние, которое МЫ поставили ради движения рта во время речи
        self._face_auto = None
        self.server_state = "offline"
        self.server_ready = False
        self.stt_state = "loading"      # loading | ready | error
        self.stt_ready = False
        self._status_text, self._status_color = INITIAL_STATUS
        self._last_speaker = "jane"     # чей цвет на эквалайзере
        self._last_char_level = -1.0    # последний уровень, отданный лицу
        self._last_char_speaker = ""
        self._story_end_at = 0.0      # когда закончили рассказ (защита от повтора)
        # «Сейчас идёт рассказ»: включается уроком-аудированием ИЛИ просьбой
        # ученика («расскажи историю»). Только тогда в конце речи Джейн
        # закрывает глаза на 3 с — иначе это делал бы любой длинный ответ.
        self._story_context = False
        self.reactions = reactions.ReactionTracker()   # 3 промаха → похвала
        self._mood_plan = None          # план эмоций текущей реплики
        # лицо во время речи меняется по КОЛБЭКАМ из tts.py (начало звука
        # очередного куска), поэтому «сколько уже прозвучало» не считаем
        # эталон для сверки произношения: последняя английская подсказка
        # переводчика (ученик должен произнести её вслух) и время её появления
        self._pron_ref = ""
        self._pron_at = 0.0
        # (слово, значение) карточки словаря, чей пример стал эталоном:
        # при вердикте GOOD именно ей начисляем «+1» (см. _vocabulary_success)
        self._pron_card = None
        self._hero_fonts = {}      # заполним ниже, после создания окна

        # ---------- звуки (просьба ученика 05.12.2026) ----------
        # Щелчок на кнопках, свой звук на верный ответ и на промах,
        # отдельный — на конец урока. Выключатель — в «Настройках».
        # Звуки синтезируются в data/sfx/ сами: в git их нет.
        try:
            sfx.set_enabled(settings_store.get_sfx())
            sfx.install_ctk(ctk)      # перехват ДО создания кнопок
            sfx.build_all()
        except Exception as exc:          # noqa: BLE001
            print("ℹ️ Звуки не подключились: %s" % exc)

        # ---------- окно ----------
        self.window = ctk.CTk()
        self.window.title(window_title())
        self.window.geometry("1160x760")
        # минимальная высота уменьшена: при 620 px всё помещается целиком
        # (шапка + эквалайзер + чат + поле ввода + кнопки)
        # минимум по ширине: при широкой панели нижней панели кнопок ещё хватает
        # места (иначе «Настройки»/«Пользователи» уезжали за край карточки)
        self.window.minsize(1040, 620)
        self.window.configure(fg_color=self.palette["window"])

        # шрифты подбираем, когда окно уже есть (нужен список семейств системы)
        theme.resolve_fonts(self.window)
        self._hero_fonts = theme.pillow_fonts()   # и файлы для отрисовки шапки

        # ---------- фон: градиент на Canvas ----------
        self._bg_job = None
        self._hero_cache = (None, None)
        self.base = tk.Canvas(self.window, highlightthickness=0, bd=0,
                              bg=self.palette["grad_top"])
        self.base.pack(fill="both", expand=True)
        self.base.bind("<Configure>", self._on_base_resize)

        # ---------- передача вызовов в главный поток ----------
        self.dispatcher = Dispatcher(schedule=self.window.after,
                                    cancel=self.window.after_cancel)
        self.dispatcher.start()

        # ---------- активный пользователь ----------
        # Заготовка профиля создаётся даже без формы, но считается НЕПОЛНОЙ:
        # пока профиль не заполнен (имя + пол), общение с Джейн недоступно.
        self.current_user = self._resolve_user()
        self.profile_ready = user_manager.is_complete(self.current_user)
        self.window.title(self.window_title())   # имя преподавателя из профиля
        profile_store.set_active_user(self.current_user["id"])
        print("👤 Активный профиль: #%s %s (полный: %s)"
              % (self.current_user["id"], self.current_user["name"], self.profile_ready))

        # ---------- железо и сеть ----------
        self.vad = audio_vad.AudioVAD()
        # Модель грузится В ФОНЕ (preload ниже): иначе старт окна «замирал»
        # на десятки секунд, пока Whisper читается с диска.
        self.stt = stt_engine.STTEngine(on_state=self._on_stt_state,
                                        hotwords_provider=self._stt_hotwords)
        self.llm = LLMClient()
        # перевод RU→EN для подсказки (наша же модель: ~0.3 с на фразу)
        self.translator = translate.Translator(
            self.llm, max_tokens=getattr(config, "TRANSLATE_MAX_TOKENS", 90))
        # подсказки-переводы по наведению (25.10.2026): словарь в памяти +
        # файловый кэш data/glossary.json; модель зовётся ТОЛЬКО в паузах
        self.glossary = glossary.Glossary(llm=self.llm)
        self.glossary_controller = GlossaryController(
            self.glossary, is_idle=self._glossary_idle)

        # ---------- контроллеры ----------
        # роль-Аналитик: разбирает реплики ученика в режиме урока
        analyst = Analyst(self.llm) if config.ANALYST_ENABLED else None
        # роль-Планировщик: короткий план урока (в промпт Учителя)
        planner = Planner(self.llm) if config.PLANNER_ENABLED else None
        self.chat = ChatController(llm=self.llm, dispatch=self._dispatch,
                                   mode=self.mode, lang=self.current_lang,
                                   user_id=self.current_user["id"],
                                   analyst=analyst, planner=planner)

        # Облачная болтовня (05.12.2026): только «Свободное общение».
        self._refresh_cloud_client()

        self.chat.on_message = self.add_message
        self.chat.on_status = self._set_status
        self.chat.on_busy = self._set_busy
        self.chat.on_response = self._on_response
        self.chat.on_analysis = self._on_analysis   # разбор → строка над вводом
        self.chat.on_plan = self._on_plan           # план урока → туда же

        # ---------- тест уровня (адаптивный, любой активной моделью) ----------
        self.level_test = LevelTestController(dispatch=self._dispatch)

        # ---------- повторение слов (окно «Повторение», этап B) ----------
        # Заход собирает VocabularyController (без Tk), окно только показывает.
        # Открывает его сама Джейн при запуске — см. maybe_review_vocabulary.
        self.vocab = VocabularyController(user_id=self.current_user["id"])
        self.vocab_panel = None        # открытое окно повторения (или None)
        self._vocab_wanted = False     # повторение ждёт готовности распознавания
        # окно открыто ПОСЛЕ автозапуска (при старте) — урок взведём, когда
        # его закроют. Для захода с карты этот флаг остаётся False.
        self._arm_after_vocab = False
        # Дрилл перед сценой (09.11.2026): сцена не умеет дрилл в сессии,
        # поэтому одна фраза из прошлой ошибки спрашивается ДО сцены.
        self._scene_drill = None

        self.recorder = RecordingController(
            vad=self.vad, stt=self.stt, dispatch=self._dispatch,
            on_status=self._set_status,
            on_recording_changed=self._on_recording_changed,
            on_recognized=self._on_recognized,
        )

        # ---------- занятие по карте ----------
        # Держит текущую сессию урока (lesson.LessonSession); логика правил —
        # в lesson.py, интерфейс — здесь.
        self.lesson = LessonController(
            dispatch=self._dispatch,
            on_started=self._on_lesson_started,
            on_reply=self._on_lesson_reply,
            on_finished=self._on_lesson_finished,
            on_aborted=self._on_lesson_aborted,
        )
        self._pending_lesson = None      # урок, ждущий готовности распознавания
        # Автозапуск урока (Джейн сама ведёт занятие): взведён — следующая
        # реплика ученика начнёт следующий урок по карте (решение §14.5).
        self._auto_lesson_armed = False
        self._auto_lesson_used = False   # одна попытка за запуск
        self._excursion = None           # §201: экскурс-гид
        # Чат-диспетчер (05.12.2026): таймер паузы и ожидающий урок
        self._dispatch_job = None
        self._dispatch_lesson = ""
        # Отложенное действие, ждущее LLM-сервер (см. _run_when_server_ready)
        self._server_task = None
        # Задание с картинкой в конце урока: данные фото (тема, порог букв)
        # или None. Пока не None, реплика ученика проверяется по порогу и
        # в модель НЕ уходит (порог жёсткий, решение ученика 25.10.2026).
        self._picture = None
        # Ответ учителя ещё В ПУТИ: ученик отправил реплику, модель думает.
        # Если эта реплика закрывает урок, итог и задание с фото ждут её ответа
        # (баг 25.10.2026: итог влезал РАНЬШЕ реплики и обрывал озвучку).
        self._reply_in_flight = False
        # Урок ЗАКРЫТ по зачёту задания, но фото-задание ещё не показано.
        # Пока флаг стоит, реплики ученика в модель НЕ уходят: иначе он'успевал
        # ответить на вопрос, который бот задал уже после конца урока, и фото
        # выскакивало посреди его ответа (живой баг 05.11.2026, урок 2.2).
        self._lesson_closing = False
        # Какую фразу мы УЖЕ просили повторить (фаза «ждём повтор», §36b).
        # Без этого приложение просило бы одно и то же на каждый разбор.
        self._asked_repeat = ""
        self._model_pending = None      # §133: модель, отложенная до конца урока
        self._deferred_finish = None    # сессия урока, ждущая конца ответа
        # ...и до какого момента ждём конца ОЗВУЧКИ (баг 26.10.2026: итог
        # показывался, пока реплика ещё звучала, и глушил её).
        self._deferred_deadline = None
        # §36: задания урока. _lesson_payload — словарь урока для промпта
        # (title/topic/task/exam + номер задания и фаза), _last_student_text —
        # за какую реплику пришёл разбор Аналитика (зачёт по варианту Б).
        self._lesson_payload = None
        self._last_student_text = ""

        # ---------- карта прогресса ----------
        # curriculum.json читаем ОДИН раз: карта и вкладка «Профиль»
        # берут данные отсюда (см. progress_map.ProgressMap)
        self.progress_map = progress_map.ProgressMap()
        self.map_view = None

        # ---------- интерфейс ----------
        self._build_ui()

        self.monitor = ServerMonitor(
            on_state=self._on_server_state,
            schedule=self.window.after,
            cancel=self.window.after_cancel,
        )

        # ---------- старт ----------
        # Файл прогресса заводим молча: раньше здесь появлялась третья
        # вступительная реплика «📊 Создан профиль ученика…», и чат встречал
        # ученика тремя абзацами (решение 22.10.2026 — оставить приветствие
        # и строку уровня, всё остальное лишнее).
        profile_store.ensure_profile(self.current_user["id"])
        self.check_server()
        self.monitor.start()
        self.stt.preload()                      # Whisper — в фоне, окно не ждёт
        # Соединение с edge-tts тоже «холодное» в первые секунды после запуска
        # (замер: 1-й запрос до 7 с, потом 1.0–1.3 с) — греем его ЗАРАНЕЕ,
        # иначе первая реплика Джейн обрывается долгой паузой посреди фразы.
        # Голос берём из settings.json ДО прогрева: иначе прогрев скачает
        # mp3 голосом по умолчанию, а ученик выбрал другой (26.10.2026).
        tts.set_voice(settings_store.get_voice_en())
        tts.warmup_async()
        self.window.after(60, self._redraw)     # первая отрисовка после раскладки
        self.window.after(120, self._visual_tick)   # эквалайзер: кто говорит
        self._refresh_input_state()             # чат закрыт, пока нет профиля/модели
        # неполный профиль → обязательная форма; иначе (нет уровня) — тест
        self.window.after(200, self._first_run_flow)

    # =====================================================
    # Пользователи
    # =====================================================
    @property
    def teacher_name(self):
        """Как зовут преподавателя у активного ученика (по умолчанию Verbot).

        Имя живёт В ПРОФИЛЕ (поле teacher_name): ученик называет преподавателя
        сам, и это его личный выбор. Пусто → config.TEACHER_NAME.
        """
        return user_manager.teacher_name(self.current_user)

    def window_title(self):
        """Заголовок окна для ЭТОГО ученика (лаунчер добавляет свои пометки)."""
        return window_title(self.teacher_name)

    def _resolve_user(self):
        """Активный профиль: последний из profiles/ либо НЕПОЛНАЯ заготовка.

        Форму здесь НЕ показываем: за неё отвечает _first_run_flow (после
        сборки окна). Так один путь и для первого запуска, и для «пустого»
        профиля — оба обязаны задать имя и пол.
        """
        users = user_manager.list_users()
        if users:
            return user_manager.get_last_user() or users[0]
        # профилей нет — заготовка (complete=False), её заполнит форма
        return (user_manager.create_user("Ученик", "other", None, None, "", "🙂",
                                         complete=False)
                or user_manager.get_last_user())

    # =====================================================
    # Гейт: обязательный профиль + готовность сервера
    # =====================================================
    def _first_run_flow(self):
        """После старта: заполнить профиль → дождаться модели → тест уровня."""
        self._refresh_input_state()
        if not self.profile_ready:
            self._prompt_profile_setup()
            return
        self._after_profile_ready()

    def _after_profile_ready(self):
        """Профиль полон: показать экран загрузки модели и предложить тест.

        Пока сервер грузится — модальный экран BootPanel (он сам закроется,
        когда модель готова; можно «продолжить без модели»). Тест уровня
        запускаем только при готовом сервере (он умеет ждать, но два окна
        ожидания подряд — лишнее).
        """
        if not self.server_ready and self.server_state == "loading":
            BootPanel.ask(self.window, self.palette, self.check_server)
        self._refresh_input_state()
        if self.server_ready and not (self.current_user or {}).get("level"):
            self.window.after(300, lambda: self._level_test_then_vocab())
        else:
            self.window.after(300, self._review_then_arm)

    def _level_test_then_vocab(self):
        """Порядок запуска: вводный тест уровня → повторение слов.

        Тест модальный (wait_window), поэтому строка после него выполняется
        только когда окно теста закрыто — два окна не наложатся.
        """
        try:
            self.run_level_test((self.current_user or {}).get("id"))
        finally:
            self._review_then_arm()

    def _prompt_profile_setup(self):
        """Обязательная форма: без имени и пола общение с Джейн запрещено."""
        user = self.current_user or {}
        data = FirstRunForm.ask(self.window, self.palette)     # режим «первого запуска»
        if not data:
            self.add_message(self.teacher_name, SETUP_HINT)
            return

        target = user.get("id")
        if target:
            user_manager.update_user(target, dict(self._form_profile(data), complete=True))
        else:
            created = user_manager.create_user(**self._form_profile(data), complete=True)
            target = created["id"] if created else None
        if not target:
            self.add_message(self.teacher_name, SETUP_HINT)
            return

        self.current_user = user_manager.get_user(target) or self.current_user
        self.profile_ready = user_manager.is_complete(self.current_user)
        profile_store.set_active_user(target)
        profile_store.ensure_profile(target)
        self.chat.set_user(target)
        self.vocab.user_id = target       # слова копятся у нового профиля
        self.chat_view.clear()
        self.info_bar.clear()
        self._show_greeting()
        self._refresh_hero()
        self._refresh_input_state()
        self._refresh_side_views()
        self._after_profile_ready()

    def _refresh_input_state(self):
        """Поле ввода активно только при ПОЛНОМ профиле и готовом сервере."""
        ready = bool(self.profile_ready and self.server_ready)
        if not self.profile_ready:
            hint = "Заполни профиль"
        elif not self.server_ready:
            hint = "Загружаю модель…"
        else:
            hint = ""
        self.input_bar.set_enabled(ready, hint)

    @staticmethod
    def _form_profile(data):
        """Поля профиля из формы. Уровень НЕ берём: его ставит вводный тест,
        поэтому у нового профиля уровень остаётся «не определён»."""
        return {
            "name": data["name"], "name_latin": data.get("name_latin") or "",
            "gender": data["gender"], "age": data["age"],
            "goal": data.get("goal", ""), "avatar": data.get("avatar"),
            # как ученик называет преподавателя (пусто → config.TEACHER_NAME)
            "teacher_name": data.get("teacher_name") or "",
            # §177: галочка «режим разработки» из формы (все карты открыты)
            "dev": bool(data.get("dev")),
        }

    def _greeting(self):
        """Вступительная реплика: приветствие + строка уровня.

        Решение ученика (22.10.2026): вступительного текста было слишком много
        (три абзаца), а строка «уровень пока не определён» после теста
        оставалась висеть рядом с новой «уровень определён: A2». Теперь три
        короткие строки (третья — о том, что бот умеет, 05.12.2026), и строка
        уровня ЗАМЕНЯЕТСЯ на месте (см.
        _update_greeting_level), а не дописывается второй репликой.
        """
        u = self.current_user or {}
        lines = ["%s Привет, %s! Я %s, твой преподаватель английского."
                 % (user_manager.display_avatar(u.get("avatar")),
                    u.get("name") or "друг", self.teacher_name)]
        level = self._student_level(u)          # §174: уровень по карте
        if level:
            lines.append("🎯 Твой уровень: %s — задания подберу под него." % level)
        else:
            lines.append("🎯 Уровень пока не определён — пройдём вводный тест, "
                         "и я подстроюсь.")
        # 🧭 05.12.2026 (просьба ученика): бот не просто здоровается, а сразу
        # говорит, ЧТО УМЕЕТ, и спрашивает, с чего начать. Это заодно учит
        # ученика, что чат — диспетчер: можно просить словами, а не искать
        # кнопку. Третья строка намеренно КОРОТКАЯ (22.10.2026: вступление
        # не должно быть простынёй — всего ≤ 40 слов, проверяет test_greeting).
        lines.append("🧭 Куда двинемся: урок, твой прогресс, правило английского "
                     "или просто разговор? Скажи своими словами, чего хочется, — "
                     "я пойму.")
        return "\n".join(lines)

    def _hero_subtitle(self):
        """Подпись шапки: аватар + имя + уровень активного ученика."""
        u = self.current_user or {}
        name = str(u.get("name") or "").strip()
        if not name:
            return subtitle_text(self.teacher_name)
        sub = "%s %s" % (user_manager.display_avatar(u.get("avatar")), name)
        sub += " · уровень %s" % user_manager.level_label(
            self._student_level(u))
        return sub

    def _refresh_hero(self):
        """Шапка — КАРТИНКА (кэш _hero_cache): после смены данных сбрасываем кэш."""
        self._hero_cache = (None, None)
        try:
            self._redraw()
        except Exception as exc:
            print(f"⚠️ Шапка не обновилась: {exc}")

    def select_user(self, user_id, force=False):
        """Сделать профиль активным: контроллер, история и прогресс — его.

        force=True — перечитать профиль, даже если id СОВПАДАЕТ. Это нужно
        после удаления: новый профиль занимает освободившийся слот и получает
        тот же id, а прежняя проверка «id тот же» молча выходила — в памяти
        оставался УДАЛЁННЫЙ ученик (в шапке висел его уровень, история и
        прогресс не переключались).
        """
        if not force and user_id == (self.current_user or {}).get("id"):
            return
        user = user_manager.get_user(user_id)
        if not user:
            return
        if self.lesson.is_active:
            # занятие принадлежит прошлому ученику — прерываем, не засчитывая
            self._pending_lesson = None
            self.lesson.abort()
            self.lesson.reset()
        self.current_user = user
        self.profile_ready = user_manager.is_complete(user)
        user_manager.set_last_user(user_id)
        profile_store.set_active_user(user_id)
        profile_store.ensure_profile(user_id)
        self.chat.set_user(user_id)         # сброс истории диалога
        try:
            self.reactions.reset()          # у нового ученика свой счёт
        except Exception:
            pass
        self._story_context = False
        self._vocab_wanted = False
        self._close_excursion()   # §201: экскурс прежнего ученика — прочь
        self._arm_after_vocab = False
        self._auto_lesson_armed = False   # у нового ученика свой автозапуск
        self._auto_lesson_used = False
        self.vocab.user_id = user_id      # слова следующего ученика — его
        # имя преподавателя живёт в ПРОФИЛЕ: у другого ученика оно может быть
        # своим, поэтому заголовок окна обновляем вместе со всем остальным
        self.window.title(self.window_title())
        self.chat_view.clear()
        self.info_bar.clear()
        self._show_greeting()
        self._refresh_hero()
        self._refresh_input_state()
        self._refresh_side_views()
        if self.users_panel is not None:
            self.users_panel.refresh(user_id)

    def add_user(self):
        if user_manager.is_full():
            return
        data = FirstRunForm.ask(self.window, self.palette)
        if not data:
            return
        created = user_manager.create_user(**self._form_profile(data))
        if not created:
            # профиль не сохранился — не молчим, иначе выглядит как «не нажалось»
            self.add_message(
                self.teacher_name,
                "⚠️ Не удалось сохранить профиль. "
                "Проверь папку profiles\\ и попробуй ещё раз.")
            return
        self.select_user(created["id"], force=True)
        self.window.after(300, lambda: self.run_level_test(created["id"]))

    def edit_user(self, user_id):
        user = user_manager.get_user(user_id)
        if not user:
            return
        data = FirstRunForm.ask(self.window, self.palette, user=user)
        if not data:
            return
        user_manager.update_user(user_id, dict(data, complete=True))
        if user_id == (self.current_user or {}).get("id"):
            self.current_user = user_manager.get_user(user_id)
            self.profile_ready = user_manager.is_complete(self.current_user)
            self.add_message(self.teacher_name, "✅ Профиль обновлён.")
            self.window.title(self.window_title())   # имя преподавателя могло измениться
            self._refresh_hero()
            self._refresh_input_state()
            self._refresh_side_views()
        if self.users_panel is not None:
            self.users_panel.refresh((self.current_user or {}).get("id"))

    def delete_user(self, user_id):
        created = None
        was_active = (user_id == (self.current_user or {}).get("id"))
        user_manager.delete_user(user_id)

        remaining = user_manager.list_users()
        if not remaining:
            # профилей не осталось — просим создать нового (форма первого запуска)
            data = FirstRunForm.ask(self.window, self.palette)
            created = None
            if data:
                created = user_manager.create_user(**self._form_profile(data))
            if created is None:
                # заготовка (неполный профиль): чат останется закрыт до заполнения
                created = user_manager.create_user("Ученик", "other", None, None, "", "🙂",
                                                   complete=False)
            if created is None:
                # профиль так и не создался — говорим прямо, а не молчим
                self.add_message(
                    self.teacher_name,
                    "⚠️ Не удалось сохранить профиль. "
                    "Проверь папку profiles\\ и попробуй ещё раз.")
                if self.users_panel is not None:
                    self.users_panel.refresh(None)
                return
            remaining = [created]

        if was_active and remaining:
            # force: новый профиль занимает освободившийся слот (тот же id);
            # без этого в памяти оставался удалённый ученик с его уровнем
            self.select_user(remaining[0]["id"], force=True)
        elif self.users_panel is not None:
            self.users_panel.refresh((self.current_user or {}).get("id"))

        if created:
            self.window.after(300, lambda: self.run_level_test(created["id"]))

    def run_level_test(self, user_id):
        """Адаптивный тест уровня: показать окно и сохранить уровень в профиль.

        Панели передаём пробу готовности сервера (решение B): пока модель
        грузится, окно теста показывает «Модель загружается…» и стартует само,
        когда сервер ответит ready. Иначе первые вопросы тихо уходили бы в
        резервный банк и уровень получался бы неточным.
        """
        try:
            level = LevelTestPanel.ask(self.window, self.palette, self.level_test,
                                       user_id, ready_probe=self.check_server)
        except Exception as exc:
            print("⚠️ Тест уровня не открылся: %s" % exc)
            return None
        if level:
            self.current_user = user_manager.get_user(user_id) or self.current_user
            # Строку уровня меняем ПРЯМО В ПРИВЕТСТВИИ: раньше рядом с
            # «уровень не определён» появлялась вторая реплика «уровень
            # определён: A2», и в чате висели два противоположных сообщения.
            # Отдельная реплика остаётся только если приветствия нет
            # (например, чат очистили или уровень перепроходят позже).
            if not self._update_greeting_level():
                self.add_message(self.teacher_name, LEVEL_TEST_NOTE % level)
            self._refresh_hero()          # уровень — в шапку (это картинка)
        if self.users_panel is not None:
            self.users_panel.refresh((self.current_user or {}).get("id"))
        return level

    # =====================================================
    # Сборка интерфейса
    # =====================================================
    def _build_ui(self):
        p = self.palette

        # ---------- карточка «чат» ----------
        self.left_frame = ctk.CTkFrame(self.base, fg_color=p["surface"],
                                       corner_radius=theme.R["card"],
                                       border_width=1, border_color=p["border"])
        self.visualizer = AudioVisualizer(self.left_frame, p, height=30, bars=30)

        # Вкладки «Чат» / «Карта» / «Профиль» живут ВНУТРИ левой карточки,
        # а шапка и эквалайзер остаются НАД ними (вариант А) — они общие.
        self.tabs = _Tabview(
            self.left_frame, fg_color=p["surface"],
            segmented_button_fg_color=p["btn"],
            segmented_button_selected_color=p["accent"],
            segmented_button_selected_hover_color=p["accent_hover"],
            segmented_button_unselected_color=p["btn"],
            segmented_button_unselected_hover_color=p["btn_hover"],
            text_color=p["text"], corner_radius=theme.R["block"],
            command=self._on_tab_changed,
        )
        self.chat_tab = self.tabs.add("Чат")
        self.map_tab = self.tabs.add("Карта")
        # 05.12.2026: вкладки «Профиль» больше НЕТ. Просьба ученика: сведения
        # об ученике живут там, где живут ученики — в «Пользователях», по
        # клику на имя. Вкладку не возвращать.
        # 05.12.2026: «Слова» — ВКЛАДКА, а не окно поверх. Модальное окно
        # перехватывало клики, и приложение нельзя было закрыть («не отвечает»).
        self.vocab_tab = self.tabs.add("Слова")
        # 🔴 05.12.2026 (жалоба ученика): вкладка была ПУСТОЙ. Панель слов
        # создавалась только кодом, а нажатие на саму вкладку ничего не
        # делало — ученик видел пустое окно и думал, что приложение сломалось.
        # Теперь у вкладки есть своя страница: счётчики и кнопка.
        self._build_vocab_home()

        self._ui_ready = False      # до конца сборки на смену вкладок не реагируем

        # Приветствие показываем НЕ через параметр greeting: нам нужна его
        # метка, чтобы потом заменить строку уровня в этом же сообщении.
        self.chat_view = ChatView(self.chat_tab, p, on_replay=self._replay_reply,
                                  on_hover_word=self._hover_translation,
                                  on_speak_word=self._speak_word,
                                  on_card=self._rule_card)

        # ---------- нижняя часть вкладки «Чат» ----------
        # Решение ученика 23.10.2026: робот живёт ПОД чатом отдельным блоком
        # справа, а поле ввода и кнопки уезжают влево (config.ROBOT_IN_CHAT =
        # False). Раньше робот лежал ПОВЕРХ чата, и реплики обтекали его —
        # правый край текста менялся при прокрутке, а полоса прокрутки
        # пряталась под роботом.
        self.bottom_row = ctk.CTkFrame(self.chat_tab, fg_color="transparent")
        self.input_control = ctk.CTkFrame(self.bottom_row, fg_color="transparent")
        self.input_control.pack(side="left", fill="both", expand=True)

        # ---------- полоса идущего занятия ----------
        # «🎓 Урок 1.1 · Hello / Hi · говорение · 4/12  [Выйти]» живёт В
        # КОЛОНКЕ ВВОДА, над полем: появляясь, она отнимает высоту у поля,
        # а не у чата (решение ученика 23.10.2026).
        self.input_bar = InputBar(self.input_control, p, on_send=self.send_text)
        self.lesson_bar = LessonBar(self.input_control, p,
                                    on_exit=self.exit_lesson,
                                    before=self.input_bar)
        self.control_bar = ControlBar(self.input_control, p,
                                      on_record=self._start_recording,
                                      on_record_release=self._stop_recording,
                                      on_settings=self.open_panel,
                                      on_clear=self.clear_chat,
                                      on_users=self.open_users_panel)
        # Кнопки — в самый низ, поле ввода — над ними.
        # ВАЖНО: поле ввода растягивается (expand=True). Колонка ввода по
        # высоте равна роботу (161 px), а поле (52) и кнопки (42) занимали
        # только 102 px — над полем оставалась пустая полоса 59 px, ученик
        # видел её как «провал» между полосой урока и полем ввода.
        # Теперь пустоту забирает само поле: высота = колонка − кнопки.
        self.control_bar.pack(side="bottom", fill="x", pady=(8, 0))
        self.input_bar.pack(side="bottom", fill="both", expand=True)

        # ---------- робот-персонаж (idle-анимация) ----------
        # Робот — украшение: его сбой не должен ломать окно, поэтому весь
        # блок в try/except (см. _build_character).
        self.character = None
        self.robot_host = None
        self._build_character(p)
        self._show_greeting()          # первая реплика (её метку запоминаем)

        # ---------- тонкая строка «учительского» вида ----------
        # Разбор Аналитика и фокус плана урока — ОТДЕЛЬНОЙ полосой над
        # полем ввода (в чат такие служебные строки не пишем). Виджет сам
        # прячется, пока данных нет, поэтому при старте её не видно.
        self.info_bar = InfoBar(self.chat_tab, p, before=self.chat_view)

        # ---------- подсказка перевода (RU → EN) ----------
        # English-вариант фразы ученика. Отправки нет: ученик сам решает.
        # Кнопки-динамика больше нет — произношение слушают КЛИКОМ по слову
        # или примеру (см. ui/widgets/hint_bar.py).
        self.hint_bar = HintBar(self.chat_tab, p,
                                on_insert=self._hint_insert,
                                on_listen=self._hint_listen,
                                before=self.chat_view,
                                on_close=self._pron_forget)

        # ---------- КОНСТРУКТОР ПРЕДЛОЖЕНИЯ НА РУССКОМ (решение 101) ----------
        # Панель под чатом: чипы ТОЛЬКО по-русски, ученик собирает русское
        # предложение, в голове переводит и говорит по-английски в микрофон.
        # Английского на экране нет: en у чипа нужен только движку реакций.
        # Показывается только в сцене (сама прячется, как lesson_bar).
        # Кнопки микрофона и 🔊 в панели НЕ дублируем (решение ученика 03.11.2026):
        # «Запись» уже есть внизу окна, 🔊 — в облачке каждой реплики Вербота.
        # ---------- «послушать рассказ ещё раз» (§103) ----------
        # Урок-аудирование: рассказ звучит ОДИН раз, повторить нечем.
        # Полоса появляется сама после рассказа и прячется после зачёта
        # пересказа. Сама себя не показывает — за это отвечает
        # _story_bar_sync (как hint_bar, который тоже прячется без данных).
        self.story_bar = StoryBar(self.chat_tab, p,
                                  on_replay=self._replay_story,
                                  before=self.chat_view)

        self.chip_builder = ChipBuilder(self.chat_tab, p, before=self.chat_view)

        # ---------- кнопки на старте (решение ученика 27.10.2026) ----------
        # Пока ученик ничего не сделал, ему не надо угадывать, что писать:
        # три кнопки прямо в чате. Первое действие — и ряд убирается.
        self.quick_row = ctk.CTkFrame(self.chat_tab, fg_color="transparent")
        self._quick_start_buttons()

        self._build_hero()

        # Порядок упаковки важен! pack отдаёт место СНАЧАЛА упакованным,
        # поэтому нижние элементы крепим к низу первыми — тогда они никогда
        # не обрезаются, а чат забирает ровно то, что осталось (expand).
        # Раньше чат упаковывался раньше кнопок: при недостатке высоты
        # панель управления уходила за нижний край окна.
        self.hero.pack(side="top", fill="x", padx=theme.CARD_PAD, pady=(theme.CARD_PAD, 8))
        self.visualizer.pack(side="top", fill="x", padx=theme.CARD_PAD + 4, pady=(0, 6))
        self.tabs.pack(side="top", fill="both", expand=True,
                       padx=theme.CARD_PAD - 6, pady=(0, theme.CARD_PAD - 6))

        # ---- вкладка «Чат»: нижний ряд прижат к низу, чат растёт ----
        self.bottom_row.pack(side="bottom", fill="x", padx=6,
                             pady=(0, theme.CARD_PAD - 6))

        # стартовые кнопки — НАД полосой ввода. Здесь без before=: chat_view
        # ещё НЕ упакован (Tk ругается «isn't packed»). Поздняя упаковка снизу
        # встаёт ВЫШЕ полосы ввода, а чат растягивается над ними обоими.
        self.quick_row.pack(side="bottom", fill="x", padx=6, pady=(0, 8))

        # чат — последним: он и только он растягивается
        self.chat_view.pack(side="top", fill="both", expand=True,
                            padx=6, pady=(0, 8))

        # ---- вкладка «Карта» ----
        self._build_map_tab()

        # ---------- правая панель «настройки» ----------
        self.right_panel = SettingsPanel(self.base, p,
                                         mode=self.mode, theme_name=self.current_theme,
                                         on_save=self.save_settings, on_close=self.close_panel,
                                         models=model_registry.available_models(),
                                         model=self.current_model_id,
                                         voices=tts.voices(), voice=tts.VOICE_EN,
                                         cloud=cloud_chat.settings(),
                                         cloud_status=cloud_chat.status_line(),
                                         on_cloud_check=self._check_cloud,
                                         sfx_on=settings_store.get_sfx(),
                                         on_model_change=self._model_picked,
                                         on_voice_change=self._voice_picked)

        # ---------- правая панель «пользователи» ----------
        self.users_panel = UsersPanel(self.base, p,
                                      active_id=self.current_user["id"],
                                      on_add=self.add_user,
                                      on_edit=self.edit_user,
                                      on_delete=self.delete_user,
                                      on_select=self.select_user,
                                      on_close=self.close_panel,
                                      on_test=self.run_level_test,
                                      on_profile=self._show_user_profile)
        # §174: уровень в списке и в шапке страницы профиля — ПО КАРТЕ
        # (тот же, что в сводке), а не только из вводного теста.
        try:
            self.users_panel.level_of = self._panel_level
        except Exception:
            pass
        # Профиль рисуется в боксе панели «Пользователи» (вкладки больше нет).
        self.profile_box = self.users_panel.profile_box

        # «Держать кнопку»: отпускание мыши в ЛЮБОМ месте останавливает запись
        # (иначе, уведя курсор и отпустив вне кнопки, запись зависла бы).
        self.window.bind("<ButtonRelease-1>", self._on_global_release, add="+")
        self._ui_ready = True      # с этого момента реагируем на смену вкладок
        # 🔴 05.12.2026 (решение ученика): при запуске открываем сразу «Карту»,
        # а не чат. Ученик увидел пустое поле ввода и не понял, что делать;
        # на карте видно, где он в программе и какой урок следующий.
        # Ставим ПОСЛЕ _ui_ready: до него _on_tab_changed молчит, и карта
        # осталась бы «спящей» (без отрисовки и пульсации).
        try:
            self.tabs.set("Карта")
        except Exception as exc:
            print("⚠️ Старт с карты не удался: %s" % exc)
        # 05.12.2026: счётчики на вкладке «Слова» считаем СРАЗУ, ещё до
        # первого захода на вкладку. Иначе страница держала «Загружаю…»
        # до первого переключения вкладок.
        try:
            self.window.after(300, self._vocab_home_refresh)
        except Exception:
            pass

    # -----------------------------------------------------
    # Кнопки на старте: урок / слова / свободное общение
    # -----------------------------------------------------
    def _quick_button(self, text, command):
        """Кнопка ряда в чате: тон кнопки и тонкая рамка, как внизу."""
        p = self.palette
        btn = ctk.CTkButton(self.quick_row, text=text, command=command,
                            width=1, height=34, cursor="hand2",
                            corner_radius=theme.R["button"],
                            border_width=1, border_color=p["border"],
                            fg_color=p["btn"], hover_color=p["btn_hover"],
                            text_color=p["text"], font=theme.FONT_UI)
        btn.pack(side="left", padx=(0, 8))
        return btn

    def _quick_start_buttons(self):
        """Стартовые кнопки: урок / слова / свободное общение."""
        self.quick_lesson_btn = self._quick_button("🎓  Провести урок",
                                                   self._quick_lesson)
        # 05.12.2026: кнопку «📚 Слова» убрали — её заменила ВКЛАДКА «Слова».
        # Две точки входа в одно и то же путали ученика.
        self.quick_talk_btn = self._quick_button("💬  Свободное общение",
                                                 self._quick_talk)

    def _quick_set(self, buttons):
        """Показать в чате СВОЙ ряд кнопок: [(текст, команда), ...].

        Решение ученика 03.12.2026: после итога урока никуда НЕ уводим —
        ученик должен успеть прочитать статистику. Вместо перехода на карту
        он сам жмёт «Повторить» или «Закрыть». Ряд один и тот же, поэтому
        стартовые кнопки здесь заменяются, а _show_quick их вернёт, когда
        чат снова окажется пустым.
        """
        row = getattr(self, "quick_row", None)
        if row is None:
            return False
        try:
            for child in list(row.winfo_children()):
                child.destroy()
            self._quick_custom = True
            for text, command in (buttons or ()):
                self._quick_button(text, command)
            if not row.winfo_manager():
                row.pack(side="bottom", fill="x", padx=6, pady=(0, 8),
                         before=self.chat_view)
            return True
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Кнопки в чате не показались: %s" % exc)
            return False

    def _quick_reset(self):
        """Вернуть стартовые кнопки (после своих кнопок в чате)."""
        if not getattr(self, "_quick_custom", False):
            return False
        row = getattr(self, "quick_row", None)
        if row is None:
            return False
        try:
            for child in list(row.winfo_children()):
                child.destroy()
        except Exception:
            pass
        self._quick_custom = False
        self._quick_start_buttons()
        return True
    def _hide_quick(self):
        """Первое действие ученика — стартовые кнопки больше не нужны."""
        row = getattr(self, "quick_row", None)
        if row is None:
            return
        try:
            if row.winfo_manager():
                row.pack_forget()
        except Exception:
            pass

    def _show_quick(self):
        self._quick_reset()
        """Вернуть стартовые кнопки (после «Очистить» чат снова пустой)."""
        row = getattr(self, "quick_row", None)
        if row is None:
            return
        try:
            if not row.winfo_manager():
                # before= обязательно: иначе ряд встанет НИЖЕ полосы ввода
                row.pack(side="bottom", fill="x", padx=6, pady=(0, 8),
                         before=self.chat_view)
        except Exception:
            pass

    def _quick_lesson(self):
        """🎓 Провести урок — следующий урок по карте сразу, без реплики."""
        self._hide_quick()
        if not self.profile_ready:
            self.add_message(self.teacher_name, SETUP_HINT)
            return
        try:
            # 06.12.2026: берём урок, который реально можно провести (без
            # материала не объявляем и не начинаем — правило ученика).
            lesson_id = self._viable_lesson()
        except Exception as exc:
            print("⚠️ Следующий урок не определён: %s" % exc)
            lesson_id = None
        if not lesson_id:
            self.add_message(self.teacher_name, ALL_LESSONS_NOTE)
            return
        # ученик выбрал урок сам — автозапуск больше не нужен
        self._auto_lesson_armed = False
        self._auto_lesson_used = True
        self.start_lesson(lesson_id, auto=True)

    def _quick_words(self):
        """📚 Слова — тот же заход, что и по просьбе словами в чате."""
        self._hide_quick()
        if self.lesson.is_active:
            self.add_message(self.teacher_name,
                             "⚠️ Сначала заверши урок — слова открою после.")
            return
        if not self.profile_ready:
            self.add_message(self.teacher_name, SETUP_HINT)
            return
        if not getattr(config, "VOCAB_ENABLED", True):
            self.add_message(self.teacher_name, "📚 Повторение слов выключено в настройках.")
            return
        self._open_words_now()

    def _quick_talk(self):
        """💬 Свободное общение — урок НЕ начинаем, просто разговариваем."""
        self._hide_quick()
        line = vocab_lines.pick_free(getattr(self, "_free_line", ""))
        self._free_line = line
        self._auto_lesson_armed = False      # урок сам не начнётся
        self._auto_lesson_used = True
        mark = self.add_message(self.teacher_name, line)
        try:
            self.chat_view.enable_replay(mark)
        except Exception:
            pass
        self._say(line)

    def _build_character(self, p):
        """Создать робота ПОД чатом, справа от поля ввода и кнопок.

        Решение ученика 23.10.2026: робот больше не лежит поверх чата.
        Поэтому чат не знает про робота вообще (нет ни обтекания, ни отступа
        под полосу прокрутки) — облачка занимают всю ширину.

        Любая ошибка (нет картинки, нет слоёв лица) не должна ломать окно:
        ученик просто останется без робота.
        """
        width = int(getattr(config, "ROBOT_WIDTH", CHARACTER_WIDTH) or CHARACTER_WIDTH)
        try:
            # Фон блока — как у карточки: Tk не умеет прозрачность, иначе
            # Canvas робота нарисовал бы прямоугольник другого цвета.
            # Размер блока = reserve робота, поэтому рисунок встаёт ровно.
            self.robot_host = ctk.CTkFrame(self.bottom_row, fg_color=p["surface"],
                                           corner_radius=0, width=1, height=1)
            # anchor="s": робот прижат к НИЗУ строки. Без этого pack центрирует
            # его по вертикали, и под роботом остаётся пустое место (замечание
            # ученика 23.10.2026: «слишком высоко, под ним пусто»).
            self.robot_host.pack(side="right", anchor="s", padx=(ROBOT_GAP, 0))
            self.robot_host.pack_propagate(False)
            # gap=0: без отступа под роботом (картинка уже обрезана по
            # видимому содержимому, см. character.Character._measure_ink)
            self.character = character.Character(self.robot_host, width=width,
                                                 dispatch=self._dispatch, gap=0)
            if self.character.available:
                reserve_w, reserve_h = self.character.reserve
                self.robot_host.configure(width=reserve_w, height=reserve_h)
                self.character.start_idle()
        except Exception as exc:
            print("⚠️ Робот-персонаж не подключился: %s" % exc)
            self.character = None

    def _build_hero(self):
        """Шапка — ОДНА картинка: градиент, заголовок, подпись и пилюля статуса.

        Раньше здесь лежали обычные CTkLabel поверх градиента. Customtkinter
        для bg_color="transparent" берёт цвет РОДИТЕЛЯ (цвет карточки), поэтому
        под каждой строкой заголовка рисовался тёмный прямоугольник вплотную
        к буквам, а под круглой пилюлей «Готов» — тёмный квадрат. Теперь
        текстов-виджетов на градиенте нет вообще: всё вписано в изображение.
        """
        p = self.palette
        self.hero = ctk.CTkFrame(self.left_frame, fg_color=p["surface"],
                                 corner_radius=theme.R["card"], height=HERO_HEIGHT)
        self.hero.pack_propagate(False)

        self.hero_bg = ctk.CTkLabel(self.hero, text="", fg_color="transparent",
                                    bg_color=p["hero_a"])
        self.hero_bg.place(x=0, y=0, relwidth=1, relheight=1)

    # =====================================================
    # Вкладки: карта и профиль
    # =====================================================
    def _build_map_tab(self):
        """Вкладка «Карта»: карта локации, где ученик сейчас.

        Стартуем не всегда с «Пустыни», а с первой НЕпройденной локации
        (см. ProgressMap.first_open_location): ученику показывают его место
        в программе. Переключение ◀ ▶ — на самой карте.
        """
        try:
            start_location = self.progress_map.first_open_location(
                self._active_profile()) or "desert"
        except Exception:
            start_location = "desert"
        self.map_view = MapView(self.map_tab, self.palette,
                                location_id=start_location,
                                on_point_click=self.on_point_click,
                                map_obj=self.progress_map,
                                on_location_change=self._on_location_change)
        self.map_view.pack(fill="both", expand=True, padx=4, pady=4)
        self.map_view.set_active(False)      # включим при старте с «Карты»
        self._map_location = start_location  # её же покажет вкладка «Профиль»

    def _on_location_change(self, location_id):
        """Ученик посмотрел другую локацию: запоминаем выбор до сессии.

        Заодно обновляем «Профиль»: там название и прогресс ИМЕННО этой
        локации (а не всегда «Пустыни»).
        """
        self._map_location = location_id
        try:
            self._refresh_profile_tab()
        except Exception:
            pass

    def _panel_level(self, user):
        """§174: уровень для панели «Пользователи» — как в сводке (по карте)."""
        user = user or {}
        try:
            profile = profile_store.load(user.get("id"))
        except Exception:                        # noqa: BLE001
            profile = {}
        return self._student_level(user, profile=profile)

    def _show_user_profile(self, user):
        """Клик по имени в «Пользователях» -> сводка ЭТОГО ученика.

        Решение ученика 05.12.2026: отдельной вкладки «Профиль» нет, сведения
        открываются по имени. Данные берём по id выбранного ученика, а не по
        «активному»: ученик может смотреть профиль другого, не переключаясь.
        """
        user = user or {}
        user_id = user.get("id")
        try:
            profile = profile_store.load(user_id) or {}
        except Exception as exc:
            print("⚠️ Профиль ученика не прочитался: %s" % exc)
            profile = {}
        if isinstance(profile, dict):
            profile = dict(profile)
            profile["level"] = user.get("level")
            profile["dev"] = bool(user.get("dev"))      # §177: режим разработки
        # сводка строится по self.current_user: подставляем выбранного,
        # чтобы цифры были его, и возвращаем как было.
        saved = self.current_user
        try:
            self.current_user = user
            self._refresh_profile_tab(profile, force=True)
        finally:
            self.current_user = saved
        return True


    def _student_level(self, user=None, profile=None):
        """§174: уровень ученика — ПО КАРТЕ (локация, где он сейчас).

        Жалоба ученика 14.12.2026: «мой уровень должен соответствовать тому
        уровню, до куда я прошёл». Уровень из вводного теста (22.10.2026 — A2)
        остаётся в профиле как история, а показываем и в промпт отдаём уровень
        карты: Пустыня → A0.
        Карты нет (заглушки в тестах) — честный запасной путь: профиль ученика.
        """
        user = (self.current_user if user is None else user) or {}
        if getattr(self, "progress_map", None) is not None:
            try:
                if profile is None:
                    profile = profile_store.load(user.get("id"))
                level = progress_map.student_level(
                    profile, user, map_obj=self.progress_map)
                if level:
                    return level
            except Exception as exc:             # noqa: BLE001
                print("⚠️ Уровень по карте не посчитан: %s" % exc)
        return str(user.get("level") or "").strip().upper()

    def _active_profile(self):
        """Прогресс активного ученика. Ошибки наружу не пробрасываем."""
        try:
            profile = profile_store.load((self.current_user or {}).get("id")) or {}
        except Exception:
            return {}
        # Уровень живёт в профиле УЧЕНИКА (user_manager), а карте он нужен
        # рядом с прогрессом: локации ниже уровня считаются пройденными
        # (progress_map.skipped_lessons, решение 25.10.2026). Это КОПИЯ для
        # чтения — файл прогресса не меняется.
        if isinstance(profile, dict):
            profile = dict(profile)
            profile["level"] = self._student_level(profile=profile)
            # §177: режим разработки (галочка в профиле ученика) — карта
            # открыта целиком. Тоже копия для чтения.
            profile["dev"] = bool((self.current_user or {}).get("dev"))
        return profile

    def _profile_tab_visible(self):
        """Видно ли сейчас сводку профиля (страница в «Пользователях»).

        05.12.2026: вкладку «Профиль» убрали, сводка живёт в панели
        «Пользователи» по клику на имя. Пересборка по-прежнему стоит дорого
        (читает базу ошибок), поэтому собираем ТОЛЬКО когда её видно.
        """
        if getattr(self, "active_panel", None) != "users":
            return False
        panel = getattr(self, "users_panel", None)
        try:
            return bool(panel is not None and panel.profile_visible())
        except Exception:
            return False

    def _refresh_profile_tab(self, profile=None, force=False):
        """Пересобрать сводку профиля (уровень, ошибки, слабые темы…)."""
        box = getattr(self, "profile_box", None)
        if not force and not self._profile_tab_visible():
            # 05.12.2026: пересборка «Статистики» читает базу ошибок и на живых
            # данных стоила 33 с НА ПОТОКЕ ОКНА. А видно её только на вкладке
            # «Профиль». Поэтому: невидимо — не собираем, помечаем «устарело»
            # и соберём при открытии вкладки.
            self._profile_dirty = True
            return
        self._profile_dirty = False
        if box is None:
            return
        for child in box.winfo_children():
            child.destroy()
        if profile is None:
            profile = self._active_profile()
        # Локация, где ученик сейчас: та, что открыта на карте, иначе первая
        # непройденная. Раньше здесь жёстко считалась «Пустыня» — и в городе
        # профиль показывал прогресс пустыни.
        location_id = str(getattr(self, "_map_location", "") or "")
        if not location_id:
            try:
                location_id = self.progress_map.first_open_location(profile)
            except Exception:
                location_id = ""
        try:
            done, total = self.progress_map.get_location_progress(location_id, profile)
        except Exception:
            done, total = (0, 0)
        try:
            location_title = (self.progress_map.get_location(location_id) or {}).get("title") or ""
        except Exception:
            location_title = ""
        p = self.palette
        for heading, value in profile_summary(self.current_user, profile,
                                              (done, total), location_title):
            ctk.CTkLabel(box, text=heading, anchor="w",
                         font=theme.FONT_SECTION,
                         text_color=p["muted"]).pack(anchor="w", padx=6, pady=(10, 0))
            ctk.CTkLabel(box, text=str(value), anchor="w", justify="left",
                         wraplength=520, font=theme.FONT_UI,
                         text_color=p["text"]).pack(anchor="w", padx=6)
        self._build_stats_section(box, p, profile)

    def _build_stats_section(self, box, p=None, profile=None):
        """«Статистика» в профиле: таблица «Правило · Раз · Примеры» (§46).

        Считаем по базе stats_store (SQLite), а не по JSON: в JSON история
        обрезана до 20 записей на тип, а карте пробелов нужен весь счёт.
        Сетка из CTkLabel, НЕ treeview — у нас своя тёмная тема и шрифты.
        Красный счёт = правило встречалось 2+ раза (пробел).
        """
        p = p or self.palette
        user_id = (self.current_user or {}).get("id")
        try:
            # первый заход: перенести ошибки из JSON в таблицу (§46), иначе
            # ученик увидит «пусто» при 20 записанных ошибках в профиле
            stats_store.ensure_migrated(
                profile if profile is not None else self._active_profile(), user_id)
        except Exception as exc:
            print("Статистика: перенос из профиля не удался (%s)" % exc)
        try:
            rows = gaps.table_rows(user_id)
        except Exception as exc:
            print("Статистика не прочитана: %s" % exc)
            rows = []
        ctk.CTkLabel(box, text="📊 Статистика", anchor="w",
                     font=theme.FONT_SECTION,
                     text_color=p["muted"]).pack(anchor="w", padx=6, pady=(18, 0))
        if not rows:
            ctk.CTkLabel(box, text="Пока пусто: ошибок ещё не было.",
                         anchor="w", font=theme.FONT_UI,
                         text_color=p["text"]).pack(anchor="w", padx=6)
            return
        grid = ctk.CTkFrame(box, fg_color="transparent")
        grid.pack(anchor="w", fill="x", padx=4, pady=(2, 6))
        for col, title in enumerate(("Правило", "Раз", "Примеры")):
            ctk.CTkLabel(grid, text=title, anchor="w", font=theme.FONT_UI,
                         text_color=p["muted"]).grid(row=0, column=col, sticky="w",
                                                    padx=(0, 10), pady=(0, 4))
        for line, item in enumerate(rows, start=1):
            tally = str(item.get("count", 0))
            ctk.CTkLabel(grid, text=str(item.get("label") or item.get("rule")),
                         anchor="w", font=theme.FONT_UI,
                         text_color=p["text"]).grid(row=line, column=0, sticky="w",
                                                    padx=(0, 10))
            ctk.CTkLabel(grid, text=tally, anchor="w", font=theme.FONT_UI,
                         text_color=p["err"] if item.get("gap") else p["text"]
                         ).grid(row=line, column=1, sticky="w", padx=(0, 10))
            ctk.CTkLabel(grid, text=str(item.get("examples") or "—"), anchor="w",
                         justify="left", wraplength=300, font=theme.FONT_UI,
                         text_color=p["muted"]).grid(row=line, column=2, sticky="w")
        ctk.CTkLabel(box,
                     text="Красный счёт — пробел: правило встречалось 2+ раза. "
                          "«Прочее» пробелом не считается.",
                     anchor="w", justify="left", wraplength=520,
                     font=theme.FONT_UI,
                     text_color=p["muted"]).pack(anchor="w", padx=6, pady=(0, 4))

    def _refresh_side_views(self):
        """Обновить «Карту» и «Профиль» (после смены ученика и т. п.)."""
        try:
            profile = self._active_profile()
            if getattr(self, "map_view", None) is not None:
                self.map_view.refresh(profile)
            self._refresh_profile_tab(profile, force=True)
        except Exception as exc:
            print(f"⚠️ Карта/профиль не обновились: {exc}")

    def _on_tab_changed(self, *_args):
        """Переключение вкладок: пауза робота и «пробуждение» карты.

        Вызывается и как command (по клику), и через trace переменной
        сегмента (программное переключение); лишние аргументы игнорируем.
        """
        if not getattr(self, "_ui_ready", False):
            return
        try:
            name = self.tabs.get()
        except Exception:
            return
        on_chat = (name == "Чат")
        if on_chat:
            # 🔴 05.12.2026: чат собран со СКРЫТОЙ вкладкой (старт с «Карты»),
            # прокрутка оставалась сдвинутой вниз и приветствие уезжало за
            # верхний край — ученик видел ПУСТОЙ чат до своего первого слова.
            try:
                self.chat_view.on_shown()
            except Exception as exc:                 # noqa: BLE001
                print("⚠️ Чат не пересчитался при показе: %s" % exc)
        if getattr(self, "character", None) is not None:
            try:
                # робот «дышит» только на вкладке «Чат» (карта — без анимаций)
                self.character.start_idle() if on_chat else self.character.stop_idle()
            except Exception:
                pass
        if getattr(self, "map_view", None) is not None:
            # карта рисуется и пульсирует ТОЛЬКО когда её видно
            self.map_view.set_active(name == "Карта")
            if name == "Карта":
                self.map_view.refresh(self._active_profile())
        # 05.12.2026: ветки «Профиль» больше нет — вкладки нет.
        if name == "Слова":
            # 🔴 05.12.2026: вкладка была пустой — нажатие ничего не делало.
            # Панели нет -> показываем страницу вкладки со счётчиками.
            # Показываем на КАЖДЫЙ заход: если вкладку спрятал сбой
            # перерисовки (см. _Tabview), страница вернётся сама.
            if getattr(self, "vocab_panel", None) is None:
                self._vocab_home_show()

    def _start_blocked_note(self, lesson_id, point_id=""):
        """Почему урок закрыт — ЧЕЛОВЕЧЕСКИМИ словами.

        🔴 06.12.2026: раньше любая закрытость говорила «начни с открытого»,
        и ученик не понимал, чего не хватает. Теперь, если мешают СЛОВА,
        говорим прямо: «усвоено 27 из 45, нужно 36» и что делать.
        """
        try:
            if not point_id:
                point_id = self._point_of_lesson(lesson_id)
            loc_id = self.progress_map.location_of(point_id)
            level = str((self.progress_map.get_location(loc_id) or {})
                        .get("level") or "")
            import word_gate
            report = word_gate.block_report(self._active_profile(), point_id,
                                            level)
            gate = word_gate.location_gate(
                self._active_profile(),
                self.progress_map.location_gates(self._active_profile()),
                loc_id)
        except Exception:                            # noqa: BLE001
            return LESSON_LOCKED_NOTE
        # Сначала — карта ЦЕЛИКОМ: если закрыта она, блок тем более.
        if gate and gate.get("blocked_by_words"):
            return ("🔒 Эта карта закрыта по СЛОВАМ: усвоено %d %%, а минимум "
                    "сейчас %d %% (80 %% — норма, плюс перенос долга). Открой "
                    "вкладку «Слова» и повтори — тогда откроется."
                    % (gate.get("percent", 0), gate.get("floor", 0)))
        if report.get("has_words") and not report.get("passed"):
            return ("🔒 Сначала слова этого блока: усвоено %d из %d, нужно %d "
                    "(80 %%). Открой вкладку «Слова» и повтори — тогда урок "
                    "и следующие откроются."
                    % (report["confirmed"], report["total"], report["need"]))
        return LESSON_LOCKED_NOTE
    def _block_is_locked(self, point_id, profile=None):
        """Блок закрыт? (красный жетон: предыдущий блок не пройден)"""
        profile = self._active_profile() if profile is None else profile
        try:
            return self.progress_map.get_point_state(point_id, profile) \
                == progress_map.LOCKED
        except Exception:                      # noqa: BLE001 — карта битая
            return False

    def _lesson_is_locked(self, lesson_id):
        """Урок закрыт? (предыдущий в плане ещё не пройден)"""
        try:
            return self.progress_map.get_lesson_state(
                str(lesson_id or ""), self._active_profile()) == progress_map.LOCKED
        except Exception:                      # noqa: BLE001 — карта битая
            return False

    # -----------------------------------------------------
    # §168 (13.12.2026): ВОРОТА СЛОВ внутри блока (вариант B)
    # -----------------------------------------------------
    def _gate_for(self, lesson_id, point_id=""):
        """Ворота слов перед уроком: нужно ли и стоит ли (см. word_gate)."""
        try:
            lid = str(lesson_id or "")
            point = str(point_id or "").strip()
            if not point:
                point = self.progress_map.point_of_lesson(lid) or ""
            lessons = self.progress_map.lessons_of(point)
            level = ""
            try:
                loc = self.progress_map.location_of(point)
                level = str((self.progress_map.get_location(loc) or {}).get("level") or "")
            except Exception:                       # noqa: BLE001
                level = ""
            return word_gate.gate_state(self._active_profile(), lessons, lid,
                                        point, level)
        except Exception as exc:                    # noqa: BLE001
            print("Ворота слов не посчитались: %s" % exc)
            return {"needed": False, "passed": True, "words": []}

    def _start_word_gate(self, lesson_id, point_id="", state=None):
        """Ворота слов на странице «Слова» вместо урока (§168).

        Спрашиваем 5 «созревших» слов, верных нужно 4. Прошёл — урок начнётся
        сам; не прошёл — урок остаётся закрытым, слова можно повторить ещё.
        None — ворот нет ИЛИ страница не открылась: тогда урок идёт как обычно
        (запирать ученика из-за своей поломки нельзя).
        """
        state = state or self._gate_for(lesson_id, point_id)
        words = list(state.get("words") or [])
        if not state.get("needed") or state.get("passed") or not words:
            return None
        if getattr(self, "vocab_tab", None) is None:
            print("Ворота: вкладки «Слова» нет — урок не запираю")
            return None
        items = []
        for card in words:
            en = str(card.get("en") or "").strip()
            if not en:
                continue
            items.append({"ru": str(card.get("word") or card.get("ru") or ""),
                          "en": en,
                          "context": str(card.get("example") or ""),
                          "contexts": [],
                          "show": False,
                          "point": str(card.get("point") or point_id or "")})
        if not items:
            return None
        session = lesson_mod.LessonSession(
            str(lesson_id), point_id=point_id or None,
            lesson_type=lesson_mod.WORDS_CHECK,
            title="Слова перед уроком")
        if not session.start_words(items, show=False):
            return None
        self.word_pass = int(round(100.0 * word_gate.GATE_PASS / len(items)))
        self._gate_lesson = (str(lesson_id), str(point_id or ""))
        if self._open_words_lesson_page(session):
            print("Ворота: урок %s, слов %d, нужно %d"
                  % (lesson_id, len(items), word_gate.GATE_PASS))
            return session
        self._gate_lesson = None
        return None


    def _block_lesson_states(self, point, profile=None):
        """{id урока: completed/unlocked/locked} для окна блока."""
        profile = self._active_profile() if profile is None else profile
        out = {}
        try:
            lessons = self.progress_map.lessons_of(str((point or {}).get("id")))
        except Exception:                      # noqa: BLE001
            return out
        for item in lessons:
            lid = str(item.get("id") or "")
            if not lid:
                continue
            try:
                state = self.progress_map.get_lesson_state(lid, profile)
            except Exception:                  # noqa: BLE001
                continue
            # §168: урок открыт, но перед ним ВОРОТА СЛОВ — кнопка «5 слов».
            if state == progress_map.UNLOCKED:
                gate = self._gate_for(lid, str((item or {}).get("point_id")
                                               or point.get("id") or ""))
                if gate.get("needed") and not gate.get("passed"):
                    state = "words"
            out[lid] = state
        return out

    def on_point_click(self, point_id):
        """Клик по кружку карты: окно блока уроков → старт выбранного урока.

        Закрытый блок (красный жетон) не открывается: сначала предыдущий.
        """
        profile = self._active_profile()
        if self._block_is_locked(point_id, profile):
            self.add_message(self.teacher_name, BLOCK_LOCKED_NOTE)
            return
        try:
            point = self.progress_map.get_point(point_id) or {}
        except Exception:
            point = {}
        # Название локации — по САМОЙ точке, а не всегда «Пустыня»
        # (живой баг 09.11.2026: в городе окно блока подписывалось «Пустыня»).
        location_title = ""
        try:
            location_id = self.progress_map.location_of(point_id)
            location_title = (self.progress_map.get_location(location_id) or {}).get("title") or ""
        except Exception:
            pass
        chosen = None
        try:
            chosen = BlockPanel.ask(self.window, self.palette, point,
                                    location_title,
                                    exams={},            # §111: экзаменов нет — плашек нет
                                    states=self._block_lesson_states(point,
                                                                   profile))
        except Exception as exc:
            print("⚠️ Окно блока не открылось: %s" % exc)
        if chosen == VOCAB_RESULT:
            # нажали «📚 Повторить слова» — окно повторения вместо урока
            self.review_vocabulary()
        elif chosen:
            self.start_lesson(chosen, point_id)

    # =====================================================
    # ЗАНЯТИЕ по карте (lesson.py + LessonController)
    # =====================================================
    def start_lesson(self, lesson_id, point_id=None, student_text="",
                     auto=False):
        """Начать занятие по уроку с карты (после выбора в окне блока).

        student_text — первая реплика ученика, когда урок начинает САМА Джейн;
        auto — урок выбран автоматически по учебному плану (влияет только на
        строку в чате). Оба параметра необязательны: с карты всё как раньше.
        """
        if not self.profile_ready:
            self.add_message(self.teacher_name, SETUP_HINT)
            return None
        if self.lesson.is_active:
            self.add_message(self.teacher_name, "⚠️ Сначала заверши текущий урок — кнопка «Выйти».")
            return None

        data = self._lesson_data(lesson_id, point_id)
        if data is None:
            self.add_message(self.teacher_name, "⚠️ Не нашёл этот урок в учебном плане.")
            return None

        # §168 (13.12.2026): перед уроком могут стоять ВОРОТА СЛОВ (вариант B).
        # Сначала 5 слов на странице «Слова», и только потом урок. Если слов
        # не нашлось или страница не открылась — ворот нет, урок идёт как раньше.
        gate = self._gate_for(data["id"], data.get("point_id"))
        # ворота — только для урока, который и так открыт: закрытый урок
        # сначала требует предыдущий, а не слова.
        if (gate.get("needed") and not gate.get("passed")
                and not self._lesson_is_locked(data["id"])):
            print("Ворота слов перед уроком %s: %d слов"
                  % (data["id"], gate.get("total") or 0))
            if self._start_word_gate(data["id"], data.get("point_id"), gate) is not None:
                return None
        
        # закрытый урок (предыдущий не пройден) не начинаем — даже если
        # id пришёл не из окна блока (защита в глубине)
        if self._lesson_is_locked(data["id"]) and not self._test_tail_flag():
            self.add_message(self.teacher_name,
                             self._start_blocked_note(data["id"], data.get("point_id")))
            return None

        # урок «голосом» невозможен без микрофона и без распознавания
        # 🔴 06.12.2026 (правило ученика): урок, который провести НЕЧЕМ,
        # не объявляем и не начинаем. Живое противоречие: бот писал
        # «словарь ещё не написан, урок пропустил», а полоса внизу висела
        # «Урок 2.5 · Задание 1/5». Проверка стоит ДО создания сессии,
        # поэтому полосы и объявления не будет вовсе.
        can_run, why = self._lesson_can_run(data["id"], data)
        if not can_run:
            print("🧭 Урок %s не начинаю: %s" % (data["id"], why))
            nxt = self._viable_lesson(data["id"])
            if nxt and nxt != data["id"]:
                print("🧭 Вместо него беру %s" % nxt)
                return self.start_lesson(nxt, auto=auto)
            self.add_message(self.teacher_name,
                             "📚 Этот урок пока провести нечем — материала нет. "
                             "Идём дальше по карте.")
            return None

        # урок «голосом» невозможен без микрофона и без распознавания
        if lesson_mod.needs_microphone(data["type"]):
            ready, message = self._microphone_ready()
            if not ready:
                self.add_message(self.teacher_name, message)
                if self.stt_state == "loading":
                    # распознавание ещё грузится — запомним урок и начнём,
                    # как только Whisper будет готов (см. _apply_stt_state)
                    self._pending_lesson = (lesson_id, point_id)
                    self._set_status("● Готовлю распознавание…", "warn")
                return None

        self._pending_lesson = None
        return self._begin_lesson(data, student_text=student_text, auto=auto)

    def _lesson_data(self, lesson_id, point_id=None):
        """Данные урока и его блока из учебного плана (или None)."""
        try:
            lesson = self.progress_map.get_lesson(lesson_id) or {}
        except Exception:
            lesson = {}
        if not lesson:
            return None
        if not point_id:
            point_id = self._point_of_lesson(lesson_id)
        point = {}
        if point_id:
            try:
                point = self.progress_map.get_point(point_id) or {}
            except Exception:
                point = {}
        block_title = str(point.get("block_title") or "").strip()
        title = str(lesson.get("title") or lesson_id).strip()
        topic = " — ".join(x for x in (block_title, title) if x) or title
        lesson_type = lesson.get("type")
        return {
            "id": str(lesson.get("id") or lesson_id),
            "title": title,
            "type": lesson_type,
            "topic": topic,
            "point_id": point_id,
            "block_number": point.get("number"),
            "block_title": block_title,
            # что Джейн делает в начале: для listening — рассказывает историю
            "task": lesson_mod.opening_task(lesson_type),
            "story": lesson_mod.is_story_lesson(lesson_type),
            # проверочное занятие: Джейн не учит новому, а спрашивает по блоку
            "check": lesson_mod.is_check_lesson(lesson_type),
            # §108: у фото-урока картинка ПРИВЯЗАНА в плане — название урока
            # описывает именно её, случайного выбора больше нет.
            "picture": str(lesson.get("picture") or ""),
            # экзамен: в промпт уходит блок «ровно 10 вопросов, без подсказок»
            "exam": lesson_mod.is_check_lesson(lesson_type),
            # сколько реплик ученика до автозавершения (у проверки больше)
            "reply_target": lesson.get("replies"),
            "code": lesson.get("code"),
        }

    def _point_of_lesson(self, lesson_id):
        """В каком блоке лежит урок (по всей карте, а не только по «Пустыне»).

        Раньше перебирались блоки одной Пустыни: урок города, начатый кнопкой
        «Провести урок», оставался без названия блока в теме занятия.
        """
        try:
            found = self.progress_map.point_of_lesson(lesson_id)
            if found:
                return str(found)
        except Exception:
            pass
        return None

    def _microphone_ready(self):
        """(готово?, сообщение) для уроков, где нужно говорить."""
        try:
            has_mic = self.vad.has_input_device()
        except Exception:
            has_mic = False
        if not has_mic:
            return (False, "🎤 Микрофон не найден — урок «говорение» сейчас недоступен.")
        if self.stt_ready:
            return (True, "")
        if self.stt_state == "loading":
            return (False, "⏳ Готовлю распознавание — начну урок через несколько секунд.")
        return (False, "❌ Распознавание речи недоступно — перезапусти приложение.")

    def _begin_lesson(self, data, student_text="", auto=False):
        """Создать сессию занятия, настроить интерфейс и начать диалог.

        student_text — реплика ученика, с которой начался урок (её Джейн
        сначала услышит в затравке), auto — урок выбран самой Джейн по плану.
        """        # 🔴 22.11.2026: новый урок начинается «с чистого листа»: фото-задание
        # прошлого урока снимается, флаг «урок закрывается» тоже — иначе
        # реплики в новом уроке тихо пропускались бы (см. _handle_reply).
        self._clear_picture_task()
        # 🔴 §147 (07.12.2026): страница «Слова» от прошлого захода не
        # должна висеть над уроком — она забирает голос ученика.
        self._drop_words_page_for_lesson(force=True)
        _progress_hide(self, )   # §162: чужое облачко прошлого урока снять
        self._lesson_closing = False
        # Правило 04.12: «урок не засчитан» — про ПРОШЛЫЙ урок, сбрасываем.
        self._lesson_failed = False
        # Шаг 3 (02.11.2026): сцена привязана к уроку КАРТЫ — отдельной кнопки
        # нет (решение ученика). Нашли сцену — урок идёт как диалог «сцена».
        scene_id = self._scene_for_lesson(data.get("id"))
        scene_counts, scene_title = (self._scene_parts(scene_id) if scene_id
                                     else ([], ""))
        session = self.lesson.start(
            lesson_id=data["id"], point_id=data.get("point_id"),
            lesson_type=(lesson_mod.SCENE if scene_id else data.get("type")),
            title=data.get("title"),
            topic=data.get("topic"), block_number=data.get("block_number"),
            block_title=data.get("block_title"),
            reply_target=data.get("reply_target"), code=data.get("code"))
        if session is None:
            return None

        # 24.11.2026: В ЛОГ ПИШЕМ, КАКОЙ УРОК НАЧАЛСЯ. Живой урок Пустыни 1.1
        # (23.11) в логе не назывался ни разу — урок опознали только по
        # содержимому реплик. Строка нужна до первого запроса к модели.
        print("\U0001F393 Урок начался: %s — %s [%s]"
              % (data.get("id"), data.get("title") or "", data.get("type") or ""))

        # §86 (17.11.2026): у урока есть готовый материал (data/lessons_a2.json)
        # — сцена, вопросы по ней и фразы. Заданий тогда больше обычного:
        # сначала вопросы по сцене (ведёт модель), потом фразы (приложение).
        # 🔴 §146 (06.12.2026): у урока-РАССКАЗА есть БАНК вопросов. Каждый
        # запуск задаём N случайных из банка — до того, как считать задания.
        try:
            picked = lesson_material.new_run(data.get("id"))
            if picked:
                print("\U0001F3B2 §146: вопросов на этот запуск: %d"
                      % len(picked))
        except Exception as exc:
            print("\u26a0\ufe0f Вопросы урока не выбрались: %s" % exc)
        material = self._material_of(data.get("id"))
        # фото после урока берётся ПО ТЕМЕ этого урока (§86, шаг 3)
        # §108: у фото-урока картинка задана ПЛАНОМ — она важнее темы.
        self._picture_material = dict(material or {})
        if data.get("picture"):
            self._picture_material["picture"] = data.get("picture")
        # §94 (25.11.2026): уровень фото — у ЛОКАЦИИ, а не у профиля.
        # Ученик A2 шёл по Пустыне (A0) и получал «не меньше 105 букв».
        # Блок нужен для порога: на A0 он растёт от блока к блоку.
        self._picture_point = data.get("point_id") or ""
        self._picture_block_n = data.get("block_number")
        if material:
            try:
                session.set_tasks_total(lesson_material.tasks_count(data.get("id")))
            except Exception as exc:
                print("\u26a0\ufe0f Заданий по материалу не поставил: %s" % exc)

        if scene_id and session.start_scene(scene_id, scene_counts):
            # сцена: ШАГИ становятся заданиями урока (6 шагов = 6 заданий)
            print("🎬 Сцена: %s — %s (шагов %d, вопросов %d)"
                  % (scene_id, scene_title or "", session.tasks_total,
                     sum(scene_counts)))
        else:
            if scene_id:
                print("⚠️ Сцена %s не началась — урок поведёт модель" % scene_id)
            # §55: дрилл по прошлой ошибке ставится НИЖЕ — после объявления
            # урока (§64, 10.11.2026): раньше задание стояло ВЫШЕ начала.

        # 🧪 ТЕСТ (временный): флаг-файл ставит урок на последний шаг
        if self._test_tail_flag():
            self._jump_to_lesson_tail(session)

        # занятие — это учёба: режим Джейн «урок» (без служебной строки в чат)
        self.mode = "lesson"
        self.chat.set_mode("lesson")
        try:
            self.right_panel.set_values(mode="lesson")
        except Exception:
            pass

        lesson_payload = {"title": data.get("title"), "type": data.get("type"),
                          "topic": data.get("topic"), "task": data.get("task"),
                          "exam": bool(data.get("check")),
                          # §55: id урока нужен, чтобы ошибка знала, ГДЕ случилась
                          "lesson_id": str(data.get("id") or "")}
        # §36: без заданий task_prompt() пустой — словарь экзамена и
        # аудирования не меняется ни на байт.
        lesson_payload.update(session.task_prompt())
        # §86: материал уходит в промпт — модель спрашивает по СЦЕНЕ, а не
        # выдумывает («какое самое большое здание рядом», живой урок 4.1).
        if material:
            # 🔴 §146: у урока-рассказа сцены в промпте НЕТ. Сцена сбивала
            # модель: она спрашивала «What is your full name?» про Тома и
            # Анну, приложение такой вопрос не засчитывало.
            if not material.get("quiz"):
                lesson_payload["scene"] = material.get("scene")
            lesson_payload["ask"] = material.get("ask")
            lesson_payload["ask_done"] = 0
            if material.get("quiz"):
                lesson_payload["quiz"] = True
            # §167: аудирование — пересказ первым, вопросы после
            if material.get("retell"):
                lesson_payload["retell"] = True
            # §184 (17.12.2026): аудирование «слушаем по фразе»
            if material.get("listen_steps"):
                lesson_payload["listen_steps"] = True
            # §90.1: слова темы — фильтр «промах по слову или выдумка модели»
            lesson_payload["words"] = material.get("words")
        # §97.2 (30.11.2026): урок-аудирование идёт по ГОТОВОМУ рассказу из
        # материала. Без него модель сочиняла свою «историю» и уходила в
        # допрос про завтрак и работу (живой урок 1.5).
        story_lines = list((material or {}).get("story") or ())
        if story_lines:
            lesson_payload["story"] = story_lines
            print("🎧 Рассказ урока: %d фраз из материала" % len(story_lines))
        self._lesson_payload = dict(lesson_payload)
        try:
            self.chat.set_lesson(lesson_payload)
        except Exception:
            pass
        self.info_bar.clear()
        opening = "🎓 Начинаем %s (%s)." % (
            session.label(), lesson_mod.type_label(session.lesson_type))
        if auto:
            opening += "\n📚 По плану дальше — этот урок. Поехали!"
        if (material or {}).get("listen_steps"):
            # §184 (17.12.2026): пересказа больше нет — фраза и сразу вопрос
            opening += ("\n🎧 Слушаем по фразе: одна фраза рассказа — "
                        "сразу вопрос по ней.")
        elif data.get("story"):
            opening += "\n🎧 Слушай историю, а потом перескажи её — по-русски или по-английски."
        if data.get("check"):
            opening += ("\n🎯 Это ЭКЗАМЕН по блоку: %s, подсказок нет "
                        "(даже перевода). Отвечай вслух по-английски. "
                        "Балл скажу в конце — %d из 10 нужно, чтобы сдать."
                        % (ru_text.questions(exam_mod.QUESTIONS), exam_mod.PASS_SCORE))
        # 🔴 05.12.2026 (жалоба ученика: «не успеваю прочитать "Начинаем
        # Урок 1.8"»). Причина: объявление писало в ЧАТ, а через миллисекунды
        # урок слов переключал вкладку на «Слова» — текст уезжал за кадр.
        # Теперь для уроков-СТРАНИЦ полное объявление живёт на самой странице
        # (см. _open_words_lesson_page), а в чат идёт короткая строка.
        self._lesson_page_note = ""
        if lesson_mod.is_words_lesson(data.get("type")):
            self._lesson_page_note = opening
            opening = ("🎓 %s — урок на вкладке «Слова»." % session.label())
        if session.is_scene:
            # Сцена: по-русски можно — модель в сцене не зовётся, язык урока
            # от русской строки не «переключается».
            opening += ("\n🎬 Сцена: «%s». Я официант, ты гость. Отвечай "
                        "по-английски вслух (можно и текстом). Шагов: %d."
                        % (scene_title or session.scene_id, session.scene_total_steps))
        try:
            self.reactions.reset()          # новый урок — новый счёт стараний
        except Exception:
            pass
        self._story_context = bool(data.get("story"))   # урок-аудирование
        # §101 (01.12.2026): рассказ из материала произносим САМИ один раз
        self._story_narrated = False
        # §142: связка «поговорили — теперь фразы» говорится ОДИН раз за урок
        self._phrase_part_announced = False
        self._story_heard = set()      # §102: слова пересказа за весь урок
        self._story_phrase_ok = False  # §167: фраза о рассказе была?
        self._story_plays = 0          # §103: сколько раз рассказ повторяли
        self._story_retold = False     # §103: пересказ зачтён — кнопку прячем
        # ЭКЗАМЕН: своя сессия со баллом (10 вопросов, 0/1/2 за ответ).
        # Балл по ходу ученику не показываем — только в конце.
        self._exam = (exam_mod.ExamSession(session.lesson_id, session.point_id)
                      if data.get("check") else None)
        self._exam_pending = []          # тексты ответов, ждущие разбора
        self._exam_done = False
        self._exam_last = None           # итог последнего экзамена (для чата)
        # Счёт вопросов для промпта: затравка УЖЕ содержит первый вопрос,
        # поэтому перед первым ответом ученика задан 1 вопрос.
        self._sync_exam_asked()
        # 🔴 06.12.2026: если урок уже ОБЪЯВЛЕН диспетчером (сводка +
        # «Начинаем Урок 2.6»), второй раз не пишем — иначе одна и та же
        # строка висит в чате дважды.
        if getattr(self, "_lesson_announced", False):
            self._lesson_announced = False
        else:
            self.add_message(self.teacher_name, opening)
        # §107 (02.12.2026): при АВТОПЕРЕХОДЕ называем урок голосом —
        # «Урок 1.2. Good morning / Good evening». Ученик должен слышать,
        # куда попал, а не догадываться по реплике модели.
        if auto:
            self._say("Урок %s. %s." % (getattr(session, "code", "") or "",
                                         data.get("title") or ""))
        # 🔴 §146 (06.12.2026): РАССКАЗ говорит ПРИЛОЖЕНИЕ — слово в слово из
        # файла. Модель рассказ НЕ сочиняет и НЕ пересказывает: на живой
        # истории 1.5 она ушла в допрос про завтрак и работу.
        # 🔴 §146.1 (06.12.2026, жалоба ученика): «не надо озвучивать весь
        # текст». Синтезатор читал рассказ целиком, ученик не дослушал и
        # злился. Теперь рассказ — ТЕКСТ в чате, голоса нет.
        try:
            story_now = lesson_material.story_lines(data.get("id"))
        except Exception as exc:
            print("\u26a0\ufe0f Рассказ урока не прочитался: %s" % exc)
            story_now = []
        quiz_mode = bool(story_now) and lesson_material.has_quiz(data.get("id"))
        if quiz_mode:
            self.add_message(self.teacher_name,
                             "\U0001F4D6 Рассказ урока:\n" + "\n".join(story_now))
            self.add_message(self.teacher_name,
                             "\U0001F9E9 Прочитай рассказ — потом я задам "
                             "вопросы по нему. Отвечай по-английски.")
            print("\U0001F4D6 §146: рассказ из файла (%d строк), вопросов на "
                  "запуск: %d" % (len(story_now),
                                  len(lesson_material.ask(data.get("id")))))
        # §86: то, о чём будем говорить, ученик видит ДО вопроса: сцену
        # пишет человек, модель её не пересказывает (иначе переврёт).
        if material and material.get("scene") and not (
                story_now and lesson_material.has_quiz(data.get("id"))):
            self.add_message(self.teacher_name,
                             "🎬 Сцена урока:\n" +
                             lesson_material.scene_text(data.get("id")))
            # 🔴 06.12.2026 (§138): сцена — ОБРАЗЕЦ, а вопросы урока — про
            # жизнь ученика (правило 1.10). Без связки вопрос «What is your
            # name?» после сцены про Тома и Анну выглядел ошибкой: «почему бот
            # спрашивает, как меня зовут, а текст про Тома и Анну?» Связку
            # говорит ПРИЛОЖЕНИЕ: модель её не перепишет и не забудет.
            bridge = ""
            try:
                bridge = lesson_material.scene_bridge(data.get("id"))
            except Exception as exc:
                print("⚠️ Связка сцены не собралась: %s" % exc)
            if bridge:
                self.add_message(self.teacher_name, bridge)
        try:
            self.tabs.set("Чат")          # урок идёт в чате — покажем его
        except Exception:
            pass
        self.lesson_bar.set_lesson(session.label(),
                                   lesson_mod.type_label(session.lesson_type),
                                   session.progress_text())
        self._apply_lesson_input_state(session)
        self._lesson_state("thinking")
        if session.is_scene:
            # вопросы задаёт ПРИЛОЖЕНИЕ: сервер (модель) не нужен вообще
            # Решение 106 (09.11.2026): дрилл по прошлой ошибке идёт и в
            # сценном уроке — раньше он был только в ветке «урок ведёт
            # модель», то есть на всём пути сцен НЕ РАБОТАЛ ВООБЩЕ.
            if self._start_scene_drill(session):
                return session
            self._scene_ask(session)
            return session
        # §64 (скриншот 10.11.2026): дрилл по прошлой ошибке идёт ПОСЛЕ
        # объявления урока и ЗАМЕНЯЕТ первую реплику модели. Раньше модель
        # звалась всё равно и вторым заданием 1/3 просила повторить ОШИБКУ
        # («I was hoping you could say "want to see"») — ученик повторял
        # верно, а приложение считало это промахом.
        if self._start_mistake_drill(session):
            return session          # задание говорит приложение, модель не нужна
        # §107 (02.12.2026): ФОТО — отдельный урок блока. Задание даёт
        # ПРИЛОЖЕНИЕ сразу (картинка + порог букв), модель не зовётся:
        # раньше фото приезжало хвостом к последнему уроку и мешало итогу.
        if lesson_mod.is_photo_lesson(session.lesson_type):
            self._lesson_state("thinking")
            self._wait_for_speech(self._start_picture_task)
            return session
        # 04.12.2026: УРОКИ СЛОВ — два этапа. Задания даёт ПРИЛОЖЕНИЕ.
        if self._start_words_lesson(session):
            return session
        # §80: 4-й урок блока — петля. Задания тоже даёт ПРИЛОЖЕНИЕ.
        if self._start_loop_lesson(session):
            return session
        # §82: у урока есть русские фразы — задание даёт ПРИЛОЖЕНИЕ,
        # модель не нужна вообще (как в сцене).
        if self._start_translate_lesson(session):
            return session
        if self.server_ready:
            self._open_lesson_dialog(lesson_payload, student_text)
        else:
            # сервер молчит — ждём его («ожидание»), занятие пока «на паузе»
            self._run_when_server_ready(
                lambda: self._open_lesson_dialog(lesson_payload, student_text),
                on_timeout=self._lesson_server_timeout)
        return session

    @staticmethod
    def _test_tail_flag():
        """Включён ли 🧪 тестовый режим «сразу конец урока» (см. config)."""
        path = getattr(config, "LESSON_TEST_TAIL_FLAG", "")
        try:
            return bool(path) and os.path.exists(path)
        except Exception:
            return False

    def _test_lesson_id(self):
        """🧪 Тест: ЛЮБОЙ обычный урок (не экзамен) — первый по карте.

        Закрытость и «пройдено» намеренно не смотрим: прогресс ученика уже
        ушёл вперёд (1.1–1.3 пройдены, дальше экзамен 1.4), а проверить надо
        ОБЫЧНОЕ занятие с тремя заданиями и фото в конце.
        """
        try:
            order = list(getattr(self.progress_map, "_lesson_order", []) or [])
        except Exception as exc:
            print("⚠️ Тест: карта не прочиталась (%s)" % exc)
            return ""
        for lesson_id in order:
            data = self._lesson_data(lesson_id) or {}
            if lesson_mod.is_check_lesson(data.get("type")):
                continue                    # экзамен пропускаем
            return lesson_id
        return ""

    def _jump_to_lesson_tail(self, session):
        """🧪 Тест: подвести урок к ПОСЛЕДНЕМУ шагу (задание + реплика).

        Нужен, чтобы проверить конец урока (итог → похвала → фото), не
        проходя три задания заново. Включается флаг-файлом, в обычной работе
        не вызывается.
        """
        try:
            if lesson_mod.is_check_lesson(session.lesson_type):
                print("⚠️ ТЕСТ: это ЭКЗАМЕН, а нужен обычный урок — пропускаю прыжок")
                return
            if session.has_tasks:
                session.tasks_done = max(0, session.tasks_total - 1)
                session.task_phase = lesson_mod.TASK_ASK
            # реплик оставляем ОДНУ до страховочного предела (не до плана 12:
            # план больше не закрывает урок, lesson.py §38)
            session.replies = max(0, session.hard_reply_limit - 1)
        except Exception as exc:
            print("⚠️ Тестовый прыжок в конец урока не удался: %s" % exc)
            return
        print("🧪 ТЕСТ: урок сразу на последнем шаге "
              "(задание %d/%d, реплика %d/%d — осталась одна)"
              % (session.task_index, session.tasks_total or 0,
                 session.replies + 1, session.hard_reply_limit))
        # Сообщение ПО-АНГЛИЙСКИ: русская реплика переключает язык урока
        # (проверено 26.10.2026 — при русском тексте ответ шёл по-русски).
        self.add_message(self.teacher_name,
                         "🧪 TEST MODE: this lesson starts at the LAST step. "
                         "Answer once and I will show the summary and the "
                         "photo task.")

    def _open_lesson_dialog(self, lesson_payload, student_text=""):
        """Дать Джейн начать занятие (первая реплика урока).

        student_text — что ученик сказал перед стартом: Джейн сначала коротко
        ответит на это, а потом поведёт урок (пусто — обычная затравка).
        """
        try:
            self.chat.begin_lesson(lesson_payload, student_text=student_text)
        except Exception as exc:
            print("⚠️ Не удалось начать занятие в чате: %s" % exc)

    def _continue_lesson_dialog(self):
        """Служебный ход: модель даёт СЛЕДУЮЩЕЕ задание (§64, 10.11.2026).

        Нужен там, где реплику проверило приложение (дрилл): в модель она не
        уходила, ответа не было — и урок молча стоял на 2 из 3.
        """
        if not getattr(self, "server_ready", False):
            try:
                self._run_when_server_ready(self._continue_lesson_dialog)
            except Exception as exc:
                print("⚠️ Урок не продолжится: %s" % exc)
            return False
        try:
            ok = bool(self.chat.continue_lesson())
        except Exception as exc:
            print("⚠️ Продолжение урока не удалось: %s" % exc)
            return False
        if not ok:
            print("⚠️ Продолжение урока не заказано (модель занята)")
        return ok

    def _lesson_server_timeout(self):
        """Сервер не ответил за отведённое время — занятие придётся закрыть."""
        if self.lesson.is_active:
            self.lesson.abort()

    def _apply_lesson_input_state(self, session):
        """Включить/выключить текст и запись по типу урока."""
        if session is None or not session.is_active:
            self.input_bar.set_locked(False)
            self.control_bar.set_record_enabled(True)
            self._apply_gloss_state(None)
            return
        self._apply_gloss_state(session)
        # §106: переводчик включается/выключается вместе с уроком
        self._apply_translate_state(session)
        if session.allows_text():
            self.input_bar.set_locked(False)
        else:
            # На экзамене словарь выключен совсем (подсказок нет) — поле
            # остаётся замком даже с русскими буквами.
            self.input_bar.set_locked(
                True, lesson_mod.locked_hint(session.lesson_type),
                allow_dictionary=session.allows_dictionary())
        self.control_bar.set_record_enabled(session.allows_voice())

    def _apply_gloss_state(self, session):
        """Подсказки-переводы по наведению: в уроке-рассказе ВЫКЛЮЧЕНЫ.

        🔴 §146.2 (07.12.2026, живой урок 3.1). Ученик: «бот просит
        пересказать содержимое, но какой смысл, если я вижу текст на
        английском и там же есть перевод по наведению мыши». Пока идёт
        опрос по содержанию, подсказки мешают читать рассказ самому.
        """
        view = getattr(self, "chat_view", None)
        setter = getattr(view, "set_gloss", None)
        if setter is None:
            return
        on = True
        try:
            if session is not None:
                on = not (self._material_of(
                    getattr(session, "lesson_id", "")) or {}).get("quiz")
        except Exception:
            on = True
        try:
            setter(on)
        except Exception as exc:
            print("\u26a0\ufe0f Подсказки-переводы не переключились: %s" % exc)

    def _apply_translate_state(self, session=None):
        """Сказать полю ввода, есть ли сейчас ПОДСКАЗКА-ПЕРЕВОД (§106).

        Зовётся при каждом входе в урок и при выходе из него: в
        уроке-аудировании кнопка обязана звать «Отправить», а не
        «💡 Перевести», иначе русский пересказ снова уедет в переводчик.
        """
        bar = getattr(self, "input_bar", None)
        setter = getattr(bar, "set_translate_enabled", None)
        if setter is None:
            return
        try:
            if session is None:
                session = self.lesson.current()
        except Exception:
            session = None
        try:
            off = self._translation_off()
        except Exception:
            off = False
        try:
            setter(not off)
        except Exception:
            pass

    def _note_hint(self):
        """Подсказка перевода пошла в дело (ученик произнёс её).

        Нужна ИТОГУ занятия: сколько раз ученик выкручивался подсказкой.
        Вне занятия ничего не считаем.
        """
        session = self.lesson.current()
        if session is None or not session.is_active:
            return
        session.use_hint()

    def _note_mistakes(self, count):
        """Записать ошибки разбора в сессию занятия (для итога)."""
        session = self.lesson.current()
        if session is None or not session.is_active:
            return
        session.add_mistakes(count)

    # §110 (03.12.2026). Решение ученика: «это должно быть правилом, я не
    # должен каждый урок или блок или карту это исправлять». Поэтому правки
    # идут в итог через ОДИН слив, а не «не забыть подключить новый путь».
    #
    # Зачем ещё и копилка: правку одной и той же реплики видят ДВА пути —
    # Аналитик (errors) и проверка описания фото (changes). Без копилки итог
    # считал бы одну ошибку дважды. Одна и та же пара (было → стало) в одном
    # ответе ученика = ОДНА запись в итоге.
    def _correction_store(self, session):
        """Копилка правок ЭТОГО урока: что уже попало в итог (§110)."""
        lesson_id = getattr(session, "lesson_id", None)
        store = getattr(self, "_corrections", None)
        if not isinstance(store, dict) or store.get("lesson") != lesson_id:
            store = {"lesson": lesson_id, "seen": set(), "pairs": set()}
            self._corrections = store
        return store

    @staticmethod
    def _correction_pairs(items=None, pair=None):
        """Пары (было, стало) из правки любого вида (§110).

        У правок разные имена полей: Аналитик и фото — wrong/right, разбор
        сцены — said/fix. Берём терпимо: не нашли — просто не считаем.
        """
        out = []
        if pair:
            try:
                out.append((str(pair[0] or "").strip().lower(),
                            str(pair[1] or "").strip().lower()))
            except (TypeError, IndexError):
                pass
        for item in items or ():
            if not isinstance(item, dict):
                continue
            wrong = item.get("wrong")
            if wrong is None:
                wrong = item.get("said")
            if wrong is None:
                wrong = item.get("error")
            right = item.get("right")
            if right is None:
                right = item.get("fix")
            if right is None:
                right = item.get("correct")
            out.append((str(wrong or "").strip().lower(),
                        str(right or "").strip().lower()))
        return [p for p in out if p[0] or p[1]]

    def _note_corrections(self, items=None, stage="", pair=None, whole=False):
        """ВСЕ правки, которые ученик ВИДЕЛ, — в ИТОГ урока (§110).

        items — список правок (Аналитик / фото / разбор сцены), pair —
        готовая пара для дрилла и петли (там правка строкой «Correct: …»).
        whole=True — путь, который заново разбирает УЖЕ учтённые реплики
        (разбор сцены в конце урока): считаем только новые пары.
        Возвращает, сколько записей добавлено в итог.
        """
        pairs = self._correction_pairs(items, pair)
        if not pairs:
            return 0
        session = self.lesson.current()
        if session is None or not session.is_active:
            return 0
        store = self._correction_store(session)
        reply = int(getattr(session, "replies", 0) or 0)
        fresh = []
        for item in pairs:
            if whole:
                if item in store["pairs"]:
                    continue
            elif (reply, item) in store["seen"]:
                continue
            store["seen"].add((reply, item))
            store["pairs"].add(item)
            fresh.append(item)
        if not fresh:
            print("🖍️ Правки уже в итоге урока (%s): %d" % (stage, len(pairs)))
            return 0
        self._note_mistakes(len(fresh))
        print("🖍️ В итог урока из «%s»: правок %d" % (stage or "?", len(fresh)))
        return len(fresh)

    def _lesson_state(self, state):
        """Состояние робота во время занятия (пока заглушка — только лог)."""
        if getattr(self, "character", None) is None:
            return
        try:
            self.character.set_state(state)
        except Exception:
            pass

    # ---------- колбэки занятия ----------
    def _on_lesson_started(self, session):
        # урок пошёл — стартовые кнопки в чате больше не нужны
        self._hide_quick()
        self.lesson_bar.set_lesson(session.label(),
                                   lesson_mod.type_label(session.lesson_type),
                                   session.progress_text())

    def _on_lesson_reply(self, state):
        if not state:
            return
        # §36: у урока с заданиями полоса показывает ЗАДАНИЯ («Задание 2/3»),
        # а не реплики; экзамен и аудирование — по-прежнему реплики.
        session = self.lesson.current()
        text = (session.progress_text() if session is not None
                else "%d/%d" % (state["replies"], state["target"]))
        self.lesson_bar.set_progress(text)

    def _finish_exam(self):
        """Экзамен отвечен полностью: итог, запись в профиль, закрытие."""
        exam = getattr(self, "_exam", None)
        if exam is None or getattr(self, "_exam_done", False):
            return None
        self._exam_done = True
        result = exam.result()
        self._exam_last = result
        user_id = (self.current_user or {}).get("id")
        try:
            profile_store.record_exam(exam.lesson_id, result["score"],
                                     result["passed"], user_id)
        except Exception as exc:
            print("⚠️ Не удалось записать балл экзамена: %s" % exc)
        try:
            self.lesson.finish()        # дальше — _on_lesson_finished
        except Exception as exc:
            print("⚠️ Экзамен не закрылся: %s" % exc)
        return result

    @staticmethod
    def exam_summary_text(result):
        """Итог экзамена для чата (по решению ученика — в КОНЦЕ занятия)."""
        if not result:
            return "🎯 Экзамен закончен."
        lines = ["🎯 ЭКЗАМЕН: %s" % exam_mod.score_text(result.get("score"))]
        marks = "".join(str(int(x)) for x in (result.get("answers") or []))
        if marks:
            lines.append("📋 Баллы за ответы: %s" % " ".join(marks))
        if result.get("passed"):
            lines.append("✅ Сдал! Порог %d из 10 пройден — блок засчитан."
                         % exam_mod.PASS_SCORE)
        else:
            lines.append("❌ Пока не сдал: нужно %d из 10. Пересдача — в любой "
                         "момент, ограничений нет." % exam_mod.PASS_SCORE)
        full = int(result.get("correct_full") or 0)
        lines.append("💪 Полных ответов (2 балла): %d из %d."
                     % (full, int(result.get("questions") or 0)))
        mistakes = int(result.get("mistakes") or 0)
        lines.append("📝 Ошибок в разборе: %d." % mistakes)
        failed = int(result.get("unverified") or 0)
        if failed:
            # честно: за такие ответы больше 1 балла не давали
            lines.append("🔍 Не разобрано ответов: %d (за них не выше 1 балла)."
                         % failed)
        return "\n".join(lines)

    def _on_lesson_finished(self, session):
        """Урок доигран до конца: засчитываем и обновляем карту."""
        # 🔴 §162 (12.12.2026): ученик не должен решить, что программа
        # повисла. Итог показывается не сразу: сначала надо дождаться
        # конца озвучки последнего ответа (до 20 с) — на экране в это
        # время ничего не меняется. Облачко говорит, ЧЕМ занят робот.
        _progress_show(self, BUBBLE_SUMMARY)
        user_id = (self.current_user or {}).get("id")
        # Ответ учителя на последнюю реплику ещё В ПУТИ: не показываем итог
        # сейчас, иначе он встанет РАНЬШЕ реплики и оборвёт её озвучку
        # (живой баг 25.10.2026: фото пришло раньше ответа, Вербот запнулся).
        # Дождёмся конца ответа — см. _run_deferred_finish.
        if getattr(self, "_reply_in_flight", False):
            self._deferred_finish = session
            try:
                self.window.after(
                    int(getattr(config, "LESSON_TAIL_FALLBACK_MS", 20000)),
                    self._run_deferred_finish)
            except Exception:
                pass
            return
        exam_result = getattr(self, "_exam_last", None)
        # на экзамене урок засчитывается ТОЛЬКО при сданном балле (решение:
        # балл нужен для перехода вперёд, пересдач без ограничений)
        if exam_result is not None and not exam_result.get("passed"):
            self.add_message(self.teacher_name, self.exam_summary_text(exam_result))
            self._end_lesson()
            self._refresh_side_views()
            self._lesson_state("thinking")
            return
        # Сдано ли занятие — решает кнопка «Далее»: путь выше открыт только
        # когда урок пройден (правило ученика 04.12.2026).
        passed = not getattr(self, "_lesson_failed", False)
        self._lesson_failed = False
        if not passed:
            print("🚫 Урок %s НЕ засчитан" % session.lesson_id)
        else:
            try:
                profile_store.record_lesson_completed(session.lesson_id,
                                                      user_id)
            except Exception as exc:
                print("⚠️ Не удалось засчитать урок: %s" % exc)

        if exam_result is not None:
            self.add_message(self.teacher_name, self.exam_summary_text(exam_result))
            self._end_lesson()
            self._refresh_side_views()
            self._lesson_state("happy")
            # §107: после сданного экзамена тоже ведём ДАЛЬШЕ по плану
            # (следующий урок блока — фото), а не оставляем ученика в чате.
            self._schedule_nav_after_lesson(session, block_done="", delay=0)
            _end_buttons = getattr(self, "_lesson_end_buttons", None)
            if _end_buttons is not None:
                _end_buttons(session, passed=True)
            return

        # Итог обычного занятия (25.10.2026): счётчики копились в сессии,
        # но нигде не показывались. Балла тут нет — только реплики,
        # подсказки, ошибки и похвала; подсказки НЕ наказывают.
        block_done = ""
        try:
            profile = self._active_profile()
            if (session.point_id
                    and self.progress_map.get_point_state(session.point_id, profile)
                    == progress_map.COMPLETED):
                block_done = session.block_title or session.point_id
        except Exception:
            block_done = ""
        text = lesson_summary.summary_text(session, block_title=block_done)
        # Звук конца урока: сдан — вверх, не сдан — молчим (промах уже звучал)
        if passed:
            sfx.play("done")
        self.add_message(self.teacher_name, text)
        # Голосом — короткая АНГЛИЙСКАЯ похвала: русский итог английским
        # голосом читать нельзя (цель проекта — говорение).
        praise = lesson_summary.praise_text(session)
        self.add_message(self.teacher_name, praise)
        # Похвала — тоже ПОСЛЕ речи: tts.speak() глушит текущую реплику, и
        # последний ответ обрывался на полуслове (баг 26.10.2026).
        if getattr(self, "_speech_busy", False):
            self._say_after_current(praise)
        else:
            self._say(praise)
        self._end_lesson()
        self._refresh_side_views()
        self._lesson_state("happy")
        # Задание с картинкой — В КОНЦЕ урока (решение ученика): фото
        # приходит репликой преподавателя, ответ голосом или письмом.
        # Выгружаем ТОЛЬКО когда Вербот досказал: иначе фото и просьба
        # влезали посреди реплики/похвалы (баг 26.10.2026).
        if getattr(session, "is_scene", False):
            # сцена: фото-задание после неё не даём — пилот идёт без модели
            print("🎬 Сцена закрыта: фото-задание пропущено")
            self._schedule_nav_after_lesson(session, block_done, delay=0)
            _end_buttons = getattr(self, "_lesson_end_buttons", None)
            if _end_buttons is not None:
                _end_buttons(session, passed=passed)
            return
        # §107 (02.12.2026): фото больше НЕ приезжает хвостом к последнему
        # уроку — у него свой урок в блоке (у Пустыни 1.6). Здесь только
        # переход: следующий урок блока автоматически или карта.
        # Решение ученика 03.12.2026: итог урока НЕ уводит с экрана. Переход
        # только запоминаем (delay=0), а в чате ждут кнопки «Повторить» и
        # «Закрыть»: «Закрыть» ведёт туда, куда раньше вело автоматически.
        self._schedule_nav_after_lesson(session, block_done, delay=0)
        _end_buttons = getattr(self, "_lesson_end_buttons", None)
        if _end_buttons is not None:
            _end_buttons(session, passed=passed)

    # ---------- итог урока: ждём кнопку ученика (03.12.2026) ----------
    def _lesson_end_buttons(self, session, passed=True):
        """Итог показан — НЕ уводим с экрана, даём прочитать статистику.

        Решение ученика 03.12.2026: после итога приложение само уходило на
        карту, и статистику прочитать было некогда. Теперь в чате кнопки:
          • «Повторить урок» — тот же урок заново;
          • «Далее» — СЛЕДУЮЩИЙ урок блока. Только когда урок зачтён:
            не сдал — путь на уровень выше не открыт (решение 04.12.2026);
          • «Закрыть» — на карту, смотреть свой прогресс.
        """
        lesson_id = str(getattr(session, "lesson_id", "") or "")
        point_id = str(getattr(session, "point_id", "") or "")
        self._summary_repeat = ({"lesson": lesson_id, "point": point_id}
                                if lesson_id else None)
        buttons = [("🔁  Повторить урок", self._repeat_after_summary)]
        if passed:
            buttons.append(("➡️  Далее", self._next_after_summary))
        buttons.append(("✅  Закрыть", self._close_after_summary))
        shown = self._quick_set(buttons)
        print("📄 Итог урока: ждём кнопку ученика%s%s"
              % ("" if passed else " (урок не зачтён — «Далее» нет)",
                 "" if shown else " — кнопки не показались"))
        return shown

    def _repeat_after_summary(self):
        """«Повторить урок»: тот же урок заново, запомненный переход отменён."""
        self._hide_quick()
        self._quick_reset()
        target = getattr(self, "_summary_repeat", None) or {}
        self._summary_repeat = None
        self._nav_pending = None            # на карту не пойдём
        lesson_id = str(target.get("lesson") or "")
        point_id = str(target.get("point") or "")
        if not lesson_id:
            print("⚠️ Повтор: урок не запомнился")
            return False
        print("🔁 Повтор урока %s по просьбе ученика" % lesson_id)
        try:
            self.start_lesson(lesson_id, point_id)
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Урок не повторился: %s" % exc)
            return False
        return True

    def _next_after_summary(self):
        """«Далее»: следующий урок блока (путь выше открыт — урок зачтён)."""
        self._hide_quick()
        self._quick_reset()
        target = getattr(self, "_summary_repeat", None) or {}
        self._summary_repeat = None
        if getattr(self, "lesson", None) is not None and self.lesson.is_active:
            return False
        point_id = str(target.get("point") or "")
        lesson_id = str(target.get("lesson") or "")
        nxt = ""
        try:
            nxt = self._next_lesson_of_block(point_id, lesson_id)
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Следующий урок не определён: %s" % exc)
        self._nav_pending = None
        if nxt:
            print("➡️ Далее: открываю следующий урок %s" % nxt)
            try:
                self.start_lesson(nxt, point_id, auto=True)
                return True
            except Exception as exc:                 # noqa: BLE001
                print("⚠️ Следующий урок не начался: %s" % exc)
        print("➡️ Далее: уроков в блоке больше нет — открываю карту")
        self._show_map_with_flash(point_id)
        return True

    def _close_after_summary(self):
        """«Закрыть»: статистику прочитали — на карту, смотреть прогресс."""
        self._hide_quick()
        self._quick_reset()
        target = getattr(self, "_summary_repeat", None) or {}
        self._summary_repeat = None
        point_id = str(target.get("point") or "")
        if getattr(self, "lesson", None) is not None and self.lesson.is_active:
            return False
        self._nav_pending = None
        print("📄 Итог закрыт учеником: открываю карту")
        self._show_map_with_flash(point_id)
        return True

    def _is_last_lesson_of_block(self, session):
        """Последний ли урок блока по ПЛАНУ (решение ученика 01.12.2026).

        На карту ведём ТОЛЬКО после ПОСЛЕДНЕГО урока блока. Если ученик
        перепроходит урок в середине блока, открываем список уроков —
        даже когда блок по прогрессу был пройден раньше.
        None — определить не удалось (тогда решает прогресс).
        """
        try:
            rows = self.progress_map.lessons_of(session.point_id)
            ids = [str((row or {}).get("id") or "") for row in rows]
            ids = [i for i in ids if i]
            if not ids:
                return None
            return ids[-1] == str(session.lesson_id)
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Последний урок блока не определён: %s" % exc)
            return None

    # ---------- переход после урока (§98) ----------
    def _schedule_nav_after_lesson(self, session, block_done="", delay=1600,
                                   last_of_block=None):
        """Запомнить, куда вести ученика после урока (запрос 30.11.2026).

        Правило ученика: урок кончился — сами открываем СПИСОК УРОКОВ блока,
        а если блок пройден — КАРТУ с вспышкой на точке. delay=0 значит
        «решит вызывающий»: когда после итога идёт фото-задание, переход
        ждёт ответа на него (см. _picture_reply).
        """
        try:
            point_id = str(getattr(session, "point_id", "") or "")
            lesson_id = str(getattr(session, "lesson_id", "") or "")
            if not point_id:
                return False
            if last_of_block is None:
                last_of_block = self._is_last_lesson_of_block(session)
            self._nav_pending = {"point": point_id, "lesson": lesson_id,
                                 "block_done": bool(block_done),
                                 "last_of_block": last_of_block}
            if delay:
                self.window.after(int(delay), self._apply_nav_pending)
            return True
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Переход после урока не запланирован: %s" % exc)
            return False

    def _next_lesson_of_block(self, point_id, lesson_id):
        """Следующий урок блока по ПЛАНУ (§107, решение ученика 02.12.2026).

        Порядок уроков задаёт план (`lessons_of`), а не прогресс:
        перепрохождение середины блока всё равно ведёт ВПЕРЁД по списку.
        Пусто — урок последний в блоке.
        """
        try:
            rows = self.progress_map.lessons_of(point_id) or []
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Следующий урок не определён: %s" % exc)
            return ""
        ids = [str((row or {}).get("id") or "") for row in rows]
        ids = [i for i in ids if i]
        try:
            index = ids.index(str(lesson_id))
        except ValueError:
            return ""
        return ids[index + 1] if index + 1 < len(ids) else ""

    def _apply_nav_pending(self):
        """Куда вести ученика после урока (§107).

        Правило ученика 02.12.2026:
          • урок кончился сам → СРАЗУ следующий урок блока, и бот объявляет
            его номер и название;
          • урок был последним в блоке → карта с вспышкой на точке;
          • ученик сам вышел («Выйти») → список уроков блока.
        """
        nav = getattr(self, "_nav_pending", None)
        # 🔴 05.12.2026: урок слов идёт СТРАНИЦЕЙ. Пока страница открыта,
        # ученик смотрит итог — переключать вкладку из-под него нельзя.
        if getattr(self, "words_page_ctrl", None) is not None:
            self._nav_pending = nav
            try:
                self.window.after(1500, self._apply_nav_pending)
            except Exception:
                self._nav_pending = None
            return
        self._nav_pending = None
        if not nav:
            return
        # ученик уже начал другой урок — мешать не будем
        if self.lesson.is_active:
            return
        point_id = nav["point"]
        lesson_id = nav["lesson"]
        profile = self._active_profile()
        # 🔴 01.12.2026 (жалоба ученика): на карту ведём ТОЛЬКО после
        # ПОСЛЕДНЕГО урока блока. Раньше решало состояние точки, а оно
        # бывает «пройдено» и тогда, когда ученик перепроходит урок в
        # середине блока: после 1.1 открывалась карта вместо списка уроков.
        done = nav.get("last_of_block")
        if done is None:
            done = bool(nav.get("block_done"))
            try:
                done = (self.progress_map.get_point_state(point_id, profile)
                        == progress_map.COMPLETED)
            except Exception:                        # noqa: BLE001
                pass
        # §107: ученик вышел сам — список уроков (дальше его выбор)
        if nav.get("to_list"):
            print("🧭 Ученик вышел из урока: открываю список уроков %s"
                  % point_id)
            self._open_lesson_list(point_id, lesson_id, profile)
            return
        next_id = ""
        if not done:
            next_id = self._next_lesson_of_block(point_id, lesson_id)
        if next_id:
            print("🧭 Урок закрыт: открываю СЛЕДУЮЩИЙ урок %s (блок %s)"
                  % (next_id, point_id))
            try:
                self.start_lesson(next_id, point_id, auto=True)
                return
            except Exception as exc:                 # noqa: BLE001
                print("⚠️ Следующий урок не начался: %s" % exc)
            # не вышло — не молчим: пусть ученик выберет сам
            self._open_lesson_list(point_id, lesson_id, profile)
            return
        if done:
            print("🧭 Блок пройден: открываю карту, вспышка на %s" % point_id)
            self._show_map_with_flash(point_id)
            return
        # урок последний в блоке, но блок ещё не «пройден» (например,
        # остались непройденные уроки) — показываем список
        print("🧭 Дальше уроков нет: открываю список уроков блока %s" % point_id)
        self._open_lesson_list(point_id, lesson_id, profile)

    def _open_lesson_list(self, point_id, lesson_id="", profile=None):
        """Окно со списком уроков блока (выбор ученика)."""
        profile = profile if profile is not None else self._active_profile()
        try:
            point = self.progress_map.get_point(point_id) or {}
            location_id = self.progress_map.location_of(point_id)
            location_title = (self.progress_map.get_location(location_id)
                              or {}).get("title") or ""
        except Exception:                            # noqa: BLE001
            point, location_title = {}, ""
        chosen = None
        try:
            chosen = BlockPanel.ask(
                self.window, self.palette, point, location_title,
                exams={},            # §111: экзаменов нет — плашек нет
                states=self._block_lesson_states(point, profile),
                flash=lesson_id)
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Список уроков после занятия не открылся: %s" % exc)
        if chosen == VOCAB_RESULT:
            self.review_vocabulary()
        elif chosen and chosen != lesson_id:
            self.start_lesson(chosen, point_id)

    def _show_map_with_flash(self, point_id):
        """Вкладка «Карта» + вспышка пройденной точки (§98)."""
        try:
            self.tabs.set("Карта")
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Вкладка «Карта» не открылась: %s" % exc)
        try:
            map_view = getattr(self, "map_view", None)
            if map_view is None:
                return
            # вкладка показывается с задержкой — вспышку даём после отрисовки
            self.window.after(300, lambda: map_view.flash_token(
                point_id, getattr(config, "MAP_FLASH_SECONDS", 3.0)))
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Вспышка на карте не запустилась: %s" % exc)

    # ---------- задание с картинкой ----------
    def _clear_picture_task(self):
        """Снять задание с картинкой (живой баг 22.11.2026).

        Ученик открыл на карте «Работу над ошибками», а ответ на ПЕРВЫЙ вопрос
        петли ушёл в проверку ОПИСАНИЯ ФОТО: `_picture` оставался от прошлого
        урока, а в `_handle_reply` проверка фото стоит РАНЬШЕ петли и сцены —
        реплика съедалась. Задание снимается и при конце урока, и при старте
        нового (в логе было «🔁 Петля 1/6», а зачёта нет).
        """
        if getattr(self, "_picture", None) is None:
            return False
        print("🧹 Задание с картинкой снято (урок закрыт или начат новый)")
        self._picture = None
        try:
            self.input_bar.clear_counter()
        except Exception:
            pass
        return True

    def _picture_level(self):
        """Уровень для порога букв: сначала ЛОКАЦИЯ урока, потом профиль.

        §94 (25.11.2026): раньше брался только уровень ПРОФИЛЯ — ученик A2
        на первом уроке Пустыни получал «не меньше 105 букв». У локаций
        уровень в плане уже есть (пустыня A0, лес A1, город A2).
        Пусто → "" (порог как у A2, как было).
        """
        point_id = getattr(self, "_picture_point", "") or ""
        level = ""
        if point_id:
            try:
                place = self.progress_map.location_of(point_id)
                level = str((self.progress_map.get_location(place) or {})
                            .get("level") or "")
            except Exception as exc:
                print("⚠️ Уровень локации не прочитан: %s" % exc)
        if not level:
            level = self._student_level() or ""
        return level

    def _picture_block_number(self):
        """Номер блока для порога букв (0 — не знаем)."""
        number = getattr(self, "_picture_block_n", None)
        if number:
            return number
        point_id = getattr(self, "_picture_point", "") or ""
        try:
            return (self.progress_map.get_point(point_id) or {}).get("number") or 0
        except Exception:
            return 0

    def _start_picture_task(self):
        """Показать фото и включить порог букв. Одно фото за заход.

        Ответ принимается и голосом, и письмом — путь один (текст
        реплики), поэтому проверка тоже одна (_picture_reply).
        """
        # §62 (жалоба ученика 07.11.2026): фото каждый урок одно и то же —
        # брался первый ключ по алфавиту (bus-stop). Теперь показываем по кругу,
        # список показанных лежит в профиле ученика.
        user_id = (self.current_user or {}).get("id")
        try:
            used = profile_store.pictures_used(user_id)
        except Exception as exc:
            print("⚠️ Список показанных фото не прочитан: %s" % exc)
            used = []
        material = getattr(self, "_picture_material", None) or {}
        # §86 (шаг 3): фото по теме урока — у каждой картинки в
        # assets/pictures/pictures.json есть topic и points.
        task = picture_task.describe_task(self._picture_level(), used=used,
                                          topic=material.get("topic") or "",
                                          key=material.get("picture") or "",
                                          block=self._picture_block_number())
        if not task:
            print("ℹ️ Фото для задания не найдено (§18: assets/pictures)")
            # Фото нет — урок всё равно кончился: снимаем блокировку, иначе
            # приложение навсегда перестанет пускать реплики в модель.
            self._lesson_closing = False
            return False
        self._picture = task
        self._lesson_closing = False        # фото показано — реплики снова идут
        try:
            profile_store.mark_picture_shown(task.get("key"), user_id=user_id)
        except Exception as exc:
            print("⚠️ Показанное фото не записано: %s" % exc)
        # Текст задания — ПО-АНГЛИЙСКИ (просьба ученика 26.10.2026):
        # русская реплика учителя в истории переключает урок на русский.
        # §86: слова урока — МЯГКАЯ подсказка, требования нет. Решение
        # ученика 16.11.2026: фразы урока использовать не обязательно.
        words = [str(w).strip() for w in (material.get("words") or [])
                 if str(w).strip()][:5]
        task["words"] = words
        hint = (" Try to use: %s." % ", ".join(words)) if words else ""
        text = ("📷 New task: describe what you see in the photo. "
                "Say or write at least %d letters.%s"
                % (task["threshold"], hint))
        mark = self.add_message(self.teacher_name, text, picture=task["path"])
        try:
            self.input_bar.set_counter(task["threshold"])
        except Exception:
            pass
        # Просьбу говорим ПОСЛЕ текущей речи (иначе обрываем её на полуслове),
        # а у самой реплики появляется значок 🔊 — как у прочих ответов (§43).
        self._say_after_current(
            "New task. Describe what you see in the photo. Say or write at"
            " least %d letters." % task["threshold"], mark=mark)
        return True

    def _picture_reply(self, text):
        """Проверить описание фото. True — реплику модель НЕ получает."""
        task = self._picture or {}
        level = task.get("level") or self._picture_level()
        # §94: порог берём тот, что показали ученику (у A0 он от блока).
        result = picture_task.check_description(text, level,
                                                threshold=task.get("threshold"))
        try:
            self.input_bar.set_counter(result["threshold"])
        except Exception:
            pass
        if result["ok"]:
            self._picture = None
            try:
                self.input_bar.clear_counter()
            except Exception:
                pass
            words_line = picture_task.words_report(text, task.get("words"))
            mark = self.add_message(
                self.teacher_name,
                "✅ Task accepted: %d letters of %d. Well done!%s"
                % (result["letters"], result["threshold"],
                   ("\n" + words_line) if words_line else ""))
            # Голосом тоже: раньше задание было «немым» (§43).
            self._say_after_current(
                "Task accepted. %d letters of %d. Well done!"
                % (result["letters"], result["threshold"]), mark=mark)
            # Грамматику смотрим ВДОГОНКУ и не наказываем за неё: задание уже
            # засчитано, исправленный вариант придёт отдельной репликой (§42).
            self._start_picture_check(text)
            # §107: ФОТО — отдельный урок блока. Задание сдано → урок сдан:
            # идём через обычный зачёт, чтобы сработали итог и переход
            # (следующий урок блока или карта).
            # getattr: у заглушек в тестах этого метода может не быть (§85)
            _credit_photo = getattr(self, "_credit_photo_lesson", None)
            if _credit_photo is not None:
                _credit_photo(text)
            # §98: если переход после урока ждал ответа на фото — самое время
            if getattr(self, "_nav_pending", None):
                self.window.after(1200, self._apply_nav_pending)
            return True
        self.add_message(self.teacher_name, self._picture_hint(result))
        return True

    def _credit_photo_lesson(self, text):
        """§107: засчитать урок-фото (задание одно) — и закрыть урок.

        Задание уже принято по порогу букв (проверка выше), модель в этом
        уроке не участвует вовсе. Если урок идёт как обычный хвост
        (фото-уроку нет — старая сборка плана), просто ничего не делаем.
        """
        try:
            session = self.lesson.current()
        except Exception:
            session = None
        if session is None or not getattr(session, "is_active", False):
            return False
        if not lesson_mod.is_photo_lesson(getattr(session, "lesson_type", "")):
            return False
        print("📷 Фото-урок сдан: закрываю урок")
        return self._credit_task(session, text, marked=False)

    def _picture_hint(self, result):
        """Почему описание не принято — простыми словами (по-английски)."""
        reason = result.get("reason")
        if reason == "repeated":
            return ("🔁 One word repeats too often (%d %%). "
                    "Say the same thing in OTHER words."
                    % int(round(result.get("top_share", 0) * 100)))
        if reason == "few_words":
            return ("🔁 Too few different words: %d, need at least %d. "
                    "Add a couple more phrases."
                    % (result.get("unique", 0), result.get("want_unique", 0)))
        missing = max(0, result["threshold"] - result["letters"])
        return ("✏️ %d letters of %d — add %d more. "
                "Say or write a couple more sentences."
                % (result["letters"], result["threshold"], missing))

    # ---------- мягкая проверка грамматики описания (§42) ----------
    def _start_picture_check(self, text):
        """Проверить грамматику описания — в ФОНЕ, после зачёта задания.

        Задание уже принято по длине (picture_task), поэтому проверка ничего
        не отменяет: она приходит вдогонку подсказкой. Модель просим вернуть
        ИСПРАВЛЕННЫЙ ТЕКСТ, изменения считает код (замер §18: так ложных
        правок почти нет).
        """
        if not getattr(config, "PICTURE_CHECK_ENABLED", True):
            return False
        if not str(text or "").strip():
            return False
        try:
            threading.Thread(target=self._picture_check_worker, args=(text,),
                             daemon=True).start()
        except Exception as exc:
            print("⚠️ Проверка грамматики не запустилась: %s" % exc)
            return False
        return True

    def _picture_check_worker(self, text):
        """Фон: один короткий запрос к модели за исправленным текстом."""
        level = (self._picture or {}).get("level") or self._picture_level()
        try:
            ok, raw = self.llm.complete(
                photo_check.build_messages(text, level),
                max_tokens=getattr(config, "PICTURE_CHECK_MAX_TOKENS", 220),
                temperature=0.0,
                timeout=getattr(config, "PICTURE_CHECK_TIMEOUT", 45))
        except Exception as exc:
            print("⚠️ Проверка грамматики: %s" % exc)
            return
        if not ok:
            print("⚠️ Проверка грамматики не удалась: %s" % raw)
            return
        self._dispatch(lambda: self._apply_picture_check(text, raw))

    def _apply_picture_check(self, text, raw):
        """Главный поток: показать исправленный текст и запомнить правки.

        Если ответ модели не похож на исправление (переписала текст, ответила
        пустым) — молчим: лучше тишина, чем чужой текст вместо правки.
        """
        data = photo_check.report(text, raw)
        if not data.get("ok"):
            print("ℹ️ Проверка грамматики: ответ модели не похож на исправление"
                  " — не показываю")
            return
        # Текст с раскраской (§43, §44): зелёным горят ТОЛЬКО слова, которые
        # изменил Вербот, и они стоят внутри предложения ученика; красные
        # ошибки — в его собственной реплике (_mark_student_text).
        mark = self.add_message(self.teacher_name, data.get("text") or "",
                                spans=data.get("spans") or [])
        spoken = data.get("spoken") or ""
        if spoken:
            self._say_after_current(spoken, mark=mark)
        self._mark_student_text(text, data)
        self._remember_photo_mistakes(text, data)
        # §108 (02.12.2026): ошибки из описания фото идут И В ИТОГ урока.
        # Раньше они копились только в базе, а итог честно показывал ноль —
        # ученик видел «без ошибок», хотя они были. Задание при этом СДАНО
        # (правки не наказывают, §18/§42).
        # §110: правки описания фото идут в итог через ОБЩИЙ слив — как и
        # правки Аналитика. Одну и ту же правку одной реплики видят оба
        # пути; дважды она не посчитается (одна пара = одна запись).
        self._note_corrections(data.get("changes"), stage="описание фото")
        return data

    def _mark_student_text(self, text, data):
        """Подсветить ошибки КРАСНЫМ в реплике самого ученика (§43).

        Ученик просил, чтобы ошибки сразу бросались в глаза: красным в его
        тексте и зелёным в исправлении. Если метки реплики нет (чат чистили,
        текст не совпал) — молча выходим: подсветка не обязательна.
        """
        view = getattr(self, "chat_view", None)
        if view is None or not data:
            return 0
        try:
            mark = view.last_user_mark()
            if not mark or view.message_text(mark) != text:
                return 0
            spans = photo_check.spans_for_changes(text, data.get("changes") or [])
            if not spans:
                return 0
            view.mark_message(mark, spans)
            return len(spans)
        except Exception as exc:
            print("⚠️ Подсветка ошибок в реплике ученика: %s" % exc)
            return 0

    def _remember_photo_mistakes(self, text, data):
        """Правки из описания — в профиль ученика (та же копилка ошибок)."""
        try:
            analysis = photo_check.analysis_from(data)
            user_id = (self.current_user or {}).get("id")
            profile_store.record_analysis(analysis, text, "", user_id)
        except Exception as exc:
            print("⚠️ Ошибки из описания фото не записались: %s" % exc)

    def _on_lesson_aborted(self, session):
        """Ученик вышел раньше: урок не засчитан, открываем СПИСОК УРОКОВ.

        §107 (решение ученика 02.12.2026): «если ученик решил выйти из
        текущего урока, то он попадает на список уроков». Автоперехода на
        следующий урок в этом случае НЕТ — ученик сам решил остановиться.
        """
        self.add_message(self.teacher_name, "⏸ Урок прерван — он не засчитан. Ошибки из разбора сохранены.")
        # 🔴 05.12.2026: урок слов идёт СТРАНИЦЕЙ — при «Выйти» страницу
        # надо убрать, иначе она висит поверх будущего урока, а поле ввода
        # в чате остаётся закрытым.
        if getattr(self, "words_page_ctrl", None) is not None:
            self.words_page_ctrl = None
            self._lock_chat_for_words_page(False)
            self._destroy_vocab_panel()
            try:
                self.tabs.set("Чат")
            except Exception:
                pass
        point_id = str(getattr(session, "point_id", "") or "")
        lesson_id = str(getattr(session, "lesson_id", "") or "")
        self._end_lesson()
        if point_id:
            self._nav_pending = {"point": point_id, "lesson": lesson_id,
                                 "block_done": False, "last_of_block": False,
                                 "to_list": True}
            try:
                self.window.after(600, self._apply_nav_pending)
            except Exception:                    # noqa: BLE001
                self._apply_nav_pending()

    def exit_lesson(self):
        """Кнопка «Выйти»: прервать занятие и вернуть обычный ввод."""
        session = self.lesson.current()
        if session is None or not session.is_active:
            self._end_lesson()
            return
        self.lesson.abort()

    def _end_lesson(self):
        """Свернуть интерфейс занятия (полоса, блокировка, тема промпта)."""
        # §162: урок закончен — облачко «пишу итог» больше не нужно.
        _progress_hide(self, )
        self._asked_repeat = ""
        # 🔴 22.11.2026: фотозадание живёт ВНЕ урока — если его не снять здесь,
        # после урока любая реплика (в т.ч. в петле и в обычном чате) уходила
        # в проверку описания фото вместо своего места.
        self._clear_picture_task()
        self._apply_gloss_state(None)  # §146.2: после урока подсказки снова включены
        self._scene_drill = None       # дрилл перед сценой закрыт вместе с уроком
        self._scene_asked_again = {}   # §81: счёт уточнений на новый урок
        self._scene_chips_off()         # конструктор прячется вместе с уроком
        self._server_task = None        # занятие закрыто — ожидание сервера не нужно
        self._story_context = False     # рассказ был частью урока
        self._story_narrated = False    # §101: рассказ снова не сказан
        self._story_heard = set()       # §102: пересказ начинается заново
        self._story_phrase_ok = False   # §167: фраза о рассказе была?
        self._story_plays = 0           # §103: счёт повторов рассказа
        self._story_retold = False      # §103: зачёт пересказа снят
        self._story_tries = 0          # §105: попытки пересказа
        self._story_hint_shown = False  # §105: подсказка не показана
        self._story_bar_sync()          # полоса повтора гаснет вместе с уроком
        self._phrases_after_answer = False   # Б1-38: флаги перехода
        self._scene_answer_in = False
        self._exam = None               # экзамен закрыт вместе с занятием
        self._exam_pending = []
        self._lesson_payload = None     # §36: словарь урока больше не нужен
        self._last_student_text = ""
        # §133: выбор модели, сделанный во время урока, применяем ТЕПЕРЬ
        # (на уроке перезапуск сервера убил бы занятие).
        pending_model = getattr(self, "_model_pending", None)
        self._model_pending = None
        if pending_model:
            try:
                self._apply_model(pending_model)
            except Exception as exc:                 # noqa: BLE001
                print("⚠️ Отложенная модель не применилась: %s" % exc)
        try:
            self.chat.set_exam_asked(None)   # счёт вопросов экзамена сброшен
        except Exception:
            pass
        self.lesson_bar.clear()
        self.input_bar.set_locked(False)
        # Урок слов закрылся — снять «страничную» блокировку поля. Если
        # страница ещё на экране (ученик читает итог), поле остаётся
        # закрытым до «Готово»: иначе текст молча уйдёт в закрытую страницу.
        if getattr(self, "words_page_ctrl", None) is None:
            self._lock_chat_for_words_page(False)
        # §106: урок кончился — подсказка-перевод снова обычная
        self._apply_translate_state(None)
        self.control_bar.set_record_enabled(True)
        # Если урок слов ещё на экране (ученик читает итог) — запись и поле
        # остаются закрытыми: ответ только на странице.
        if getattr(self, "words_page_ctrl", None) is not None:
            self._lock_chat_for_words_page(True)
        try:
            self.chat.set_lesson(None)
        except Exception:
            pass

    def _register_lesson_reply(self, text=""):
        """Учесть реплику ученика в занятии (голос и текст — одинаково).

        На ЭКЗАМЕНЕ текст ответа откладываем: балл считается сразу после
        разбора Аналитика (он приходит чуть позже и знает ошибки), иначе
        правило «2 ошибки и больше → 1 балл» никогда бы не срабатывало.
        """
        exam = self._exam_session()
        if exam is not None and exam.is_active and str(text or "").strip():
            try:
                self._exam_pending.append(str(text))
            except Exception:
                self._exam_pending = [str(text)]
        if self.lesson.is_active:
            try:
                self.lesson.register_reply()
            except Exception as exc:
                print("⚠️ Счёт занятия сбился: %s" % exc)
        # после реплики ученика номер вопроса сдвинулся (экзамен)
        if exam is not None and exam.is_active:
            self._sync_exam_asked()

    # ---------- задания урока (§36, 26.10.2026) ----------
    def _sync_lesson_prompt(self, just_credited=False, closing=False,
                            drill_done=False):
        """Пересобрать словарь урока для промпта (номер задания, фаза).

        just_credited=True — задание только что засчитано: преподаватель
        должен СРАЗУ дать следующее (в этой же реплике).
        closing=True — эта реплика ЗАКРЫВАЕТ урок: спрашивать больше нельзя,
        только подтвердить ответ и похвалить (просьба ученика 26.10.2026).
        drill_done=True — закончилась РАЗМИНКА (дрилл): задание ещё не сдано,
        но модель должна сразу дать ПЕРВОЕ задание урока (§70).
        """

        session = self.lesson.current()
        payload = getattr(self, "_lesson_payload", None)
        if session is None or not isinstance(payload, dict):
            return
        merged = dict(payload)
        # §70: флаги «одного раза» НЕ должны залипать: task_done_now стоял
        # в словаре до конца урока, и модель на каждую реплику слышала
        # «задание сдано, дай следующее» — отсюда повторы заданий.
        for flag in ("task_done_now", "drill_done_now", "lesson_closing",
                     "task_new_required"):
            merged.pop(flag, None)
        try:
            merged.update(session.task_prompt())
        except Exception as exc:
            print("⚠️ Задания урока не попали в промпт: %s" % exc)
            return
        # §86: сколько вопросов по сцене уже позади — по числу засчитанных
        # заданий (сначала идут вопросы, потом фразы).
        if merged.get("ask"):
            try:
                merged["ask_done"] = int(getattr(session, "tasks_done", 0) or 0)
            except (TypeError, ValueError):
                merged["ask_done"] = 0
            # Б1-38: ответ на последний вопрос уже прозвучал — модели нельзя
            # просить его снова, она должна подтвердить ответ и не спрашивать.
            if getattr(self, "_scene_answer_in", False):
                merged["ask_done"] = len(merged.get("ask") or [])
                merged["scene_answer_in"] = True
        # §167: промпт должен знать, прозвучал ли пересказ (аудирование)
        if merged.get("retell"):
            merged["retold"] = bool(getattr(self, "_story_retold", False))
        if just_credited:
            merged["task_done_now"] = True
        if drill_done:
            merged["drill_done_now"] = True
            merged.pop("task_done_now", None)

        if closing:
            merged["lesson_closing"] = True
        self._lesson_payload = merged
        try:
            self.chat.set_lesson(merged)
        except Exception:
            pass

    def _mark_lesson_closing(self):
        """Реплика закрывает урок → сказать модели «без вопросов»."""
        session = self.lesson.current()
        if session is None or not session.is_active:
            return False
        try:
            closing = bool(session.should_finish)
        except Exception:
            return False
        if not closing:
            return False
        self._sync_lesson_prompt(closing=True)
        return True

    def _world_lessons(self):
        """Уроки МИРА, который ученик проходит сейчас (§150).

        🔴 07.12.2026: «в упражнении «слова» слова и фразы со старых
        дриллов, уровень выше, чем я прохожу сейчас». Разминка по прошлой
        ошибке брала ЛЮБУЮ старую ошибку — в том числе из материала
        города (A2), который ученик проходил раньше.
        Пустой список — фильтра нет (поведение как раньше).
        """
        try:
            import progress_map
            import word_bank
            wordmap = progress_map.ProgressMap()
            profile = self._profile() if hasattr(self, "_profile") else {}
            loc_id = word_bank.current_location(profile, wordmap)
            return word_bank.world_lessons(wordmap, loc_id)
        except Exception as exc:
            print("⚠️ Мир ученика не определился: %s" % exc)
            return []

    def _drill_top_pair(self):
        """Пара «было -> стало» для разминки из ТЕКУЩЕГО мира (§150).

        Мир не определился или заглушка без метода — фильтра нет:
        разминка работает как раньше (None вместо пустого списка).
        """
        world = getattr(self, "_world_lessons", None)
        lessons = []
        try:
            if callable(world):
                lessons = world() or []
        except Exception as exc:
            print("⚠️ Мир для разминки не определился: %s" % exc)
            lessons = []
        return gaps.top_pair((getattr(self, "current_user", None) or {}).get("id"),
                             lessons=lessons or None)

    def _start_mistake_drill(self, session):
        """§55: первое задание урока — дрилл по ПРОШЛОЙ ошибке ученика.

        Материал берём из базы ошибок (gaps.top_pair): пара «было -> стало»
        уже встретилась минимум дважды. Модель ничего не выдумывает, зачёт
        идёт по тексту (lesson.says_fix), как в фазе «fix». Экзамен и
        аудирование дрилл НЕ получают: там промпт прежний.
        """
        if not getattr(config, "LESSON_MISTAKE_DRILL", True):
            return False
        if session is None or not session.has_tasks:
            return False
        try:
            if (lesson_mod.is_check_lesson(session.lesson_type)
                    or lesson_mod.is_story_lesson(session.lesson_type)
                    or getattr(session, "is_loop", False)):
                return False        # петля и так состоит из отработки
        except Exception:
            return False
        try:
            pair = self._drill_top_pair()
        except Exception as exc:
            print("⚠️ Дрилл по ошибке не собран: %s" % exc)
            return False
        if not pair:
            return False
        rule_id, trio, words = self._drill_plan(pair)
        started = session.start_drill(pair.get("wrong"), pair.get("correct"),
                                      phrases=trio, rule_id=rule_id,
                                      words=words)
        if not started:
            return False
        print("🎯 Дрилл по прошлой ошибке: %r -> %r (%s, раз: %s; правило %s, фраз %s)"
              % (pair.get("wrong"), pair.get("correct"), pair.get("label"),
                 pair.get("count"), rule_id or "нет", len(trio)))
        # первая фраза дрилла показывается сразу, без хода модели
        self._drill_ask(session)
        return True

    # ---------------- дрилл подстановки: окно, а не модель (§55 шаг 2) -------------
    def _drill_plan(self, pair):
        """Правило библиотеки и тройка фраз для пары из базы ошибок.

        Возвращает (rule_id, фразы, слова пары). Пусто — дрилл пойдёт
        старым путём, одной фразой. Модель здесь не участвует.
        """
        try:
            import phrases as phrases_mod
        except Exception as exc:
            print("⚠️ Библиотека фраз недоступна: %s" % exc)
            return "", [], []
        rule_id = phrases_mod.rule_for_words(pair.get("wrong"),
                                             pair.get("correct")) or ""
        if not rule_id:
            return "", [], []
        item = phrases_mod.rule(rule_id) or {}
        return rule_id, phrases_mod.pick(rule_id, 0), item.get("words") or []

    def _drill_ask(self, session):
        """Показать в чате ситуацию по-русски — текст, а не голос.

        TTS русский не читает, а переводить ситуацию не надо: ученик должен
        сам выбрать слово (решение 67). Модель фразу НЕ сочиняет.
        """
        current = session.drill_current()
        if not current:
            # §62 (живой урок 2.3, 07.11.2026): у правила нет библиотеки фраз
            # (например «can you advise to me?»), и дрилл МОЛЧА ждал точную
            # фразу «Can you advise me?» — ученик не видел задания, говорил
            # своё, приложение три раза просило «скажи ещё раз», задание ушло
            # «с подсказкой». Теперь задание показываем САМИ.
            return self._drill_ask_single(session)
        self.add_message(self.teacher_name,
                         "🎯 Drill %d/%d. Say it in English.\n%s" % (current["index"],
                                                current["total"],
                                                current["ru"]))
        print("🎯 Дрилл %d/%d: %r" % (current["index"], current["total"],
                                       current["en"]))
        return True

    def _drill_ask_single(self, session):
        """Дрилл без библиотеки фраз: показываем задание сами (§62)."""
        want = ""
        for item in (getattr(session, "repeat_expected", None) or []):
            text = str(item or "").strip()
            if text:
                want = text
                break
        if not want:
            return False
        wrong = str(getattr(session, "drill_wrong", "") or "").strip()
        # §65: эталон виден СРАЗУ. Прежнее «You said: "...". Say it correctly.»
        # ученик читал как «повтори правильно», говорил старую фразу и получал
        # «Not quite» при верном ответе (живой урок 10.11.2026, city/3.2).
        # §70: это РАЗМИНКА, а не задание урока — номер задания не занимает.
        if wrong:
            text = ("🎯 Warm-up. Say: \"%s\" (last time: \"%s\")."
                    % (want, wrong))
        else:
            text = ("🎯 Warm-up. Say: \"%s\"." % want)
        self.add_message(self.teacher_name, text)
        print("🎯 Дрилл (одна фраза): %r" % want)
        return True

    def _drill_reply(self, text):
        """Ответ ученика в дрилле: проверяет ПРИЛОЖЕНИЕ, модель не зовём.

        Возвращает True, если реплику забрал дрилл (в модель она не уходит).
        """
        session = self.lesson.current()
        if session is None:
            return False
        if getattr(session, "task_phase", "") != lesson_mod.TASK_DRILL:
            return False
        if not getattr(session, "drill_phrases", None):
            # §62: дрилл из ОДНОЙ фразы (правила нет в библиотеке пар).
            # Раньше реплика уходила модели, задание ждало точную фразу —
            # отсюда «три раза одно и то же» на живом уроке 2.3.
            return self._drill_reply_single(session, text)
        try:
            res = session.drill_check(text)
        except Exception as exc:
            print("⚠️ Проверка фразы дрилла сбилась: %s" % exc)
            return False
        result = res.get("result")
        phrase = res.get("phrase") or {}
        english = str(phrase.get("en") or "")
        why = str(res.get("why") or "").strip()
        if result == "ok":
            line = "✅ " + english + ("\n" + why if why else "")
        elif result == "wrong_side":
            line = ("❌ That is the other side of the pair.\n👉 " + english
                    + ("\n" + why if why else "")
                    + "\nSay it again: " + str(phrase.get("ru") or ""))
        elif result == "miss":
            hint = str(phrase.get("hint2") or "").strip()
            line = ("🤏 " + hint if hint else "🤏 Try again: "
                    + str(phrase.get("ru") or ""))
        elif result == "reveal":
            line = ("👉 Correct: " + english
                    + ("\n" + why if why else ""))
        elif result == "done":
            line = "✅ " + english + ("\n" + why if why else "")
        else:
            return False
        self.add_message(self.teacher_name, line)
        if result in ("wrong_side", "reveal"):
            # §110: в этих двух ветках ученик видит ВЕРНУЮ фразу.
            self._note_corrections(pair=(text, english), stage="дрилл")
        if result in ("ok", "reveal", "done") and english:
            try:
                self._say(english)          # эталон — вслух, по-английски
            except Exception:
                pass
        if res.get("finished"):
            self._drill_finish(session)
        elif res.get("next") and result != "wrong_side":
            # при другой стороне пары ситуацию уже повторили в той же строке
            self._drill_ask(session)
        return True

    def _drill_reply_single(self, session, text):
        """Ответ в дрилле из ОДНОЙ фразы: проверяет приложение (§62).

        Зачёт — по СМЫСЛУ (§65, решение 109): «I'd like to see» вместо
        «would like to see» — верно, это та же мысль. Если код смысла не
        увидел, последний шанс даёт модель — но только в момент промаха и
        только если старой ошибки в реплике нет.
        """
        want = ""
        for item in (getattr(session, "repeat_expected", None) or []):
            phrase = str(item or "").strip()
            if phrase:
                want = phrase
                break
        if not want:
            return False
        try:
            said_ok = lesson_mod.says_fix(text, [want])
        except Exception as exc:
            print("⚠️ Проверка дрилла сбилась: %s" % exc)
            said_ok = False
        if said_ok:
            return self._drill_pass_single(session, text, want)
        # §65: слова другие — но, может быть, смысл тот же (синонимы).
        # Модель НЕ оправдывает старую ошибку: «want to see» так и останется
        # промахом, поэтому такие реплики к ней не идут.
        if not _said_old_error(getattr(session, "drill_wrong", ""), text):
            if self._meaning_second_look(
                    text, want,
                    lambda verdict: self._drill_verdict_single(
                        session, text, want, verdict)):
                return True
        return self._drill_miss_single(session, text, want)

    def _drill_verdict_single(self, session, text, want, verdict):
        """Пришёл ответ модели «тот же смысл?» по фразе дрилла (§65)."""
        if session is None or not getattr(session, "is_active", False):
            return False
        if verdict is None:
            # §120-B: судья промолчал — не наказываем.
            return self._meaning_unclear(text)
        if verdict:
            print("👍 Модель: смысл тот же — засчитываю (%r)" % (text or ""))
            return self._drill_pass_single(session, text, want, same=True)
        return self._drill_miss_single(session, text, want)

    def _drill_pass_single(self, session, text, want, same=False):
        """Фраза принята: короткая похвала, эталон, варианты, зачёт задания."""
        said = ("👍 Same meaning — counted. " if same else "✅ ") + want
        self.add_message(self.teacher_name, said)
        self._say_after_current(want)
        print("🏁 Дрилл (одна фраза) пройден: %r" % text)
        _mark_pair_done(getattr(session, "drill_wrong", ""), want,
                       getattr(self, "current_user", None))
        self._offer_alts(want)
        self._credit_task(session, text, marked=False)
        cont = getattr(self, "_continue_after_drill", None)   # заглушки тестов
        if cont is not None:
            cont(session)
        return True

    def _drill_miss_single(self, session, text, want):
        """Смысл не совпал: попытка, после MAX_TASK_ATTEMPTS — эталон и зачёт."""
        tries = session.note_task_attempt()
        if tries >= lesson_mod.MAX_TASK_ATTEMPTS:
            # попытки кончились: показываем эталон и засчитываем с пометкой
            self.add_message(self.teacher_name, "👉 Correct: " + want)
            self._note_corrections(pair=(text, want), stage="дрилл (эталон)")
            self._say_after_current(want)
            self._offer_alts(want)
            self._credit_task(session, text, marked=True)
            cont = getattr(self, "_continue_after_drill", None)   # заглушки тестов
            if cont is not None:
                cont(session)
            return True
        self.add_message(self.teacher_name,
                         "🤏 Not quite. Say: \"%s\"." % want)
        # §110: ученик ВИДИТ верную фразу — в итог урока.
        self._note_corrections(pair=(text, want), stage="дрилл")
        print("🤏 Дрилл (одна фраза), попытка %d: %r" % (tries, text))
        return True

    def _offer_alts(self, phrase):
        """Показать равнозначные варианты фразы (решение 109).

        Смысл тот же, слова другие — это и есть обогащение словаря. Тексты
        лежат в data/paraphrases_a2.json: фразы пишет человек, модель их НЕ
        сочиняет (решение 67). Нет вариантов — строки просто нет.
        """
        try:
            alts = phrases.alts(phrase)
        except Exception as exc:
            print("⚠️ Варианты не подобрались: %s" % exc)
            return
        if not alts:
            return
        shown = " · ".join("\"%s\"" % item for item in alts[:2])
        self.add_message(self.teacher_name, "💡 Same meaning: " + shown)

    def _meaning_second_look(self, said, want, on_verdict):
        """Спросить МОДЕЛЬ: «ученик сказал то же самое другими словами?»

        Нужен только в момент промаха (§65, решение 109): код сравнивает
        слова, а синонимы («see» / «watch») умеет только модель. Окно не
        мерзнет — вызов идёт в фоне, ответ возвращается в главный поток
        через _dispatch. True — проверка запущена, решение придёт в on_verdict.
        """
        if not getattr(config, "DRILL_MEANING_MODEL", True):
            return False
        if not getattr(self, "server_ready", False):
            return False
        said = str(said or "").strip()
        want = str(want or "").strip()
        if not said or not want:
            return False
        if getattr(self, "_meaning_busy", False):
            # §120 (05.12.2026, жалоба ученика «судят слишком строго»): ДВЕ
            # реплики подряд. Раньше вторая получала промах, не дождавшись
            # судью, — верный вариант назывался ошибкой. Теперь держим ОДНУ
            # отложенную проверку: она стартует, когда придёт ответ по первой.
            self._meaning_pending = (said, want, on_verdict)
            print("⏳ Судья занят — проверка отложена: %r" % said)
            return True
        self._start_meaning_look(said, want, on_verdict)
        return True

    def _start_meaning_look(self, said, want, on_verdict):
        """Запустить проверку смысла в ФОНЕ (окно не мерзнет)."""
        self._meaning_busy = True
        print("🤔 Спрашиваю модель, тот же ли смысл: %r / %r" % (said, want))
        messages = [
            {"role": "system", "content": MEANING_PROMPT},
            {"role": "user",
             "content": "Target: \"%s\"\nStudent: \"%s\"" % (want, said)},
        ]

        def worker():
            verdict = None
            try:
                ok, raw = self.llm.complete(messages, max_tokens=6,
                                            temperature=0.0, timeout=20)
                if ok:
                    verdict = _meaning_verdict(raw)
                else:
                    print("⚠️ Модель не проверила смысл: %s" % raw)
            except Exception as exc:
                print("⚠️ Проверка смысла сбилась: %s" % exc)

            def done():
                self._meaning_busy = False
                try:
                    on_verdict(verdict)
                except Exception as exc:
                    print("⚠️ Ответ проверки смысла не принят: %s" % exc)
                self._meaning_pending_flush()
            try:
                self._dispatch(done)
            except Exception:
                self._meaning_busy = False

        threading.Thread(target=worker, daemon=True).start()
        return True

    def _meaning_pending_flush(self):
        """§120-A: запустить ОДНУ отложенную проверку смысла, если она ждала."""
        pending = getattr(self, "_meaning_pending", None)
        self._meaning_pending = None
        if not pending or getattr(self, "_meaning_busy", False):
            return False
        said, want, on_verdict = pending
        self._start_meaning_look(said, want, on_verdict)
        return True

    def _meaning_unclear(self, text=""):
        """§120-B: модель НЕ ответила — это не ошибка ученика.

        Попытку НЕ считаем и в базу пробелов НЕ пишем: молчание судьи не
        должно превращаться в «ты ошибся». Ученик слышит «скажи ещё раз».
        """
        self.add_message(self.teacher_name,
                         "🤏 I could not check that one — say it once more, please.")
        print("🤷 Судья не ответил — попытку не считаю: %r" % (text or ""))
        return True

    # ---------------- урок с переводом РУССКИХ фраз (§82) ----------------
    # ---------------- материал урока: сцена + вопросы + фразы (§86) --------
    def _material_of(self, lesson_id):
        """Материал урока или None (§86). Ошибка файла урок не роняет."""
        try:
            return lesson_material.get(lesson_id)
        except Exception as exc:
            print("\u26a0\ufe0f Материал урока не прочитался: %s" % exc)
            return None

    def _note_ask_answered(self, session):
        """§141: какой ВОПРОС УРОКА получил зачёт (не выдуманный моделью).

        🔴 06.12.2026, живой урок 3.1. Модель спросила «What is your full
        name?» — это реплика из СЦЕНЫ (Anna: What is your full name?), а не
        вопрос урока. Ученик ответил, зачёт поставился (2/7), и приложение
        решило, что вопросов пройдено больше, чем есть: третий вопрос урока
        («What do you say when you meet someone?») прозвучал, а ответ
        «i say hi» ПРОПАЛ — урок ушёл на фразы, не дождавшись.

        Теперь считаем зачёты только по вопросам ИЗ ask материала.
        """
        material = self._material_of(getattr(session, "lesson_id", "") or "")
        ask = [str(q) for q in ((material or {}).get("ask") or ())]
        if not ask:
            return
        lid = str(getattr(session, "lesson_id", "") or "")
        if getattr(self, "_ask_credited_key", "") != lid:
            self._ask_credited = set()
            self._ask_credited_key = lid
        # На КАКОЙ вопрос отвечал ученик (снимок из _reply), а не «какой
        # вопрос последний»: зачёт приходит после реплики учителя.
        question = str(getattr(self, "_question_being_answered", "") or "")
        if not question:
            try:
                question = str(getattr(self.chat, "_last_question", "") or "")
            except Exception:
                question = ""
        if not question:
            return
        try:
            import scene_material
            norm = scene_material.norm_question(question)
        except Exception as exc:
            print("⚠️ Вопрос для счёта не сравнился: %s" % exc)
            return
        for item in ask:
            if scene_material.norm_question(item) == norm:
                self._ask_credited.add(norm)

    def _question_is_material(self, session, question):
        """Это вопрос ИЗ ФАЙЛА урока (а не выдуманный моделью)?

        §141 (06.12.2026). Живой урок 3.1: модель спросила «What is your full
        name?» — реплику из СЦЕНЫ. Ученик ответил, зачёт поставился, и
        приложение посчитало, что вопросов урока пройдено больше, чем есть:
        третий вопрос прозвучал, а ответ «i say hi» ПРОПАЛ.
        """
        material = self._material_of(getattr(session, "lesson_id", "") or "")
        ask = [str(q) for q in ((material or {}).get("ask") or ())]
        if not ask or not str(question or "").strip():
            return True          # судить не по чему — не мешаем
        try:
            import scene_material
            norm = scene_material.norm_question(str(question))
        except Exception:
            return True
        return any(scene_material.norm_question(item) == norm for item in ask)

    def _material_ask_left(self, session):
        """Сколько вопросов по сцене осталось (0 — дальше фразы)."""
        material = self._material_of(getattr(session, "lesson_id", ""))
        if not material:
            return 0
        try:
            done = int(getattr(session, "tasks_done", 0) or 0)
        except (TypeError, ValueError):
            done = 0
        # 🔴 22.11.2026 (живой урок): `tasks_done` отстаёт на один ход — зачёт
        # ставит Аналитик, уже после ответа учителя. Из-за этого урок с 3
        # вопросами не переходил на фразы: ученик ответил на все три, а здесь
        # было «осталось 1», и бот ждал ответа на вопрос, которого не задавал.
        # Поэтому берём БОЛЬШЕЕ из счётчика и реально заданных вопросов.
        counter = getattr(self, "_scene_asked_count", None)
        said = counter(session) if counter is not None else 0
        behind = max(done, said)
        # §167: у аудирования первое задание — ПЕРЕСКАЗ, а не вопрос.
        # Без сдвига урок считал вопрос пройденным и уходил в разговор
        # на один вопрос раньше: третий вопрос не звучал вовсе.
        if material.get("retell"):
            behind = max(0, behind - 1)
        return max(0, len(material.get("ask") or []) - behind)

    def _scene_answer_pending(self, session):
        """Ответ на ПОСЛЕДНИЙ вопрос сцены ещё НЕ в счёте? (Б1-38)

        🔴 Б1-38 (03.12.2026, живой лог 2.2 и 2.3). Ученик отвечал на третий
        вопрос, приложение видело «задано 3 из 3» и СРАЗУ уходило на фразы:
        верный ответ «the last letter of anna's name is a» не оценивался
        вообще и молча пропадал.

        Считаем не «сколько задано», а «задано, но не засчитано»: пока
        ответа на последний вопрос нет в счёте, переходить нельзя.
        """
        if session is None:
            return False
        material = self._material_of(getattr(session, "lesson_id", ""))
        if not material or not material.get("ask"):
            return False
        total = len(material.get("ask") or [])
        counter = getattr(self, "_scene_asked_count", None)
        asked = counter(session) if counter is not None else 0
        if asked < total:
            return False            # заданы ещё не все вопросы
        try:
            done = int(getattr(session, "tasks_done", 0) or 0)
        except (TypeError, ValueError):
            done = 0
        return done < total         # заданы все, а ответ ещё не засчитан

    def _resume_phrases_after_scene(self):
        """Последний ответ сцены разобран — теперь можно на фразы (Б1-38).

        Фразы объявляем через `_wait_for_speech`: сначала бот досказывает
        похвалу за ответ, потом звучит/печатается новое задание (§105).
        """
        if not getattr(self, "_phrases_after_answer", False):
            return False
        session = self.lesson.current()
        if session is None or not getattr(session, "is_active", False):
            self._phrases_after_answer = False
            return False
        self._scene_answer_in = False
        if self._scene_answer_pending(session):
            return False            # разбор пришёл, а зачёта нет — ждём ответ
        self._phrases_after_answer = False
        starter = getattr(self, "_wait_for_speech", None)

        def _go():
            try:
                self._start_material_translate(self.lesson.current())
            except Exception as exc:
                print("⚠️ Переход на фразы сбился: %s" % exc)

        if starter is not None:
            starter(_go)
        else:
            _go()
        print("➡️ Б1-38: последний ответ разобран — дальше фразы")
        return True
    def _scene_asked_count(self, session):
        """Сколько вопросов по сцене РЕАЛЬНО прозвучало (§91.8/§91.9).

        🔴 22.11.2026: урок застрял. Ученик ответил на все три вопроса, но
        `tasks_done` отстаёт на ход (зачёт ставит Аналитик уже после ответа
        учителя). Переход на фразы ждал `tasks_done == 3`, не дожидался, а
        бот к этому времени уже не задавал вопросов (§91.8) — ученику нечего
        было отвечать, урок стоял.

        Считаем по списку заданных вопросов в контроллере. Нет контроллера или
        метода (заглушки в тестах) — 0, прежнее поведение.
        """
        chat = getattr(self, "chat", None)
        counter = getattr(chat, "asked_scene_count", None)
        if counter is None:
            return 0
        try:
            return int(counter(getattr(session, "lesson_id", "")) or 0)
        except Exception:
            return 0

    def _start_material_translate(self, session):
        """Вопросы по сцене пройдены — дальше фразы на перевод (§86).

        Решение ученика 17.11.2026 (вариант 3): урок из двух частей.
        Сначала разговор по сцене — его ведёт МОДЕЛЬ (вопросы открытые,
        «which phone would you take and why», код такое принять не может).
        Потом фразы: их даёт ПРИЛОЖЕНИЕ и сверяет с эталоном (§82).
        """
        if session is None or not getattr(session, "is_active", False):
            return False
        if not getattr(session, "has_tasks", False):
            return False
        if getattr(session, "all_tasks_done", False):
            return False
        material = self._material_of(session.lesson_id)
        if not material or not material.get("phrases"):
            return False
        # 🔴 §144 (06.12.2026): ученик — «давай нахер уберём эти таски, мы и
        # так тренируем говорение по пути диалога». Фразы на перевод
        # выключены: после вопросов урок идёт ЖИВЫМ РАЗГОВОРОМ.
        if not bool(getattr(config, "LESSON_PHRASES", True)):
            if self._material_ask_left(session):
                return False             # ещё не все вопросы по сцене
            # 🔴 06.12.2026 (§144.1). ДИАЛОГ ЗАСТРЕВАЛ: переход в разговор
            # срабатывал на КАЖДОЙ реплике. Функция возвращала True, а
            # `_reply` на True делает `return` — и реплика ученика не уходила
            # в модель. В живом логе: «🗣 вопросы прозвучали — дальше живой
            # разговор» дважды подряд, после второго — тишина.
            # Правило: переключаемся ОДИН раз, и реплику НЕ съедаем —
            # пусть модель ответит (она уже знает про TALK MODE).
            if str(getattr(session, "task_phase", "") or "") == lesson_mod.TASK_TALK:
                return False             # уже разговариваем — ведёт модель
            # getattr: у заглушек в тестах метода может не быть (§85).
            talk = getattr(session, "start_talk", None)
            if talk is not None and talk():
                print("🗣 §144: вопросы прозвучали — дальше живой разговор"
                      " (реплик разговора: %s)"
                      % (int(getattr(session, "tasks_total", 0) or 0)
                         - int(getattr(session, "tasks_done", 0) or 0)))
                # промпт обязан узнать о разговоре СРАЗУ: иначе модель
                # продолжит спрашивать вопросы из файла (§144).
                self._sync_lesson_prompt()
            return False                 # реплика идёт в модель, не в пустоту
        if self._material_ask_left(session):
            return False                 # ещё не все вопросы по сцене
        try:
            done = int(getattr(session, "tasks_done", 0) or 0)
        except (TypeError, ValueError):
            return False
        # 22.11.2026: сравнение строго с `done` не срабатывало, когда зачёт
        # опаздывал (ученик ответил на все вопросы, а done = 2). Смотрим, все
        # ли вопросы РЕАЛЬНО прозвучали — иначе бот застревал без вопроса.
        counter = getattr(self, "_scene_asked_count", None)
        asked = max(done, counter(session) if counter is not None else 0)
        if asked < len(material.get("ask") or []):
            return False                 # ещё не все вопросы по сцене
        print("➡️ §86: вопросы по сцене пройдены — дальше фразы")
        return bool(self._translate_ask(session))

    def _start_translate_lesson(self, session):
        """Фразы есть — задание даёт приложение, модель не зовём (§82).

        Решение ученика 15.11.2026: уроки ДО петли — не «ответь официанту»,
        а перевод РУССКОЙ фразы: ученик строит английскую сам. Фраза лежит
        в data/tasks_a2.json, поэтому от урока к уроку не меняется.
        """
        if not bool(getattr(config, "LESSON_PHRASES", True)):
            return False             # §144: фразы на перевод выключены
        if session is None or not translate_task.has(session.lesson_id):
            return False
        try:
            if (lesson_mod.is_check_lesson(session.lesson_type)
                    or lesson_mod.is_story_lesson(session.lesson_type)):
                return False
        except Exception:
            return False
        # §86 (17.11.2026): урок из двух частей — сначала разговор по сцене
        # (его ведёт модель), фразы приложение даёт ПОСЛЕ вопросов.
        # getattr: у заглушек в тестах этого метода нет (§85).
        left = getattr(self, "_material_ask_left", None)
        if left is not None and left(session):
            return False
        if not session.start_translate():
            return False
        print("🇷🇺 Урок с переводом фраз: %s (заданий %d, фраз в файле %d)"
              % (session.lesson_id, session.tasks_total,
                 len(translate_task.phrases_for(session.lesson_id))))
        self._translate_ask(session)
        return True

    def _translate_ask(self, session):
        """Показать русскую фразу — ТЕКСТОМ: английский голос её не прочтёт.

        Задание нумеруется как обычное (полоса урока), фразу модель НЕ
        сочиняет и НЕ переводит — сверка идёт с эталоном из файла.
        """
        if session is None or not getattr(session, "is_active", False):
            return False
        phrase = translate_task.pick(session.lesson_id, session.tasks_done)
        if not phrase:
            return False
        session.start_translate()      # зачёт возвращает фазу в TASK_ASK
        # 🔴 06.12.2026 (§142): переход с разговора на фразы был РЕЗКИМ —
        # ученик видел «Task 4/7. Say it in English» сразу после хорошего
        # диалога и не понимал, что произошло: «зачем он перешёл на таски?
        # это не красиво». Теперь приложение говорит ОДНУ связку один раз за
        # урок: сначала разговор, потом фразы — и почему.
        if not getattr(self, "_phrase_part_announced", False):
            self._phrase_part_announced = True
            self.add_message(self.teacher_name,
                             "🗣 Поговорили — теперь фразы. Я даю фразу "
                             "по-русски, ты говоришь её по-английски "
                             "голосом. Это и есть тренировка речи.")
        self.add_message(self.teacher_name,
                         "🎯 Задание %d/%d. Скажи по-английски:\n🇷🇺 %s"
                         % (session.task_index, session.tasks_total,
                            phrase.get("ru")))
        print("🇷🇺 Перевод %d/%d (правило %s): %r"
              % (session.task_index, session.tasks_total,
                 phrase.get("rule") or "?", phrase.get("ru")))
        try:
            self.lesson_bar.set_progress(session.progress_text())
        except Exception:
            pass
        return True

    def _translate_reply(self, text):
        """Ответ на перевод: сверяет ПРИЛОЖЕНИЕ, модель — только на MAYBE.

        Возвращает True, если реплику забрал урок-перевод (в модель она не
        уходит). OK — зачёт; NO (пусто/по-русски) — подсказка без ошибки в
        базе; MAYBE — смысл оценивает модель (§77), как в дрилле.
        """
        session = self.lesson.current()
        if session is None:
            return False
        if getattr(session, "task_phase", "") not in (
                lesson_mod.TASK_TRANSLATE, lesson_mod.TASK_LOOP,
                lesson_mod.TASK_WORDS):
            return False
        phrase = self._current_phrase(session)
        if not phrase:
            return False
        want = str(phrase.get("context") or phrase.get("en") or "")
        verdict = translate_task.check(text, want)
        if verdict == translate_task.OK:
            return self._translate_pass(session, text, phrase)
        if verdict == translate_task.NO:
            return self._translate_miss(session, text, phrase, soft=True)
        if self._meaning_second_look(
                text, want,
                lambda same: self._translate_verdict(session, text, phrase, same)):
            return True
        return self._translate_miss(session, text, phrase)

    def _note_pain_point(self, session, phrase, text):
        """Правило 1.7: запомнить БОЛЕВУЮ ТОЧКУ — конструкцию, а не фразу.

        Отдельный метод, чтобы тесты подменяли запись и не трогали базу.
        """
        keys = list((phrase or {}).get("key") or [])
        if not keys:
            return ""
        try:
            return stats_store.pain_miss(
                keys, rule=str((phrase or {}).get("rule") or ""),
                want=str((phrase or {}).get("en") or ""),
                said=str(text or ""),
                lesson=str(getattr(session, "lesson_id", "") or ""))
        except Exception as exc:
            print("⚠️ Болевая точка не записалась: %s" % exc)
            return ""

    def _loop_pain_win(self, phrase):
        """Конструкция применена ВЕРНО. Оригинал точку не закрывает (1.7)."""
        keys = list((phrase or {}).get("key") or [])
        if not keys:
            return False
        try:
            closed = stats_store.pain_win(
                keys, phrase_en=str((phrase or {}).get("en") or ""))
        except Exception as exc:
            print("⚠️ Победа над точкой не записалась: %s" % exc)
            return False
        if closed:
            print("🩹 Болевая точка закрыта: %s" % "+".join(keys))
        return closed

    def _loop_traps(self, items):
        """Ловушки по открытым болевым точкам: та же конструкция, новые слова."""
        try:
            points = stats_store.pain_points(only_open=True)
        except Exception as exc:
            print("⚠️ Болевые точки не прочитались: %s" % exc)
            return []
        if not points:
            return []
        try:
            traps = loop_tasks.trap_items(points, exclude=items)
        except Exception as exc:
            print("⚠️ Ловушки не собрались: %s" % exc)
            return []
        if traps:
            print("🪤 Ловушки по точкам: %s"
                  % ", ".join(str(t.get("en")) for t in traps))
        return traps

    def _loop_form_miss(self, session, text, phrase):
        """Правило 1.7: в петле судим ФОРМУ, а не только смысл.

        Модель-судья прощает грамматику («грамматическая ошибка никогда не
        DIFFERENT»). Живой урок 1.7 показал цену: на «have you ever fly»
        (нужно flown) пришло SAME, и пункт петли засчитался. Петля же
        существует ровно для того, чтобы лечить форму.

        Ключ формы назван в МАТЕРИАЛЕ (поле key/absent), код ничего не
        выдумывает. Нет ключа — молчим и работает прежняя проверка.
        """
        if session is None or not getattr(session, "is_loop", False):
            return False
        phrase = phrase or {}
        if not phrase.get("key") and not phrase.get("absent"):
            return False
        want = str(phrase.get("en") or "")
        try:
            verdict = loop_form.check(text, want, phrase.get("key"),
                                      phrase.get("absent"))
        except Exception as exc:
            print("⚠️ Судья формы упал: %s" % exc)
            return False
        if verdict != loop_form.FORM:
            return False
        print("❌ Форма не та: %r -> нужно %r (ключ формы: %s)"
              % (text or "", want, phrase.get("key")))
        self._note_pain_point(session, phrase, text)
        self.add_message(self.teacher_name,
                         loop_form.hint(want, phrase.get("key")))
        return True

    def _translate_verdict(self, session, text, phrase, same):
        """Пришёл ответ модели «тот же смысл?» по фразе перевода."""
        if session is None or not getattr(session, "is_active", False):
            return False
        if same is None:
            # §120-B: судья промолчал — не наказываем (ни попытки, ни базы).
            return self._meaning_unclear(text)
        if same:
            if self._loop_form_miss(session, text, phrase):
                return self._translate_miss(session, text, phrase)
            print("👍 Модель: смысл тот же — засчитываю перевод (%r)" % (text or ""))
            return self._translate_pass(session, text, phrase, same=True)
        return self._translate_miss(session, text, phrase)

    def _translate_pass(self, session, text, phrase, same=False):
        """Перевод принят: эталон вслух, строка «почему», зачёт задания.

        🔴 05.12.2026 (жалоба ученика): в уроке слов эталон — ФРАЗА целиком
        (`context`), а не одно слово. Раньше здесь бралось `en`, и на верный
        ответ ученик видел «✅ hi» вместо «Hi, Anna!» — подтверждалась только
        часть фразы (живой лог: «Перевод засчитан: 'hi, anne.' -> 'hi'»).
        """
        want = str(phrase.get("context") or phrase.get("en") or "")
        why = str(phrase.get("why") or "").strip()
        line = ("👍 Same meaning — counted. " if same else "✅ ") + want
        if why:
            line += "\n" + why
        self.add_message(self.teacher_name, line)
        try:
            self._say(want)
        except Exception:
            pass
        self._offer_alts(want)
        print("🏁 Перевод засчитан: %r -> %r" % (text or "", want))
        self._credit_task(session, text, marked=False)
        self._after_credit(session, phrase, ok=True)
        return True

    def _translate_miss(self, session, text, phrase, soft=False):
        """Промах: ПОДСКАЗКА, задание не двигаем. После MAX попыток — эталон.

        soft=True — это «NO» (пусто или по-русски): не ответ, а просьба о
        помощи. Попытку считаем (иначе урок встанет навсегда), но подсказка
        другая — «скажи по-английски».
        """
        # 04.12.2026: у уроков слов эталон — фраза-контекст.
        want = str(phrase.get("context") or phrase.get("en") or "")
        tries = session.note_task_attempt()
        if tries >= lesson_mod.MAX_TASK_ATTEMPTS:
            why = str(phrase.get("why") or "").strip()
            self.add_message(self.teacher_name,
                             "👉 Correct: " + want + ("\n" + why if why else ""))
            # §110: эталон показан (это же путь петли) — в итог урока.
            self._note_corrections(pair=(text, want), stage="эталон фразы")
            self._say_after_current(want)
            self._offer_alts(want)
            # Этап 1 «учу» — ОБУЧЕНИЕ: в пробелы не пишем, ученик только
            # знакомится со словом (решение 04.12.2026).
            if not (getattr(session, "word_items", None)
                    and getattr(session, "word_show", False)):
                self._translate_record(session, text, phrase)
            self._credit_task(session, text, marked=True)
            self._after_credit(session, phrase, ok=False)
            return True
        if soft:
            hint = "🤏 In English, please — even a few words."
        else:
            hint = "🤏 Not quite. "
            rule = str(phrase.get("rule") or "")
            label = gaps.RULE_RU.get(rule, "")
            hint += ("Think about: %s." % label) if label else "Try again."
            # §87.3 (18.11.2026): после ВТОРОГО промаха называем САМО СЛОВО.
            # Живой урок city/4.2: ученик шесть раз сказал «worse than early»
            # и шесть раз слышал только название правила: слово before так и не
            # прозвучало (эталон приходит только на пределе попыток).
            if tries >= 2:
                missing = lesson_mod.missing_words(text, want)
                if 0 < len(missing) <= 2:
                    hint += " Try this word: %s." % ", ".join(
                        '"%s"' % w for w in missing)
        self.add_message(self.teacher_name, hint)
        # §87.3: подсказку печатаем ЦЕЛИКОМ — иначе в логе не видно,
        # показали ли ученику слово (add_message в лог не пишет).
        print("🤏 Перевод не принят (попытка %d, %s): %r | подсказка: %r"
              % (tries, "не ответ" if soft else "промах",
                 text or "", hint))
        return True

    def _translate_record(self, session, text, phrase):
        """Промах по фразе — в базу пробелов, с ПРАВИЛОМ из фразы (§82).

        Так и работает «выявление пробелов»: правило задания попадает в
        пробелы, и петля (§80) берёт его в работу. Ответ без английских
        слов (пусто, по-русски) НЕ пишем: сверять нечего, база бы засорилась
        (§62 — она уже засорялась посторонними ошибками).
        """
        said = str(text or "").strip()
        if not any(ch.isascii() and ch.isalpha() for ch in said):
            print("ℹ️ Промах без английских слов — в пробелы не пишу: %r"
                  % said[:40])
            return False
        # 04.12.2026: у уроков слов эталон — фраза-контекст.
        want = str(phrase.get("context") or phrase.get("en") or "")
        analysis = {
            "move_type": "A", "move_status": "N",
            # §80 долг: поле lesson раньше было пустым у ВСЕХ записей — новые
            # пишем с уроком, чтобы было видно, ГДЕ правило не далось.
            "lesson": getattr(session, "lesson_id", ""),
            "errors": [{
                "type": "grammar",
                "wrong": said[:80],
                "correct": want[:80],
                "note": str(phrase.get("ru") or "")[:80],
                "rule": str(phrase.get("rule") or ""),
            }],
        }
        try:
            # count_session=False: промах внутри урока — не конец занятия
            profile_store.record_analysis(
                analysis, said, "", (self.current_user or {}).get("id"),
                count_session=False)
        except Exception as exc:
            print("⚠️ Промах перевода не записался: %s" % exc)
            return False
        print("📝 Промах перевода в пробелы: %r -> %r (правило %s)"
              % (said[:40], want, phrase.get("rule") or "?"))
        return True

    # ---------------- урок-петля: работа над ошибками (§80) ----------------
    # ---------------- уроки слов: два этапа (04.12.2026) ----------------
    # -----------------------------------------------------
    # ПРАВИЛО 06.12.2026: урок, который НЕ МОЖЕТ идти, не объявляем
    # -----------------------------------------------------
    # Живое противоречие: бот писал «словарь ещё не написан, урок пропустил»,
    # а полоса внизу продолжала показывать «Урок 2.5 · Задание 1/5». То есть
    # урок объявляли и начинали, хотя провести его нечем. Правило: сначала
    # ПРОВЕРЯЕМ, есть ли у урока материал, и только потом объявляем/стартуем.
    # Без материала — урок молча пропускается (запись в профиле
    # skipped_no_material), а берётся следующий, который реально можно вести.
    def _words_items_for(self, point_id, show):
        """Пункты урока слов для блока ([] — словаря нет).

        Один источник для «можно ли провести урок» и для самого урока:
        раньше проверка и запуск собирали материал по отдельности, и они
        могли разойтись.
        """
        point_id = str(point_id or "")
        if not point_id:
            return []
        level = ""
        try:
            loc_id = self.progress_map.location_of(point_id)
            level = str((self.progress_map.get_location(loc_id) or {})
                        .get("level") or "").strip().upper()
        except Exception as exc:                     # noqa: BLE001
            print("🎯 Слова: уровень карты не определился (%s)" % exc)
        rounds = 0
        try:
            rounds = int(profile_store.vocab_session_rounds(
                (self.current_user or {}).get("id")) or 0)
        except Exception:
            rounds = 0
        # 🔴 06.12.2026: словарь повторов знает, где ученик ошибался и что ещё
        # не подтверждал. Урок «помню» спрашивает такие слова ПЕРВЫМИ, а
        # остальные берёт окном по кругам (word_drill.rotate) — так за 2-3
        # захода спрашиваются ВСЕ слова блока, а не первые 20.
        weak = []
        if not show:
            try:
                cards = profile_store.vocabulary_cards(
                    (self.current_user or {}).get("id")) or []
                for card in cards:
                    if not isinstance(card, dict):
                        continue
                    en = str(card.get("en") or "").strip()
                    if not en:
                        continue
                    if int(card.get("misses") or 0) > 0 or int(card.get("level") or 0) <= 0:
                        weak.append(en)
            except Exception as exc:                 # noqa: BLE001
                print("⚠️ Слабые слова не прочитались: %s" % exc)
                weak = []
        try:
            if show:
                return list(word_drill.stage_one(point_id, level, rounds=rounds))
            return list(word_drill.stage_two(point_id, level, rounds=rounds,
                                             weak=weak))
        except Exception as exc:                     # noqa: BLE001
            print("🎯 Слова: материал не собрался (%s)" % exc)
            return []

    def _lesson_can_run(self, lesson_id, data=None):
        """Может ли урок реально пройти → (да/нет, причина).

        Сейчас проверяем только уроки слов: без словаря блока задания нет,
        и вести такой урок нечем. Остальные типы проверять не нужно —
        у них материал не обязателен (ведёт модель или приложение).
        """
        data = data if data is not None else (self._lesson_data(lesson_id) or {})
        try:
            kind = lesson_mod.normalize_type(data.get("type"))
        except Exception:                            # noqa: BLE001
            kind = str(data.get("type") or "")
        if kind not in (lesson_mod.WORDS, lesson_mod.WORDS_CHECK):
            return True, ""
        point_id = str(data.get("point_id") or self._point_of_lesson(lesson_id) or "")
        show = (kind == lesson_mod.WORDS)
        if self._words_items_for(point_id, show):
            return True, ""
        return False, "у блока %s нет словаря" % (point_id or "?")

    def _viable_lesson(self, lesson_id=None):
        """Первый урок по плану, который РЕАЛЬНО можно провести (06.12.2026).

        Возвращает id. Уроки без материала помечаются в профиле
        (skipped_no_material) и НЕ засчитываются как пройденные: когда
        словарь будет написан, ученик пройдёт их по-настоящему.
        """
        profile = self._active_profile() or {}
        if not lesson_id:
            try:
                lesson_id = self.progress_map.next_lesson(profile)
            except Exception as exc:                 # noqa: BLE001
                print("⚠️ Следующий урок не определён: %s" % exc)
                return ""
        if not lesson_id:
            return ""
        order = list(getattr(self.progress_map, "_lesson_order", []) or [])
        if lesson_id not in order:
            return lesson_id
        skipped = []
        for cand in order[order.index(lesson_id):]:
            ok, why = self._lesson_can_run(cand)
            if ok:
                if skipped:
                    # Засчитываем пропуск: иначе следующий урок остаётся
                    # ЗАКРЫТЫМ (закрытость считается по предыдущему), и
                    # ученик упрётся в «начни с открытого». Сами id помним
                    # в профиле: когда словари напишем, эти уроки можно
                    # вернуть — они не «пройдены», а «пропущены».
                    print("🧭 Пропускаю уроки без материала: %s" % ", ".join(skipped))
                    self._remember_skipped_lessons(skipped)
                    user_id = (self.current_user or {}).get("id")
                    for sk in skipped:
                        try:
                            profile_store.record_lesson_completed(sk, user_id)
                        except Exception as exc:         # noqa: BLE001
                            print("⚠️ Пропуск %s не засчитан: %s" % (sk, exc))
                return cand
            print("🧭 Урок %s провести нечем (%s) — не объявляю" % (cand, why))
            skipped.append(cand)
        if skipped:
            self._remember_skipped_lessons(skipped)
            user_id = (self.current_user or {}).get("id")
            for sk in skipped:
                try:
                    profile_store.record_lesson_completed(sk, user_id)
                except Exception:
                    pass
        return ""

    def _remember_skipped_lessons(self, lesson_ids):
        """Запомнить пропущенные «без материала» уроки в профиле ученика.

        Нужно, чтобы потом (когда словарь написан) было видно, какие уроки
        ученик не проходил по-настоящему. Ошибка записи не ломает урок.
        """
        try:
            user_id = (self.current_user or {}).get("id")
            profile = profile_store.load(user_id) or {}
            known = list(profile.get("skipped_no_material") or [])
            for lid in lesson_ids or ():
                lid = str(lid or "")
                if lid and lid not in known:
                    known.append(lid)
            if known == (profile.get("skipped_no_material") or []):
                return False
            profile["skipped_no_material"] = known
            profile_store.save(profile, user_id)
            return True
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Пропущенные уроки не записались в профиль: %s" % exc)
            return False


    def _start_words_lesson(self, session):
        """Этап 1 «учу» (слово видно) или этап 2 «помню» (слово скрыто).

        Решение ученика 04.12.2026: сначала слово видно — обучение
        (порога нет, баллов не даёт); потом слово скрыто — ученик вспоминает
        сам, и это работает как петля: порог, прогресс-бар, не сдал —
        следующая петля закрыта.

        Материал — data/words_<уровень>.json по блоку. Нет слов у этого блока
        — урок поведёт модель, как раньше: выдумывать задания код не станет.
        """
        if session is None:
            return False
        kind = str(getattr(session, "lesson_type", "") or "")
        if kind not in (lesson_mod.WORDS, lesson_mod.WORDS_CHECK):
            return False
        point_id = str(getattr(session, "point_id", "") or "")
        show = (kind == lesson_mod.WORDS)
        # 06.12.2026: материал собирает ОДНА функция — та же, что отвечает на
        # вопрос «можно ли вести этот урок» (_lesson_can_run). Иначе проверка
        # и запуск могли разойтись, и урок объявлялся пустым.
        items = self._words_items_for(point_id, show)
        if not items:
            print("🎯 Слова: блока %s нет в словаре — урок НЕ начинаю" % point_id)
            return False
        if not session.start_words(items, show=show):
            return False
        edge = 0 if show else int(loop_progress.required())
        self.word_pass = edge
        # 🔴 05.12.2026 (просьба ученика): урок слов идёт СТРАНИЦЕЙ,
        # как вкладка «Слова», а не сообщениями в чате. Чат остаётся
        # запасным путём: если страница не открылась, урок не встаёт.
        if self._open_words_lesson_page(session):
            return True
        title = ("🎯 Слова: учу — %d слов. Слово видно: собери фразу с ним."
                 if show else
                 "🎯 Слова: помню — %d слов. Слова НЕ видно: вспомни сам. "
                 "Порог — %d %%.")
        text = (title % len(items)) if show else (title % (len(items), edge))
        # Страница не открылась — урок идёт В ЧАТЕ: объявление нужно здесь,
        # иначе ученик увидит задание без «Начинаем Урок …» (05.12.2026).
        note = str(getattr(self, "_lesson_page_note", "") or "").strip()
        self.add_message(self.teacher_name, (note + "\n" + text) if note else text)
        print("🎯 %s %s: слов %d, порог %d"
              % (kind, point_id, len(items), edge))
        self._words_ask(session)
        return True

    def _open_words_lesson_page(self, session):
        """Урок слов СТРАНИЦЕЙ во вкладке «Слова» (05.12.2026).

        Просьба ученика: «не нравится, когда урок слов идёт в формате чата;
        в формате страницы «слова» намного лучше». Страница та же, что в
        обычном повторении (ui/panels/vocab_panel.py), но пункты даёт УРОК
        (controllers/words_lesson_controller.py).

        False — страница не открылась (нет вкладки, ошибка Tk): тогда урок
        пойдёт в ЧАТЕ, как раньше. Врать «урок идёт на странице» нельзя.
        """
        if session is None or getattr(self, "vocab_tab", None) is None:
            return False
        show = bool(getattr(session, "word_show", True))
        try:
            ctrl = WordsLessonController(self, session)
            self._destroy_vocab_panel()
            self._vocab_home_hide()
            # 🔴 05.12.2026: объявление урока — НА СТРАНИЦЕ (подзаголовок).
            # В чате оно не читается: вкладку переключаем сразу после старта.
            total = len(getattr(session, "word_items", []) or [])
            edge = int(getattr(self, "word_pass", 0) or 0)
            if show:
                hint = ("🎯 Учу: %d. Слово видно — назови фразу с ним. "
                        "Баллов не ставлю: это обучение." % total)
            else:
                hint = ("🎯 Помню: %d. Слова не видно — вспомни сам. "
                        "Порог — %d %%." % (total, edge))
            note = str(getattr(self, "_lesson_page_note", "") or "").strip()
            subtitle = (note + "\n" + hint) if note else hint
            panel = VocabPanel(
                self.vocab_tab, self.palette, ctrl,
                on_record_start=self._vocab_record_start,
                on_record_stop=self._vocab_record_stop,
                on_say=self._say,
                on_finish=self._words_page_finished,
                title=("🎯 Слова: учу" if show else "🎯 Слова: помню"),
                lesson_mode=True, subtitle=subtitle)
            panel.pack(fill="both", expand=True)
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Урок слов страницей не открылся: %s" % exc)
            self.vocab_panel = None
            self.words_page_ctrl = None
            self._vocab_home_show()
            return False
        self.words_page_ctrl = ctrl
        self.vocab_panel = panel
        try:
            ctrl.bind(panel.apply_verdict)      # ответ судьи придёт в страницу
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Страница слов не приняла связь с моделью: %s" % exc)
        try:
            self.tabs.set("Слова")
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Вкладка «Слова» не открылась: %s" % exc)
        # Пока идёт урок слов, ученик говорит по-английски (как в повторении).
        try:
            self.stt.set_language("en")
        except Exception:
            pass
        # 🔴 05.12.2026 (просьба ученика): пока урок идёт СТРАНИЦЕЙ, поле
        # ввода чата закрыто совсем — отвечать надо на вкладке «Слова».
        # Открывается снова, когда урок сдан («Готово») или прерван («Выйти»).
        self._lock_chat_for_words_page(True)
        print("🎯 %s %s: страница слов, пунктов %d, порог %d"
              % (session.lesson_type, session.point_id,
                 len(getattr(session, "word_items", []) or []),
                 int(getattr(self, "word_pass", 0) or 0)))
        return True

    def _lock_chat_for_words_page(self, on):
        """Закрыть/открыть поле ввода чата на время урока-страницы.

        Решение ученика 05.12.2026: «когда идёт урок "слова", поле ввода
        должно быть активно только если пройти сессию урока или выйти из
        урока». Закрываем и клавиатуру, и кнопку отправки, и запись —
        запись у страницы своя. Ошибки не рвут урок: поле — не главное.
        """
        try:
            setter = getattr(self.input_bar, "set_page_closed", None)
            if setter is not None:
                setter(bool(on))
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Поле ввода не закрылось на уроке слов: %s" % exc)
        try:
            self.control_bar.set_record_enabled(not on)
        except Exception:
            pass
        return bool(on)

    def _words_lesson_credit(self, session, ok, text="", item=None,
                             revealed=False):
        """Зачёт пункта урока слов СО СТРАНИЦЫ (05.12.2026).

        Счёт «верно N из M», порог и итог живут в сессии урока — поэтому
        страница зовёт ЭТОТ метод, а не считает сама.
        Промах этапа 2 пишем в пробелы (это проверка), этап 1 «учу» — нет
        (решение ученика 04.12.2026: обучение ошибок не копит).
        """
        if session is None:
            return False
        # 🔴 05.12.2026 (§131): страница зовёт зачёт на КАЖДЫЙ пункт, но
        # session.replies при этом НЕ рос, и защита от двойного зачёта
        # (already_credited: «тот же текст + та же реплика») съедала второй
        # пункт с ТОЙ ЖЕ фразой («see you tomorrow!» и «see you tomorrow.»).
        # Урок застревал на 19 из 20: не закрывался и НЕ засчитывался —
        # 1.6 пройден, а 1.7 остался закрытым (живой баг 05.12.2026).
        # В чате реплику считает register_reply, страница — нет: зовём сами.
        try:
            session.register_reply()
        except Exception:                        # noqa: BLE001
            pass
        if ok:
            try:
                session.word_correct = int(
                    getattr(session, "word_correct", 0) or 0) + 1
            except Exception:
                session.word_correct = 1
        # 🔴 06.12.2026: ответ урока слов идёт в СЛОВАРЬ ПОВТОРОВ — именно он
        # копит «подтверждённые» слова для ворот карты (word_gate). Раньше
        # урок слов словарь не трогал, и ворота не могли открыться никогда.
        # item берём ДО credit_task: после зачёта указатель уже следующий.
        card_now = dict(item) if isinstance(item, dict) else dict(
            getattr(session, "word_current", lambda: None)() or {})
        try:
            en_word = str(card_now.get("en") or "").strip()
            if en_word:
                profile_store.register_word_lesson_answer(
                    str(card_now.get("ru") or ""), en_word, bool(ok),
                    (self.current_user or {}).get("id"))
        except Exception as exc:                 # noqa: BLE001
            print("⚠️ Ответ урока слов не записан в словарь: %s" % exc)
        if not ok and text and not getattr(session, "word_show", False):
            try:
                self._translate_record(session, text, dict(item or {}))
            except Exception as exc:                 # noqa: BLE001
                print("⚠️ Промах слова не записался: %s" % exc)
        try:
            session.credit_task(text or "", marked=not ok)
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Пункт урока слов не зачтён: %s" % exc)
        try:
            self.lesson_bar.set_progress(session.progress_text())
        except Exception:
            pass
        # Пункты кончились — итог этапа (он же закрывает урок).
        if session.word_current() is None:
            return self._words_result(session)
        return True

    def _words_page_finished(self, summary):
        """«Готово» на странице урока слов: убрать страницу, вернуть в чат."""
        self.words_page_ctrl = None
        self._lock_chat_for_words_page(False)     # урок сдан — поле свободно
        self._destroy_vocab_panel()
        # В обычном чате язык снова определяем сами.
        try:
            self.stt.set_language(None)
        except Exception:
            pass
        print("🎯 Урок слов закрыт страницей: %s" % (summary or {}))
        # §168: это могли быть ВОРОТА СЛОВ перед уроком — тогда записываем
        # результат и, если сдано, ведём ученика в урок.
        gate = getattr(self, "_gate_lesson", None)
        if gate:
            self._gate_lesson = None
            self._finish_word_gate(gate, summary or {})
        try:
            self.tabs.set("Чат")
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Возврат в чат не удался: %s" % exc)
        self._refresh_side_views()
        if not self.lesson.is_active:
            self._show_quick()
        # Итог уже сказан — можно вести ученика дальше по карте.
        self._apply_nav_pending()
        return True
    def _finish_word_gate(self, gate, summary):
        """Ворота слов сданы или нет (§168): записать и решить, что дальше.

        Прошёл — урок начинается сразу (ученик уже здесь). Не прошёл — урок
        остаётся за воротами, а слова можно повторить ещё раз: ворота не
        «наказание», а просьба повторить то, чему пора на повтор.
        """
        lesson_id, point_id = (str(gate[0]), str(gate[1])) if gate else ("", "")
        good = int((summary or {}).get("good") or 0)
        miss = int((summary or {}).get("miss") or 0)
        total = good + miss
        user_id = (self.current_user or {}).get("id")
        passed = False
        try:
            passed = word_gate.save_gate(lesson_id, good, total, user_id)
        except Exception as exc:                    # noqa: BLE001
            print("Ворота: результат не записался: %s" % exc)
        if passed:
            try:
                self.add_message(self.teacher_name,
                                 "✅ Слова вспомнил — начинаем урок.")
            except Exception:                       # noqa: BLE001
                pass
            self.window.after(300, lambda: self.start_lesson(lesson_id, point_id))
            return True
        try:
            self.add_message(
                self.teacher_name,
                "🔒 Вспомнил %d из %d — нужно %d. Урок подождёт: повтори слова "
                "ещё раз, и он откроется."
                % (good, total, word_gate.GATE_PASS))
        except Exception:                           # noqa: BLE001
            pass
        try:
            self._say("Let us repeat these words once more.")
        except Exception:                           # noqa: BLE001
            pass
        return False

    def _words_ask(self, session):
        """Показать пункт урока слов: русское слово, фраза с пропуском."""
        if session is None or not getattr(session, "is_active", False):
            return False
        item = session.word_current()
        if not item:
            return False
        session.start_words()          # зачёт возвращает фазу в TASK_ASK
        show = bool(getattr(session, "word_show", True))
        ru = str(item.get("ru") or "")
        en = str(item.get("en") or "")
        context = str(item.get("context") or "")
        gap = vocabulary.gap_in(context, en) or context
        # Этап 1: слово ВИДНО (это обучение). Этап 2: только русское слово.
        head = ("🇷🇺 %s · %s" % (ru, en)) if show else ("🇷🇺 %s" % ru)
        self.add_message(self.teacher_name,
                         "🎯 %d/%d\n%s\n💬 %s"
                         % (session.task_index, session.tasks_total,
                            head, gap))
        print("🎯 Слова %d/%d: %s | %s"
              % (session.task_index, session.tasks_total, ru, gap))
        try:
            self.lesson_bar.set_progress(session.progress_text())
        except Exception:
            pass
        return True

    def _start_loop_lesson(self, session):
        """4-й урок блока — ПЕТЛЯ вместо экзамена (решение ученика 15.11.2026).

        Правила берём из пробелов ученика (loop_progress.session_rules), пункты
        собирает loop_tasks из data/*.json. Модель в петле не нужна совсем.
        Материала нет — урок пойдёт как раньше (модель ведёт занятие), чтобы
        не запирать ученика в пустом уроке.
        """
        if session is None or not getattr(session, "is_loop", False):
            return False
        try:
            rules = [str(b.get("rule") or "")
                     for b in loop_progress.session_rules()]
        except Exception as exc:
            print("⚠️ Пробелы для петли не собрались: %s" % exc)
            return False
        # Правило 1.6: петля берёт материал НЕ ВЫШЕ уровня своей карты.
        # Уровень узнаём по уроку: урок -> точка -> локация -> level.
        # Не узнали — level пустой, и работает старое поведение (весь
        # материал): врать про уровень хуже, чем не фильтровать.
        level = ""
        try:
            point_id = self.progress_map.point_of_lesson(
                str(getattr(session, "lesson_id", "") or ""))
            loc_id = self.progress_map.location_of(point_id)
            level = str((self.progress_map.get_location(loc_id) or {})
                        .get("level") or "").strip().upper()
        except Exception as exc:
            print("🔁 Петля: уровень карты не определился (%s)" % exc)
        # §135.1 (06.12.2026): фразы берём из ТЕКУЩЕГО блока, а то, что
        # ученик уже сказал верно в прошлых петлях, не спрашиваем заново.
        # Раньше план всегда брал первые три пункта каждого правила — во втором
        # блоке звучали ровно те же 9 фраз, что в первом (живой прогон 06.12).
        block, done = "", set()
        try:
            block = loop_tasks.lesson_block(getattr(session, "lesson_id", ""))
            done = list(profile_store.loop_done())
        except Exception as exc:
            print("🔁 Петля: память фраз не прочиталась (%s)" % exc)
        items = loop_tasks.plan(rules, level=level, block=block, done=done)
        items = items + self._loop_traps(items)
        missing = loop_tasks.missing(rules, level=level)
        if missing:
            print("🔁 Петля: нет материала по правилам %s" % ", ".join(missing))
        if not rules:
            # 🔴 06.12.2026 (решение ученика): «если ученик усвоил — идём
            # изучать новое». Пробелов нет — петлю НЕ ведём и модель не
            # зовём: урок засчитывается, и путь открыт дальше. Раньше здесь
            # начинался разговор модели «про ошибки», которых нет.
            return self._close_loop_without_gaps(
                session, "все пробелы закрыты")
        if not items:
            # Пробелы есть, а фраз под них нет — не запираем и не выдумываем.
            return self._close_loop_without_gaps(
                session, "нет материала по правилам %s" % ", ".join(rules))
        if not session.start_loop(items):
            return False
        print("🔁 Петля: правила %s, пунктов %d"
              % (", ".join(session.loop_rules), len(items)))
        # §111: порог = 80 % + перенос прошлой петли. Если прошлая петля
        # не добрала — здесь порог выше, и ученик видит цифру сразу.
        try:
            edge = loop_progress.required()
            extra = loop_progress.carry()
        except Exception:
            edge, extra = loop_progress.PASS_PERCENT, 0
        if extra:
            print("🔁 Петля: перенос %d %% → порог %d %%" % (extra, edge))
        self.add_message(self.teacher_name,
                         "🔁 Работа над ошибками. Сегодня — только то, что не "
                         "получалось: %s.\nПунктов: %d, порог — %d %%."
                         % (", ".join(gaps.RULE_RU.get(r, r)
                                       for r in session.loop_rules),
                            len(items), edge))
        self._loop_ask(session)
        return True

    def _close_loop_without_gaps(self, session, reason=""):
        """Петля не нужна: закрываем урок БЕЗ заданий и засчитываем.

        Решение ученика 06.12.2026: «пробелы если исключены — двигаемся
        дальше… усвоил — идём изучать новое». Петля — контрольная точка
        блока, а не вечный повтор: если по правилам работы не осталось,
        держать ученика в уроке нечем.
        """
        print("🔁 Петля: закрываю без заданий (%s)"
              % (reason or "пробелов нет"))
        try:
            self.add_message(
                self.teacher_name,
                "🔁 Работу над ошибками проводить не с чего: %s. "
                "Урок засчитываю — идём дальше." % (reason or "пробелов нет"))
        except Exception:
            pass
        try:
            session.finish()
        except Exception as exc:
            print("⚠️ Сессия петли не закрылась: %s" % exc)
        try:
            profile_store.record_lesson_completed(
                session.lesson_id, (self.current_user or {}).get("id"))
        except Exception as exc:
            print("⚠️ Петля без заданий не засчиталась: %s" % exc)
        self._end_lesson()
        try:
            self._refresh_side_views()
        except Exception:
            pass
        self._lesson_state("happy")
        self._schedule_nav_after_lesson(session, "", delay=0)
        end_buttons = getattr(self, "_lesson_end_buttons", None)
        if end_buttons is not None:
            end_buttons(session, passed=True)
        return True

    def _loop_ask(self, session):
        """Показать пункт петли: правило и РУССКАЯ фраза (текстом, не голосом)."""
        if session is None or not getattr(session, "is_active", False):
            return False
        item = session.loop_current()
        if not item:
            return False
        session.start_loop()          # зачёт возвращает фазу в TASK_ASK
        rule = str(item.get("rule") or "")
        self.add_message(self.teacher_name,
                         "🎯 %d/%d · %s\n🇷🇺 %s"
                         % (session.task_index, session.tasks_total,
                            gaps.RULE_RU.get(rule, rule), item.get("ru")))
        print("🔁 Петля %d/%d (%s): %r"
              % (session.task_index, session.tasks_total, rule,
                 item.get("ru")))
        try:
            self.lesson_bar.set_progress(session.progress_text())
        except Exception:
            pass
        return True

    def _loop_done_note(self, phrase):
        """§135.1: фраза сказана верно — в следующую петлю её не берём.

        Отдельный метод, чтобы тесты подменяли запись в профиль и не трогали
        живые данные (как _loop_remember и _continue_after_drill).
        """
        try:
            key = loop_tasks.item_key(phrase)
        except Exception:
            return False
        if not key:
            return False
        try:
            profile_store.mark_loop_done(key)
        except Exception as exc:
            print("⚠️ Отработанная фраза петли не записалась: %s" % exc)
            return False
        return True

    def _loop_remember(self, percent, pass_percent=None):
        """§111: записать перенос недобора в следующую петлю.

        Отдельный метод — чтобы тесты могли подменить запись в профиль и не
        трогали живые данные (как _continue_after_drill у дрилла).
        """
        try:
            return loop_progress.remember(percent, pass_percent)
        except Exception as exc:
            print("⚠️ Перенос петли не записался: %s" % exc)
            return 0

    def _after_words_credit(self, session, phrase, ok):
        """Зачёт пункта урока слов.

        Этап 1 «учу» — обучение: порога нет, на оценку ничего не влияет.
        Этап 2 «помню» — как петля: считаем верные, в конце ставим процент.
        """
        show = bool(getattr(session, "word_show", True))
        if ok:
            try:
                session.word_correct = int(getattr(session, "word_correct", 0)) + 1
            except Exception:
                session.word_correct = 1
        if self._words_ask(session):
            return True
        return self._words_result(session)

    def _words_result(self, session):
        """Пункты кончились: итог этапа слов."""
        total = max(1, int(getattr(session, "tasks_total", 0) or 0))
        correct = int(getattr(session, "word_correct", 0) or 0)
        show = bool(getattr(session, "word_show", True))
        if show:
            # Этап 1 — обучение: баллов нет, путь дальше открыт.
            print("🎯 Слова: учу — %d слов, верно %d. Баллов не ставим."
                  % (total, correct))
            self.add_message(
                self.teacher_name,
                "🎯 Слова: учу — %d из %d. Это обучение, баллов не ставлю. "
                "Дальше — урок «Слова: помню»: там слова уже не будет."
                % (correct, total))
            self._lesson_failed = False
        else:
            edge = int(getattr(self, "word_pass", 0) or 0)
            if not edge:
                try:
                    edge = int(loop_progress.required())
                except Exception:
                    edge = int(loop_progress.PASS_PERCENT)
            state = word_drill.score(correct, total, edge)
            percent = int(state.get("percent") or 0)
            print("🏁 Слова: помню — %d из %d = %d %% (порог %d %%) — %s"
                  % (correct, total, percent, edge,
                     "СДАНО" if state.get("pass") else "НЕ СДАНО"))
            if state.get("pass"):
                self.add_message(
                    self.teacher_name,
                    "🏅 Слова сданы: %d из %d (%d %%), порог — %d %%. "
                    "Теперь петля." % (correct, total, percent, edge))
                self._lesson_failed = False
            else:
                self.add_message(
                    self.teacher_name,
                    "🏁 Слова не сданы: %d из %d (%d %%), а нужно %d %%. "
                    "Вспомни эти слова в следующий раз — петля пока закрыта."
                    % (correct, total, percent, edge))
                # 🔴 урок НЕ засчитан: путь дальше не открыт (04.12.2026)
                self._lesson_failed = True
        try:
            profile_store.bump_vocab_rounds((self.current_user or {}).get("id"))
        except Exception:
            pass
        try:
            session.finish()
            self._close_lesson_after_credit()
        except Exception as exc:
            print("⚠️ Урок слов не закрылся: %s" % exc)
        return True

    def _loop_score(self, session):
        """Оценка петли: доля ВЕРНЫХ ответов на ВСЕ пункты.

        🔴 Правило ученика 04.12.2026: порог 80 %% — это ПРОХОДНОЙ БАЛЛ,
        а не «остановись, когда набрал 80». Петля спрашивает 100 %% пунктов,
        и только потом решаем: прошёл или нет. Раньше урок закрывался на
        первом же «порог взят», и три пункта из девяти не спрашивались.

        Считаем по ОТВЕТАМ этой петли, а не по сериям правил: ученику
        понятно «6 из 9 верно = 67 %%». Серии правил остаются для бара
        в окне блока.
        """
        total = max(1, int(getattr(session, "tasks_total", 0) or 0))
        done = int(getattr(session, "tasks_done", 0) or 0)
        marked = int(getattr(session, "tasks_marked", 0) or 0)
        ok = max(0, min(done, done - marked))
        percent = int(round(100.0 * ok / total))
        try:
            edge = int(loop_progress.required())
            extra = int(loop_progress.carry())
        except Exception:
            edge, extra = int(loop_progress.PASS_PERCENT), 0
        return {"percent": percent, "pass": percent >= edge,
                "pass_percent": edge, "carry": extra,
                "correct": ok, "total": total}

    def _loop_result(self, session):
        """Пункты кончились: считаем оценку и честно говорим результат."""
        state = self._loop_score(session)
        percent = int(state.get("percent") or 0)
        edge = int(state.get("pass_percent") or 0)
        ok = int(state.get("correct") or 0)
        total = int(state.get("total") or 0)
        print("🏁 Петля: %d из %d верно = %d %% (проходной %d %%) — %s"
              % (ok, total, percent, edge,
                 "ПРОЙДЕНА" if state.get("pass") else "НЕ ПРОЙДЕНА"))
        if state.get("pass"):
            self.add_message(self.teacher_name,
                             "🏅 Петля сдана: %d из %d верно (%d %%), проходной "
                             "балл — %d %%. Блок идёт дальше."
                             % (ok, total, percent, edge))
            self._lesson_failed = False
            self._loop_remember(percent, edge)      # долг закрыт
        else:
            left = max(0, edge - percent)
            self.add_message(self.teacher_name,
                             "🏁 Петля не сдана: %d из %d верно (%d %%), а нужно "
                             "%d %%. Уровень пока не открыт — эти правила "
                             "вернутся в следующий раз."
                             % (ok, total, percent, edge))
            # 🔴 урок НЕ засчитан: ученик не продвинулся (правило 04.12.2026)
            self._lesson_failed = True
            print("🔁 Петля не сдана: недобрано %d %% → перенос в следующую"
                  % left)
            self._loop_remember(percent, edge)
        try:
            session.finish()
            self._close_lesson_after_credit()
        except Exception as exc:
            print("⚠️ Петля не закрылась: %s" % exc)
        return True

    def _current_phrase(self, session):
        """Фраза текущего задания: у петли — из плана, у перевода — из файла."""
        if getattr(session, "word_items", None):
            return session.word_current()
        if getattr(session, "is_loop", False):
            return session.loop_current()
        return translate_task.pick(session.lesson_id, session.tasks_done)

    def _after_credit(self, session, phrase, ok):
        """После зачёта задания: петля считает порог, перевод даёт новую фразу.

        ok=True — ответ был верный (серия правила растёт), ok=False — эталон
        показали (серия сбрасывается, правило остаётся в работе).
        """
        if session is None:
            return False
        if not getattr(session, "has_tasks", False):
            return False
        # 🔴 04.12.2026: последний зачёт ЗАКРЫВАЕТ сессию (credit_task ставит
        # finished). Раньше проверка is_active съедала это событие: оценка
        # петли не считалась вовсе.
        # 04.12.2026: урок слов — этап 1 (обучение) или этап 2 (как петля).
        if getattr(session, "word_items", None):
            return self._after_words_credit(session, phrase, ok)
        if not getattr(session, "is_loop", False):
            if not getattr(session, "is_active", False):
                return False
            self._translate_ask(session)
            return True
        rule = str((phrase or {}).get("rule") or "")
        if rule:
            try:
                if ok:
                    stats_store.drill_ok(rule, step=1)
                else:
                    stats_store.drill_fail(rule)
            except Exception as exc:
                print("⚠️ Отметка правила в петле не записалась: %s" % exc)
        if ok:
            self._loop_pain_win(phrase)
            self._loop_done_note(phrase)
        # Счёт по ОТВЕТАМ этой петли. Досрочно НЕ закрываем: спрашиваем все
        # пункты, а оценку ставим в конце (правило ученика 04.12.2026).
        score = self._loop_score(session)
        print("🔁 Петля: верно %d из %d = %d %% (проходной %d %%)"
              % (score["correct"], score["total"], score["percent"],
                 score["pass_percent"]))
        if self._loop_ask(session):
            return True
        return self._loop_result(session)

    def _drill_finish(self, session):
        """Дрилл кончился: короткое слово ученику. Задание НЕ засчитываем (§70)."""
        clean = bool(getattr(session, "drill_clean", False))
        pair_wrong = str(getattr(session, "drill_wrong", "") or "")
        pair_correct = str(getattr(session, "drill_correct", "") or "")
        line = ("🏁 Drill done." if clean
                else "🏁 Drill done. There were misses — we will repeat it later.")
        self.add_message(self.teacher_name, line)
        print("🏁 Дрилл закончен: правило=%s фраз=%s ошибок=%s чисто=%s"
              % (getattr(session, "drill_rule", ""), session.drill_total,
                 getattr(session, "drill_errors", 0), clean))
        # §70 (11.11.2026): дрилл — РАЗМИНКА, задание он больше НЕ съедает.
        # Ученик: «за урок отработали одну фразу, это не серьёзно».
        try:
            moved = session.finish_drill(clean)
        except Exception as exc:
            moved = False
            print("⚠️ Разминка не закрылась: %s" % exc)
        if moved:
            self._asked_repeat = ""
            if clean:
                _mark_pair_done(pair_wrong, pair_correct,
                               getattr(self, "current_user", None))
            self._sync_lesson_prompt(drill_done=True)
            try:
                self.lesson_bar.set_progress(session.progress_text())
            except Exception:
                pass
            print("🏁 Разминка закрыта: задание %d/%d ещё не сдано"
                  % (session.tasks_done + 1, session.tasks_total))
        # §55 шаг 2: «отработано». Историю ошибок НЕ трогаем.
        rule = str(getattr(session, "drill_rule", "") or "")
        if rule:
            try:
                import stats_store
                if clean:
                    state = stats_store.drill_ok(rule, step=session.drill_total or 1)
                    print("🏅 Правило отработано: %s (серия %s, отметка %s)"
                          % (rule, state.get("streak"),
                             state.get("mastered_at") or "пока нет"))
                else:
                    stats_store.drill_fail(rule)
                    print("🎯 Правило осталось в работе: %s" % rule)
            except Exception as exc:
                print("⚠️ Отметка «отработано» не записалась: %s" % exc)
        cont = getattr(self, "_continue_after_drill", None)   # заглушки тестов
        if cont is not None:
            cont(session)

    def _continue_after_drill(self, session):
        """Дрилл закрыт — следующее задание просим у модели САМИ (§64).

        Живой урок 10.11.2026: дрилл засчитал задание 1, в модель ничего не
        ушло и урок встал на «Задание 2 из 3» — ученик ждал, бот молчал.
        Возвращает True, если продолжение заказано.
        """
        if session is None or not getattr(session, "is_active", False):
            return False
        try:
            if session.all_tasks_done:
                return False        # урок закрыт зачётом — итог придёт сам
        except Exception:
            return False
        # §82: урок-перевод и после разминки ведёт ПРИЛОЖЕНИЕ, не модель.
        if translate_task.has(session.lesson_id):
            if self._start_translate_lesson(session):
                return True
        step = getattr(self, "_continue_lesson_dialog", None)
        if step is None:            # заглушка в тестах — молчим
            return False
        print("➡️ Дрилл закрыт: прошу у модели следующее задание")
        return bool(step())

    # ---------- дрилл перед сценой (09.11.2026) ----------
    def _start_scene_drill(self, session):
        """Одна фраза из прошлой ошибки ПЕРЕД сценой. True — сцену отложили.

        Почему отдельно от session.start_drill: сцена считает задания
        ШАГАМИ, и зачёт дрилла внутри сессии сдвинул бы счёт шагов (урок
        закрылся бы раньше времени). Поэтому дрилл живёт в приложении и
        задание НЕ засчитывает — он только повторяет фразу вслух.
        """
        if not getattr(config, "LESSON_MISTAKE_DRILL", True):
            return False
        if session is None or not getattr(session, "is_scene", False):
            return False
        try:
            pair = self._drill_top_pair()
        except Exception as exc:
            print("⚠️ Дрилл перед сценой не собран: %s" % exc)
            return False
        if not pair:
            return False
        wrong = str(pair.get("wrong") or "").strip()
        correct = str(pair.get("correct") or "").strip()
        if not correct:
            return False
        try:
            tries = max(1, int(getattr(config, "DRILL_TRIES", 2)))
        except (TypeError, ValueError):
            tries = 2
        self._scene_drill = {"wrong": wrong, "correct": correct,
                             "tries": 0, "max": tries}
        if wrong:
            # §65: эталон сразу — «Say it correctly» читалось как «повтори»
            line = ("🎯 Before the scene, one phrase from last time: \"%s\""
                    " (last time: \"%s\")." % (correct, wrong))
        else:
            line = "🎯 Before the scene, one phrase from last time: \"%s\"." % correct
        self.add_message(self.teacher_name, line)
        print("🎯 Дрилл перед сценой: %r -> %r (%s)"
              % (wrong, correct, pair.get("label") or pair.get("rule")))
        return True

    def _scene_drill_reply(self, text):
        """Ответ на дрилл ПЕРЕД сценой. True — реплику забрали (модель не нужна)."""
        drill = getattr(self, "_scene_drill", None)
        if not drill:
            return False
        session = self.lesson.current()
        if session is None or not getattr(session, "is_scene", False):
            self._scene_drill = None
            return False
        correct = str(drill.get("correct") or "")
        try:
            ok = bool(lesson_mod.says_fix(text, [correct]))
        except Exception as exc:
            print("⚠️ Проверка дрилла перед сценой сбилась: %s" % exc)
            ok = False
        if ok:
            print("🎯 Дрилл перед сценой сдан с %d-й попытки" % (drill["tries"] + 1))
            return self._scene_drill_pass(session, correct)
        # §65: слова другие — спрашиваем модель, тот же ли смысл. Старую
        # ошибку модель не оправдает, такие реплики к ней не идут.
        if not _said_old_error(drill.get("wrong"), text):
            if self._meaning_second_look(
                    text, correct,
                    lambda verdict: self._scene_drill_verdict(
                        session, correct, verdict)):
                return True
        return self._scene_drill_fail(session, text, correct)

    def _scene_drill_verdict(self, session, correct, verdict):
        """Пришёл ответ модели «тот же смысл?» по фразе перед сценой (§65)."""
        if session is None or not getattr(session, "is_scene", False):
            self._scene_drill = None
            return False
        if verdict is None:
            # §120-B: судья промолчал — не наказываем.
            return self._meaning_unclear()
        if verdict:
            print("👍 Дрилл перед сценой: смысл тот же — засчитываю")
            return self._scene_drill_pass(session, correct)
        return self._scene_drill_fail(session, None, correct)

    def _scene_drill_pass(self, session, correct):
        """Фраза перед сценой принята: эталон, варианты и начало сцены."""
        drill = getattr(self, "_scene_drill", None) or {}
        _mark_pair_done(drill.get("wrong"), correct,
                        getattr(self, "current_user", None))
        self._scene_drill = None
        self.add_message(self.teacher_name, "✅ " + correct)
        self._offer_alts(correct)
        self._say_then_scene(session, correct)
        return True

    def _scene_drill_fail(self, session, text, correct):
        """Смысл не совпал: попытка, после попыток — эталон и сцена."""
        drill = getattr(self, "_scene_drill", None) or {"tries": 0, "max": 2}
        drill["tries"] = int(drill.get("tries") or 0) + 1
        if drill["tries"] < int(drill.get("max") or 2):
            self._scene_drill = drill
            self.add_message(self.teacher_name,
                             "🤏 Not quite. Say: \"%s\"." % correct)
            # §110: верная фраза показана — в итог урока.
            self._note_corrections(pair=(text, correct), stage="дрилл сцены")
            print("🎯 Дрилл перед сценой: промах (%.40r)" % (text or ""))
            return True
        self._scene_drill = None
        self.add_message(self.teacher_name, "👉 Correct: " + correct)
        self._note_corrections(pair=(text, correct), stage="дрилл сцены")
        print("🎯 Дрилл перед сценой: попытки кончились, показываю эталон")
        self._offer_alts(correct)
        self._say_then_scene(session, correct)
        return True

    def _say_then_scene(self, session, english):
        """Сказать эталон и, когда речь доиграет, задать первый вопрос сцены."""
        try:
            self._say(english)
        except Exception:
            pass
        try:
            self._wait_for_speech(lambda: self._scene_ask(session))
        except Exception as exc:
            print("⚠️ Сцена не началась после дрилла: %s" % exc)
            self._scene_ask(session)

    # ---------------- сцена-пилот: диалог ведёт окно (шаг 3) ------------------
    def _scene_for_lesson(self, lesson_id):
        """Сцена, привязанная к уроку карты ("" — урок обычный)."""
        if not getattr(config, "LESSON_SCENE", True):
            return ""
        try:
            import scenes as scenes_mod
            return scenes_mod.for_lesson(lesson_id)
        except Exception as exc:
            print("⚠️ Библиотека сцен недоступна: %s" % exc)
            return ""

    def _scene_parts(self, scene_id):
        """(сколько вопросов в каждом шаге, название по-русски) для старта."""
        try:
            import scenes as scenes_mod
            return (scenes_mod.counts(scene_id), scenes_mod.title(scene_id))
        except Exception as exc:
            print("⚠️ Сцена %s не прочиталась: %s" % (scene_id, exc))
            return ([], "")

    def _scene_ask(self, session):
        """Задать очередной вопрос сцены: в чат и вслух, только по-английски.

        Русская подсказка («сколько вас») УБРАНА 03.11.2026: она мешала и
        дублировала ховер-перевод. Формулировки в scenes_a2.json остаются.
        Модель НЕ зовётся.
        """
        try:
            import scenes as scenes_mod
            item = scenes_mod.question(session.scene_id, session.scene_step,
                                       session.scene_q)
        except Exception as exc:
            print("⚠️ Вопрос сцены не найден: %s" % exc)
            return False
        if not item:
            print("⚠️ Вопрос сцены пуст: шаг %s, вопрос %s"
                  % (session.scene_step, session.scene_q))
            return False
        english = str(item.get("en") or "").strip()
        print("🎬 Сцена: шаг %d/%d, вопрос №%d"
              % (item.get("step"), item.get("of_steps"), item.get("number")))
        # Чипы — по слоту ТЕКУЩЕГО вопроса: набор зависит от места диалога
        try:
            self.chip_builder.show_slot(item.get("slot"))
        except Exception as exc:
            print("⚠️ Чипы конструктора не построены: %s" % exc)
        # 🔊 в облачке вопроса — когда звук доиграл (как у реплик урока)
        mark = self.add_message(self.teacher_name, english)
        try:
            self._say(english, on_done=lambda: self._replay_after(mark))
        except Exception:
            pass
        return True

    def _scene_reply(self, text):
        """Ответ ученика в сцене: проверяет ПРИЛОЖЕНИЕ, модель не зовём.

        Возвращает True, если реплику забрала сцена (в модель она не уходит).
        """
        session = self.lesson.current()
        if session is None or not getattr(session, "is_scene", False):
            return False
        if not session.is_active:
            return False
        try:
            res = session.scene_check(text)
        except Exception as exc:
            print("⚠️ Ответ сцены не разобран: %s" % exc)
            return False
        result = res.get("result")
        item = {}
        try:
            import scenes as scenes_mod
            item = scenes_mod.question(session.scene_id, session.scene_step,
                                       session.scene_q) or {}
        except Exception:
            item = {}
        question = str(item.get("en") or "")
        slot = str(item.get("slot") or "")     # метка места диалога (§57)
        if result == "retry":
            # молчание или русский: повторяем ТОТ ЖЕ вопрос, один раз
            self.add_message(self.teacher_name,
                             "🤏 Sorry, I didn't get that. Say it in English, "
                             "please.")
            print("🎬 Сцена: ответ не принят (%.40r)" % (text or ""))
            self._scene_ask(session)
            return True
        if result == "skip":
            print("🎬 Сцена: вопрос пропущен — осечек %s" % res.get("tries"))
        # §81: УТОЧНЯЮЩИЙ ВОПРОС — не ответ по сценарию.
        # Живой урок 15.11.2026: «what does it mean?» приняли за ответ, шаг
        # засчитался, а вопрос официанта так и остался без ответа. Теперь
        # уточнение НЕ двигает сценарий и не идёт в счёт реплик.
        if result == "ok" and self._is_scene_clarify(slot, text):
            if self._scene_clarify(session, text):
                return True          # реплику забрала сцена, шаг стоит
            # уточнений уже два: идём обычным путём, ниже
        print("🎬 Сцена: ответ принят (%.40r)" % (text or ""))

        # ДВИЖОК РЕАКЦИЙ (§57, 03.11.2026): сцена ОТВЕЧАЕТ на смысл, а не
        # читает скрипт подряд. Разбираем только ПРИНЯТЫЙ английский ответ:
        # пустое и русское уже ушло в retry/skip выше. Модель не зовём.
        reaction, again, react_mod = "", "", None
        if result == "ok" and slot:
            try:
                import scene_reactions as react_mod
                if react_mod.has_slot(slot):
                    sense = react_mod.intent(slot, text)
                    # Готовую реакцию отдаёт ДВИЖОК; None = сказать нечего
                    # (переспрос, «не знаю», пусто) — тогда вопрос повторяем.
                    reaction = react_mod.reply_to(slot, sense) or ""
                    if not reaction:
                        # незнакомое слово переспрашиваем словами слота,
                        # просьбу повторить — просто повтором вопроса
                        again = ("unknown" if sense.kind == react_mod.OTHER
                                 else "repeat")
            except Exception as exc:
                react_mod = None
                print("⚠️ Движок реакций не ответил: %s" % exc)

        lost = getattr(self, "_scene_lost", None)
        if lost is None:
            lost = self._scene_lost = {}
        key = (session.scene_id, session.scene_step, session.scene_q)
        if again:
            if lost.get(key, 0) < 1:
                lost[key] = 1
                line = ""
                if again == "unknown" and react_mod is not None:
                    try:
                        line = react_mod.unknown(slot)   # свой переспрос слота
                    except Exception:
                        line = ""
                print("🎬 Сцена: не понял (%.40r) — переспрос" % (text or ""))
                # Переспрос САМ содержит вопрос («Sorry, what would you like
                # to drink?»), поэтому вопрос второй раз НЕ задаём: иначе
                # официант спрашивал одно и то же дважды (живой баг 03.11.2026).
                # Просьба повторить («sorry?») — наоборот: реплики нет,
                # вопрос надо задать заново.
                self._scene_say(session, line, ask=(again != "unknown"))
                return True
            # второй раз не поняли: не застреваем — «OK.» и шаг идёт дальше
            print("🎬 Сцена: не понял дважды (%.40r) — идём дальше"
                  % (text or ""))
            reaction = "OK."
        lost.pop(key, None)

        try:
            session.scene_note(question, text)  # в разбор — в КОНЦЕ сцены
        except Exception:
            pass
        try:
            self._register_lesson_reply(text)   # реплика идёт в счёт урока
        except Exception:
            pass
        step_done = bool(session.scene_advance().get("step_done"))
        if step_done:
            self._scene_credit(session)
        done = session.finished or session.all_tasks_done
        # Реакция — ВСЛУХ, и только ПОСЛЕ неё следующий вопрос или итог
        self._scene_say(session, reaction, finish=done)
        return True

    # ---------------- уточняющий вопрос в сцене (§81) ----------------
    def _is_scene_clarify(self, slot, text):
        """Спросил про слово, а не ответил по сценарию? (решает движок)"""
        try:
            import scene_reactions as react_mod
            return bool(react_mod.is_clarify(slot, text))
        except Exception as exc:
            print("⚠️ Уточнение не распознано: %s" % exc)
            return False

    def _scene_clarify(self, session, text):
        """Уточнение: ответить нельзя — ПОВТОРИТЬ вопрос и не двигаться.

        Счёт: реплика в счёт урока НЕ идёт и шаг не засчитывается — раньше
        ученик получал шаг за собственный вопрос (жалоба 15.11.2026).
        Уточнять можно дважды: дальше не застреваем — реплика идёт обычным
        путём (ученик мог просто не суметь построить ответ).
        """
        key = (session.scene_id, session.scene_step, session.scene_q)
        seen = getattr(self, "_scene_asked_again", None)
        if seen is None:
            seen = self._scene_asked_again = {}
        times = int(seen.get(key) or 0)
        if times >= 2:
            print("🎬 Сцена: уточнений уже два — реплика идёт как ответ")
            return False
        seen[key] = times + 1
        print("🎬 Сцена: уточняющий вопрос, шаг не двигаем (%.40r)" % (text or ""))
        line = ("Sorry, let's do this question first. 🙂" if not times
                else "Almost — this question, please. 🙂")
        # ask=True: после реплики вопрос ЗВУЧИТ ЗАНОВО — позиция в сцене
        # не сдвинулась, поэтому _scene_ask задаст тот же самый вопрос.
        self._scene_say(session, line)
        return True

    def _replay_after(self, mark):
        """Звук доиграл — поставить 🔊 в облачко реплики Вербота.

        Живёт у САМОЙ реплики (решение ученика 03.11.2026), как в уроке:
        кнопки в панели-конструкторе больше нет.
        """
        try:
            self._dispatch(lambda: self.chat_view.enable_replay(mark))
        except Exception as exc:
            print("⚠️ Значок 🔊 не поставлен: %s" % exc)

    def _scene_chips_off(self):
        """Сцена кончилась: убрать конструктор с экрана."""
        try:
            self.chip_builder.clear()
        except Exception:
            pass

    def _scene_say(self, session, line, finish=False, ask=True):
        """Озвучить РЕАКЦИЮ, и только ПОСЛЕ неё — следующий вопрос или итог.

        Решение ученика (03.11.2026): реакция озвучивается голосом ВСЕГДА, и
        сразу после неё идёт следующий вопрос. Озвучка в фоне, поэтому шаг
        ждёт её конца — иначе tts.speak оборвёт реакцию на полуслове.

        ask=False — вопрос уже прозвучал внутри реплики (переспрос), второй
        раз его не задаём.
        """
        line = str(line or "").strip()

        def _next():
            def _run():
                try:
                    if finish:
                        self._scene_finish(session)
                    elif ask:
                        self._scene_ask(session)
                except Exception as exc:
                    print("⚠️ Сцена: следующий шаг не пошёл: %s" % exc)

            try:
                self._dispatch(_run)
            except Exception:
                _run()

        if line:
            mark = self.add_message(self.teacher_name, line)

            def _after():
                # значок 🔊 — украшение: его сбой не должен обрывать диалог
                try:
                    self._replay_after(mark)
                except Exception as exc:
                    print("⚠️ Значок 🔊 не поставлен: %s" % exc)
                _next()

            try:
                self._say(line, on_done=_after)
                return True
            except Exception as exc:
                print("⚠️ Сцена: реакция не озвучена: %s" % exc)
        _next()
        return True

    def _scene_credit(self, session):
        """Засчитать ШАГ сцены: полоса урока, промпт (модель его не читает)."""
        before = getattr(session, "tasks_marked", 0)
        if not session.scene_credit():
            return False
        marked = getattr(session, "tasks_marked", 0) > before
        print("✅ Сцена: шаг %d/%d засчитан%s"
              % (session.tasks_done, session.tasks_total,
                 " с оговоркой" if marked else ""))
        self._sync_lesson_prompt(just_credited=True)
        try:
            self.lesson_bar.set_progress(session.progress_text())
        except Exception:
            pass
        return True

    def _scene_finish(self, session):
        """Сцена пройдена: слово ученику, РАЗБОР (шаг 4), итог урока.

        Разбор идёт ОДНИМ запросом к модели и только здесь: по ходу сцены
        модель не зовётся вовсе (решение ученика: правок в моменте нет).
        Пока разбор в пути, итог урока не показываем — иначе он встанет
        раньше и разбор придёт после «всё, урок кончен».
        """
        marked = getattr(session, "tasks_marked", 0)
        line = ("🏁 Сцена пройдена: %d шагов из %d."
                % (session.tasks_done, session.tasks_total))
        if marked:
            line += (" Шагов с оговоркой: %d — к ним вернёмся позже." % marked)
        self._scene_chips_off()      # конструктор больше не нужен
        self.add_message(self.teacher_name, line)
        print("🏁 Сцена закончена: %s, шагов %d/%d, с оговоркой %d, ответов %d"
              % (session.scene_id, session.tasks_done, session.tasks_total,
                 marked, getattr(session, "scene_answers", 0)))
        if self._start_scene_review(session):
            return                   # итог покажет _apply_scene_review
        self._close_lesson_after_credit()

    # ---------- разбор ошибок в конце сцены (шаг 4) ----------
    def _start_scene_review(self, session):
        """Запустить разбор сцены в ФОНЕ. False — разбора не будет."""
        if not getattr(config, "SCENE_REVIEW_ENABLED", True):
            return False
        rows = list(getattr(session, "scene_said", None) or [])
        if not rows:
            print("🔎 Разбор сцены: ответов не было — разбирать нечего")
            return False
        if not self.server_ready:
            print("🔎 Разбор сцены: сервер молчит — разбор пропущен")
            return False
        # честная строка ожидания: разбор идёт 1-3 с, но ученик не должен
        # думать, что урок просто оборвался
        self.add_message(self.teacher_name,
                         "🔎 Смотрю твои ответы — сейчас покажу, что стоит "
                         "поправить.")
        try:
            threading.Thread(target=self._scene_review_worker,
                             args=(session, rows), daemon=True).start()
        except Exception as exc:
            print("⚠️ Разбор сцены не запустился: %s" % exc)
            return False
        print("🔎 Разбор сцены: отправлен в модель, ответов %d" % len(rows))
        return True

    def _scene_review_worker(self, session, rows):
        """Фон: ОДИН короткий запрос к модели за разбором всей сцены."""
        level = self._student_level() or "A2"
        try:
            import scene_review as review_mod
            ok, raw = self.llm.complete(
                review_mod.build_messages(rows, level),
                max_tokens=getattr(config, "SCENE_REVIEW_MAX_TOKENS", 240),
                temperature=0.0,
                timeout=getattr(config, "SCENE_REVIEW_TIMEOUT", 45))
        except Exception as exc:
            print("⚠️ Разбор сцены не удался: %s" % exc)
            self._dispatch(lambda: self._apply_scene_review(session, None, rows))
            return
        if not ok:
            print("⚠️ Разбор сцены: модель не ответила (%s)" % raw)
            self._dispatch(lambda: self._apply_scene_review(session, None, rows))
            return
        self._dispatch(lambda: self._apply_scene_review(session, raw, rows))

    def _apply_scene_review(self, session, raw, rows):
        """Главный поток: показать разбор, записать ошибки и закрыть урок."""
        try:
            import scene_review as review_mod
        except Exception as exc:
            print("⚠️ Модуль разбора недоступен: %s" % exc)
            self._close_lesson_after_credit()
            return
        data = review_mod.parse(raw, rows) if raw else {
            "ok": False, "mistakes": [], "why": "no-answer"}
        if not data.get("ok"):
            print("🔎 Разбор сцены: не показываю (%s)" % data.get("why"))
            self.add_message(self.teacher_name,
                             "🔎 Разбор сейчас не получился — покажу в "
                             "следующий раз.")
            self._close_lesson_after_credit()
            return
        mistakes = list(data.get("mistakes") or [])
        self.add_message(self.teacher_name, review_mod.review_text(data))
        print("🔎 Разбор сцены: правок %d%s"
              % (len(mistakes),
                 "".join(" | «%s» -> %s" % (m.get("said"), m.get("fix"))
                         for m in mistakes)))
        if mistakes:
            # ошибки — в базу пробелов: следующее занятие начнётся с дрилла
            try:
                profile_store.record_analysis(
                    review_mod.analysis_from(data, session.lesson_id),
                    " ".join(str(m.get("said") or "") for m in mistakes),
                    "", (self.current_user or {}).get("id"))
            except Exception as exc:
                print("⚠️ Ошибки сцены не записались: %s" % exc)
            try:
                # §110: разбор сцены перечитывает УЖЕ учтённые реплики —
                # считаем только пары, которых в итоге урока ещё нет.
                self._note_corrections(mistakes, stage="разбор сцены",
                                       whole=True)
            except Exception:
                pass
        self._close_lesson_after_credit()

    def _credit_task_by_text(self, text):
        """Вариант В: ученик ПОВТОРИЛ исправление — засчитать задание сразу.

        Проверка текстовая (вхождение/difflib), без модели, поэтому вызывается
        ДО ответа учителя: он уже знает, что задание сдано, и даёт следующее
        в той же реплике. Синонимы («скажи иначе») этот путь не ловит — для
        них вариант Б, разбор Аналитика (_task_from_analysis).
        """
        session = self.lesson.current()
        if session is None or not session.is_active or not session.has_tasks:
            return False
        try:
            matched = session.says_fix(text)
        except Exception as exc:
            print("⚠️ Проверка повтора сбилась: %s" % exc)
            return False
        if not matched:
            return False
        return self._credit_task(session, text, marked=False)

    # Служебные слова рассказа: их назовёт кто угодно, за пересказ не считаем.
    # Список УЖЕ, чем stt_context.PROTECTED: там защита от подмены слов
    # именами (door, hello, morning), а для пересказа это как раз СОДЕРЖАНИЕ
    # рассказа — именно их ученик и должен назвать.
    STORY_STOP = frozenset("""
        a an the is am are was were be been at in on of to for with from by
        and or but not no yes do does did so if then than too very as about
        i you he she it we they me him her us them my your his its our their
        this that these those there here what who where when why how which
        can could will would shall should may might must have has had
        """.split())

    # Глаголы, которых хватает для «целой фразы» на A0 (§167). Нужны, чтобы
    # отличить пересказ от перечисления слов: «Nina, phone, Mark, Monday» —
    # это ещё не фраза, а «Nina has a phone» — уже она.
    STORY_VERBS = frozenset("""
        is are am was were be have has had do does did go goes want wants like
        likes love loves live lives ask asks say says tell tells write writes
        ring rings work works learn learns help helps speak speaks meet meets
        sit sits smile smiles show shows count counts come comes see sees give
        gives let lets thank thanks need needs wait waits talk talks play plays
        eat eats drink drinks read reads open opens watch watches look looks
        put puts take takes call calls get gets make makes know knows think

        find finds sleep sleeps stay stays wake wakes brush brushes paint paints
        dry dries wash washes wear wears buy buys sell sells cook cooks
        dance dances sing sings swim swims run runs jump jumps walk walks
        drive drives ride rides fly flies carry carries bring brings
        answer answers finish finishes start starts stop stops close closes
        visit visits travel travels listen listens rest rests turn turns
        move moves hate hates try tries use uses cut cuts hold holds keep keeps
        send sends pay pays spend spends build builds break breaks choose
        chooses forget forgets remember remembers understand understands
        begin begins leave leaves arrive arrives return returns dream dreams
        cry cries laugh laughs draw draws teach teaches study studies
        feel feels hear hears notice notices promise promises invite invites
        stand stands fall falls happen happens die dies grow grows
        change changes push pushes pull pulls pick picks drop drops
        throw throws catch catches climb climbs cross crosses follow follows
        join joins share shares taste tastes smell smells order orders
        repeat repeats spell spells explain explains cannot
        """.split())

    # 🔴 §170 (13.12.2026): живой аудит 6.4 — пересказ «Nick cannot find his
    # phone.» не получил зачёта: «фраза: нет». Четыре слова и глагол в фразе
    # были, а в списке STORY_VERBS не было ни find, ни cannot. Смысл робот не
    # судит, но список «что считается глаголом» обязан быть шире: теперь он
    # дополнен, а форма слова (opens / painted / sleeping) ищется по основе.
    @classmethod
    def _verb_like(cls, word):
        """Слово похоже на глагол: сам глагол или его форма (-s/-ed/-ing)."""
        w = str(word or "").lower().strip("'")
        if not w:
            return False
        if w in cls.STORY_VERBS:
            return True
        for suffix in ("ing", "es", "ed", "s", "d"):
            if not w.endswith(suffix):
                continue
            base = w[:-len(suffix)]
            if len(base) < 3:
                continue
            if base in cls.STORY_VERBS or (base + "e") in cls.STORY_VERBS:
                return True
        return False

    @classmethod
    def _retold_in_phrase(cls, said, story_words, ru_heard=()):
        """§167: ученик сказал ФРАЗУ о рассказе, а не список слов.

        Просьба ученика 13.12.2026: «может получится больше тренировка именно
        памяти, а не способность формулировать и строить предложения». Смысл
        робот не судит (решение 03.12) — проверяем ФОРМУ: минимум 4 слова и
        глагол; хотя бы одно слово должно быть из рассказа. По-русски — от
        3 слов (русские окончания считаются по story_ru).
        """
        text = str(said or "")
        # 🔴 Кириллица считается ОТДЕЛЬНО: шаблон [A-Za-z] её не видит, и
        # русский пересказ получал «фраза: нет» при живых словах рассказа.
        cyr = re.findall(r"[а-яёА-ЯЁ]+", text)
        tokens = re.findall(r"[a-zA-Z']+", text)
        if ru_heard and len(cyr) + len(tokens) >= 3:
            return True                     # русская фраза о рассказе
        if len(tokens) < 4:
            return False
        low = [word.lower() for word in tokens]
        if not any(cls._verb_like(word) for word in low):
            return False
        return any(word in story_words for word in low)

    @classmethod
    def _story_words(cls, lines):
        """Слова рассказа, которые ученик должен назвать в пересказе."""
        out = set()
        for line in lines:
            for word in re.findall(r"[a-z']+", str(line).lower()):
                if len(word) < 3 or word in cls.STORY_STOP:
                    continue
                out.add(word)
        return out

    def _credit_story_retelling(self, text):
        """§102: урок-аудирование закрывается ПЕРЕСКАЗОМ.

        Решение ученика 01.12.2026 (вариант Б). Раньше у 1.5 было ноль
        заданий: `🏁 Все задания сданы` не наступало никогда, урок шёл
        бесконечно, ни итога, ни фото (Б1-20). Теперь задание одно —
        пересказ, и его засчитывает ПРИЛОЖЕНИЕ (без модели): берём слова
        рассказа и смотрим, сколько из них ученик назвал. Считаем НАКОПИТЕЛЬНО
        за урок: пересказ на A0 идёт двумя-тремя короткими репликами.

        Вопрос («what is the story?») не засчитываем: пересказ — не вопрос.
        """
        session = self.lesson.current()
        if session is None or not getattr(session, "is_active", False):
            return False
        if not getattr(session, "has_tasks", False):
            return False
        if getattr(session, "tasks_done", 0) > 0:
            return False                    # задание уже сдано
        payload = getattr(self, "_lesson_payload", None) or {}
        # 🔴 §153 (08.12.2026, живой урок basics/1). У урока-РАССКАЗА в
        # payload тоже есть story, и приложение начинало считать ПЕРЕСКАЗ:
        # «🎧 Пересказ: слов рассказа 1 из 14 (нужно 4)». Ученик отвечал
        # на вопрос, а его ответ судили как пересказ.
        if payload.get("quiz") and not payload.get("retell"):
            return False        # урок-рассказ: задание — ВОПРОСЫ
        # §167: у АУДИРОВАНИЯ пересказ — ПЕРВОЕ задание, вопросов пока нет.
        if getattr(self, "_story_retold", False):
            return False                    # пересказ уже зачтён — второй раз нет
        lines = [str(item) for item in (payload.get("story") or ())
                 if str(item).strip()]
        if not lines:
            return False
        said = str(text or "").strip()
        if not said:
            return False
        # Короткая реплика-вопрос («what is the story?») — не пересказ.
        # Но ДЛИННЫЙ пересказ с цитатой в конце («… how are you?») —
        # пересказ: в живом уроке ученик пересказывает диалог дословно,
        # и вопрос в кавычках не должен отменять зачёт (§103).
        if said.endswith("?") and len(re.findall(r"[A-Za-z']+", said)) <= 4:
            return False
        words = self._story_words(lines)
        heard = getattr(self, "_story_heard", None)
        if heard is None:
            heard = set()
        heard |= set(word for word in re.findall(r"[a-z']+", said.lower())
                     if word in words)
        # §104 (02.12.2026): пересказ разрешён и ПО-РУССКИ, а сравнивали мы
        # только с английскими словами рассказа — русский пересказ не мог
        # засчитаться никогда. Теперь русские слова идут через свой словарь
        # основ (story_ru) и приводятся к английским словам рассказа.
        ru_heard = story_ru.matched(said) & set(words)
        if ru_heard:
            heard |= ru_heard
            print("🔤 Пересказ по-русски: %s" % ", ".join(sorted(ru_heard)))
        self._story_heard = heard
        # 🔴 §167 (13.12.2026, просьба ученика): «может получится тренировка
        # памяти, а не способность строить предложения». Раньше зачёт давало
        # ЧИСЛО СЛОВ рассказа: «Нина, телефон, Марк, понедельник» — и всё.
        # Теперь нужна ФРАЗА: минимум 4 слова и глагол. Слова копятся за
        # урок (пересказ идёт 1-2 репликами), но фраза должна прозвучать.
        phrase_ok = self._retold_in_phrase(said, words, ru_heard)
        if phrase_ok:
            self._story_phrase_ok = True
        # 🔴 §167: порог по СЛОВАМ снижен нарочно. Раньше он был «четверть
        # слов рассказа» (для 20 слов — 5), и честная фраза «Nina is at home.
        # Her phone rings.» (4 слова рассказа) зачёта не получала: это была
        # проверка ПАМЯТИ, а не умения сказать. Теперь память проверяют
        # ВОПРОСЫ (3 штуки по деталям), а пересказ судит ФРАЗУ.
        need = 3
        print("🎧 Пересказ: слов рассказа %d из %d (нужно %d), фраза: %s"
              % (len(heard), len(words), need,
                 "да" if getattr(self, "_story_phrase_ok", False) else "нет"))
        if len(heard) < need or not getattr(self, "_story_phrase_ok", False):
            # Не по теме / одни слова без фразы: зачёт НЕ ставим, но и не
            # молчим вечно. Со второй попытки подсказываем, о чём говорить.
            self._story_tries = getattr(self, "_story_tries", 0) + 1
            print("🎧 Пересказ не зачтён: попытка %d" % self._story_tries)
            if (self._story_tries >= 2
                    and not getattr(self, "_story_hint_shown", False)):
                self._story_hint_shown = True
                self._story_retell_hint()
            return False
        # §167: флаг ставим ДО зачёта — промпт должен уже знать, что
        # пересказ позади, иначе следующие 3 задания пойдут по старому блоку
        # «расскажи рассказ» и вопросы из банка не прозвучат.
        self._story_retold = True
        ok = self._credit_task(session, said, marked=False)
        if ok:
            # §103: пересказ сдан — слушать рассказ больше незачем
            # устойчиво к заглушкам в тестах (у них метода может не быть)
            _sync = getattr(self, "_story_bar_sync", None)
            if _sync is not None:
                _sync()
            print("U0001F501 Пересказ зачтён — кнопку повтора рассказа убираю")
        else:
            self._story_retold = False
        return ok

    def _story_retell_hint(self):
        """Пересказ не по теме (второй раз): подсказать, О ЧЁМ говорить.

        Ученик может честно не понять, что от него хотят: на A0 «tell me
        this story back» звучит абстрактно. Подсказка — на русском (это
        объяснение задания, а не учебный английский), и только ОДИН раз за
        урок: дальше повторять одно и то же — то самое «по кругу», на
        которое ученик жаловался.
        """
        print("💡 Пересказ: подсказываю, о чём говорить")
        try:
            self.add_message(
                self.teacher_name,
                "💡 Перескажи СВОИМИ словами: кто пришёл, куда, что сказали. "
                "Достаточно 3–4 простых фраз — по-русски тоже можно.")
        except Exception:
            pass
        self._say("Who is at the door? What do they say to each other?")

    def _credit_task(self, session, text="", marked=False):
        """Засчитать задание: полоса, промпт, а последнее — закрыть урок."""
        # §87.5 (18.11.2026): «с подсказкой» — про ЭТОТ зачёт, а не про все прошлые.
        # Раньше печаталось по КУМУЛЯТИВНОМУ tasks_marked, и 6/9…9/9 в логе
        # выглядели «с подсказкой», хотя сданы верно (живой урок city/4.2).
        marked_before = getattr(session, "tasks_marked", 0)
        # §141: запомнить, какой ВОПРОС ИЗ ФАЙЛА получил зачёт (см. ниже)
        self._note_ask_answered(session)
        try:
            session.credit_task(text, marked=marked)
        except Exception as exc:
            print("⚠️ Зачёт задания не получился: %s" % exc)
            return False
        self._asked_repeat = ""        # новое задание — новая просьба
        marked_now = getattr(session, "tasks_marked", 0) > marked_before
        print("✅ Задание засчитано: %d/%d%s (реплика: %.60r)"
              % (session.tasks_done, session.tasks_total,
                 " с подсказкой" if marked_now else "",
                 text or ""))
        self._sync_lesson_prompt(just_credited=True)
        try:
            self.lesson_bar.set_progress(session.progress_text())
        except Exception:
            pass
        if session.all_tasks_done:
            self._close_lesson_after_credit()
        # §161 (12.12.2026): «когда я правильно отвечаю, пусть робот
        # улыбается иногда». Улыбку показываем ПОСЛЕ похвалы (в
        # _finish_speech), иначе её сразу сменит «говорящее» лицо.
        try:
            chance = float(getattr(config, "PRAISE_SMILE_CHANCE", 0.5))
        except (TypeError, ValueError):
            chance = 0.5
        draw = getattr(self, "_rand", None)
        if chance > 0 and draw is not None and draw() < chance:
            self._smile_after_speech = True
        return True

    def _answer_fits_material(self, session, question, text):
        """§160: ответ называет то же, что и ГОТОВЫЙ ответ урока.

        Нужен там, где модель-судья ошибается на верном ответе
        («the book is in a bag» на «What is in the bag?»).
        Сравнение — в lesson_material.answer_matches (чистая функция).
        """
        try:
            lid = str(getattr(session, "lesson_id", "") or "")
            if not lid or not str(question or "").strip():
                return False
            return bool(lesson_material.answer_matches(
                lid, question, text))
        except Exception as exc:                   # noqa: BLE001
            print("⚠️ Сверка с файлом не сработала: %s" % exc)
            return False

    def _retell_pending(self):
        """§167: аудирование — пересказ ещё НЕ зачтён (вопросы рано)."""
        payload = getattr(self, "_lesson_payload", None) or {}
        return bool(payload.get("retell")) and not payload.get("retold")

    def _quiz_reask_state(self, session, question):
        """§160: новых вопросов нет — что делать с ОТКРЫТЫМ вопросом.

        "new"   — задать его ещё раз (первый повтор);
        "asked" — уже повторяли: урок надо закрывать, а не ждать;
        "na"    — не урок-рассказ или есть ещё НЕзаданные вопросы.
        """
        question = str(question or "").strip()
        if not question:
            return "na"
        # §160: в вопросе может сидеть похвала («That's right! What fruit
        # does Mark have?») — на повтор ученик должен услышать ВОПРОС.
        try:
            import praise as praise_mod
            _head, _tail = praise_mod.split_leading(question)
            if _head and _tail.strip():
                question = _tail.strip()
        except Exception:
            pass
        try:
            mat = self._material_of(getattr(session, "lesson_id", "")) or {}
        except Exception:
            return "na"
        if not mat.get("quiz"):
            return "na"                        # обычный урок — не наш случай
        if self._retell_pending():
            return "na"                    # §167: сначала пересказ
        total = len([q for q in (mat.get("ask") or ()) if str(q).strip()])
        if total and self._scene_asked_count(session) < total:
            return "na"                        # есть НЕзаданные — их даст модель
        # Список повторов — свой на КАЖДЫЙ урок: иначе вопрос из прошлого
        # занятия закрыл бы задание в новом.
        lid = str(getattr(session, "lesson_id", "") or "")
        if getattr(self, "_quiz_reasked_lid", "") != lid:
            self._quiz_reasked = set()
            self._quiz_reasked_lid = lid
        done = self._quiz_reasked
        key = question.lower().strip()
        if key in done:
            return "asked"
        done.add(key)
        print("🔁 §160: банк кончился, вопрос открыт — спрашиваю снова: %r"
              % question)
        line = '🔁 One more try, please: "%s"' % question
        mark = self.add_message(self.teacher_name, line)
        # 🔴 §179: теперь ждём ответ ИМЕННО на этот вопрос. Без этого снимок
        # «на какой вопрос отвечал ученик» (`_last_question` до ухода в
        # модель) оставался от ПРОШЛОГО вопроса — и зачёт за верный ответ
        # уходил не тому вопросу.
        try:
            self.chat._last_question = question
        except Exception:                        # noqa: BLE001
            pass
        self._say_after_current(question, mark=mark)
        return "new"



    def _quiz_open_questions(self, session):
        """§160: вопросы урока, за которые ещё НЕ было зачёта."""
        try:
            mat = self._material_of(getattr(session, "lesson_id", "")) or {}
        except Exception:
            return []
        ask = [str(q) for q in (mat.get("ask") or ()) if str(q).strip()]
        if not ask:
            return []
        credited = set(getattr(self, "_ask_credited", None) or ())
        out = []
        for item in ask:
            try:
                import scene_material
                norm = scene_material.norm_question(item)
            except Exception:
                norm = item.lower().strip()
            if norm not in credited:
                out.append(item)
        return out

    def _quiz_answer_pending(self, session, question):
        """§172/§179: этот вопрос прозвучал ТОЛЬКО ЧТО и ждёт ответа?

        §172 (14.12.2026, живой урок): учитель сказал «Right! Where is the
        shop?» — задал ПОСЛЕДНИЙ вопрос банка, — а `_quiz_close_if_exhausted`
        уже считал «банк кончился, задание открыто» и добавлял вторым пузырём
        «🔁 One more try, please: "Where is the shop?"». Ученик ещё не успел
        ответить, а бот уже просил повторить.

        🔴 §179 (16.12.2026, живой урок 3.3 «Nice to meet you»): ученик
        ответил МИМО второго вопроса, потом верно на 3-й, 4-й и 5-й —
        «Задание засчитано: 4/5», учитель сказал «Well done.» и всё: ни
        вопроса, ни итога — урок стоял. Открытым остался вопрос №2, а снимок
        «на какой вопрос отвечал ученик» (`_question_being_answered`) —
        вопрос №5. Старая проверка «вопросы не совпали» решала, что вопрос
        №2 прозвучал только что, и ждала ответа вечно.

        Теперь смотрим, какой вопрос задала ПОСЛЕДНЯЯ реплика учителя
        (`chat._last_question`): это он — ждём ответ; реплика без вопроса
        («Well done.») — можно переспрашивать (§160).
        """
        try:
            import scene_material
        except Exception:                       # noqa: BLE001
            return False
        asked = str(question or "").strip()
        if not asked:
            return False
        chat = getattr(self, "chat", None)
        latest = str(getattr(chat, "_last_question", "") or "").strip()
        try:
            if chat is not None and hasattr(chat, "_last_question"):
                if not latest:
                    return False        # последняя реплика — без вопроса
                return (scene_material.norm_question(latest)
                        == scene_material.norm_question(asked))
        except Exception:                       # noqa: BLE001
            return False
        # Заглушки в тестах (§172): чата нет — прежний способ, по снимку.
        answered = str(getattr(self, "_question_being_answered",
                               "") or "").strip()
        if not answered:
            return False
        try:
            return (scene_material.norm_question(answered)
                    != scene_material.norm_question(asked))
        except Exception:                       # noqa: BLE001
            return False

    def _quiz_close_if_exhausted(self):
        """§160: спросить больше нечего — урок ЗАКРЫВАЕМ, а не ждём.

        Возвращает True, если что-то сделали (вопрос задан повторно или
        урок закрыт).
        """
        session = self.lesson.current()
        if session is None or not getattr(session, "is_active", False):
            return False
        if not getattr(session, "has_tasks", False):
            return False
        if getattr(session, "all_tasks_done", False):
            return False
        try:
            mat = self._material_of(getattr(session, "lesson_id", "")) or {}
        except Exception:
            return False
        if not mat.get("quiz"):
            return False                   # обычный урок — не наш случай
        if self._retell_pending():
            return False                   # §167: сначала пересказ
        total = len([q for q in (mat.get("ask") or ()) if str(q).strip()])
        if not total or self._scene_asked_count(session) < total:
            return False                   # вопросы ещё есть — рано
        open_questions = self._quiz_open_questions(session)
        if not open_questions:
            return False                   # всё зачтено — закроет зачёт
        question = open_questions[0]
        # 🔴 §172 (14.12.2026): вопрос только что задан — ЖДЁМ ответ.
        # Иначе бот добавлял второй пузырь «One more try, please: "…"» на
        # вопрос, который сам же и задал секунду назад.
        if self._quiz_answer_pending(session, question):
            return False
        if self._quiz_reask_state(session, question) == "new":
            return True                    # задали ещё раз, ждём ответ
        # Вопрос уже повторяли (или повторять нечего) — закрываем честно:
        # остаток заданий идёт в итог С ПОМЕТКОЙ, как при пределе попыток.
        print("🏁 §160: вопросы банка кончились — добираю остаток "
              "и закрываю урок")
        self._reply_in_flight = True
        self._credit_rest_tasks(session)
        if session.is_active:
            self.lesson.finish()
        else:
            self.lesson.credit_finished()
        return True


    def _close_lesson_after_credit(self):
        """Урок закрылся зачётом задания: итог — ПОСЛЕ речи учителя (§32)."""
        if getattr(self, "_speech_busy", False):
            # преподаватель ещё говорит: итог ждёт конца озвучки
            self._reply_in_flight = True
        print("🏁 Все задания сданы — закрываю урок (ждём речь: %s)"
              % bool(getattr(self, "_speech_busy", False)))
        # Урок закрыт: до показа фото-задания новые реплики в модель не идут.
        # Иначе бот успевал задать вопрос уже ПОСЛЕ конца урока и тут же
        # выгружал фото (живой баг 05.11.2026).
        self._lesson_closing = True
        self.lesson.credit_finished()

    def _credit_rest_tasks(self, session):
        """Урок закрывается по пределу реплик: остаток заданий — с пометкой.

        Решение ученика 26.10.2026 (вариант Б): иначе итог говорил «Заданий:
        2 из 3», а урок всё равно засчитывался — цифры не сходились.
        """
        if session is None or not getattr(session, "has_tasks", False):
            return 0
        if getattr(session, "all_tasks_done", False):
            return 0
        try:
            added = session.credit_rest(marked=True)
        except Exception as exc:
            print("⚠️ Остаток заданий не засчитан: %s" % exc)
            return 0
        if added:
            print("ℹ️ Предел реплик: заданий добрано с подсказкой — %d" % added)
        return added


    def _ask_repeat_if_needed(self):
        """Попросить ВЕРНЫЙ ПОВТОР самим приложением (живой баг 05.11.2026).

        Почему не модель: в фазе «ждём повтор» промпт прямо запрещает ей
        что-либо спрашивать («just wait for the repeat»). Модель честно
        молчит, а приложение ждёт повтор — которого никто не попросил.
        На живом уроке 2.3 это дало тупик: ученик ответил, бот похвалил
        и замолчал, задание 3/3 осталось несданным, урок встал.

        Фразу-образец держит КОД (она уже лежит в session.repeat_expected),
        поэтому просьба звучит всегда и всегда с правильным текстом.
        """
        session = self.lesson.current()
        if session is None or not getattr(session, "is_active", False):
            return False
        if str(getattr(session, "task_phase", "") or "") != lesson_mod.TASK_FIX:
            return False
        want = [str(w).strip() for w in
                (getattr(session, "repeat_expected", None) or []) if str(w).strip()]
        if not want:
            return False
        # §76: одно слово повторять не просим НИКОГДА — для слов есть
        # отдельное занятие «Слова». Если фразу собрать не удалось, просто
        # не просим: попытки идут, урок закроется сам.
        if all(lesson_mod._words_count(item) < lesson_mod.MIN_PHRASE_WORDS
               for item in want):
            print("⏭️ Правка короче фразы — повтор не прошу: %r" % (want,))
            return False
        key = "|".join(want)
        if key == getattr(self, "_asked_repeat", ""):
            return False
        self._asked_repeat = key
        phrase = want[0]
        # §76: раньше здесь стояла ОДНА зашитая реакция на любую ошибку, и
        # ученик слышал её каждый раз («зачем-то каждый раз says почти-почти»).
        # Реакцию по смыслу даёт модель, а код только просит повторить фразу
        # и всегда показывает, какую именно.
        text = ('✏️ Say it once more, please: "%s".' % phrase)
        mark = self.add_message(self.teacher_name, text)
        self._say_after_current("Now say it once more, please. " + phrase,
                                mark=mark)
        return True

    def _form_silent(self, session):
        """Идёт ли часть «вопросы по сцене» (§90, вариант Б).

        Там форма не правится: задание сдаётся за ответ ПО СМЫСЛУ вопроса,
        ошибки уходят в базу и в разбор в конце урока. Когда вопросы
        кончились (дальше фразы) — правило снимается, правка работает как
        раньше.
        """
        if not getattr(config, "LESSON_ASK_PHASE_SILENT", True):
            return False
        try:
            if self._material_ask_left(session) > 0:
                return True
        except Exception as exc:
            print("⚠️ Часть урока не определилась: %s" % exc)
            return False
        # 🔴 01.12.2026 (живой урок 1.1): счётчик «сколько вопросов осталось»
        # уходит на один вперёд — зачёт за ПРЕДЫДУЩИЙ ответ ставится уже
        # после того, как прозвучал следующий вопрос. Из-за этого верный
        # ответ «anna said hello» терял защиту §90: «said -> say» красили
        # красным и задание уходило в «ждём повтор». Поэтому смотрим ещё и
        # ФАЗУ: пока идёт часть «вопросы по сцене», форма не правится.
        try:
            # §144: в фазе ЖИВОГО РАЗГОВОРА форму тоже не правим — цель
            # разговора говорить, ошибки уходят в базу и в разбор в конце.
            if str(getattr(session, "task_phase", "") or "") == lesson_mod.TASK_TALK:
                return True
            ask = (self._material_of(session.lesson_id) or {}).get("ask") or []
            done = int(getattr(session, "tasks_done", 0) or 0)
            if (str(getattr(session, "task_phase", "") or "")
                    == lesson_mod.TASK_ASK and done < len(ask)):
                return True
        except Exception as exc:
            print("⚠️ Фаза урока не определилась: %s" % exc)
        return False

    def _task_from_analysis(self, result):
        """Вариант Б: разбор Аналитика решает, сдано ли задание (§36).

        Второго вызова модели НЕТ: те же поля, что и раньше, плюс
        answer_state. Нужен там, где сравнение текстом бессильно: ученик
        сказал ту же мысль ДРУГИМИ словами («I am going to» вместо «I will»).
        """
        session = self.lesson.current()
        if session is None or not session.is_active or not session.has_tasks:
            return False
        if not result or not result.get("ok"):
            return False
        text = getattr(self, "_last_student_text", "")
        if session.already_credited(text):
            return False          # этот же ответ уже засчитан по тексту (В)
        # 🔴 §141 (06.12.2026): в части «вопросы по сцене» засчитываем ТОЛЬКО
        # ответы на вопросы ИЗ ФАЙЛА. Ответ на вопрос, который модель
        # придумала (или взяла из сцены), — разговор, а не задание: иначе он
        # съедает место настоящего вопроса и урок уходит на фразы раньше.
        phase = str(getattr(session, "task_phase", "") or "")
        # §144 (06.12.2026): фаза ЖИВОГО РАЗГОВОРА. Вопросов из файла больше
        # нет — засчитываем ту реплику, которая вообще похожа на ответ:
        # ученик говорит своими словами, и это и есть тренировка.
        if phase == lesson_mod.TASK_TALK:
            if lesson_mod.answer_or_confirmed(text, result.get("question_ok")):
                return self._credit_task(session, text, marked=False)
            if session.note_task_attempt() >= lesson_mod.MAX_TASK_ATTEMPTS:
                return self._credit_task(session, text, marked=True)
            return False
        # 🔴 §146.1 (06.12.2026): урок-РАССКАЗ. Вопрос по тексту проверяет
        # ПОНИМАНИЕ, а не форму. Живой прогон: Аналитик нашёл «ошибку» в верном
        # ответе «Her name is Anna.» и задание ушло в «ждём повтор» — урок
        # повторял один и тот же вопрос 57 ходов подряд. Зачёт сразу.
        mat_now = {}
        try:
            mat_now = self._material_of(session.lesson_id) or {}
        except Exception:
            mat_now = {}          # §153: заглушки в тестах метода не имеют
        if phase == lesson_mod.TASK_ASK and mat_now.get("quiz"):
            # 🔴 §156 (09.12.2026, живой лог basics/0.1): ученик ответил
            # «Ben is from Russia too» на вопрос «Where is Ben's friend from?»
            # — и задание засчиталось, хотя Аналитик прямо сказал «НЕТ».
            # Форму в уроке-рассказе по-прежнему не судим (понимание важнее),
            # но ответ НЕ НА ВОПРОС зачёта не даёт. От застревания спасают
            # MAX_TASK_ATTEMPTS и §153 (повтор вопроса не выпускается).
            # §182 (17.12.2026): «я не знаю» — НЕ ответ. Живой урок 3.5:
            # ученик ответил «я не знаю» на вопрос о рассказе, приложение
            # засчитало это как верный ответ (4/6), а учитель похвалил.
            # Задание закрываем С ПОМЕТКОЙ (как за предел попыток): урок не
            # должен встать, а ответ ученика учителю скажет сам (блок §182).
            if lesson_mod.says_dont_know(text):
                print("🤷 §182: «не знаю» — не ответ, засчитываю с пометкой")
                return self._credit_task(session, text, marked=True)
            qok = result.get("question_ok")
            # 🔴 §160 (12.12.2026, живой урок 1.2): «the book is in a bag»
            # на вопрос «What is in the bag?» — ВЕРНО по смыслу, но
            # модель-судья сказала «нет». Готовый ответ есть в файле,
            # поэтому смотрим второй раз по нему: слово в слово не
            # требуем, но предметы должны сойтись.
            if qok is False:
                asked_now = str(getattr(self, "_question_being_answered", "")
                                or result.get("question") or "")
                if self._answer_fits_material(session, asked_now, text):
                    print("\U0001F527 §160: модель сказала «не на вопрос», а"
                          " с файлом ответ сходится — зачитываю")
                    qok = True
            if qok is not False and lesson_mod.answer_or_confirmed(text, qok):
                return self._credit_task(session, text, marked=False)
            # §160: банк вопросов кончился, а задание открыто — урок встал
            # бы навсегда (спрашивать нечего). Даём ОДНУ повторную попытку
            # на этот же вопрос, а если и она мимо — закрываем честно.
            open_q = str(getattr(self, "_question_being_answered", "")
                         or result.get("question") or "")
            reask = self._quiz_reask_state(session, open_q)
            if reask == "new":
                self._reask_done_this_turn = True
                return False
            if reask == "asked":
                # Вопрос уже повторяли, ответ снова мимо: держать урок
                # открытым нельзя — закрываем с пометкой (как при
                # пределе попыток), иначе ученику нечего отвечать.
                print("👉 §160: вопрос повторяли, ответ мимо — "
                      "засчитываю с пометкой")
                return self._credit_task(session, text, marked=True)
            if session.note_task_attempt() >= lesson_mod.MAX_TASK_ATTEMPTS:
                print("👉 Ответ не на вопрос, попытки кончились — засчитываю "
                      "с пометкой")
                return self._credit_task(session, text, marked=True)
            return False
        answered_q = str(getattr(self, "_question_being_answered", "") or "")
        if (phase == lesson_mod.TASK_ASK and answered_q
                and not self._question_is_material(session, answered_q)):
            print("⏭️ Вопрос не из урока (%r) — зачёт не ставлю" % answered_q)
            return False
        state = str(result.get("answer_state") or "").strip().lower()
        errors = result.get("errors") or []
        # §85 (16.11.2026): УТОЧНЯЮЩИЙ ВОПРОС — НЕ ОТВЕТ (то же правило, что
        # §81 для сцен). Живой урок city/4.1: ученик спросил «your question is
        # strange», приложение записало это как попытку ответить и стало ждать
        # повтор. Попытку НЕ тратим и повтора не просим: вопрос задан, на него
        # надо ответить, а задание остаётся открытым.
        if str(result.get("move_type") or "").strip().upper() == "Q":
            print("❓ Уточняющий вопрос ученика — попытку не считаю: %r"
                  % (text or ""))
            return False
        # §36/§55: замер 31.10.2026 (живой урок 2.1): ученик повторил фразу
        # ВЕРНО, модель похвалила («you repeated it perfectly»), а задание
        # осталось открытым — Аналитик вернул needs_fix из-за заглавной буквы.
        # Ученик ждал итог, которого не будет. Правило: разбор НЕ нашёл
        # ошибок → задание сдано, каким бы ни был answer_state (кроме
        # unclear: «не понял, ответ ли это»).
        # §76: реплика должна быть похожа на ОТВЕТ по заданию. Иначе урок
        # засчитывает задание за «bye» / «bolger» / одно слово (живой урок
        # city/3.3, 11.11.2026). Мусор попытку всё равно считает — иначе
        # урок висел бы вечно.
        # §93 (24.11.2026): короткий ответ («hello», «red», «seven») — тоже
        # ответ, если Аналитик подтвердил, что он по ВОПРОСУ. Разбор — в
        # lesson.answer_or_confirmed.
        answer_like = lesson_mod.answer_or_confirmed(
            text, result.get("question_ok"))
        if not answer_like:
            print("⏭️ Не ответ по заданию (%r) — зачёт не ставлю" % (text or ""))
            if session.note_task_attempt() >= lesson_mod.MAX_TASK_ATTEMPTS:
                return self._credit_task(session, text, marked=True)
            return False
        # §89 (19.11.2026): ОТВЕТ НЕ НА ВОПРОС — НЕ ЗАЧЁТ. Решение ученика
        # 18.11.2026: «задание без проверки смысла — бессмысленное задание».
        # Живой урок city/4.3: на вопрос «Which phone did Ann take?» ученик
        # сказал «the small phone has a bad battery» — и задание 1/9 было
        # засчитано (в chat-уроке правка идёт молча и задание сдаётся сразу).
        if result.get("question_ok") is False:
            return self._off_topic_miss(session, text,
                                        str(result.get("question") or ""))
        # §90 (21.11.2026, решение ученика — вариант Б): в части «вопросы по
        # сцене» ФОРМА не правится. Ответил по вопросу — задание сдано, даже
        # если в форме есть ошибки. Ошибки не теряются: их пишет _record и
        # показывает разбор в конце урока. Причина: проверка находила ошибки
        # на ВЕРНЫХ фразах (замер: 7 ложных на 15), и ученик слышал «скажи
        # ещё раз» за правильный ответ.
        # getattr: у заглушек в тестах этого метода нет (§85), живое приложение
        # его всегда имеет.
        form_silent = getattr(self, "_form_silent", None)
        silent = bool(form_silent(session)) if form_silent is not None else False
        # §97.1 (30.11.2026): если Аналитик ПОДТВЕРДИЛ «ответ по вопросу»,
        # состояние unclear его не отменяет. Живой урок 1.4: на «When does
        # Anna see Tom again?» ученик сказал «tomorrow», §89 — «да», а в логе
        # «состояние=unclear -> ждём повтор». Один разбор себе противоречил.
        # Шум («ok», «hmm») сюда не попадает: §93 его не пускает заранее.
        confirmed = result.get("question_ok") is True
        if confirmed and state == lesson_mod.ANSWER_UNCLEAR:
            print("✅ §97.1: unclear, но вопрос подтвердил ответ — засчитываю")
        if (state != lesson_mod.ANSWER_UNCLEAR or confirmed) and silent:
            wrong = [str(i.get("wrong")) for i in errors
                     if isinstance(i, dict) and i.get("wrong")]
            fix = [str(i.get("correct")) for i in errors
                   if isinstance(i, dict) and i.get("correct")]
            print("🔇 Форма не правится (вопросы по сцене): %s -> %s "
                  "(задание сдано)"
                  % (", ".join(wrong) or "-", ", ".join(fix) or "-"))
            # §90.1 (21.11.2026): молча прощать НЕЛЬЗЯ, если промах по СЛОВУ.
            # «poor» вместо «bad» — это нехватка слова, а не форма. Задание
            # всё равно сдано (вариант Б), но ученик увидит, чего не хватило,
            # и слово уйдёт в словарь (mark_word_misses в контроллере).
            missed = lesson_mod.word_misses(errors, getattr(
                self, "_lesson_payload", None))
            if missed:
                print("🔤 Промах по СЛОВУ: %s"
                      % ", ".join("%s -> %s" % (m["wrong"], m["correct"])
                                  for m in missed))
            return self._credit_task(session, text, marked=False)
        no_errors = (not errors
                     and (state != lesson_mod.ANSWER_UNCLEAR or confirmed))
        try:
            target_ok = session.target_repeated(text)
        except Exception as exc:
            print("⚠️ Проверка целевой правки сбилась: %s" % exc)
            target_ok = False
        credited = state == lesson_mod.ANSWER_REPEAT_OK or no_errors or target_ok
        print("🎯 Задание %d/%d: фаза=%s состояние=%s ошибок=%d -> %s"
              % (session.task_index, session.tasks_total, session.task_phase,
                 state or "-", len(errors),
                 ("зачёт" + (" (целевая правка повторилась)" if (target_ok
                              and not no_errors) else ""))
                 if credited else "ждём повтор"))
        if session.task_phase in (lesson_mod.TASK_FIX, lesson_mod.TASK_DRILL):
            # §62: зачёт даёт ЦЕЛЕВАЯ правка. Посторонняя ошибка в той же
            # реплике (артикль, порядок слов) верный повтор не отменяет:
            # живой урок 2.3 (07.11.2026) — дрилл на «advise me», ученик сказал
            # правку, но задание ушло в «ждём повтор» из-за артикля в другом
            # месте, и одно и то же пришлось повторять три раза.
            if credited:
                return self._credit_task(session, text, marked=False)
            if session.note_task_attempt() >= lesson_mod.MAX_TASK_ATTEMPTS:
                # ученик так и не повторил верно: засчитываем С ПОМЕТКОЙ,
                # иначе урок висел бы вечно (решение ученика 26.10.2026)
                return self._credit_task(session, text, marked=True)
            return False
        # фаза «первый ответ»: либо задание сдано, либо просим повторить
        if state == lesson_mod.ANSWER_CORRECT or no_errors:
            return self._credit_task(session, text, marked=False)
        corrections = [item.get("correct") for item in errors
                       if isinstance(item, dict)]
        if state == lesson_mod.ANSWER_NEEDS_FIX or corrections:
            wrongs = [item.get("wrong") for item in errors
                      if isinstance(item, dict)]
            # §77 (12.11.2026): в chat-уроке по ходу НЕ правим. Цель такого
            # урока — говорить без остановок, поэтому ошибка уходит в базу и
            # в разбор в конце, а задание всё равно сдано: смысл ответа верный
            # (ошибки — форма, а не смысл). marked=False: это НЕ зачёт «с
            # пометкой», ученик ответил по делу.
            if not lesson_mod.corrects_on_the_fly(
                    getattr(session, "lesson_type", "")):
                print("🔇 Правка молча (%s): %s -> %s (задание сдано)"
                      % (getattr(session, "lesson_type", "?"),
                         ", ".join(str(w) for w in wrongs if w) or "-",
                         ", ".join(str(c) for c in corrections if c) or "-"))
                return self._credit_task(session, text, marked=False)
            # §76: передаём САМУ реплику — из неё соберётся фраза для
            # повтора («i don't sell anything» -> «i don't buy anything»),
            # а не одно слово.
            session.expect_repeat(corrections, wrongs=wrongs, said=text)
            self._sync_lesson_prompt()   # «ждём верный повтор этой фразы»
            # первую ошибку попыткой НЕ считаем: попытки — это неудачные
            # ПОВТОРЫ (иначе 3 ошибки подряд «съедали» задание сразу)
            return False
        # Ответ НЕ ПО ЗАДАНИЮ (болтовня, «hello», разбор не удался — unclear):
        # попытка всё равно считается. Без этого задание висело до самого
        # предела реплик, и урок закрывался с «Заданий: 2 из 3» (§41).
        if session.note_task_attempt() >= lesson_mod.MAX_TASK_ATTEMPTS:
            return self._credit_task(session, text, marked=True)
        return False

    def _off_topic_miss(self, session, text, question=""):
        """§89: ученик ответил не на заданный вопрос — задание НЕ сдано.

        Переспрашивает УЧИТЕЛЬ: блок NOT AN ANSWER стоит в его промпте, и вопрос
        звучит в ТОЙ ЖЕ реплике (§87 — не два пузыря на одну ошибку). Поэтому
        приложение второй пузырь не добавляет; страховка есть со ВТОРОГО
        промаха: модель не всегда слушается блока, а вопрос ученик должен
        услышать точно.

        Предел попыток обязателен: без него урок встанет навсегда.
        """
        tries = session.note_task_attempt()
        print("🚫 Ответ не на вопрос (%r): %r — попытка %d/%d"
              % (question or "-", text or "", tries,
                 lesson_mod.MAX_TASK_ATTEMPTS))
        if tries >= lesson_mod.MAX_TASK_ATTEMPTS:
            print("👉 Предел попыток: засчитываю с пометкой, чтобы урок не встал")
            return self._credit_task(session, text, marked=True)
        if tries >= 2 and question:
            text_out = '🎯 My question: "%s"' % question
            try:
                self.add_message(self.teacher_name, text_out)
                self._say_after_current(question)
            except Exception as exc:
                print("⚠️ Вопрос показать не удалось: %s" % exc)
        return False

    # ---------- экзамен ----------
    def _sync_exam_asked(self):
        """Сказать модели, какой вопрос экзамена идёт по счёту.

        Без этого она не знает, сколько уже спросила, и закрывает экзамен
        раньше времени (живой прогон 25.10.2026: закрыла на 8-м ответе
        из 10). Считаем по репликам сессии: затравка = вопрос 1.
        """
        try:
            chat = getattr(self, "chat", None)
            if chat is None:
                return              # чат ещё не создан (старт приложения)
            exam = getattr(self, "_exam", None)
            if exam is None:
                chat.set_exam_asked(None)
                return
            session = self.lesson.current()
            replies = int(getattr(session, "replies", 0) or 0)
            asked = min(exam_mod.QUESTIONS, replies + 1)
            chat.set_exam_asked(asked)
        except Exception as exc:
            print("Счёт вопросов экзамена сбился: %s" % exc)

    # ---------- экзамен ----------
    def _exam_session(self):
        """Текущая сессия экзамена (None — занятие не экзамен)."""
        exam = getattr(self, "_exam", None)
        if exam is None:
            return None
        if not self.lesson.is_active and not exam.aborted:
            return None
        return exam

    def _exam_score_answer(self, result=None):
        """Оценить отложенный ответ экзамена (после разбора Аналитика)."""
        exam = self._exam_session()
        if exam is None or not exam.is_active:
            return None
        pending = getattr(self, "_exam_pending", None) or []
        if not pending:
            return None
        text = pending.pop(0)
        # Ошибки знает только Аналитик. Если разбор не удался (дважды — он
        # повторяется в контроллере), ошибки НЕИЗВЕСТНЫ: передаём None, и
        # exam даёт не больше 1 балла. Раньше сбой разбора дарил 2 балла
        # (решение ученика 25.10.2026).
        errors = None
        if result and result.get("ok"):
            errors = len(result.get("errors") or [])
        step = exam.answer(text, errors=errors, used_hint=False)
        try:
            self.lesson_bar.set_progress(exam.progress_text)
        except Exception:
            pass
        return step

    # =====================================================
    # Фон-градиент и раскладка
    # =====================================================
    def _on_base_resize(self, _event=None):
        """При изменении окна перерисовываем фон (с небольшой задержкой)."""
        if self._bg_job is not None:
            try:
                self.window.after_cancel(self._bg_job)
            except Exception:
                pass
        self._bg_job = self.window.after(REDRAW_DELAY_MS, self._redraw)

    def _redraw(self):
        self._bg_job = None
        w = self.base.winfo_width()
        h = self.base.winfo_height()
        if w < 50 or h < 50:
            return
        try:
            gradient.draw_vertical(self.base, w, h,
                                   self.palette["grad_top"], self.palette["grad_bottom"])
        except Exception as exc:
            print(f"⚠️ Не удалось нарисовать фон: {exc}")
        self._layout(w, h)

    def _layout(self, w=None, h=None):
        """Расставляет карточки: слева чат, справа активная панель (если открыта)."""
        w = w or self.base.winfo_width()
        h = h or self.base.winfo_height()
        if w < 50 or h < 50:
            return

        pad, gap = theme.PAGE_PAD, theme.GAP
        inner_h = max(260, h - 2 * pad)
        right_w = (PANEL_WIDTH + gap) if self.panel_visible else 0
        left_w = max(320, w - 2 * pad - right_w)

        # customtkinter запрещает передавать width/height в place(),
        # поэтому размеры задаём относительными долями (это он разрешает).
        self.left_frame.place(x=pad, y=pad,
                              relwidth=left_w / float(w), relheight=inner_h / float(h))
        if self.panel_visible:
            panel = self.users_panel if self.active_panel == "users" else self.right_panel
            panel.place(x=w - pad - PANEL_WIDTH, y=pad,
                        relwidth=PANEL_WIDTH / float(w),
                        relheight=inner_h / float(h))

        self._update_hero(max(160, left_w - 2 * theme.CARD_PAD))

        # Углы карточек на градиенте: CTk закрашивает скруглённый угол
        # фоном родителя (canvas → grad_top), а не самим градиентом, и в
        # углах проступали тёмные квадраты. Подставляем настоящий цвет
        # градиента на верхнем и нижнем краю карточки.
        corners = self._card_corners(h, pad, pad + inner_h)
        for card in (self.left_frame, self.right_panel, self.users_panel):
            try:
                card.configure(background_corner_colors=corners)
            except Exception:
                pass

    def _card_corners(self, height, top_y, bottom_y):
        """Цвета градиента для углов карточки: (TL, TR, BR, BL).

        Градиент вертикальный, поэтому верхние углы берут цвет на верхнем
        краю карточки, нижние — на нижнем (низ заметнее: там градиент уже
        уходит в фиолетовый).
        """
        p = self.palette
        span = max(1, int(height) - 1)

        def color(y):
            t = max(0.0, min(1.0, float(y) / span))
            return gradient.lerp_hex(p["grad_top"], p["grad_bottom"], t)

        top, bottom = color(top_y), color(bottom_y)
        return (top, top, bottom, bottom)

    def _update_hero(self, width=None):
        """Собирает шапку картинкой: градиент + тексты + пилюля статуса.

        Пересобираем только при смене ширины, темы или текста статуса —
        иначе картинка генерировалась бы каждые 3 секунды (опрос сервера).
        """
        if width is None:
            width = self.hero.winfo_width()
        width = int(width)
        if width < 50:
            return
        subtitle = self._hero_subtitle()
        key = (width, self.current_theme, self._status_text,
               self._status_color, subtitle)
        if self._hero_cache[0] == key:
            return

        p = self.palette
        try:
            img = gradient.hero_full(
                (width, HERO_HEIGHT), p,
                emoji=TITLE_EMOJI, title=TITLE_TEXT, subtitle=subtitle,
                badge=self._status_text,
                badge_text_color=p.get(self._status_color, p["ok"]),
                badge_bg=p.get(self._status_color + "_soft", p["muted_soft"]),
                fonts=self._hero_fonts,
                title_pos=TITLE_POS, subtitle_pos=SUBTITLE_POS,
                badge_margin=BADGE_MARGIN, radius=theme.R["card"],
            )
            cimg = ctk.CTkImage(light_image=img, dark_image=img,
                                size=(width, HERO_HEIGHT))
        except Exception as exc:
            print(f"⚠️ Не удалось собрать шапку: {exc}")
            return

        self._hero_cache = (key, cimg)          # держим ссылку, иначе картинка пропадёт
        try:
            self.hero_bg.configure(image=cimg)
        except Exception as exc:
            print(f"⚠️ Шапка не обновилась: {exc}")

    # =====================================================
    # Мостик «фон → главный поток»
    # =====================================================
    def _dispatch(self, fn):
        """Выполнить fn в главном потоке Tk (виджеты из чужих потоков трогать нельзя)."""
        self.dispatcher.dispatch(fn)

    # =====================================================
    # Обратная связь от контроллеров
    # =====================================================
    def add_message(self, sender, text, picture=None, spans=None):
        """Показать реплику; возвращает метку (для Джейн — можно обновить).

        picture — путь к фото: реплика показывается с картинкой
        (задание «опиши фото», §18).
        spans — [(начало, конец, "err"/"ok")] в тексте реплики (§43).
        """
        # spans — раскраска текста (§43): ошибки красным, исправления зелёным
        mark = self.chat_view.add_message(sender, text, picture=picture,
                                          spans=spans)
        # запоминаем метку последней реплики ПРЕПОДАВАТЕЛЯ: к ней привяжем
        # кнопку «прослушать повторно», когда озвучка закончится. Метку
        # возвращает только преподавательская реплика (для «Вы» — None),
        # поэтому сравнивать имя не нужно: оно теперь настраивается.
        if mark:
            self._jane_mark = mark
        # разбор в словарь-подсказку — в фоне и только в паузе. Реплики
        # УЧЕНИКА тоже: на письме он хочет проверить и свои слова
        # (решение 25.10.2026, было — только преподаватель).
        try:
            self.glossary_controller.request(text)
        except Exception:
            pass
        return mark

    # ---------------- подсказки-переводы по наведению (25.10.2026) -------------
    def _glossary_idle(self):
        """Приложение свободно? Перевод-подсказка ждёт именно такой паузы.

        Приоритет ученика: ответ учителя и озвучка. Пока идёт «Думает…»,
        распознавание или звук — разбор реплики не начинаем.
        """
        if self.busy or self._speech_busy:
            return False
        recording = getattr(self, "recording", None)
        if recording is True:
            return False
        return True

    def _speak_word(self, word, slow):
        """Клик по слову в подсказке: Вербот произносит его по-английски.

        slow=False — обычный темп, slow=True — вдвое медленнее (скорость
        задаёт сама edge-tts, поэтому тон голоса не «плывёт», как при
        замедлении готового mp3). Решение ученика 25.10.2026.
        """
        word = str(word or "").strip()
        if not word:
            return
        self._say(word, rate=tts.WORD_SLOW_RATE if slow else None)

    def _hover_translation(self, text, position):
        """Курсор над словом в реплике преподавателя: (en, ru) или None.

        Модель НЕ вызывается — только словарь в памяти, ответ мгновенный.
        """
        try:
            return self.glossary.lookup(text, position)
        except Exception:
            return None
    def _show_greeting(self):
        """Показать приветствие и запомнить его метку.

        Метка нужна, чтобы после теста уровня ЗАМЕНИТЬ строку «уровень пока не
        определён» прямо в этом сообщении, а не дописывать вторую реплику.
        """
        self._greeting_mark = self.add_message(self.teacher_name, self._greeting())
        return self._greeting_mark

    def _update_greeting_level(self):
        """Обновить строку уровня в приветствии. True — если получилось."""
        mark = getattr(self, "_greeting_mark", None)
        if not mark:
            return False
        try:
            return bool(self.chat_view.update_message(mark, self._greeting()))
        except Exception as exc:
            print("⚠️ Строка уровня в приветствии не обновилась: %s" % exc)
            return False

    def _set_status(self, text, color_key="ok"):
        """Пилюля статуса в шапке.

        Текст вписан в картинку шапки, поэтому здесь только запоминаем
        состояние и просим перерисовать — но лишь если оно изменилось
        (иначе шапка пересобиралась бы на каждом опросе сервера).
        """
        if (text, color_key) == (self._status_text, self._status_color):
            return
        self._status_text, self._status_color = text, color_key
        self._update_hero()

    @staticmethod
    def _rand():
        """Случайное число 0..1 (§161). Отдельным методом — тесты
        подменяют его, чтобы улыбка была предсказуемой."""
        import random
        return random.random()

    def _set_busy(self, busy):
        self.busy = busy
        self.input_bar.set_busy(busy)
        if busy:
            self._character_state("thinking")      # «думает»: прищур и форма рта
        elif self._character_state() == "thinking":
            self._character_state("idle")
        # §162 (12.12.2026): пока модель думает — облачко над роботом
        # («Wait, I'm thinking...»). Ответ пришёл — снимаем ТОЛЬКО его:
        # если облачко уже показывает другую работу (например, итог
        # урока), стирать его нельзя.
        if busy:
            _progress_show(self, BUBBLE_THINKING)
        else:
            _progress_hide(self, BUBBLE_THINKING)

    def _bubble(self, text=BUBBLE_THINKING, seconds=BUBBLE_MAX_SECONDS):
        """Показать над роботом облачко с текстом процесса (§162).

        seconds — через сколько убрать само (0 — не убирать). Страховка:
        облачко не должно остаться на экране, если следующий шаг сорвётся.
        """
        token = int(getattr(self, "_bubble_token", 0)) + 1
        self._bubble_token = token
        self._bubble_text = str(text or BUBBLE_THINKING)
        ok = self._thinking_bubble(True, self._bubble_text)
        window = getattr(self, "window", None)
        # Прошлый таймер снимаем: иначе за урок их копится столько же,
        # сколько было запросов к модели, и все срабатывают вхолостую.
        prev = getattr(self, "_bubble_job", None)
        self._bubble_job = None
        if prev is not None and window is not None:
            try:
                window.after_cancel(prev)
            except Exception:                  # noqa: BLE001
                pass
        if window is not None and seconds and float(seconds) > 0:
            try:
                self._bubble_job = window.after(
                    int(float(seconds) * 1000),
                    lambda t=token: self._bubble_expire(t))
            except Exception:                      # noqa: BLE001
                self._bubble_job = None
        return ok

    def _bubble_expire(self, token):
        """Время вышло: убрать облачко, если его не перебили новым."""
        if int(getattr(self, "_bubble_token", 0)) != int(token):
            return False
        return self._bubble_off()

    def _bubble_off(self, only=None):
        """Убрать облачко. only — убрать только ЭТОТ текст (§162).

        only нужен там, где облачко уже показывает другую работу: конец
        ответа модели не должен стирать «пишу итог урока».
        """
        if only and str(getattr(self, "_bubble_text", "")) != str(only):
            return False
        self._bubble_token = int(getattr(self, "_bubble_token", 0)) + 1
        self._bubble_text = ""
        return self._thinking_bubble(False)

    def _thinking_bubble(self, on, text=None):
        """Показать/убрать облачко у робота. Нет робота — тихо ничего."""
        char = getattr(self, "character", None)
        if char is None or not getattr(char, "available", False):
            return False
        try:
            if on:
                return bool(char.show_bubble(text or None))
            return bool(char.hide_bubble())
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Облачко робота не сработало: %s" % exc)
            return False

    # -----------------------------------------------------
    # Подсказка перевода (RU → EN)
    # -----------------------------------------------------
    def _wants_translation(self, text):
        """Нужна ли подсказка: есть русские буквы и перевод включён."""
        if not getattr(config, "TRANSLATE_ENABLED", True):
            return False
        # §104 (02.12.2026): в уроке-аудировании русская речь — это ПЕРЕСКАЗ,
        # то есть ОТВЕТ. Живой урок 1.5: ученик начал пересказывать
        # по-русски, и реплика ушла в переводчик вместо зачёта.
        # §106 (02.12.2026): в уроке-аудировании переводчика НЕТ ВООБЩЕ —
        # и русский, и английский текст там ОТВЕТ (пересказ).
        off = getattr(self, "_translation_off", None)
        if off is not None and off():
            return False
        return translate.has_cyrillic(text)

    def _translation_off(self):
        """Переводчика в этом уроке НЕТ ВООБЩЕ? (§106, решение 02.12.2026)

        Правило ученика: в уроке на прослушивание и пересказ кнопка перевода
        не нужна — там и русский, и английский текст это ОТВЕТ. Раньше
        правило действовало только ДО зачёта пересказа, и после зачёта
        переводчик возвращался. Теперь — на ВЕСЬ урок.

        Уроки на перевод фраз (`translate_task`) — наоборот, живут
        переводом: там правило не действует.
        """
        try:
            session = self.lesson.current()
        except Exception:
            return False
        if session is None or not getattr(session, "is_active", False):
            return False
        try:
            if translate_task.has(session.lesson_id):
                return False      # урок-перевод: подсказка ему нужна
        except Exception:
            pass
        try:
            if lesson_mod.is_story_lesson(getattr(session, "lesson_type", "")):
                return True
        except Exception:
            pass
        # страховка: материал с рассказом — тоже пересказ
        payload = getattr(self, "_lesson_payload", None) or {}
        return bool(payload.get("story"))

    def _retell_answer_allowed(self):
        """Совместимость: русская речь — ОТВЕТ, а не просьба о переводе.

        Оставлено как имя для тестов и старых вызовов; правило теперь одно —
        `_translation_off()` (§106).
        """
        return self._translation_off()

    def _show_translation_hint(self, text):
        """Перевести слово/фразу в фоне и показать подсказку."""
        self.hint_bar.show_status("💡 Перевожу…")
        threading.Thread(target=self._translate_worker, args=(text,),
                         daemon=True).start()

    def _translate_worker(self, text):
        """Фон: перевод коротким вызовом модели (~0.3 с).

        Одно слово → до трёх значений с примерами; фраза → одна строка.
        """
        single = translate.is_single_word(text)
        try:
            if single:
                ok, result = self.translator.translate_word(text)
            else:
                ok, result = self.translator.translate(text)
        except Exception as exc:
            print("⚠️ Перевод не удался: %s" % exc)
            ok, result = False, ["перевод недоступен"] if single else "перевод недоступен"
        self._dispatch(lambda: self._apply_translation(text, ok, result, single))

    def _apply_translation(self, source, ok, result, single=False):
        """Главный поток: показать перевод или понятную ошибку."""
        if not ok:
            reason = result[0] if isinstance(result, list) and result else result
            self.hint_bar.show_status(
                "💡 Не удалось перевести: %s. Попробуй иначе." % reason)
            return
        if single:
            self.hint_bar.show_meanings(result, source)
        else:
            self.hint_bar.show_translation(result, source)
        # ОДИНОЧНОЕ слово копится в словарь повторения САМО, без кнопок.
        # Заодно запоминаем карточку: её пример станет эталоном произношения,
        # значит при вердикте GOOD «+1» получит именно она.
        self._pron_card = self._remember_vocabulary(source, result) if single else None
        self._remember_pron_reference(result, single)
        self._character_state("thinking")

    def _hint_insert(self, english):
        """Кнопка ↺: вставить перевод в поле ввода В МЕСТО КУРСОРА.

        Ничего не отправляем: ученик может дописать фразу, поправить её
        или сказать вслух. Набранный текст сохраняется.
        """
        return self.input_bar.insert_at_cursor(english)

    def _hint_listen(self, english):
        """Нажатие на слово/пример в подсказке: озвучить ровно этот текст."""
        self._say(english)

    # -----------------------------------------------------
    # Словарь для повторения (см. vocabulary.py)
    # -----------------------------------------------------
    def _remember_vocabulary(self, source, meanings):
        """Запомнить значения переведённого слова → (слово, значение) первой карточки.

        Копится САМО, без кнопок «сохранить»: ученик перевёл слово — оно уже
        в словаре. Дубликаты не появляются, выученное слово не сбрасывается
        (это делает vocabulary.add_meanings).

        Возвращает пару (русское слово, английское значение) ПЕРВОЙ карточки:
        её пример становится эталоном произношения, поэтому при вердикте GOOD
        «+1» должен достаться именно ей.
        """
        if not getattr(config, "VOCAB_ENABLED", True):
            return None
        try:
            parsed = vocabulary.parse_meanings(meanings)
            if not parsed:
                return None
            # «привет.» и «привет» — одно слово: точку/запятую снимаем,
            # иначе в словаре заводились две карточки на одно слово
            word = translate.normalize_word(source) or str(source or "").strip()
            added = profile_store.add_vocabulary(
                word, meanings, (self.current_user or {}).get("id"))
            if added:
                print("📚 В словарь: «%s» (+%d карточ.)" % (word, len(added)))
            return (word, parsed[0]["en"])
        except Exception as exc:
            print("⚠️ Слово не записано в словарь: %s" % exc)
            return None

    def _vocabulary_success(self):
        """Вердикт GOOD: +1 к уровню карточки, чей пример был эталоном."""
        key = getattr(self, "_pron_card", None)
        if not key or not getattr(config, "VOCAB_ENABLED", True):
            return
        word, en = key
        try:
            card = profile_store.update_vocabulary_card(
                word, en, True, (self.current_user or {}).get("id"))
        except Exception as exc:
            print("⚠️ Успех слова не записан: %s" % exc)
            return
        if card:
            print("📚 «%s» → уровень %s" % (en, card.get("level")))

    # -----------------------------------------------------
    # Окно «Повторение» (этап B): открывает сама Джейн
    # -----------------------------------------------------
    def maybe_review_vocabulary(self):
        """Открыть окно повторения, если сегодня ещё не было и есть слова.

        Порядок при запуске: профиль → модель → тест уровня → повторение.
        Окно НЕ открываем: без микрофона, во время урока, поверх теста,
        второй раз за день и когда повторять нечего.
        """
        if not getattr(config, "VOCAB_ENABLED", True):
            return
        if not getattr(config, "VOCAB_REVIEW_ON_START", True):
            return
        if not self.profile_ready:
            return
        if self.lesson.is_active:
            return                      # идёт урок — повторение перенесём
        if self.vocab_panel is not None:
            return
        user_id = (self.current_user or {}).get("id")
        try:
            if vocabulary.session_today(profile_store.vocab_last_session(user_id)):
                return                  # сегодня уже повторяли — не чаще раза в день
            cards = profile_store.vocabulary_cards(user_id)
        except Exception as exc:
            print("⚠️ Слова для повторения не прочитаны: %s" % exc)
            return
        due = vocabulary.due_cards(cards)
        if not due:
            # Новые слова темы тоже материал: банк может дать 5 слов даже
            # когда повторять пока нечего (решение 54).
            try:
                if not self.vocab.has_material():
                    return              # ни повторов, ни новых — строки в чат нет
            except Exception:
                return
        ready, _message = self._microphone_ready()
        if not ready:
            if self.stt_state == "loading":
                self._vocab_wanted = True    # начнём, когда Whisper будет готов
            return
        self._vocab_wanted = False
        if due:
            message = "📚 Давай повторим %s." % ru_text.words(len(due))
        else:
            message = "📚 Сегодня новые слова по текущей теме."
        self.add_message(self.teacher_name, message)
        self._open_vocab_panel()

    def review_vocabulary(self, on_demand=True):
        """«📚 Повторить слова» в окне блока: повторение по требованию.

        Отличие от автозапуска (maybe_review_vocabulary): НЕ смотрим «сегодня
        уже повторяли», а новых слов даём порцию по просьбе
        (on_demand → config.VOCAB_ON_DEMAND_NEW), не глядя на норму дня.
        Если спрашивать нечего — Вербот говорит это голосом, пустое окно не
        открывается. Автозапуск урока после такого захода НЕ взводим: ученик
        пришёл с карты, а не поздоровался в чате.
        """
        if not getattr(config, "VOCAB_ENABLED", True):
            self.add_message(self.teacher_name, "📚 Повторение слов выключено в настройках.")
            return None
        if not self.profile_ready:
            self.add_message(self.teacher_name, SETUP_HINT)
            return None
        if self.vocab_panel is not None:
            try:
                self.tabs.set("Слова")      # заход уже идёт — просто покажем
            except Exception:
                pass
            return self.vocab_panel        # окно уже открыто — второе не нужно
        if self.lesson.is_active:
            self.add_message(self.teacher_name, "⚠️ Сначала заверши урок — повторение открою после.")
            return None
        return self._open_vocab_panel(on_demand=on_demand)

    def _build_vocab_home(self):
        """Домашняя страница вкладки «Слова»: сколько слов и кнопка.

        Нужна, чтобы вкладка НИКОГДА не была пустой. Панель карточек живёт
        в той же вкладке и заменяет эту страницу на время захода.
        """
        p = self.palette
        self.vocab_home = ctk.CTkFrame(self.vocab_tab, fg_color=p["window"])
        card = ctk.CTkFrame(self.vocab_home, fg_color=p["surface"],
                            corner_radius=theme.R["card"])
        card.pack(fill="both", expand=True, padx=16, pady=16)
        ctk.CTkLabel(card, text="📚 Слова", anchor="w",
                     font=(theme.FONT_PANEL_TITLE[0], 20, "bold"),
                     text_color=p["text_strong"]).pack(
            anchor="w", padx=20, pady=(18, 6))
        self.vocab_home_info = ctk.CTkLabel(card, text="Загружаю…",
                                            anchor="w", justify="left",
                                            font=theme.FONT_UI,
                                            text_color=p["muted"])
        self.vocab_home_info.pack(anchor="w", padx=20)
        self.vocab_home_btn = ctk.CTkButton(
            card, text="Повторить слова  ▶", command=self._vocab_home_start,
            height=40, width=200, cursor="hand2",
            corner_radius=theme.R["button"],
            fg_color=p["accent"], hover_color=p["accent_hover"],
            text_color=p["text"], font=theme.FONT_UI)
        self.vocab_home_btn.pack(anchor="w", padx=20, pady=(18, 18))
        self.vocab_home.pack(fill="both", expand=True)

    def _vocab_home_refresh(self):
        """Обновить счётчики на странице вкладки «Слова» (ошибки не рвут UI)."""
        label = getattr(self, "vocab_home_info", None)
        if label is None:
            return
        text = "Слов в профиле пока нет."
        try:
            cards = [c for c in ((self._active_profile() or {}).get("vocabulary")
                                 or []) if isinstance(c, dict)]
            known = vocabulary.stats(cards)
            text = ("Всего слов: %d · к повторению: %d · выучено: %d"
                    % (known["total"], known["due"], known["learned"]))
            if not known["due"]:
                text += "\nСейчас повторять нечего — новые слова придут с уроками."
        except Exception as exc:
            print("⚠️ Счётчики слов не прочитались: %s" % exc)
        try:
            label.configure(text=text)
        except Exception:
            pass

    def _vocab_home_show(self, refresh=True):
        """Показать страницу вкладки (панель карточек убрана)."""
        home = getattr(self, "vocab_home", None)
        if home is None:
            return False
        try:
            if not home.winfo_manager():
                home.pack(fill="both", expand=True)
        except Exception:
            return False
        if refresh:
            self._vocab_home_refresh()
        return True

    def _vocab_home_hide(self):
        """Спрятать страницу: в вкладке сейчас карточки."""
        home = getattr(self, "vocab_home", None)
        if home is None:
            return False
        try:
            if home.winfo_manager():
                home.pack_forget()
        except Exception:
            return False
        return True

    def _vocab_home_start(self):
        """Кнопка «Повторить слова» на странице вкладки — тот же заход."""
        self._quick_words()
        # Захода не случилось (нет материала / идёт урок): остаёмся на пустой
        # странице нельзя — показываем её снова и НЕ оставляем пустую вкладку.
        if getattr(self, "vocab_panel", None) is None:
            self._vocab_home_show()

    def _open_vocab_panel(self, on_demand=False):
        """Открыть ВКЛАДКУ «Слова» с повторением (05.12.2026).

        Было: модальное окно поверх главного (CTkToplevel + grab_set). Оно
        перехватывало ВСЕ клики, и главное окно нельзя было закрыть — Windows
        показывал «не отвечает». Стало: панель живёт вкладкой, как Карта.

        on_demand — ученик попросил слова сам: порция новых слов больше и
        норма дня не смотрится (см. VocabularyController.start). Пустой
        заход НЕ открывается: если спрашивать нечего, Вербот говорит голосом.
        """
        try:
            self.vocab.start(on_demand=on_demand)
        except Exception as exc:
            print("⚠️ Заход повторения не собрался: %s" % exc)
            return None
        if not self.vocab.is_active:
            self._say_words_empty()
            return None
        self._destroy_vocab_panel()
        self._vocab_home_hide()
        try:
            self.vocab_panel = VocabPanel(
                self.vocab_tab, self.palette, self.vocab,
                on_record_start=self._vocab_record_start,
                on_record_stop=self._vocab_record_stop,
                on_say=self._say,
                on_finish=self._vocab_finished)
            self.vocab_panel.pack(fill="both", expand=True)
        except Exception as exc:
            print("⚠️ Панель слов не открылась: %s" % exc)
            self.vocab_panel = None
            self._vocab_home_show()
            return None
        try:
            self.tabs.set("Слова")
        except Exception as exc:
            print("⚠️ Вкладка «Слова» не открылась: %s" % exc)
        # Пока слова открыты, ученик говорит ТОЛЬКО по-английски: жёсткий язык
        # спасает короткие слова, где автоопределение ошибается (27.10.2026).
        try:
            self.stt.set_language("en")
        except Exception:
            pass
        return self.vocab_panel

    def _destroy_vocab_panel(self):
        """Убрать панель слов из вкладки (новая панель — чистый заход)."""
        # 05.12.2026: страховка — пока панели нет, поле ввода обязано быть
        # живым. Без этого «страничная» блокировка могла остаться навсегда.
        self._lock_chat_for_words_page(False)
        panel = getattr(self, "vocab_panel", None)
        if panel is None:
            return False
        try:
            panel.destroy()
        except Exception:
            pass
        self.vocab_panel = None
        self._vocab_home_show()      # вкладка не остаётся пустой
        return True

    def _lesson_is_running(self):
        """Идёт ли сейчас урок (для страховок §147)."""
        try:
            session = self.lesson.current()
        except Exception:
            return False
        return bool(session is not None and getattr(session, "is_active", False))

    def _drop_words_page_for_lesson(self, force=False):
        """Убрать страницу «Слова», если она открыта НЕ уроком слов (§147).

        🔴 07.12.2026: ученик сказал «нет голосового ввода, я говорю, а
        слова не пишутся». Микрофон был цел — распознанный текст забирала
        открытая страница «Слова» (`panel.is_open`), и в лог шло
        «🤐 Повторение: услышал … — не слово карточки».
        """
        if not force and not self._lesson_is_running():
            return False        # урока нет — страницу не трогаем
        panel = getattr(self, "vocab_panel", None)
        if panel is None or not getattr(panel, "is_open", False):
            return False
        if getattr(self, "words_page_ctrl", None) is not None:
            return False        # это урок слов — его страница нужна
        print("🚪 §147: закрываю страницу «Слова» перед уроком")
        try:
            self._destroy_vocab_panel()
        except Exception as exc:
            print("⚠️ Страница «Слова» не закрылась: %s" % exc)
            return False
        try:
            self.tabs.set("Чат")
        except Exception:
            pass
        return True

    def _vocab_record_start(self):
        """«Запись» в окне повторения: тот же push-to-talk, что и в чате."""
        self._start_recording()

    def _vocab_record_stop(self):
        self._stop_recording()

    def _vocab_finished(self, summary):
        """Заход слов закончен: убрать панель и вернуть вкладку «Чат».

        05.12.2026: панель — вкладка, а не окно. После «Готово» ученик должен
        оказаться в чате, а не смотреть на пустую вкладку.
        """
        self.words_page_ctrl = None
        self._destroy_vocab_panel()
        # В обычном чате язык снова определяем сами (русское слово в поле
        # должно уходить в перевод, а не в английскую сверку).
        try:
            self.stt.set_language(None)
        except Exception:
            pass
        print("📚 Повторение закончено: %s" % (summary or {}))
        try:
            self.tabs.set("Чат")
        except Exception as exc:
            print("⚠️ Возврат в чат не удался: %s" % exc)
        self._refresh_side_views()
        # Живой баг 09.11.2026: после слов в чате не было кнопки «Провести
        # урок». Ряд возвращаем, если урок не идёт (в уроке он не нужен).
        if not self.lesson.is_active:
            self._show_quick()
        if self._arm_after_vocab:
            # заход был частью запуска (после теста уровня) — теперь урок
            self._arm_after_vocab = False
            self._arm_auto_lesson()
    # -----------------------------------------------------
    # Автозапуск урока: Джейн сама ведёт занятие (этап B+)
    # -----------------------------------------------------
    def _review_then_arm(self):
        """Повторение слов → взвод автозапуска урока (порядок §14.5).

        Порядок запуска: профиль → модель → тест уровня → повторение слов →
        урок. Повторение всегда идёт раньше: слова ученик вспоминает на
        разогреве, а не посреди занятия.
        """
        try:
            self.maybe_review_vocabulary()
        except Exception as exc:
            print("⚠️ Повторение не открылось: %s" % exc)
        finally:
            self._after_vocab_review()

    def _after_vocab_review(self):
        """Повторение закончилось (или не понадобилось) → взводим урок."""
        if self.vocab_panel is not None:
            # окно открыто: взведём урок, когда его закроют (_vocab_finished)
            self._arm_after_vocab = True
            return
        self._arm_auto_lesson()

    # =====================================================
    # Экскурс-гид при первом запуске (§201)
    # =====================================================
    def _excursion_targets(self):
        """Что подсветить на каждом шаге экскурса."""
        bar = self.lesson_bar
        bar_shown = bool(getattr(bar, "visible", False))
        return {
            "chat": self.chat_view,
            "input": self.input_bar,
            "record": self.control_bar.record_btn,
            "clear": self.control_bar.clear_btn,
            "users": self.control_bar.users_btn,
            "settings": self.control_bar.settings_btn,
            "map": self.map_view,
            "vocab": getattr(self, "vocab_home", None),
            "lesson_bar": bar if bar_shown else None,
            "exit": (getattr(bar, "exit_btn", None)
                     if bar_shown else None),
        }

    def _excursion_step(self, anchor):
        """Экскурс: открыть нужную вкладку и вернуть, что подсветить.

        На шагах про полосу урока и «Выйти» полоса показывается ОБРАЗЦОМ
        (`_excursion_demo_bar`): урока ещё нет, и говорить было бы не о чем.
        """
        anchor = str(anchor or "")
        try:
            if anchor == "map":
                self.tabs.set("Карта")
            elif anchor == "vocab":
                self.tabs.set("Слова")
            else:
                self.tabs.set("Чат")
        except Exception as exc:                       # noqa: BLE001
            print("⚠️ Экскурс: вкладка не переключилась: %s" % exc)
        if anchor in ("lesson_bar", "exit"):
            self._excursion_demo_bar(True)
        else:
            self._excursion_demo_bar(False)
        return self._excursion_targets().get(anchor)

    def _excursion_demo_bar(self, on):
        """Показать/убрать ОБРАЗЕЦ полосы урока для экскурса (§201).

        Показываем только если занятия нет: у идущего урока своя полоса, и
        подменять её текстом экскурса нельзя.
        """
        bar = getattr(self, "lesson_bar", None)
        if bar is None:
            return False
        try:
            if getattr(self.lesson, "is_active", False):
                return False
            if on:
                bar.set_lesson("Урок 1.1", "говорение", "Задание 1/5")
                self._excursion_bar_demo = True
            elif getattr(self, "_excursion_bar_demo", False):
                bar.clear()
                self._excursion_bar_demo = False
        except Exception as exc:                       # noqa: BLE001
            print("⚠️ Экскурс: образец полосы урока не показан: %s" % exc)
            return False
        return True

    def _maybe_start_excursion(self):
        """Экскурс-гид: один раз на профиль (флаг excursion_done).

        Возвращает True, если экскурс сейчас показан — тогда автозапуск
        урока не взводим: сначала знакомство с окном.
        """
        if getattr(self, "_excursion", None) is not None:
            return True
        if not self.profile_ready or self.lesson.is_active:
            return False
        user_id = (self.current_user or {}).get("id")
        try:
            if not excursion.should_show(user_id):
                return False
        except Exception as exc:                       # noqa: BLE001
            print("⚠️ Экскурс: флаг не прочитался: %s" % exc)
            return False
        self._excursion = ExcursionGuide(
            self.window, self.palette,
            targets=self._excursion_targets(),
            on_step=self._excursion_step,
            on_finish=lambda: self._excursion_finished(user_id))
        print("🧭 Экскурс-гид: шагов %d" % excursion.count())
        return True

    def _excursion_finished(self, user_id=None):
        """Экскурс пройден или пропущен: ставим флаг и взводим урок."""
        self._excursion = None
        self._excursion_demo_bar(False)      # образец полосы урока — прочь
        excursion.mark_done(user_id)
        try:
            self.window.after(200, self._arm_auto_lesson)
        except Exception:                              # noqa: BLE001
            pass

    def _close_excursion(self):
        """Закрыть экскурс без взвода урока (сменился ученик)."""
        guide = getattr(self, "_excursion", None)
        self._excursion = None
        self._excursion_demo_bar(False)      # образец полосы урока — прочь
        if guide is not None:
            try:
                guide.on_finish = None
                guide.finish()
            except Exception:                          # noqa: BLE001
                pass

    def _arm_auto_lesson(self):
        """Взвести автозапуск: урок начнётся с ПЕРВОЙ реплики ученика.

        Так Джейн ведёт занятие сама (решение §14.5): не спрашиваем «Начнём
        урок 1.2? Да / Позже», а просто начинаем следующий урок по карте.
        Условия: профиль полон, модель готова, урок не идёт, окно повторения
        закрыто, есть непройденный урок. Одна попытка за запуск.
        """
        # §201: при первом запуске сначала экскурс-гид по окну,
        # потом урок (иначе первая же реплика начнёт занятие).
        if self._maybe_start_excursion():
            return False
        if not getattr(config, "LESSON_AUTO_START", True):
            return False
        if self._auto_lesson_used or self._auto_lesson_armed:
            return False
        if not self.profile_ready or self.lesson.is_active:
            return False
        if self.vocab_panel is not None:
            return False            # сначала повторение слов, потом урок
        if not self.server_ready:
            return False            # модель грузится — взведём, когда будет готова
        try:
            # 06.12.2026: только тот урок, который реально можно провести
            lesson_id = self._viable_lesson()
        except Exception as exc:
            print("⚠️ Следующий урок не определён: %s" % exc)
            return False
        # §168: урок за воротами слов сам НЕ начинаем — сначала 5 слов из
        # окна блока. Иначе автозапуск молча проскакивал ворота.
        try:
            gate = self._gate_for(lesson_id)
        except Exception:                       # noqa: BLE001
            gate = {"needed": False, "passed": True}
        if gate.get("needed") and not gate.get("passed"):
            self._auto_lesson_used = True
            print("Ворота слов перед уроком %s — автозапуск не включаю"
                  % lesson_id)
            self.add_message(
                self.teacher_name,
                "🔒 Перед уроком %s — слова на повтор (%d). Открой блок на карте "
                "и нажми «📚 5 слов»." % (lesson_id, gate.get("total") or 0))
            return False
        if not lesson_id:
            self._auto_lesson_used = True          # начинать нечего
            self.add_message(self.teacher_name, ALL_LESSONS_NOTE)
            return False
        if self._test_tail_flag():
            # 🧪 ТЕСТ: не ждём реплику ученика — сразу начинаем урок
            # (он тут же встанет на последний шаг, см. _jump_to_lesson_tail)
            self._auto_lesson_used = True
            self._auto_lesson_armed = False
            test_id = self._test_lesson_id() or lesson_id
            print("🧪 ТЕСТ: начинаю урок %s сразу (без реплики ученика)" % test_id)
            self.start_lesson(test_id, auto=True)
            return True
        self._auto_lesson_armed = True
        print("🎓 Автозапуск урока взведён: следующий — %s" % lesson_id)
        return True

    def _open_words_on_request(self, text) -> bool:
        """Просьба «давай слова» → окно слов. True — реплику обработали.

        Порядок (просьба ученика 27.10.2026): сначала Вербот ОТВЕЧАЕТ
        по-английски («Okay! Here are your words.») и проговаривает фразу до
        конца — и только потом открывается окно карточек. Раньше окно
        появлялось одновременно с репликой, и ответ бота никто не слышал.
        """
        if self.lesson.is_active or not self.profile_ready:
            return False                # в уроке слова спрашивает сама Джейн
        if not getattr(config, "VOCAB_ENABLED", True):
            return False
        if not _asks_for_words(text):
            return False
        self.add_message("Вы", text)
        self._hide_quick()               # стартовые кнопки больше не нужны
        self._open_words_now()
        return True

    def _open_words_now(self):
        """Открыть слова по просьбе: сначала фраза голосом, потом карточки.

        Если спрашивать нечего (норма дня выбрана, повторы ещё не созрели),
        окно НЕ открывается вовсе — Вербот говорит об этом голосом
        (решение ученика 27.10.2026: пустой карточки больше нет).
        """
        if not self.vocab.has_material(on_demand=True):
            self._say_words_empty()
            return
        line = vocab_lines.pick_open(getattr(self, "_words_line", ""))
        self._words_line = line          # следующая фраза будет другой
        mark = self.add_message(self.teacher_name, line)
        self._open_words_after(line, mark)

    def _say_words_empty(self):
        """Слов на сегодня нет: говорим об этом голосом и окно не открываем.

        Простыми словами и ТОЛЬКО по-английски — без объяснений внутреннего
        устройства (норма дня, лестница повторов).
        """
        line = vocab_lines.pick_empty(getattr(self, "_words_empty_prev", ""))
        self._words_empty_prev = line
        mark = self.add_message(self.teacher_name, line)
        try:
            self.chat_view.enable_replay(mark)
        except Exception:
            pass
        self._say(line)
        return line

    def _open_words_after(self, line, mark=None):
        """Проговорить фразу и открыть окно слов, когда речь ДОИГРАЕТ.

        Окно открывается один раз: кто первый — конец озвучки или страховочный
        таймер VOCAB_OPEN_GUARD_MS (голос при этом не глушится).
        """
        state = {"opened": False}

        def _open():
            if state["opened"]:
                return
            state["opened"] = True
            if mark:
                # значок 🔊 у реплики — как у обычного ответа Вербот (§43)
                try:
                    self.chat_view.enable_replay(mark)
                except Exception:
                    pass
            try:
                self.review_vocabulary(on_demand=True)
            except Exception as exc:
                print("⚠️ Окно слов не открылось: %s" % exc)

        def _later():
            self._dispatch(_open)

        self._say(line, on_done=_later)
        # Страховка: озвучка зависла — окно всё равно откроется. Обычный путь
        # (конец фразы, 2-3 с) срабатывает раньше таймера.
        try:
            self.window.after(getattr(config, "VOCAB_OPEN_GUARD_MS", 8000), _later)
        except Exception:
            pass

    # -----------------------------------------------------
    # ЧАТ-ДИСПЕТЧЕР (решение ученика 05.12.2026)
    # -----------------------------------------------------
    def _route_request(self, text, sender="Вы"):
        """Понять, чего хочет ученик, и сделать это. True — реплику взяли.

        🔴 ИМЯ ВАЖНО: служебный мостик «фон → главный поток» уже называется
        _dispatch(fn). Первая версия диспетчера заняла это имя и сломала ВСЕ
        колбэки из потоков — распознавание навсегда осталось «готовлю»
        (живой запуск 05.12.2026, 22:32). Обработчик реплики — _route_request.

        Решение ученика 05.12.2026: чат — ДИСПЕТЧЕР, а не просто поле ввода.
        Что понимаем (intent_router, ключевые фразы):
          • «давай начнём учиться» → сводка и старт урока с паузой;
          • «что у меня по прогрессу» → статистика ученика;
          • «как сказать…», «в чём разница…» → ответ справочника;
          • «давай просто поговорим» → свободное общение;
          • «давай повторим слова» → окно слов (свой обработчик).
        Не узнали — реплика идёт обычным диалогом, урок сам НЕ начинается.
        """
        if not getattr(config, "DISPATCH_ENABLED", True):
            return False
        if self.lesson.is_active or not self.profile_ready:
            return False
        try:
            intent, why = intent_router.classify(text)
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Диспетчер не понял реплику: %s" % exc)
            return False
        print("🧭 Диспетчер: %s (%s) ← %r" % (intent, why, (text or "")[:60]))
        if intent == intent_router.WORDS:
            return False          # слова открывает _open_words_on_request
        if intent == intent_router.LEARN:
            return self._dispatch_learn(text, sender)
        if intent == intent_router.PROGRESS:
            return self._dispatch_progress(text, sender)
        if intent == intent_router.FREE:
            return self._dispatch_free(text, sender)
        if intent == intent_router.ASK_ENGLISH:
            return self._dispatch_ask(text, sender)
        return False              # не по теме / обычная реплика урока

    def _dispatch_learn(self, text, sender="Вы"):
        """«Давай начнём учиться» → сводка, объявление урока и ПАУЗА.

        Решение ученика 05.12.2026: перед стартом ученик должен прочитать
        «что делали» и «что проработать», а урок начинается через паузу
        DISPATCH_START_DELAY_MS (по умолчанию 6 с) или по кнопке.
        """
        self.add_message(sender, text)
        self._hide_quick()
        # 🔴 06.12.2026 (правило ученика): объявляем ТОЛЬКО тот урок, который
        # реально пойдёт. Раньше объявляли 2.5 «Words: Learn», потом бот
        # писал «словаря нет, пропускаю», а полоса внизу висела «Задание 1/5».
        # _viable_lesson пропускает уроки без материала ДО объявления.
        try:
            lesson_id = self._viable_lesson()
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Диспетчер: следующий урок не определён (%s)" % exc)
            lesson_id = None
        if not lesson_id:
            self.add_message(self.teacher_name, ALL_LESSONS_NOTE)
            return True
        data = self._lesson_data(lesson_id) or {}
        lines = ["📋 Смотрю, где мы остановились…"]
        lines.extend(self._dispatch_recap())
        title = "%s · %s" % (data.get("code") or lesson_id, data.get("title") or "")
        lines.append("🎓 Начинаем Урок %s (%s)."
                     % (title, lesson_mod.type_label(data.get("type"))))
        if lesson_mod.is_words_lesson(data.get("type")):
            lines.append("📚 Урок пойдёт на вкладке «Слова» — там всё "
                         "объявление целиком.")
        delay = max(1.0, float(getattr(config, "DISPATCH_START_DELAY_MS", 6000))
                    / 1000.0)
        # 05.12.2026 (ученик: «это тупо»): строку «стартую через 6 с — успей
        # прочитать» из чата убрали. Пауза осталась, кнопка «Начать сейчас»
        # на месте — объявлять таймер вслух не нужно, это шум.
        self.add_message(self.teacher_name, "\n".join(lines))
        print("🧭 Диспетчер: урок %s стартует через %.0f с" % (lesson_id, delay))
        self._dispatch_lesson = lesson_id
        # Кнопка «Начать сейчас»: пауза не должна быть тюрьмой
        self._quick_set([
            ("🚀  Начать сейчас", self._dispatch_start_now),
            ("Позже", self._dispatch_cancel),
        ])
        try:
            self._dispatch_job = self.window.after(
                int(delay * 1000), self._dispatch_start_now)
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Таймер старта урока не поставлен: %s" % exc)
            self._dispatch_start_now()
        return True

    def _dispatch_recap(self):
        """«В прошлый раз делали то-то», «слабые места: …» — строки сводки.

        Данные только из профиля и базы ошибок; ничего не выдумываем.
        Пусто — строк нет (сводка не врёт «у тебя всё отлично»).
        """
        out = []
        profile = self._active_profile() or {}
        try:
            done = [str(x) for x in (profile.get("completed_lessons") or [])]
        except Exception:
            done = []
        # 06.12.2026: «в прошлый раз» не может быть уроком, который мы
        # ПРОПУСТИЛИ (нет материала) — ученик его не проходил.
        try:
            skipped = set(profile.get("skipped_no_material") or [])
        except Exception:
            skipped = set()
        done_real = [lid for lid in done if lid not in skipped]
        if done_real:
            last_id = done_real[-1]
            data = self._lesson_data(last_id) or {}
            title = data.get("title") or last_id
            out.append("🕘 В прошлый раз: %s (%s). Всего пройдено уроков: %d."
                       % (title, data.get("code") or last_id, len(done_real)))
        else:
            out.append("🕘 Это твой первый урок — начнём с самого начала.")
        weak = self._dispatch_weak_rules()
        if weak:
            out.append("🎯 Слабые места: %s." % ", ".join(
                "%s (%d)" % (label, count) for label, count in weak))
        try:
            carry = int(loop_progress.carry(profile) or 0)
        except Exception:
            carry = 0
        if carry:
            out.append("🔁 Петля не добрала %d %% — порог следующей выше." % carry)
        return out

    def _dispatch_weak_rules(self, limit=3):
        """Слабые правила ученика: [(название по-русски, сколько ошибок), …].

        Берём только подтверждённые пробелы (gaps.aggregate → is_gap),
        чтобы не пугать ученика случайной ошибкой. База читается по
        активному ученику и НЕ пишется (это только чтение).
        """
        try:
            user_id = (self.current_user or {}).get("id")
            buckets = gaps.aggregate(user_id=user_id)
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Пробелы для сводки не прочитались: %s" % exc)
            return []
        out = []
        for bucket in buckets or ():
            if not isinstance(bucket, dict) or not bucket.get("is_gap"):
                continue
            label = str(bucket.get("label") or bucket.get("rule") or "").strip()
            if not label:
                continue
            out.append((label, int(bucket.get("count") or 0)))
            if len(out) >= limit:
                break
        return out

    def _dispatch_start_now(self):
        """Старт урока немедленно (кнопка «Начать сейчас» или конец паузы).

        🔴 Порядок важен: id урока читаем ДО _dispatch_cancel — тот чистит
        _dispatch_lesson, и «нажать кнопку» не начинало бы ничего (найдено
        прогоном tests/test_dispatch.py).
        """
        lesson_id = str(getattr(self, "_dispatch_lesson", "") or "")
        self._dispatch_cancel(quiet=True)
        if not lesson_id:
            return False
        if self.lesson.is_active:
            return False
        self._auto_lesson_armed = False
        self._auto_lesson_used = True
        self._quick_reset()
        print("🧭 Диспетчер: старт урока %s" % lesson_id)
        self._lesson_announced = True        # урок уже объявлен в сводке
        self.start_lesson(lesson_id, auto=True)
        return True

    def _dispatch_cancel(self, quiet=False):
        """«Позже»: пауза снята, урок не начат. Ученик может спросить что-то."""
        job = getattr(self, "_dispatch_job", None)
        self._dispatch_job = None
        if job is not None:
            try:
                self.window.after_cancel(job)
            except Exception:
                pass
        lesson_id = getattr(self, "_dispatch_lesson", "")
        self._dispatch_lesson = ""
        if lesson_id and not quiet:
            self.add_message(self.teacher_name,
                             "Хорошо, отложил урок %s. Спроси что-нибудь или "
                             "скажи «давай начнём»." % lesson_id)
            self._quick_reset()
        return None

    def _dispatch_progress(self, text, sender="Вы"):
        """«Что у меня по прогрессу» → статистика словами. Без базы не врём."""
        self.add_message(sender, text)
        self._hide_quick()
        profile = self._active_profile() or {}
        try:
            done = [str(x) for x in (profile.get("completed_lessons") or [])]
        except Exception:
            done = []
        try:
            total = len(list(getattr(self.progress_map, "_lesson_order", []) or []))
        except Exception:
            total = 0
        lines = []
        if done and total:
            lines.append("📊 Пройдено уроков: %d из %d (%d %%)."
                         % (len(done), total, int(round(100.0 * len(done) / total))))
        elif done:
            lines.append("📊 Пройдено уроков: %d." % len(done))
        else:
            lines.append("📊 Пока ни одного урока не пройдено — всё впереди.")
        if done:
            last = self._lesson_data(done[-1]) or {}
            lines.append("🕘 Последний: %s (%s)."
                         % (last.get("title") or done[-1],
                            last.get("code") or done[-1]))
        weak = self._dispatch_weak_rules()
        if weak:
            lines.append("🎯 Слабые правила: %s." % ", ".join(
                "%s (%d)" % (label, count) for label, count in weak))
        else:
            lines.append("🎯 Подтверждённых пробелов пока нет.")
        try:
            words = profile_store.vocabulary_cards((self.current_user or {}).get("id"))
            if words:
                lines.append("📚 В словаре: %d слов." % len(words))
        except Exception:
            pass
        try:
            nxt = self.progress_map.next_lesson(profile)
        except Exception:
            nxt = None
        if nxt:
            data = self._lesson_data(nxt) or {}
            lines.append("➡️ Дальше по плану: %s (%s). Скажи «давай начнём»."
                         % (data.get("title") or nxt, data.get("code") or nxt))
        self.add_message(self.teacher_name, "\n".join(lines))
        return True

    def _dispatch_free(self, text, sender="Вы"):
        """«Давай просто поговорим» → свободное общение (режим free)."""
        self.add_message(sender, text)
        self._hide_quick()
        self._auto_lesson_armed = False
        self._auto_lesson_used = True
        try:
            self.mode = "free"
            self.chat.set_mode("free")
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Режим свободного общения не включился: %s" % exc)
        line = vocab_lines.pick_free(getattr(self, "_free_line", ""))
        self._free_line = line
        self.add_message(self.teacher_name,
                         "%s\nЧтобы вернуться к занятиям, скажи «продолжим»." % line)
        return True

    def _dispatch_ask(self, text, sender="Вы"):
        """Вопрос про английский → ОТВЕТ справочником, урок НЕ начинаем."""
        self.add_message(sender, text)
        self._hide_quick()
        # Урок не взводим и не начинаем: вопрос — это не просьба заниматься
        self._auto_lesson_armed = False
        try:
            self._send_to_teacher(text)
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Ответ на вопрос про язык не ушёл: %s" % exc)
            return False
        return True

    def _maybe_start_auto_lesson(self, text, sender="Вы"):
        """Первая реплика ученика → сразу начинаем следующий урок по карте.

        🔴 05.12.2026: с ДИСПЕТЧЕРОМ это поведение выключено. Раньше ЛЮБАЯ
        первая реплика начинала урок — и нельзя было ни спросить про
        прогресс, ни узнать правило. Теперь урок стартует по явной просьбе
        («давай начнём»), по кнопке или с карты; 🧪-флаг оставлен для тестов.

        Возвращает True, если урок начат (или причина уже сказана): тогда
        реплику дальше не обрабатываем — она уходит в затравку урока, а не в
        обычный диалог. False — всё как раньше (свободное общение).
        """
        if (getattr(config, "DISPATCH_ENABLED", True)
                and not self._test_tail_flag()):
            self._auto_lesson_armed = False
            return False
        if not self._auto_lesson_armed:
            return False
        self._auto_lesson_armed = False
        self._auto_lesson_used = True
        if self.lesson.is_active or not self.profile_ready:
            return False
        try:
            lesson_id = self._viable_lesson()
        except Exception as exc:
            print("⚠️ Автозапуск: урок не определён (%s)" % exc)
            return False
        if not lesson_id:
            return False
        # реплика ученика видна в чате, а дальше Джейн начинает урок
        self.add_message(sender, text)
        print("🎓 Автозапуск: начинаю урок %s" % lesson_id)
        self.start_lesson(lesson_id, student_text=text, auto=True)
        return True

    # -----------------------------------------------------
    # Сверка произношения (см. pronunciation.py)
    # -----------------------------------------------------
    def _remember_pron_reference(self, result, single=False):
        """Запомнить английскую подсказку как эталон для сверки произношения.

        Дальше ученик должен произнести эту фразу в микрофон — тогда программа
        скажет, похоже ли получилось. Работает без модели и без сети.
        """
        if not getattr(config, "PRON_CHECK_ENABLED", True):
            return
        try:
            import pronunciation
            english = result[0] if isinstance(result, list) and result else result
            ref = pronunciation.reference_from_hint(english, single=bool(single))
        except Exception as exc:
            print("⚠️ Эталон произношения не сохранён: %s" % exc)
            return
        self._pron_ref = ref or ""
        self._pron_at = time.monotonic() if self._pron_ref else 0.0

    def _pron_forget(self):
        """Подсказку закрыли — забываем эталон (дальше идёт обычный диалог)."""
        self._pron_ref = ""
        self._pron_at = 0.0
        self._pron_card = None

    def _pronunciation_report(self, text):
        """Сверить услышанное с подсказкой, если она ещё «в силе»."""
        if not getattr(config, "PRON_CHECK_ENABLED", True) or not self._pron_ref:
            return None
        try:
            memory = float(getattr(config, "PRON_MEMORY_SECONDS", 150.0) or 0)
        except (TypeError, ValueError):
            memory = 150.0
        if memory > 0 and (time.monotonic() - self._pron_at) > memory:
            self._pron_forget()               # подсказка устарела
            return None
        try:
            import pronunciation
            return pronunciation.compare(self._pron_ref, text)
        except Exception as exc:
            print("⚠️ Сверка произношения не удалась: %s" % exc)
            return None

    def _show_pronunciation(self, text):
        """Показать вердикт сверки. True — реплику в диалог НЕ отправляем.

        «Похоже» — показываем и продолжаем обычный разговор с Джейн (она
        похвалит и поведёт урок дальше). «Почти»/«Попробуй ещё» — ученик
        остаётся на этой фразе: 🔊 послушать, как надо, и повторить.
        """
        report = self._pronunciation_report(text)
        if report is None or not report.show:
            return False
        if report.verdict == "good":
            self._vocabulary_success()      # +1 к уровню слова (до _pron_forget!)
            self._note_hint()               # подсказка + произнёс вслух = в счёт
            self._pron_forget()
            self.hint_bar.show_note("✅ Похоже! «%s»" % report.reference,
                                    report.reference)
            self._character_state("happy")
            return False
        self.hint_bar.show_note(
            str(report.message) + "\n   нажми на фразу, чтобы послушать, и повтори",
            report.reference)
        self._character_state("thinking")
        return True

    # -----------------------------------------------------
    # Лицо робота: эмоции и реакции
    # -----------------------------------------------------
    def _character_state(self, state=None):
        """Поставить/прочитать состояние лица робота."""
        char = getattr(self, "character", None)
        if char is None or not getattr(char, "available", False):
            return None
        if state is None:
            return getattr(char, "state", None)
        try:
            char.set_state(state)
        except Exception as exc:
            print("⚠️ Робот: состояние не сменилось (%s)" % exc)
        return getattr(char, "state", None)

    def _start_mood_play(self, response):
        """Начать «игру лицом» по тексту ответа: настроение по предложениям.

        Ставит лицо для ПЕРВОГО куска; дальше эмоции меняет колбэк из
        tts.py ровно в момент начала звука каждого следующего куска.
        """
        try:
            import mood as mood_mod
            plan = mood_mod.plan_reply(response)
        except Exception as exc:
            print("⚠️ Настроение не разобрано: %s" % exc)
            plan = None
        self._mood_plan = plan
        if plan is None or not plan.segments:
            self._character_state("speak_story")
            return
        self._character_state(self._mood_state(plan, 0))

    @staticmethod
    def _mood_state(plan, index):
        """Состояние лица для куска плана."""
        try:
            import character_face as cf
            segment = plan.segments[min(index, len(plan.segments) - 1)]
            return cf.state_for_mood(segment.mood, story=plan.story)
        except Exception:
            return "speaking"

    def _mood_speech(self):
        """Параметры speak() для точной синхронизации лица с озвучкой.

        Отдаём озвучке готовые ЧАСТИ реплики: tts сам скажет, когда начинается
        звук каждой (колбэк _on_mood_part). Раньше момент смены эмоции считался
        «символы ÷ скорость речи» и опаздывал до 1-2 секунд.
        """
        plan = self._mood_plan
        if plan is None or not plan.segments:
            return {}
        return {"parts": [seg.text for seg in plan.segments],
                "on_part": self._on_mood_part}

    def _on_mood_part(self, index):
        """Поток озвучки: началась очередная часть реплики → сменить лицо."""
        try:
            self._dispatch(lambda i=index: self._apply_mood_part(i))
        except Exception as exc:
            print("⚠️ Настроение: часть не передана в окно (%s)" % exc)

    def _apply_mood_part(self, index):
        """Главный поток: поставить лицо по куску плана настроения."""
        plan = self._mood_plan
        if plan is None or not plan.segments:
            return
        if index < 0 or index >= len(plan.segments):
            return
        self._character_state(self._mood_state(plan, index))

    def _react_to_analysis(self, result):
        """Реакция на разбор Аналитика: 3 промаха → верный ответ → похвала.

        Сначала УДИВЛЕНИЕ (1.5 с), потом ОДОБРИТЕЛЬНАЯ УЛЫБКА — как договорились.
        """
        try:
            correct = reactions.answer_is_correct(result)
            reaction = self.reactions.record(correct)
        except Exception as exc:
            print("⚠️ Реакция не сработала: %s" % exc)
            return
        if reaction:
            char = getattr(self, "character", None)
            if char is not None and getattr(char, "available", False):
                try:
                    char.play_sequence(reaction.steps)
                except Exception as exc:
                    print("⚠️ Сценарий реакции не запустился: %s" % exc)

    # -----------------------------------------------------
    # Эквалайзер «кто говорит»
    # -----------------------------------------------------
    # Состояния БЕЗ речи (happy / smile / idle …) держат рот ЗАСТЫВШИМ
    # (StateConfig.static_mouth или talk=False). Если озвучка идёт в таком
    # состоянии, ученик СЛЫШИТ речь, а рот стоит — живой баг 26.10.2026:
    # похвала и задание к фото читались «без рта» (лицо было happy, §37/§40).
    _TALKING_FACE = {"happy": "speak_happy", "smile": "speak_happy",
                     "scorn": "speak_happy", "sad": "speak_sad",
                     "angry": "speak_sad", "surprised": "speak_surprised",
                     "thinking": "speak_thinking", "listening": "speaking",
                     "idle": "speaking", "story_end": "speaking"}
    _SPEAKING_STATES = ("speaking", "speak_happy", "speak_sad",
                        "speak_surprised", "speak_thinking", "speak_story")

    def _keep_mouth_moving(self, char):
        """Пока идёт озвучка, лицо обязано быть «говорящим» (§41).

        Иначе рот замирает: у happy/smile/idle static_mouth или talk=False.
        """
        state = getattr(char, "state", None)
        if getattr(self, "_speech_busy", False):
            if state in self._SPEAKING_STATES:
                return
            target = self._TALKING_FACE.get(state)
            if target and self._character_state(target):
                self._face_auto = target
        else:
            # маска, которую мы сами поставили ради речи, — вернуть покой
            auto = getattr(self, "_face_auto", None)
            self._face_auto = None
            if auto and auto == state:
                self._character_state("idle")


    def _visual_tick(self):
        """Опрос громкости: 0..100 от озвучки Джейн и от микрофона ученика.

        Виджет только рисует — сигнал берём из tts.get_level() (Джейн) и
        vad.get_level() (ученик). Цвет эквалайзера показывает говорящего.
        """
        try:
            jane = 0.0
            user = 0.0
            try:
                jane = float(tts.get_level())
            except Exception:
                jane = 0.0
            try:
                if self.recorder.is_recording:
                    user = float(self.vad.get_level())
            except Exception:
                user = 0.0

            if user > 2.0 and user >= jane:
                speaker, level = "user", user
            elif jane > 2.0:
                speaker, level = "jane", jane
            else:
                speaker, level = self._last_speaker, 0.0
            self._last_speaker = speaker
            self.visualizer.update_level(level, speaker)
            self._keep_mouth_moving(getattr(self, "character", None))
            char = getattr(self, "character", None)
            if char is not None and getattr(char, "available", False):
                # не дёргаем лицо, если уровень почти не изменился
                if abs(level - self._last_char_level) > 1.5 or speaker != self._last_char_speaker:
                    self._last_char_level = level
                    self._last_char_speaker = speaker
                    char.set_level(level, speaking=(speaker == "jane" and level > 2.0))
        except Exception as exc:
            print("⚠️ Эквалайзер: %s" % exc)
        try:
            self.window.after(45, self._visual_tick)   # ~22 кадра/с (дёшево)
        except Exception:
            pass

    # =====================================================
    # §103 (02.12.2026): «послушать рассказ ещё раз»
    # =====================================================
    def _story_lines(self):
        """Строки рассказа урока-аудирования (пробелы схлопнуты, пустых нет)."""
        payload = getattr(self, "_lesson_payload", None) or {}
        lines = [" ".join(str(item).split())
                 for item in (payload.get("story") or ())]
        return [line for line in lines if line]

    def _story_bar_sync(self):
        """Полоса «послушать рассказ ещё раз»: видна, пока пересказ не сдан.

        Решение ученика 02.12.2026: повтор — только ПО ЖЕЛАНИЮ и только пока
        задание живо. После зачёта полоса прячется: слушать вместо пересказа
        учёбы не даёт.
        """
        bar = getattr(self, "story_bar", None)
        if bar is None:
            return
        if (getattr(self, "_lesson_payload", None) or {}).get("listen_steps"):
            bar.hide()         # §184: фраза уже прозвучала перед вопросом
            return
        ready = bool(self._story_lines())
        ready = ready and bool(getattr(self, "_story_narrated", False))
        ready = ready and not bool(getattr(self, "_story_retold", False))
        if ready:
            bar.show(getattr(self, "_story_plays", 0))
        else:
            bar.hide()

    def _replay_story(self):
        """Кнопка «послушать ещё раз»: только строки рассказа.

        Просьбу «now tell me this story back» НЕ повторяем: она уже звучала,
        а в каждом повторе звучала бы как новое задание.
        """
        lines = self._story_lines()
        if not lines or getattr(self, "_story_retold", False):
            return
        self._story_plays = getattr(self, "_story_plays", 0) + 1
        print("\U0001F501 Рассказ говорю повторно: раз %d" % self._story_plays)
        bar = getattr(self, "story_bar", None)
        if bar is not None:
            bar.set_busy(True)

        def _done():
            # колбэк приходит из фонового потока озвучки
            def _ui():
                if bar is not None:
                    bar.set_busy(False)
                self._story_bar_sync()
            try:
                self._dispatch(_ui)
            except Exception:
                _ui()

        self._say("\n\n".join(lines), on_done=_done)

    def _listen_step_line(self):
        """§184: фраза рассказа для аудирования «слушаем по фразе».

        Номер фразы = сколько заданий уже зачтено: 0 -> фраза 1, 1 -> фраза 2.
        Фраз больше нет (последний вопрос «О чём рассказ?») — пусто.
        """
        lines = self._story_lines()
        if not lines:
            return ""
        session = self.lesson.current()
        done = int(getattr(session, "tasks_done", 0) or 0)
        if done >= len(lines):
            return ""
        print("🎧 §184: фраза %d из %d — перед вопросом" % (done + 1,
                                                           len(lines)))
        return lines[done]

    def _story_narration(self, response):
        """Текст рассказа урока-аудирования — когда модель его не сказала.

        Живой урок 1.5 (01.12.2026): «I will tell you a short story» — и
        тишина. Ученик выпытывал: «what is the story?», «where is your story?»,
        «and what I should to do with it». Рассказ лежит в материале урока,
        поэтому говорим его САМИ, сразу после объявления, и сразу просим
        пересказ. Пустая строка — рассказ уже прозвучал (модель успела)
        или его нет вовсе.
        """
        # 🔴 §146.2 (07.12.2026, живой урок 3.1): в уроке-РАССКАЗЕ задания
        # «перескажи» НЕТ — идёт опрос по содержанию. А приложение
        # добавляло к реплике модели «🎧 Слушай рассказ — потом расскажи
        # его сам». Ученик: «не надо такое задание в этом уроке».
        session_now = self.lesson.current()
        _mat_now = (self._material_of(getattr(session_now, "lesson_id", ""))
                    if session_now is not None else None) or {}
        # §167: у АУДИРОВАНИЯ рассказ есть, и пересказ — задание, поэтому
        # блок «рассказ уже рассказан, спрашивай вопросы» здесь не работает.
        # §184 (17.12.2026): «слушаем по фразе» — одна фраза перед своим вопросом
        # (пересказа всего рассказа нет, памяти не нужно). Проверка СТОИТ
        # ПЕРВОЙ: ниже «урок-рассказ — не наш случай» отдал бы пустоту.
        if _mat_now.get("listen_steps"):
            return self._listen_step_line()
        if _mat_now.get("quiz") and not _mat_now.get("retell"):
            return ""
        lines = self._story_lines()
        if not lines or getattr(self, "_story_narrated", False):
            return ""
        heard = set(re.findall(r"[a-z']+", str(response or "").lower()))
        told = 0
        for line in lines:
            head = re.findall(r"[a-z']+", line.lower())[:4]
            same = sum(1 for word in head if word in heard)
            if head and same >= min(3, len(head)):
                told += 1
        self._story_narrated = True
        if told >= 2:
            print("🎧 Рассказ уже в ответе модели — свой не говорим")
            return ""
        print("🎧 Говорю рассказ сам: %d фраз из материала" % len(lines))
        try:
            self.add_message(self.teacher_name,
                             "🎧 Слушай рассказ — потом расскажи его сам"
                             " (по-английски или по-русски).")
        except Exception:
            pass
        ask = "\n\nNow tell me this story back, please — in English or in Russian."
        return "\n\n".join(lines) + ask

    def _on_response(self, user_text, response):
        """Ответ получен: озвучиваем, гасим эквалайзер, готовим повтор.

        Здесь же закрываем занятие, если ученик набрал нужное число реплик —
        делаем это ПОСЛЕ ответа Джейн, чтобы последняя реплика успела прозвучать.
        """
        # Ответ пришёл — отложенный итог урока больше не «ждёт модель»
        # (покажем его, когда речь доиграет: см. _finish_speech).
        self._reply_in_flight = False
        session = self.lesson.current()
        # ЭКЗАМЕН закрываем в _on_analysis: там уже посчитан балл последнего
        # ответа (разбор Аналитика приходит после ответа преподавателя).
        exam = self._exam_session()
        if (session is not None and session.is_active and session.should_finish
                and exam is None):
            # §32: итог НЕ встаёт перед озвучкой этого ответа. Поднимаем флаг
            # «ответ ещё звучит» — покажет итог _finish_speech.
            self._reply_in_flight = True
            self._credit_rest_tasks(session)
            # credit_rest мог сам закрыть сессию (задания кончились) —
            # тогда finish() промолчал бы и итог НЕ показался бы
            if session.is_active:
                self.lesson.finish()
            else:
                self.lesson.credit_finished()

        # §101 (01.12.2026): урок-аудирование. Модель объявила «сейчас
        # расскажу историю» и замолчала: ученик выпытывал рассказ вопросами.
        # Сказал «сейчас» — рассказываем СРАЗУ и САМИ: текст есть в материале.
        narration = self._story_narration(response)
        if narration:
            if (self._lesson_payload or {}).get("listen_steps"):
                # §184: фраза звучит ПЕРЕД вопросом учителя
                response = ((narration + "\n\n" + response) if response
                            else narration)
            else:
                response = ((response + "\n\n") if response else "") + narration
        # «актёрская игра»: настроение её собственного текста
        self._start_mood_play(response)
        # «конец рассказа» — ТОЛЬКО в контексте рассказа (не любой длинный ответ)
        is_story = bool(self._story_context
                        and self._mood_plan is not None
                        and self._mood_plan.story)
        mark = self._jane_mark
        def _after_speech(m=mark, story=is_story):
            # «доиграла»: для рассказа — закрыть глаза на 3 с (конец истории)
            self._dispatch(lambda: self._finish_speech(m, story))

        self._say(response, on_done=_after_speech, **self._mood_speech())
        self.visualizer.reset()

    def _finish_speech(self, mark, story):
        """Речь Джейн закончилась: кнопка повтора и «конец рассказа»."""
        # Последняя реплика урока досказана — теперь можно показать итог
        # и задание с фото (живой баг 25.10.2026: они влезали раньше).
        self._run_deferred_finish()
        # §103: рассказ доиграл — теперь видно, что его можно послушать ещё
        self._story_bar_sync()
        if mark:
            try:
                self.chat_view.enable_replay(mark)
            except Exception:
                pass
        if not story:
            # обычный ответ досказан: возвращаем спокойное лицо, иначе
            # робот остаётся с радостным выражением до следующего события
            plan = self._mood_plan
            if plan is not None and any(s.mood != "neutral" for s in plan.segments):
                self._mood_plan = None
                self._character_state("idle")
            # §161: похвала прозвучала — иногда тёплая улыбка. Состояние
            # smile само гаснет через 1,2 с и возвращается в покой.
            if getattr(self, "_smile_after_speech", False):
                self._smile_after_speech = False
                if self._character_state("smile"):
                    print("😊 Робот улыбнулся на верный ответ")
            return
        # досказала историю — закрывает глаза на пару секунд (STORY_END).
        # Защита от повтора: колбэк окончания речи может прийти дважды
        # (например, при повторном прослушивании) — иначе 3 секунды
        # запускались бы заново.
        now = time.monotonic()
        char = getattr(self, "character", None)
        if char is not None and getattr(char, "state", None) == "story_end":
            return
        if now - self._story_end_at < 6.0:
            return
        self._story_end_at = now
        self._mood_plan = None              # план больше не нужен
        self._character_state("story_end")

    def _replay_reply(self, text):
        """Кнопка «прослушать повторно»: озвучить ту же реплику заново.

        План настроения строим заново — повтор звучит с той же «игрой лицом».
        """
        self._start_mood_play(text)
        self._say(text, **self._mood_speech())

    # -----------------------------------------------------
    # Озвучка недоступна (edge-tts иногда отвечает 403)
    # -----------------------------------------------------
    def _notify_no_voice(self):
        """Один раз сообщить, что озвучка не работает, — чтобы не было загадки."""
        if getattr(self, "_voice_warned", False):
            return
        self._voice_warned = True
        reason = ""
        try:
            reason = tts.last_failure or ""
        except Exception:
            reason = ""
        hint = "🔇 Озвучка не работает (%s). Текст и уроки — в порядке." % (
            reason or "нет ответа от edge-tts")
        self.info_bar.set_analysis(hint)
        self._set_status("● Без озвучки", "warn")

    def _clear_no_voice(self):
        """Озвучка снова работает — снять предупреждение."""
        if getattr(self, "_voice_warned", False):
            self._voice_warned = False
            self.info_bar.set_analysis("")
            self._refresh_status()

    # =====================================================
    # «Учительский» вид: разбор Аналитика и план урока
    # =====================================================
    def _on_analysis(self, result):
        """Разбор Аналитика → тонкая строка (не в чат) + реакция робота."""
        self.info_bar.set_analysis(self._analysis_text(result))
        self._react_to_analysis(result)
        # ошибки копятся для ИТОГА занятия (по ходу ученику не показываем)
        if result and result.get("ok"):
            errors = result.get("errors") or []
            if errors:
                self._note_corrections(errors, stage="анализ")
        # §77: подсветить ошибки в самой реплике ученика (красным).
        self._highlight_mistakes(result)
        # §36: разбор решает, сдано ли ТЕКУЩЕЕ задание урока (вариант Б)
        self._reask_done_this_turn = False
        self._task_from_analysis(result)
        # §160: вопросы банка кончились, а урок открыт — закрываем, а не
        # ждём ответа на вопрос, которого никто не задал.
        if not getattr(self, "_reask_done_this_turn", False):
            self._quiz_close_if_exhausted()
        # §36b: если задание ждёт ПОВТОРА — попросить его самим (модель молчит)
        # §87: в части «вопросы по сцене» повтор просит УЧИТЕЛЬ — разбор идёт
        # ДО его ответа, и второй пузырь «Say it once more» был бы ровно тем
        # дублем, на который пожаловался ученик (живой урок city/4.2).
        if not getattr(getattr(self, "chat", None), "last_prechecked", False):
            self._ask_repeat_if_needed()
        # Б1-38: если это был ответ на ПОСЛЕДНИЙ вопрос сцены — разбор уже
        # есть, значит можно переходить к фразам (и только теперь).
        self._resume_phrases_after_scene()
        # ЭКЗАМЕН: разбор пришёл — теперь можно поставить балл за ответ
        step = self._exam_score_answer(result)
        if step is not None and step.get("finished"):
            self._finish_exam()          # 10-й ответ: итог и запись в профиль

    def _rule_card(self, rule, right="", wrong=""):
        """Карточка правила для клика по красному куску реплики (§79).

        Тексты правил лежат в data/cards_a2.json и написаны человеком
        (решение 67) — модель их не сочиняет. Если карточки для этого
        правила нет, возвращаем None: окно честно скажет, что правила
        пока нет, вместо выдуманного объяснения.
        """
        try:
            card = cards.pick(rule, wrong, right)
        except Exception as exc:
            print("⚠️ Карточки правил сбились: %s" % exc)
            return None
        if card is None:
            print("📖 Карточки для правила нет: %s" % (rule or "—"))
            return None
        print("📖 Карточка правила: %s (%s)" % (card.get("id"), rule or "—"))
        return card

    def _highlight_mistakes(self, result):
        """Красит ошибочные куски в последней реплике ученика (§77).

        Решение ученика 12.11.2026: при ошибке — выделение, клик и карточка
        с правилом. Здесь только ПЕРВЫЙ шаг — выделение. Куски ищутся по
        словам в ТЕКСТЕ ЕГО ЖЕ РЕПЛИКИ (photo_check.spans_for_changes),
        поэтому подчёркивается то, что он правда сказал: выдуманную правку
        Аналитика покрасить нечем (живой урок 11.11.2026 — он возвращал
        слова, которых ученик не говорил).

        НЕ красим: в chat-уроке и на экзамене правок по ходу нет — там
        «молчим и копим» (§77), подсветка была бы той же правкой, только
        картинкой.
        """
        if not result or not result.get("ok"):
            return 0
        errors = result.get("errors") or []
        if not errors:
            return 0
        session = self.lesson.current()
        if session is None or not getattr(session, "is_active", False):
            return 0
        if not lesson_mod.corrects_on_the_fly(
                getattr(session, "lesson_type", "")):
            return 0
        text = getattr(self, "_last_student_text", "") or ""
        if not text.strip():
            return 0
        # 🔴 01.12.2026 (живой урок 1.1): в части «вопросы по сцене» форма
        # НЕ правится (§90, вариант Б) — значит и КРАСНЫМ её красить нельзя.
        # Ученик видел подсветку на верном ответе «tom said hello»
        # («said -> say»). Промах по СЛОВУ красить можно: это нехватка
        # слова, а не форма.
        # getattr: у заглушек в тестах этого метода нет (§85).
        form_silent = getattr(self, "_form_silent", None)
        if form_silent is not None and form_silent(session):
            payload = getattr(self, "_lesson_payload", None)
            keep = [item for item in errors
                    if isinstance(item, dict)
                    and lesson_mod.word_misses([item], payload)]
            print("🖍️ Вопросы по сцене: крашу только промахи по СЛОВУ"
                  " (%d из %d)" % (len(keep), len(errors)))
            errors = keep
            if not errors:
                return 0
        try:
            # with_rule=True: вместе с куском отдаём правило ошибки (§79),
            # чтобы клик по красному открыл карточку правила.
            spans = photo_check.spans_for_changes(text, errors, with_rule=True)
        except Exception as exc:
            print("⚠️ Подсветка ошибок сбилась: %s" % exc)
            return 0
        if not spans:
            return 0
        mark = self.chat_view.last_user_mark()
        if not mark:
            return 0
        try:
            done = self.chat_view.mark_message(mark, spans)
        except Exception as exc:
            print("⚠️ Подсветка не применилась: %s" % exc)
            return 0
        print("🖍️ Подсветил ошибок в реплике: %d (покрашено %s, правил %s)"
              % (len(spans), done, len([x for x in spans if len(x) > 3 and str(x[3]).strip()])))
        return len(spans)


    @staticmethod
    def _analysis_text(result):
        """Короткая подпись разбора: что ученик сделал, статус, ошибки, тема."""
        if not result or not result.get("ok"):
            return ""
        parts = [MOVE_TYPE_RU.get(result.get("move_type"),
                                  result.get("move_type") or "—")]
        status = MOVE_STATUS_RU.get(result.get("move_status"))
        if status:
            parts.append(status)
        errors = result.get("errors") or []
        if errors:
            parts.append("ошибок %d" % len(errors))
        topics = result.get("topics") or []
        if topics:
            parts.append(str(topics[0]))
        return " · ".join(str(p) for p in parts if p)

    def _on_plan(self, plan_text):
        """План урока построен → показать фокус урока в строке (не в чат)."""
        self.info_bar.set_plan(self._plan_info_text(plan_text))

    @staticmethod
    def _plan_info_text(plan_text):
        """Из текста плана берём первую строку («Focus: …») без префикса."""
        plan_text = str(plan_text or "").strip()
        if not plan_text:
            return ""
        first = plan_text.splitlines()[0].strip()
        if first.lower().startswith("focus:"):
            first = first.split(":", 1)[1].strip()
        return first


    # =====================================================
    # §105 (02.12.2026): ОЧЕРЕДЬ РЕПЛИК БОТА
    # =====================================================
    # Правило ученика: «если появляется следующее задание — сначала доскажи
    # ВСЁ про прошлое, и только потом начинай новое задание».
    #
    # Что было: каждая реплика уходила в свой поток, а `tts.speak()` в начале
    # ГЛУШИТ предыдущую. Отсюда два живых безобразия: похвала за прошлое
    # задание звучала ПОСЛЕ объявления следующего (её откладывал
    # `_say_after_current`, а новое объявление уже успевало начаться), и речь
    # рвалась на полуслове.
    #
    # Что стало: одно место (`_say`) кладёт реплику в ОЧЕРЕДЬ, один поток
    # говорит их строго по порядку и НИКОГДА не обрывает начатую.

    def _say(self, text, on_done=None, parts=None, on_part=None, rate=None):
        """Поставить реплику в очередь озвучки (порядок гарантирован).

        on_done вызывается (в фоне рабочего потока) сразу после того, как
        звук ЭТОЙ реплики доиграл; UI-обновления внутри него обязаны уйти
        через dispatch в главный поток.

        parts / on_part — части реплики и колбэк «началась часть № N»: по нему
        лицо робота меняет эмоцию ровно вместе со звуком (см. _mood_speech).

        rate — НЕОБЯЗАТЕЛЬНО: скорость на эту реплику ("-50%" — вдвое
        медленнее). Нужно для медленного повтора слова по клику.
        """
        if not text:
            if on_done:
                try:
                    on_done()
                except Exception:
                    pass
            return
        item = {"text": text, "on_done": on_done, "parts": parts,
                "on_part": on_part, "rate": rate}
        self._speech_busy = True
        q = getattr(self, "_speech_q", None)
        if q is None:
            # старые сборки и заглушки в тестах: говорим сразу, как раньше
            self._speak_item(item)
            return
        q.put(item)

    def _speech_worker(self):
        """Единственный поток озвучки: берёт реплики из очереди по порядку.

        Реплику НЕ прерывает: начатую фразу всегда досказывает до конца —
        иначе теряется смысл (похвала за прошлое задание после объявления
        нового). Очередь чистит только ученик: взял слово — см.
        `_speech_flush`.
        """
        while True:
            item = self._speech_q.get()
            if item is None:
                return
            try:
                self._speak_item(item)
            except Exception as exc:          # noqa: BLE001 — звук некритичен
                print("⚠️ Озвучка из очереди сорвалась: %s" % exc)
            try:
                if self._speech_q.empty():
                    self._speech_busy = False
            except Exception:
                pass
            if item.get("on_done") is not None:
                try:
                    item["on_done"]()
                except Exception:
                    pass

    def _speak_item(self, item):
        """Произнести ОДНУ реплику (зовётся только из потока очереди)."""
        text = item.get("text") or ""
        if not text:
            return
        u = self.current_user or {}
        ok = tts.speak(text, name=u.get("name"), name_latin=u.get("name_latin"),
                       parts=item.get("parts"), on_part=item.get("on_part"),
                       rate=item.get("rate"))
        if ok is False:
            # Джейн не смогла озвучить (например, edge-tts ответил 403)
            self._dispatch(self._notify_no_voice)
        else:
            self._dispatch(self._clear_no_voice)

    def _speech_flush(self, why=""):
        """Ученик взял слово: гасим речь и выбрасываем НЕСКАЗАННОЕ.

        Зовётся при начале записи и при отправке реплики. Выбрасываем
        именно ОЧЕРЕДЬ: после новой реплики ученика старые отложенные
        строки («доскажи про прошлое задание») уже не к месту — модель
        ответит заново и в правильном порядке.
        """
        dropped = 0
        q = getattr(self, "_speech_q", None)
        if q is not None:
            while True:
                try:
                    q.get_nowait()
                    dropped += 1
                except queue.Empty:
                    break
        tts.stop()
        if dropped:
            print("🔇 Очередь реплик сброшена: %d%s"
                  % (dropped, (" (%s)" % why) if why else ""))

    # Примечание: _say объявлен выше (в блоке обратной связи), здесь пусто.

    def _on_recording_changed(self, recording):
        # запись идёт из окна повторения — подсветить кнопку и там
        panel = self.vocab_panel
        if panel is not None:
            try:
                panel.set_recording(recording)
            except Exception:
                pass
        self.control_bar.set_recording(recording)
        # слушает ученика: улыбка, кивки, моргание
        self._character_state("listening" if recording else "idle")

    def _on_recognized(self, text, lang):
        # 🔴 01.12.2026 (жалоба ученика): «я произношу правильно, а он
        # не распознаёт имена Том и Анна». Подсказки Whisper тут уже стояли и
        # не спасли: «dam», «doom» — настоящие английские слова. Правим
        # УСЛЫШАННОЕ по контексту урока (stt_context).
        text = self._fix_stt_by_context(text)
        self._hide_quick()          # сказал голосом — стартовые кнопки ушли
        self.current_lang = lang
        self.chat.set_language(lang)
        # открыто окно повторения — сказанное идёт В НЕГО, а не в чат
        # 🔴 §147 (07.12.2026, жалоба ученика: «нет голосового ввода, я
        # говорю, а слова не пишутся»). Микрофон работал: в логе видно
        # «Запись начата → Распознано», а дальше «🤐 Повторение: услышал
        # … не слово карточки» — голос забирала ОТКРЫТАЯ страница «Слова»,
        # оставшаяся от прошлого захода. В уроке она перехватывать не
        # должна: закрываем её и пускаем реплику в урок.
        panel = self.vocab_panel
        if panel is not None and panel.is_open:
            if (getattr(self, "words_page_ctrl", None) is None
                    and self._lesson_is_running()):
                print("🚪 §147: страница «Слова» мешала уроку — закрываю")
                self._destroy_vocab_panel()
            else:
                panel.accept_text(text)
                return
        # 🔴 05.12.2026: голосом — тоже сначала ДИСПЕТЧЕР (как текстом).
        if self._open_words_on_request(text):
            return
        if self._route_request(text, "Вы (голос)"):
            return
        # первая реплика голосом тоже запускает урок (до проверки языка)
        if self._maybe_start_auto_lesson(text, "Вы (голос)"):
            return
        # сказал по-русски — тоже показываем подсказку, а не пишем в чат
        if self._wants_translation(text):
            self._show_translation_hint(text)
            return
        # сверка произношения: ученик произносит фразу из подсказки
        if self._show_pronunciation(text):
            return
        # §67 (03.11.2026, расширено 10.11.2026): в занятии распознанное НЕ
        # уходит в чат само — кладём в поле. Ученик видит, что услышал
        # микрофон, правит и жмёт «✔ Отправить озвученное» (или Enter).
        if self._voice_draft(text):
            return
        self.add_message("Вы (голос)", text)
        self._handle_text(text)

    def _words_page_card(self):
        """Карточка текущего пункта урока слов на странице «Слова».

        05.12.2026: урок слов идёт СТРАНИЦЕЙ, и `self.vocab.current()` — это
        карточка обычного повторения (в этом заходе она не начиналась).
        Для подсказок распознаванию нужна именно карточка урока.
        """
        ctrl = getattr(self, "words_page_ctrl", None)
        if ctrl is None:
            return None
        try:
            return ctrl.current()
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Карточка урока слов для STT не прочиталась: %s" % exc)
            return None

    def _waiting_phrases(self):
        """Фразы, которые урок ЖДЁТ прямо сейчас (05.12.2026).

        Живая жалоба ученика: говорил «Hi, Tom!», а микрофон писал «hi dam».
        У урока слов НЕТ материала в data/lessons_*.json, поэтому имена из
        его фраз не попадали ни в подсказку Whisper, ни в пост-правку.
        Берём ВСЕ контексты пункта: на экране один, но «Tom» и «Anna» лежат
        в трёх — ученик вправе назвать любое имя, которое урок дал.
        """
        out = []
        try:
            session = self.lesson.current() if self.lesson else None
        except Exception:
            session = None
        item = None
        if session is not None:
            try:
                item = session.word_current()
            except Exception:
                item = None
        if isinstance(item, dict):
            for phrase in (item.get("contexts") or ()):
                out.append(phrase)
            out.append(item.get("context"))
            out.append(item.get("en"))
            out.append(item.get("example"))
        card = self._vocab_stt_card()
        if card:
            out.extend([card.get("target"), card.get("example"),
                        card.get("en"), card.get("gap")])
        return [str(x).strip() for x in out if str(x or "").strip()]

    def _phrase_stt_names(self):
        """Имена из фразы, которую урок ждёт (Tom, Anna) — подсказка STT.

        Замер 24.11.2026 (tools/stt_eval.py): с подсказкой имя верное 15/15,
        без подсказки — 0/15 («and took» вместо «Ann took»). Имена кладём
        ПЕРВЫМИ: длинный список размывает подсказку.
        """
        try:
            return stt_context.names_in(self._waiting_phrases())[:4]
        except Exception as exc:                     # noqa: BLE001
            print("⚠️ Имена из фразы не собрались: %s" % exc)
            return []
    def _fix_stt_by_context(self, text):
        """Пост-правка распознавания по контексту УРОКА (01.12.2026).

        Правило ученика: «мой голосовой ввод сравнивался бы с контекстом
        текста урока — если я говорю Tom, значит это Tom, а не Dam».
        Имена берём из сцены, вопросов, рассказа и ФРАЗЫ, которую урок ждёт.
        Служебные слова (him, me, the) не трогаем никогда, иначе «him»
        превращалось бы в «Tom». Нет контекста вовсе — текст не трогаем.
        """
        value = str(text or "")
        if not value.strip():
            return value
        try:
            session = self.lesson.current() if self.lesson else None
        except Exception:
            session = None
        material = {}
        if session is not None and getattr(session, "is_active", False):
            try:
                material = self._material_of(session.lesson_id) or {}
            except Exception as exc:
                print("⚠️ Контекст урока для STT не прочитался: %s" % exc)
                material = {}
        # 🔴 05.12.2026 (жалоба ученика «Tom -> dam»): у урока слов и у
        # карточки повторения материала в data/lessons_*.json НЕТ, и раньше
        # функция выходила здесь, не поправив НИЧЕГО. Контекст — это и фраза,
        # которую урок ждёт прямо сейчас («Hi, Tom!»).
        phrases = self._waiting_phrases()
        if not material and not phrases:
            return value
        # вопрос, который прозвучал сейчас, — у контроллера (там же §71)
        try:
            question = str(getattr(self.chat, "_last_question", "") or "")
        except Exception:
            question = ""
        names, words = stt_context.collect(material, question, phrases)
        # 🔴 06.12.2026 (§140): СВОЁ имя ученика неприкосновенно. Живой урок
        # 3.1: он сказал «My name is Damil», а приложение записало
        # «damil -> Tom» — имя ученика подменилось именем из сцены.
        # Имя берём из ПРОФИЛЯ (name_latin), а не из кода: у каждого своё.
        try:
            own = user_manager.get_user(
                (self.current_user or {}).get("id")) or {}
            own_name = str(own.get("name_latin") or "").strip()
            if own_name:
                words = list(words) + [own_name]
        except Exception as exc:
            print("⚠️ Своё имя для STT не прочиталось: %s" % exc)
        fixed, fixes = stt_context.fix(value, names, words, question)
        if fixes:
            print("🔧 Контекст урока: %s"
                  % ", ".join("%s -> %s" % pair for pair in fixes))
        return fixed

    def _voice_draft(self, text):
        """Показать распознанное В ПОЛЕ, а не отправлять вслепую (§67).

        Ученик (03.11.2026, повторно 10.11.2026): сперва вижу, что услышал
        микрофон; верно — «✔ Отправить озвученное» (или Enter), неверно —
        правлю руками или стираю и говорю заново. Раньше так было ТОЛЬКО в
        сценах, а в обычном уроке распознанное улетало в чат сразу: ученик
        видел «i want to fail with that car», и приходилось повторять фразу.
        Возвращает True, если текст ушёл в поле.
        """
        ctrl = getattr(self, "lesson", None)
        try:
            session = ctrl.current() if ctrl is not None else None
        except Exception:
            session = None
        if session is None or not session.is_active:
            return False
        text = str(text or "").strip()
        if not text:
            return False
        # Русская речь — это просьба о переводе, её место в подсказке,
        # а не в поле ответа (её проверили выше, здесь страховка).
        # §104: кроме урока-пересказа — там русская речь и есть ответ.
        off = getattr(self, "_translation_off", None)
        if translate.has_cyrillic(text) and not (off and off()):
            return False
        try:
            self.input_bar.set_text(text)
            self.input_bar.set_voice_draft(True)
            self.input_bar.focus_input()
            print("📝 Распознано %.40r — в поле на проверку" % text)
        except Exception as exc:
            print("⚠️ Черновик распознавания не показан: %s" % exc)
            return False
        return True

    def _on_server_state(self, state, message):
        self.server_state = state
        self.server_ready = (state == "ready")
        # §162: модель грузится ~60 с — робот говорит, что не висит.
        if state == "ready":
            _progress_hide(self, BUBBLE_WAKE)
        elif state in ("loading", "starting"):
            _progress_show(self, BUBBLE_WAKE)
        self._refresh_status()
        self._refresh_input_state()
        if self.server_ready and not (self._auto_lesson_armed
                                       or self._auto_lesson_used):
            # модель готова — урок можно начинать (если ещё не взведён)
            self.window.after(300, lambda: self._arm_auto_lesson())
        return state

    def _stt_hotwords(self):
        """Слова-подсказки для Whisper: имя ученика и слово из карточки.

        Имена — главная «жертва» распознавания («Дамиль» легко услышать как
        что-то другое). В окне повторения добавляем ЦЕЛЕВОЕ слово и пример:
        Whisper режет составные слова («flatbread» слышит как «flat bread»),
        а с подсказкой он знает, какое слово ждут (замер и жалоба 27.10.2026).
        Возвращаем строку через запятую; вызывается из фонового потока
        распознавания, поэтому только ЧИТАЕМ данные.
        """
        u = self.current_user or {}
        parts = [u.get("name"), u.get("name_latin")]
        # 🔴 05.12.2026: имена из фразы, которую урок ждёт («Hi, Tom!»).
        # Раньше их не было, и «Tom» приходило как «dam» / «dom».
        parts.extend(self._phrase_stt_names())
        card = self._vocab_stt_card()
        if card:
            parts.append(card.get("en"))
            parts.append(card.get("example"))
        parts.extend(self._scene_stt_words())
        parts.extend(self._lesson_stt_words())
        parts.extend(self._picture_stt_words())
        parts.extend(self._my_stt_words())
        # 24.11.2026: без повторов и не длиннее STT_HOTWORDS_MAX.
        # Замер tools/stt_eval.py: длинная подсказка РАЗМЫВАЕТ имена
        # («Ann» 0/15 -> 15/15 при короткой), поэтому имя не должно
        # тратиться дважды (name и name_latin часто совпадают).
        out, seen = [], set()
        for item in parts:
            text = str(item or "").strip()
            key = text.lower()
            if not text or key in seen:
                continue
            seen.add(key)
            out.append(text)
        return ", ".join(out)

    def _picture_stt_words(self):
        """Ключевые слова фото-задания — подсказка распознаванию.

        Живой урок 15.11.2026: в задании «опиши фото» подсказок не было ВООБЩЕ
        (урок к этому моменту закрыт, а сцены нет), и Whisper писал
        «balanced tower» вместо «balance tower» — семь реплик подряд.
        У фото в pictures.json есть поле points («desks», «chairs»…) — отдаём.
        """
        task = getattr(self, "_picture", None) or {}
        points = task.get("points") if isinstance(task, dict) else None
        out = []
        for item in (points or ()):
            text = " ".join("".join(ch for ch in str(item)
                                   if ch.isalpha() or ch == " ").split())
            if len(text) > 2 and text not in out:
                out.append(text)
        return out[:12]

    def _my_stt_words(self):
        """СВОИ слова ученика для распознавания (data/stt_words.txt).

        Имена и названия модель не угадывает: «Balance Tower» (башня в
        Астрахани) превращалась в «balanced tower», «balancing tower» и
        «Balenci Tower» — 7 реплик подряд, ученик злился справедливо.
        Замер на его же записях (logs/stt, 7 файлов, tools — не нужен):
           beam=1, без подсказок:  Balanced Tower   (неверно)
           beam=5, без подсказок:  Balanced Tower   (неверно, +0,1 с)
           beam=1 + подсказка:     Balance Tower    (верно, 6 из 7)
        То есть дело НЕ в жадном поиске, а в отсутствии подсказки.

        Файл читается при каждом распознавании, но кэшируется по времени
        изменения: правишь список — приложение перечитывает само, без
        перезапуска. Формат: одна фраза в строке, «#» — комментарий.
        """
        path = os.path.join(getattr(config, "BASE_DIR", "."), "data",
                           "stt_words.txt")
        try:
            stamp = os.path.getmtime(path)
        except OSError:
            return []
        cached = getattr(self, "_stt_words_cache", None)
        if cached and cached[0] == stamp:
            return list(cached[1])
        out = []
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if line not in out:
                        out.append(line)
        except OSError as exc:
            print("⚠️ Свои слова для распознавания не прочитаны: %s" % exc)
            return []
        out = out[:40]
        self._stt_words_cache = (stamp, out)
        return list(out)


    def _material_stt_names(self, session):
        """ИМЕНА из материала урока — подсказка распознаванию (§89.1).

        Живой урок 21.11.2026 (city/4.3). Вопрос «Which phone did Ann take?»,
        ученик говорит «Ann took a black phone», а Whisper пишет «n took a
        black phone», «and took a black phone», «n, duke, and black phone» —
        четыре реплики подряд. Замер на ЕГО ЖЕ записях (logs/_probe_ann.txt):
            как сейчас (без подсказки): "N took a black phone."   НЕВЕРНО
            beam=5:                     "N took a black phone."   НЕВЕРНО
            модель medium:              "N took a black phone."   НЕВЕРНО
            подсказка "Ann":            "Ann took a black phone"  ВЕРНО (8 из 10)
        То есть дело НЕ в модели и НЕ в поиске, а в отсутствии подсказки: имя
        «Ann» не встречается нигде, кроме сцены и вопроса, а в подсказку шли
        только фраза повтора, дрилл и тема.

        Берём имена действующих лиц сцены и имена собственные из вопросов (не
        первое слово вопроса: там «Which», «What»). Пусто — материал не найден.
        """
        out = []
        try:
            material = self._material_of(getattr(session, "lesson_id", ""))
        except Exception as exc:
            print("⚠️ Имена урока не прочитались: %s" % exc)
            return []
        if not material:
            return []
        for row in (material.get("scene") or ()):
            if not isinstance(row, dict):
                continue
            who = " ".join(str(row.get("who") or "").split())
            if who and who not in out:
                out.append(who)
        for question in (material.get("ask") or ()):
            parts = str(question or "").split()
            for index, word in enumerate(parts):
                word = "".join(ch for ch in word if ch.isalpha() or ch == "'")
                if index == 0 or len(word) < 3 or not word[:1].isupper():
                    continue
                if word.lower() in ("english", "russian"):
                    continue
                if word not in out:
                    out.append(word)
        return out[:8]

    def _lesson_stt_words(self):
        """Слова ИДУЩЕГО УРОКА — подсказка распознаванию (§76).

        Долг №3 из §72: подсказки были только у сцен, и в обычном уроке
        Whisper резал слова на слух. Живой урок city/3.3 (11.11.2026):
        ученик три раза сказал «sell», а в лог пришло «cell», «seal»,
        «till», «c.e.l.» — и код три раза просил повторить «sell», которого
        распознавание не слышало. Ученик: «слова не считывались правильно
        из-за отсутствия контекста».

        Отдаём то, что урок и так ЖДЁТ: фразу для повтора, фразу разминки и
        слова темы. Только урок (не сцена — у неё свой список).
        """
        session = None
        try:
            session = self.lesson.current()
        except Exception:
            session = None
        if session is None or not getattr(session, "is_active", False):
            return []
        if getattr(session, "is_scene", False):
            # 24.11.2026: ИМЕНА ПЕРСОНАЖЕЙ нужны и в сцене. Раньше здесь был
            # пустой список («у сцены свой набор»), и в живом уроке city/4.3
            # ученик говорил «Ann took a black phone», а в лог шло «and took
            # the black phone» — семь реплик подряд. Замер tools/stt_eval.py:
            # с подсказкой «Ann» имя верное 15/15, без неё 0/15.
            return self._material_stt_names(session)
        words = self._material_stt_names(session)
        # 05.12.2026: слова и имена из фразы, которую урок слов ждёт сейчас.
        # Служебные (how, are, you, the) выбрасываем: они не «ждут» ничего,
        # а длинный список размывает подсказку (замер 24.11.2026).
        protected = getattr(stt_context, "PROTECTED", frozenset())
        for phrase in self._waiting_phrases():
            words.extend(word for word in str(phrase or "").split()
                         if word.strip(".,!?").lower() not in protected)
        for item in (getattr(session, "repeat_expected", None) or []):
            words.extend(str(item).split())
        drill = str(getattr(session, "drill_correct", "") or "")
        words.extend(drill.split())
        topic = str(getattr(session, "topic", "") or "")
        words.extend(part for part in topic.replace("-", " ").split()
                     if len(part) > 2)
        clean = []
        for word in words:
            word = "".join(ch for ch in str(word) if ch.isalpha() or ch == "'")
            if len(word) > 2 and word.lower() not in [c.lower() for c in clean]:
                clean.append(word)
        return clean[:24]

    def _scene_stt_words(self):
        """Слова текущего вопроса сцены — подсказка распознаванию.

        Живой урок 09.11.2026: ученик членораздельно повторял «I'm looking for
        a jacket», а записывалось «i'm looking at jacket». Вопрос сцены ЗАРАНЕЕ
        известен, и в его слоте лежит словарь ожидаемых слов (jacket, size,
        card, receipt…). Отдаём их Whisper как подсказку.

        Пусто, если урок не сцена: в обычном уроке подсказки сцены лишь
        мешают (Whisper начинает «слышать» то, чего не было).
        """
        session = None
        try:
            session = self.lesson.current()
        except Exception:
            session = None
        if session is None or not getattr(session, "is_scene", False):
            return []
        if not getattr(session, "is_active", False):
            return []
        try:
            import scenes as scenes_mod
            import scene_reactions as react_mod
            item = scenes_mod.question(session.scene_id, session.scene_step,
                                       session.scene_q) or {}
            slot = str(item.get("slot") or "").strip()
            if not slot:
                return []
            return react_mod.slot_hotwords(slot)
        except Exception as exc:
            print("⚠️ Подсказки сцены не собраны: %s" % exc)
            return []

    def _vocab_stt_card(self):
        """Карточка, которая сейчас на экране (повторение или урок слов)."""
        page = self._words_page_card()
        if page:
            return page              # урок слов идёт страницей (05.12.2026)
        panel = self.vocab_panel
        if panel is None:
            return None
        try:
            return self.vocab.current()
        except Exception:
            return None

    def _on_stt_state(self, state, message):
        """Колбэк STTEngine (из фонового потока) → в главный поток."""
        self._dispatch(lambda: self._apply_stt_state(state, message))

    def _apply_stt_state(self, state, message):
        self.stt_state = state
        self.stt_ready = (state == "ready")
        # §162: микрофон не работает, пока грузится Whisper — говорим об этом
        # облачком, а не только бейджем в шапке.
        if state == "ready":
            _progress_hide(self, BUBBLE_EARS)
        elif state == "loading":
            _progress_show(self, BUBBLE_EARS)
        self._refresh_status()
        # урок «говорение», который ждал готовности распознавания, можно начинать
        if self.stt_ready and self._pending_lesson:
            lesson_id, point_id = self._pending_lesson
            self._pending_lesson = None
            self.window.after(200, lambda: self.start_lesson(lesson_id, point_id))
        # повторение слов ждало микрофон — теперь можно открыть окно
        if self.stt_ready and self._vocab_wanted:
            self._vocab_wanted = False
            self.window.after(200, self._review_then_arm)

    def _refresh_status(self):
        """Единая точка выбора текста бейджа: сервер + распознавание.

        Приоритет: если доступна модель, но ещё грузится Whisper — говорим об
        этом; во всех остальных случаях показываем состояние LLM-сервера.
        """
        if self.busy:                       # не сбиваем «Думает…»/«Распознаю…»
            return
        if self.server_ready and self.stt_state == "loading":
            self._set_status(STT_LOADING_TEXT, "warn")
            return
        self._set_status(STATUS_TEXT.get(self.server_state, STATUS_TEXT["offline"]),
                         STATUS_COLOR.get(self.server_state, "err"))

    # =====================================================
    # Действия пользователя
    # =====================================================
    def send_text(self):
        text = self.input_bar.get_text()
        if not text:
            return
        # Урок «только голосом»: английское сообщение в чат НЕ отправляется,
        # но РУССКОЕ слово перевести можно — в этом и смысл подсказки: ученик
        # увидит английский вариант и произнесёт его вслух (решение 23.10.2026).
        # Решаем ДО автозапуска урока: в занятии он всё равно не нужен, а
        # русское слово не должно приниматься за первую реплику.
        if (self.input_bar.is_locked
                and not getattr(self.input_bar, "has_voice_draft", False)):
            ctrl = getattr(self, "lesson", None)
            session = ctrl.current() if ctrl is not None else None
            # На ЭКЗАМЕНЕ словаря нет: русское слово тоже не переводим.
            dict_ok = session is None or session.allows_dictionary()
            if dict_ok and self._wants_translation(text):
                self.input_bar.clear_text()
                self._show_translation_hint(text)
            elif dict_ok:
                self.add_message(self.teacher_name, LOCKED_TEXT_NOTE)
            else:
                self.add_message(self.teacher_name, EXAM_NO_HINT_NOTE)
            return
        self.input_bar.clear_text()
        self._hide_quick()          # ученик начал сам — стартовые кнопки ушли
        # Просьба про слова важнее автозапуска урока: «давай повторим слова»
        # обязано открыть окно слов, а не начать урок (живой баг 27.10.2026).
        # Автозапуск при этом НЕ тратится: урок начнётся со следующей реплики.
        if self._open_words_on_request(text):
            return
        # 🔴 05.12.2026: сначала ДИСПЕТЧЕР — понять, чего ученик хочет.
        # Он и запускает урок (по явной просьбе), и отвечает про прогресс,
        # и уводит в свободное общение. Автозапуск «с любой реплики»
        # выключен решением 05.12.2026: иначе нельзя даже спросить.
        if self._route_request(text, "Вы"):
            return
        # Первая реплика запускает урок (ДО переводчика: русское «привет»
        # тоже должно начинать занятие — см. грабли №28)
        if self._maybe_start_auto_lesson(text, "Вы"):
            return
        # Русская фраза НЕ пишется в чат: она уходит в подсказку перевода
        # (решение ученика — переписать, произнести или отправить как есть).
        if self._wants_translation(text):
            self._show_translation_hint(text)
            return
        self.add_message("Вы", text)
        self._handle_text(text)

    def _handle_text(self, text, skip_translate=False):
        """Ввод пользователя — текстом или голосом (разницы нет).

        Сначала проверяем команду смены режима («урок», «перерыв»…):
        её выполняем локально, к модели не ходим и сервер не требуем.
        """
        # пока профиль не заполнен — общение невозможно (гейт)
        if not self.profile_ready:
            self.add_message(self.teacher_name, SETUP_HINT)
            return
        # пользователь что-то делает — гасим речь и очередь реплик (§105)
        self._speech_flush("отправка реплики")
        # 🔴 05.12.2026: урок слов идёт СТРАНИЦЕЙ — напечатанный ответ
        # принимает она (иначе он ушёл бы в чат-перевод и в модель).
        _page = getattr(self, "vocab_panel", None)
        if _page is not None and getattr(self, "words_page_ctrl", None) is not None:
            try:
                _page.accept_text(text)
                return
            except Exception as exc:             # noqa: BLE001
                print("⚠️ Страница слов не приняла текст: %s" % exc)

        # Голосовых команд режима («урок», «перерыв», «друг») здесь больше нет:
        # это рудимент консольной версии. В окне режим ставят сами — урок
        # включает его в _begin_lesson, а вручную переключают в «Настройках».
        # Заодно русская фраза больше не перехватывается: слово «друг»
        # спокойно переводится в подсказке, как и любое другое.

        # Урок закрылся по зачёту задания, а фото ещё не показано: реплику
        # в модель НЕ отправляем. Живой баг 05.11.2026: ученик говорил ещё до
        # конца озвучки, бот задавал вопрос УЖЕ после конца урока, и фото
        # выскакивало, не дождавшись ответа. Реплика тихо пропускается:
        # урок закончен, отвечать на неё некому и незачем.
        if getattr(self, "_lesson_closing", False) and self._picture is None:
            print("ℹ️ Урок закрыт: реплика не отправлена в модель (%r)" % (text or "")[:40])
            return

        # Задание с картинкой: пока порог букв не набран, реплика в модель
        # не уходит — преподаватель отвечает сам (порог ЖЁСТКИЙ).
        if self._picture is not None and not skip_translate:
            if self._picture_reply(text):
                return

        # Дрилл перед сценой идёт РАНЬШЕ самой сцены (09.11.2026)
        if self._scene_drill_reply(text):
            return
        # Шаг 3: в сцене ответ принимает приложение — модель не зовётся вовсе
        if self._scene_reply(text):
            return
        # §55: фразу дрилла принимает приложение — модель не нужна совсем
        if self._drill_reply(text):
            return
        # §82: перевод русской фразы — сверяет приложение (модель только на MAYBE)
        if self._translate_reply(text):
            return
        if _asks_for_story(text):
            self._story_context = True      # ученик просит историю/сказку
        # ☁️ 05.12.2026: в «Свободном общении» с облаком локальный сервер не
        # нужен — иначе фича умирала бы вместе с llama-server.
        cloud_free = False
        try:
            cloud_free = bool(self.chat.uses_cloud())
        except Exception:
            cloud_free = False
        if self.server_ready or cloud_free:
            self._send_to_teacher(text)
            return
        # сервер молчит: сначала «ожидание», и только если долго — «не отвечает»
        self._run_when_server_ready(lambda: self._send_to_teacher(text))

    def _refresh_cloud_client(self):
        """Пересобрать клиента облака из настроек (пусто -> локальная модель).

        Вызывается при старте и после «Сохранить» в настройках. Ошибка
        настроек не должна ронять приложение: тогда просто локальный путь.
        """
        client, why = None, "нет данных"
        try:
            client, why = cloud_chat.make_client()
        except Exception as exc:
            why = "сбой настроек: %s" % exc
        try:
            # Шаблон с {level}/{guidance}: уровень подставит контроллер из
            # профиля ученика (правило 05.12.2026 — уровень не в коде).
            self.chat.set_free_client(client,
                                      cloud_chat.FREE_PROMPT if client else "")
        except Exception as exc:
            print("⚠️ Облако не подключилось к чату: %s" % exc)
        if client is not None:
            data = cloud_chat.settings()
            print("☁️ Свободное общение — ОБЛАКО (%s, %s)"
                  % (data.get("cloud_model"), data.get("cloud_base_url")))
        else:
            print("💻 Свободное общение — локальная модель (%s)" % why)
        return client

    def _send_to_teacher(self, text):
        """Отправить реплику учителю (в занятии — учесть её в счёте)."""
        # Порядок важен: считаем реплику ДО отправки (на экзамене текст нужен
        # для балла), но помечаем, что ответ учителя ещё в пути — иначе итог
        # урока встанет раньше ответа (живой баг 25.10.2026).
        self._reply_in_flight = True
        self._last_student_text = text       # за какую реплику придёт разбор
        # 🔴 §141 (06.12.2026): запоминаем, на КАКОЙ вопрос отвечает ученик.
        # Зачёт приходит ПОСЛЕ реплики учителя, и к этому моменту
        # `_last_question` уже следующий вопрос. Из-за этого зачёт за «What
        # is your full name?» (вопрос из СЦЕНЫ) считался ответом на вопрос
        # урока. Снимок делается ДО ухода в модель.
        try:
            self._question_being_answered = str(
                getattr(self.chat, "_last_question", "") or "")
        except Exception:
            self._question_being_answered = ""
        session = self.lesson.current()
        self._register_lesson_reply(text)    # на экзамене текст нужен для балла
        # 🔴 Б1-38 (03.12.2026): этот ответ — на ПОСЛЕДНИЙ вопрос сцены?
        # Тогда модель обязана его оценить, а промпт — не спрашивать снова
        # (иначе она повторит третий вопрос вместо похвалы).
        self._scene_answer_in = bool(self._scene_answer_pending(session))
        # §70: снять флаги ПРОШЛОЙ реплики (иначе они живут весь урок)
        self._sync_lesson_prompt()
        # §36 (вариант В): ученик повторил исправление — задание сдано ДО
        # ответа учителя, поэтому он сразу даёт следующее в той же реплике.
        self._credit_task_by_text(text)
        # §102 (01.12.2026): урок-аудирование — задание ОДНО, пересказ.
        # Решение ученика: «рассказал — задание сдано».
        self._credit_story_retelling(text)
        # §86 (17.11.2026): вопросы по сцене кончились — дальше фразы на
        # перевод, их даёт приложение. Модель не зовём: она бы выдала ещё
        # одно «задание» по теме, а урок уже перешёл к фразам.
        # 🔴 Б1-38: НО если сейчас ответ на последний вопрос — сначала разбор
        # (реплика уходит модели), а на фразы перейдём ПОСЛЕ него.
        if self._scene_answer_in:
            self._phrases_after_answer = True
            print("🛡️ Б1-38: ответ на последний вопрос сцены — сначала разбор")
        elif self._start_material_translate(session):
            return
        # §66 (10.11.2026): зачёт мог ЗАКРЫТЬ урок. Тогда модель не зовём:
        # на просьбу «похвали и остановись» она всё равно дописывает вопрос
        # («A card is great, Danil; now tell me, what kind of card do you
        # usually use to pay»), и урок кончается пустым вопросом.
        if self._lesson_closed_now(session):
            self._finish_without_model()
            return
        # Реплика, которая закрывает урок: спрашивать больше НЕЛЬЗЯ — иначе
        # бот задаёт новый вопрос и тут же уходит в итог с фото (баг 26.10.2026).
        self._mark_lesson_closing()
        self.chat.send(text)

    def _lesson_closed_now(self, session):
        """Урок закрылся ИМЕННО этой репликой? (задания сданы, сессия мертва)"""
        if session is None:
            return False
        try:
            if not session.is_active:
                return True
            return bool(getattr(session, "has_tasks", False)
                        and session.all_tasks_done)
        except Exception:
            return False

    def _finish_without_model(self):
        """Урок закрыт: короткая похвала своими словами и итог (модель молчит).

        Вопрос в конце урока не нужен никому: отвечать на него уже нельзя,
        урок закрыт. Похвала короткая, счётчики покажет итог урока.
        """
        if getattr(self, "_story_context", False):
            # §102: у урока-аудирования единственное задание — пересказ
            line = "🎉 Good retelling — thank you! That was the whole story."
        else:
            line = "🎉 That's the last task — well done!"
        print("🏁 Урок закрыт этой репликой: модель не зовём")
        try:
            self.add_message(self.teacher_name, line)
            self._say_after_current(line)
        except Exception as exc:
            print("⚠️ Похвала в конце урока не сказалась: %s" % exc)
        # Ответа учителя не будет: снимаем ожидание, иначе итог не покажется.
        # Сам итог покажет _finish_speech (похвала доиграла) или страховочный
        # таймер — так похвала не рвётся на полуслове.
        self._reply_in_flight = False

    def _summary_bubble(self):
        """Облачко «пишу итог урока» (живёт до конца итога, §162)."""
        return _progress_show(self, BUBBLE_SUMMARY)

    def _run_deferred_finish(self):
        """Показать отложенный итог урока (ответ учителя уже прозвучал).

        Вызывается из _finish_speech (речь доиграла) и как страховка — по
        таймеру из _on_lesson_finished (модель могла не ответить вовсе).
        """
        session = getattr(self, "_deferred_finish", None)
        if session is None:
            return
        print("⏳ Отложенный итог: речь занята=%s, ждать ещё %.0f с"
              % (bool(getattr(self, "_speech_busy", False)),
                 max(0.0, self._speech_wait_left())))
        # Страховочный таймер мог сработать РАНЬШЕ, чем доиграла реплика
        # (до первого звука бывает 10 с, плюс сам ответ). Пока Вербот
        # говорит, итог не показываем — иначе похвала глушит речь на
        # полуслове (tts.speak сначала делает tts.stop), а фото выгружается
        # посреди ответа. Живой баг 26.10.2026.
        if getattr(self, "_speech_busy", False) and self._speech_wait_left() > 0:
            # §162: пока ждём конца речи, облачко напоминает, что робот
            # занят итогом (ответ модели уже не «думается»).
            _progress_show(self, BUBBLE_SUMMARY)
            try:
                self.window.after(200, self._run_deferred_finish)
                return
            except Exception:
                pass            # окна нет (проверки) — показываем как раньше
        self._deferred_finish = None
        self._deferred_deadline = None
        self._reply_in_flight = False        # защита от второго откладывания
        self._on_lesson_finished(session)

    def _say_after_current(self, text, mark=None):
        """Озвучить ПОСЛЕ уже поставленного в очередь (§105).

        Раньше здесь было ожидание «пока _speech_busy не снимется». Ожидание
        и создавало баг: пока оно тикало, приезжал ответ модели с ОБЪЯВЛЕНИЕМ
        СЛЕДУЮЩЕГО задания, звучал первым, и только потом доигрывала
        отложенная строка про прошлое задание.

        Теперь порядок держит ОЧЕРЕДЬ (`_say`): кто раньше поставлен, тот
        раньше и сказан, и начатую фразу никто не обрывает. Поэтому метод
        просто ставит реплику в очередь — и всё.
        """
        def _done():
            # значок 🔊 у реплики — как у обычного ответа Вербот (§43)
            if mark:
                self._dispatch(lambda: self.chat_view.enable_replay(mark))

        self._say(text, on_done=_done if mark else None)

    def _speech_wait_left(self):
        """Сколько ещё можно ждать конца озвучки (страховка от зависания)."""
        if getattr(self, "_deferred_deadline", None) is None:
            margin = getattr(config, "LESSON_SPEECH_WAIT_MS", 90000) / 1000.0
            self._deferred_deadline = time.monotonic() + margin
        return self._deferred_deadline - time.monotonic()

    def _wait_for_speech(self, action, step_ms=200):
        """Выполнить действие, когда озвучка ДОИГРАЕТ (не обрывая реплику).

        tts.speak() в начале глушит предыдущую речь, поэтому итог урока,
        похвала и задание с фото не должны запускаться, пока Вербот говорит
        (живой баг 26.10.2026: реплика оборвалась, а задание с фото уже
        выгрузилось). Страховка: ждём не дольше LESSON_SPEECH_WAIT_MS.
        """
        deadline = time.monotonic() + getattr(
            config, "LESSON_SPEECH_WAIT_MS", 90000) / 1000.0

        def _fire():
            try:
                action()
            except Exception as exc:
                print("⚠️ Действие после речи не выполнилось: %s" % exc)

        def _tick():
            if (not getattr(self, "_speech_busy", False)
                    or time.monotonic() >= deadline):
                _fire()
                return
            try:
                self.window.after(step_ms, _tick)
            except Exception:
                _fire()          # окна нет (проверки) — не ждём

        _tick()

    def _run_when_server_ready(self, action, on_timeout=None):
        """Выполнить действие, когда LLM-сервер ответит.

        Сначала проверяем сервер СРАЗУ (одним запросом), дальше «тикаем» по
        таймеру и читаем уже готовое состояние (монитор обновляет его в фоне).
        Сообщения: тишина → «ожидание» → (если долго) «не отвечает».
        """
        if self.server_ready:
            self._safe_call(action)
            return
        try:
            if self.check_server() == "ready":
                self._safe_call(action)
                return
        except Exception as exc:
            print("⚠️ Не удалось опросить сервер: %s" % exc)

        if self._server_task is not None:
            return                      # ожидание уже идёт — не плодим их
        self._server_task = {
            "action": action,
            "on_timeout": on_timeout,
            "waiter": ServerWaiter(
                getattr(config, "SERVER_WAIT_SECONDS", 15.0),
                getattr(config, "SERVER_WAIT_POLL_MS", 800),
                getattr(config, "SERVER_ANNOUNCE_AFTER", 1.5)),
        }
        self._poll_server_task()

    def _poll_server_task(self):
        """Шаг ожидания сервера (вызывается по таймеру)."""
        task = self._server_task
        if task is None:
            return
        status = task["waiter"].step(bool(self.server_ready))
        if status == ServerWaiter.READY:
            self._server_task = None
            self._safe_call(task["action"])
            return
        if status == ServerWaiter.TIMEOUT:
            self._server_task = None
            self.add_message(self.teacher_name, NOT_READY_OFFLINE)
            self._set_status("● Сервер не отвечает", "err")
            if task.get("on_timeout") is not None:
                self._safe_call(task["on_timeout"])
            return
        if status == ServerWaiter.ANNOUNCE:
            self._set_status("● Ожидаю сервер…", "warn")
            self.add_message(self.teacher_name, "⏳ Ожидаю LLM-сервер…")
        try:
            self.window.after(int(task["waiter"].poll_ms), self._poll_server_task)
        except Exception:
            self._server_task = None

    @staticmethod
    def _safe_call(fn):
        """Вызвать fn, не давая исключению сломать окно."""
        if fn is None:
            return
        try:
            fn()
        except Exception as exc:
            print("⚠️ Отложенное действие не выполнилось: %s" % exc)

    def _start_recording(self):
        """Нажали «Запись»: пишем, пока кнопка нажата (push-to-talk)."""
        if self.recorder.is_recording:
            return
        # ученик взял слово: гасим речь и выбрасываем несказанное (§105)
        self._speech_flush("начал запись")
        self.recorder.start()

    def _stop_recording(self):
        """Отпустили кнопку (или сработала страховка) — стоп и распознавание."""
        if not self.recorder.is_recording:
            return
        self.recorder.stop()

    def _on_global_release(self, _event=None):
        """Отпускание ЛЮБОЙ кнопки мыши: если пишем — останавливаем запись."""
        self._stop_recording()

    def toggle_recording(self):
        """Переключатель (для совместимости): старт/стоп записи."""
        if self.recorder.is_recording:
            self._stop_recording()
        else:
            self._start_recording()

    def clear_chat(self):
        if self.lesson.is_active:
            self.lesson.abort()
            self.lesson.reset()
        self.chat_view.clear()
        self.chat.clear_history()
        self.info_bar.clear()
        self.lesson_bar.clear()
        self.hint_bar.clear()
        self.input_bar.set_locked(False)
        self.control_bar.set_record_enabled(True)
        self._picture = None            # задание с картинкой сброшено
        self._lesson_closing = False
        try:
            self.input_bar.clear_counter()
        except Exception:
            pass
        # Раньше «Очистить» оставлял пустое окно. Возвращаем приветствие —
        # в нём актуальный уровень, и метка снова известна.
        self._show_greeting()
        self._show_quick()          # чат снова пустой — стартовые кнопки тут

    def _chat_tab_active(self):
        """Открыта ли вкладка «Чат» (робот «дышит» только на ней)."""
        try:
            return self.tabs.get() == "Чат"
        except Exception:
            return True

    def _set_robot_visible(self, on):
        """Спрятать/вернуть робота на время открытой правой панели.

        🔴 05.12.2026, живая проверка: при открытых «Настройках» робот виден
        НАПОЛОВИНУ. Замер (`logs/_probe_robot_panel.py`): карточка чата
        становится уже, pack сжимает робота до 100 px, а лицо рисуется в
        натуральную величину — края срезаны. При окне 1040 робот вообще
        не показывается (mapped=0). Ученик попросил просто убрать его,
        пока панель открыта: разговаривать в это время всё равно некогда.
        """
        host = getattr(self, "robot_host", None)
        if host is None:
            return
        char = getattr(self, "character", None)
        try:
            if on:
                # возвращаем на прежнее место: справа, прижат к низу строки
                host.pack(side="right", anchor="s", padx=(ROBOT_GAP, 0))
                if char is not None and self._chat_tab_active():
                    char.start_idle()
            else:
                host.pack_forget()
                if char is not None:
                    char.stop_idle()     # и анимацию тоже: лишний расход
        except Exception as exc:          # noqa: BLE001
            print("⚠️ Робот не спрятался: %s" % exc)

    def _show_panel(self, name):
        """Показать правую панель: только одну из двух."""
        for panel in (self.right_panel, self.users_panel):
            try:
                panel.place_forget()
            except Exception:
                pass
        self.active_panel = name
        self.panel_visible = True
        self._set_robot_visible(False)     # карточка чата уже — робот не влезает
        self._layout()

    def open_panel(self):
        self._show_panel("settings")

    def open_users_panel(self):
        if self.users_panel is not None:
            self.users_panel.refresh((self.current_user or {}).get("id"))
        self._show_panel("users")

    def close_panel(self):
        if not self.panel_visible:
            return
        self.panel_visible = False
        self.active_panel = None
        for panel in (self.right_panel, self.users_panel):
            try:
                panel.place_forget()
            except Exception:
                pass
        self._layout()
        self._set_robot_visible(True)      # панели нет — робот на место

    def _lesson_running(self):
        """Идёт урок? (нужно, чтобы настройки не мешали заданию)."""
        try:
            return bool(self.lesson.is_active)
        except Exception:                        # noqa: BLE001
            return False

    def save_settings(self):
        """«Сохранить» в настройках: применить и вернуться в чат.

        🔴 05.12.2026 (§133), живая жалоба: «когда я меняю настройки, задание
        не должно сбрасываться». Настройки трогали урок тремя способами:
          1) в чат ПОВЕРХ задания сыпались служебные строки (
             «Режим изменён на Урок», голос, облако) — задание уезжало вверх;
          2) режим объявлялся, даже когда он не менялся (во время урока он
             и так «урок»);
          3) смена голоса сразу произносила пример «Hi! How are you today?»,
             а tts.speak ГЛУШИТ текущую речь — обрывалась фраза задания.
        Теперь на уроке настройки молчат в чате, режим объявляется только
        при реальной смене, а пример голоса звучит лишь вне урока.
        """
        in_lesson = self._lesson_running()
        mode = self.right_panel.get_mode()
        if mode != self.mode:
            self._switch_mode(mode)

        new_theme = self.right_panel.get_theme()
        if new_theme != self.current_theme:
            self.current_theme = new_theme
            self.palette = theme.palette(new_theme)
            ctk.set_appearance_mode(new_theme)
            self._apply_theme()

        new_model = self.right_panel.get_model()
        if new_model and new_model != self.current_model_id:
            if in_lesson:
                # §133: перезапуск модели убил бы идущий урок (сервер
                # поднимается ~30 с). Запоминаем выбор и применим сразу
                # после урока — в _end_lesson.
                settings_store.set_selected_model(new_model)
                self._model_pending = new_model
                print("🔄 Модель %s применится после урока (идёт урок)"
                      % new_model)
            else:
                self._apply_model(new_model)

        new_voice = self.right_panel.get_voice()
        if new_voice and new_voice != tts.VOICE_EN:
            # на уроке — без примера голоса: он глушит фразу задания
            self._apply_voice(new_voice, sample=not in_lesson)

        self._apply_cloud_settings(announce=not in_lesson)

        # звуки: включаются/выключаются сразу, перезапуск не нужен
        try:
            sfx.set_enabled(self.right_panel.get_sfx())
            settings_store.set_sfx(self.right_panel.get_sfx())
        except Exception as exc:          # noqa: BLE001
            print("⚠️ Настройка звуков не сохранилась: %s" % exc)

        self.close_panel()

    def _apply_cloud_settings(self, announce=True):
        """Сохранить облачные настройки из окна и пересобрать клиента.

        Решение ученика 05.12.2026: ключ вводится в окне, а не в файлах.
        Ключ НЕ печатаем в лог и не показываем в чате.
        """
        panel = getattr(self, "right_panel", None)
        if panel is None or not hasattr(panel, "get_cloud"):
            return False
        try:
            data = panel.get_cloud()
        except Exception as exc:
            print("⚠️ Облачные поля не прочитались: %s" % exc)
            return False
        try:
            before = cloud_chat.settings() or {}
        except Exception:                        # noqa: BLE001
            before = {}
        try:
            settings_store.set_cloud(**data)
        except Exception as exc:
            print("⚠️ Облачные настройки не сохранились: %s" % exc)
            return False
        client = self._refresh_cloud_client()
        # §133: говорим В ЧАТ только о РЕАЛЬНОЙ смене — иначе каждое
        # «Сохранить» присылало строку про облако поверх задания.
        changed = any(before.get(key) != value for key, value in data.items())
        if not announce or not changed:
            return True
        if client is not None:
            line = "☁️ Свободное общение — облако: %s." % cloud_chat.settings().get("cloud_model")
        else:
            line = ("💻 Свободное общение — локальная модель: %s."
                    % cloud_chat.is_ready()[1])
        self.add_message(self.teacher_name, line)
        return True

    def _check_cloud(self, panel=None):
        """Кнопка «Проверить баланс»: расход и остаток, в фоне (сеть)."""
        panel = panel if panel is not None else getattr(self, "right_panel", None)
        if panel is None:
            return False

        def work():
            try:
                info = cloud_chat.balance()
            except Exception as exc:
                info = {"known": False, "reason": "сбой: %s" % exc}
            text = cloud_chat.status_line()
            if info.get("known"):
                text += "\n💰 Баланс: %.2f %s" % (info.get("amount") or 0.0,
                                                 info.get("currency") or "")
            else:
                text += "\n💰 %s" % (info.get("reason") or "баланс недоступен")

            def show():
                try:
                    panel.set_cloud_status(text)
                except Exception:
                    pass
            self._dispatch(show)
        threading.Thread(target=work, daemon=True).start()
        return True

    def _model_picked(self, model_id):
        """Ученик выбрал модель в списке — сохранить и применить СРАЗУ.

        🔴 §151 (07.12.2026). Жалоба: «выбор не сохраняется, при новом
        запуске настройки сбрасываются». Выбор модели жил только в
        окне: он уходил в приложение по кнопке «Сохранить», а выбрал и
        закрыл панель — выбор пропадал вместе с окном.
        """
        if not model_id:
            return False
        if model_id == getattr(self, "current_model_id", ""):
            settings_store.set_selected_model(model_id)
            return True          # уже эта модель — только запомнить
        if self._lesson_running():
            settings_store.set_selected_model(model_id)
            self._model_pending = model_id
            print("🔄 Модель %s применится после урока" % model_id)
            return True
        self._apply_model(model_id)
        return True

    def _voice_picked(self, voice_id):
        """Ученик выбрал голос — применить и сохранить сразу (§151)."""
        if not voice_id:
            return False
        self._apply_voice(voice_id, sample=not self._lesson_running())
        return True

    def _apply_voice(self, voice_id, sample=True):
        """Смена английского голоса: сразу, без перезапуска сервера.

        Меняется только английская речь — русские куски по-прежнему читает
        Светлана. Сразу проговариваем короткий образец, чтобы ученик услышал
        новый голос (и «h» в «Hi») не дожидаясь реплики учителя.
        """
        voice_id = tts.set_voice(voice_id)
        settings_store.set_voice_en(voice_id)
        label = next((lb for vid, lb in tts.voices() if vid == voice_id), voice_id)
        if not sample:
            # §133: на уроке ни примера, ни строки в чат — ученик занят
            # заданием, а служебный текст уезжает поверх него.
            print("🎧 Голос: %s (на уроке — без примера)" % label)
            return True
        self.add_message(self.teacher_name, "🎧 Голос: %s." % label)
        threading.Thread(target=tts.speak, args=("Hi! How are you today?",),
                         daemon=True).start()
        return True

    def _apply_model(self, model_id):
        """Смена модели: сохранить выбор и перезапустить сервер в фоне.

        Перезапуск долгий (~30 с) — делаем его в отдельном потоке, а статус
        обновляем через dispatch, чтобы окно не морозилось.
        """
        settings_store.set_selected_model(model_id)
        self.current_model_id = model_id
        label = next((m["label"] for m in model_registry.available_models()
                      if m["id"] == model_id), model_id)
        self._set_status("● Загружаю модель…", "warn")
        self.add_message(self.teacher_name, "🔄 Перезапускаю модель: %s. Это займёт до минуты." % label)
        threading.Thread(target=self._restart_model_worker, args=(model_id,),
                         daemon=True).start()

    def _restart_model_worker(self, model_id):
        def _progress(_state, message, elapsed):
            self._dispatch(lambda: self._set_status(
                "● %s (%.0f с)" % (message, elapsed), "warn"))
        ok = server_manager.restart_server(model_id, on_progress=_progress)
        self._dispatch(lambda: self._model_restart_done(ok))

    def _model_restart_done(self, ok):
        self.check_server()
        if ok:
            self.add_message(self.teacher_name, "✅ Модель загружена.")
        else:
            self.add_message(self.teacher_name, "⚠️ Модель не загрузилась. "
                                      "Подробности: logs\\llama-server.log")

    def _switch_mode(self, mode):
        """Единая точка смены режима: панель настроек и голосовые команды.

        Раньше переключение жило только в консольной версии
        (profile_manager.switch_to_teacher/friend), теперь — здесь.
        """
        self.mode = mode
        self.chat.set_mode(mode)
        self.right_panel.set_values(mode=mode)
        self.info_bar.clear()
        self.add_message(self.teacher_name, f"⚙️ Режим изменён на {commands.MODE_LABELS.get(mode, mode)}")

    # =====================================================
    # Тема
    # =====================================================
    def _apply_theme(self):
        """Одна точка смены темы вместо двух копий if/else с configure()."""
        p = self.palette
        self.window.configure(fg_color=p["window"])
        self.base.configure(bg=p["grad_top"])
        self.left_frame.configure(fg_color=p["surface"], border_color=p["border"])
        self.hero.configure(fg_color=p["surface"])
        self.hero_bg.configure(bg_color=p["hero_a"])

        self._hero_cache = (None, None)          # шапку пересобрать под новую палитру
        self.visualizer.apply_theme(p)
        self.chat_view.apply_theme(p)
        if self.character is not None:
            self.character.apply_theme(p["chat_bg"])
        self.input_bar.apply_theme(p)
        self.control_bar.apply_theme(p)
        self.info_bar.apply_theme(p)
        self.lesson_bar.apply_theme(p)
        self.hint_bar.apply_theme(p)
        if getattr(self, "story_bar", None) is not None:
            self.story_bar.apply_theme(p)
        self.chip_builder.apply_theme(p)
        self.right_panel.apply_theme(p)
        self.users_panel.apply_theme(p)

        # вкладки и «Карта» красятся вручную (у них свои цвета сегментов)
        try:
            self.tabs.configure(
                fg_color=p["surface"],
                segmented_button_fg_color=p["btn"],
                segmented_button_selected_color=p["accent"],
                segmented_button_selected_hover_color=p["accent_hover"],
                segmented_button_unselected_color=p["btn"],
                segmented_button_unselected_hover_color=p["btn_hover"],
                text_color=p["text"])
        except Exception:
            pass
        if getattr(self, "map_view", None) is not None:
            self.map_view.apply_theme(p)
        self._refresh_profile_tab()

        self._on_server_state(self.server_state, "")
        self._redraw()                            # фон + шапка + раскладка

    # =====================================================
    # Сервер и жизненный цикл
    # =====================================================
    def check_server(self):
        return self.monitor.check_now()

    def run(self):
        self.window.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.window.mainloop()

    def on_closing(self):
        """Закрыть приложение БЕЗ зависания (живой баг 04–05.12.2026).

        Что было не так: повторение слов было МОДАЛЬНЫМ окном (grab_set) —
        оно перехватывало ВСЕ клики, крестик главного окна не срабатывал, и
        Windows писал «не отвечает». 05.12.2026 окно стало ВКЛАДКОЙ, но
        обработчик всё равно пишем по шагам и с логом: сначала ГАСИМ окно,
        потом службы, потом destroy и жёсткий выход.
        """
        print("🚪 Закрытие приложения…")
        try:
            self.window.withdraw()      # окно исчезает сразу — не «висит»
        except Exception:
            pass
        # 1) Вкладка «Слова»: панель встроена, но её запись микрофона может
        #    держать поток — гасим аккуратно (05.12.2026).
        try:
            panel = getattr(self, "vocab_panel", None)
            if panel is not None:
                print("🚪 Закрываю панель слов")
                try:
                    panel.destroy()
                except Exception:
                    pass
                self.vocab_panel = None
        except Exception as exc:
            print("⚠️ Панель слов не закрылась: %s" % exc)
        for name, stopper in (("слежение", getattr(getattr(self, "monitor", None), "stop", None)),
                              ("диспетчер", getattr(getattr(self, "dispatcher", None), "stop", None)),
                              ("глоссарий", getattr(getattr(self, "glossary_controller", None), "stop", None))):
            if stopper is None:
                continue
            try:
                stopper()
            except Exception as exc:
                print("⚠️ Не остановилось (%s): %s" % (name, exc))
        try:
            if self.recorder.is_recording:
                self.recorder.stop()
        except Exception as exc:
            print("⚠️ Запись не остановилась: %s" % exc)
        try:
            if self.character is not None:
                self.character.stop_idle()
        except Exception as exc:
            print("⚠️ Персонаж не остановился: %s" % exc)
        try:
            ui_fonts.release_all()          # отпускаем шрифты, взятые у GDI
        except Exception:
            pass
        # 3) Окно. Если Tk уже разрушен — не беда.
        try:
            self.window.destroy()
        except Exception as exc:
            print("⚠️ Окно не уничтожилось: %s" % exc)
        print("🚪 Окно закрыто, выход")
        # 4) 🔴 Жёсткий выход: у приложения живут потоки (Whisper, озвучка,
        #    сеть). pythonw не завершается, пока они живы, — процесс остаётся
        #    в памяти и Windows показывает «не отвечает». Всё нужное уже
        #    сохранено, поэтому выходим принудительно.
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass
        os._exit(0)
