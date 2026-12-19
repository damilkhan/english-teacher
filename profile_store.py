# -*- coding: utf-8 -*-
# =========================================================
# PROFILE_STORE.PY — владелец ПРОГРЕССА обучения (ошибки/успехи/занятия)
# =========================================================
# Вариант B: прогресс привязан к пользователю.
#   profiles/user_N_progress.json — прогресс активного пользователя;
#   student_profile.json          — запасной «общий» путь (legacy), он же
#                                   используется тестами и режимом без входа.
#
# Личностью (name/gender/age/level/goal/avatar) владеет user_manager.py.
# Имя файла прогресса задаётся ТАМ (user_manager.progress_path), чтобы оно
# было в одном месте и delete_user мог заодно подчистить прогресс.
#
# Никакого Tk/GUI тут нет: модуль можно тестировать напрямую.
# =========================================================

import copy
import json
import os
from datetime import datetime

import config
import gaps
import stats_store
import user_manager
import vocabulary

PROFILE_FILENAME = "student_profile.json"

# Запасной путь (legacy / тесты). Если активного пользователя нет —
# работаем с ним, чтобы модуль оставался тестируемым без профилей.
PROFILE_PATH = os.path.join(config.BASE_DIR, PROFILE_FILENAME)

# id активного пользователя (устанавливается при входе в приложение).
_active_user_id = None

MISTAKE_INDICATORS = ["mistake", "error", "incorrect", "wrong", "неправильно", "ошибка"]
GRAMMAR_KEYWORDS = ["grammar", "tense", "verb", "noun", "adjective", "past", "future", "present"]
VOCAB_KEYWORDS = ["vocabulary", "word", "spelling", "meaning", "definition"]
PRAISE_INDICATORS = ["good", "excellent", "great", "perfect", "well done", "correct", "правильно", "отлично"]

MAX_ERRORS_PER_TYPE = 20
MAX_STRENGTHS = 20
MAX_WEEK_MISTAKES = 50
MAX_LEVEL_TESTS = 20          # сколько последних тестов уровня храним в истории
MAX_WEAK_TOPICS = 5           # сколько «слабых тем» выносим в промпт
ANALYSIS_LOG_LIMIT = 30       # сколько последних разборов Аналитика храним

EMPTY_PROFILE = {
    "mistakes": {"grammar": [], "vocabulary": [], "pronunciation": []},
    "topics_passed": [],
    "strengths": [],
    "total_lessons": 0,
    "level_tests": [],
    "weak_topics": [],
    "completed_lessons": [],   # id пройденных уроков карты (progress_map)
    "pictures_used": [],       # ключи показанных фото задания «опиши фото»
    # §111 (03.12.2026): перенос процента петли. Недобранный процент
    # прошлой петли прибавляется к порогу следующей (решение ученика).
    "loop_carry": 0,
}


def _empty_profile():
    """Глубокая копия пустышки.

    ВАЖНО: dict(EMPTY_PROFILE) — ПОВЕРХНОСТНАЯ копия: вложенные списки
    mistakes/strengths общие для всех вызовов, и запись в них «протекала»
    между учениками. Поэтому возвращаем глубокую копию.
    """
    return copy.deepcopy(EMPTY_PROFILE)


# ---------------------------------------------------------
# Активный пользователь и путь
# ---------------------------------------------------------
def set_active_user(user_id):
    """Задаёт активного пользователя. None → запасной общий профиль."""
    global _active_user_id
    try:
        _active_user_id = int(user_id) if user_id is not None else None
    except (TypeError, ValueError):
        _active_user_id = None
    return _active_user_id


def get_active_user_id():
    return _active_user_id


def progress_path(user_id=None):
    """Путь к файлу прогресса.

    user_id явно > активный пользователь > запасной PROFILE_PATH.
    """
    uid = _active_user_id if user_id is None else user_id
    if uid is None:
        return PROFILE_PATH
    return user_manager.progress_path(uid)


def default_profile():
    return {
        "student_name": "Student",
        "first_lesson": datetime.now().isoformat(),
        "last_lesson": None,
        "mistakes": {"grammar": [], "vocabulary": [], "pronunciation": []},
        "topics_passed": [],
        "strengths": [],
        "total_lessons": 0,
        "last_week_mistakes": [],
        "level_tests": [],       # итоги тестов уровня + разбор ответов
        "weak_topics": [],       # темы, где ученик чаще ошибался (для промпта)
        "analysis_log": [],      # разборы реплик Аналитиком (roles/analyst)
        "completed_lessons": [],  # id пройденных уроков карты (progress_map)
        "vocabulary": [],        # карточки слов для повторения (vocabulary.py)
        "vocab_last_session": None,   # дата последнего захода повторения слов
        "exams": {},             # итоги экзаменов: {id урока: {score,passed}}
        "pictures_used": [],     # ключи показанных фото (круг по 9 картинкам)
        "loop_carry": 0,         # §111: перенос процента в следующую петлю
        "excursion_done": False,  # §201: экскурс-гид по окну уже показан
    }


def ensure_profile(user_id=None):
    """Создаёт файл прогресса, если его нет.

    Возвращает (profile, created): created=True, если профиль только что создан
    (тогда GUI показывает приветственное сообщение).
    """
    path = progress_path(user_id)
    if os.path.exists(path):
        return load(user_id), False
    profile = default_profile()
    _write(profile, path)
    return profile, True


def vocab_session_rounds(user_id=None):
    """Сколько заходов слов уже было (для РОТАЦИИ контекста, 04.12.2026).

    У слова несколько фраз-контекстов; каждый заход берёт следующую, чтобы
    слово не прилипало к одной фразе. Счётчик живёт в профиле.
    """
    try:
        data = load(user_id)
    except Exception:
        return 0
    if not isinstance(data, dict):
        return 0
    try:
        return int(data.get("words_rounds") or 0)
    except (TypeError, ValueError):
        return 0


def bump_vocab_rounds(user_id=None):
    """Следующий заход слов возьмёт следующий контекст."""
    try:
        data = load(user_id)
    except Exception:
        return 0
    if not isinstance(data, dict):
        return 0
    try:
        now = int(data.get("words_rounds") or 0) + 1
    except (TypeError, ValueError):
        now = 1
    data["words_rounds"] = now
    try:
        save(data, user_id)
    except Exception as exc:
        print("⚠️ Счётчик заходов слов не записался: %s" % exc)
    return now

def load(user_id=None):
    """Читает прогресс. Битый/отсутствующий файл → безопасная пустышка."""
    try:
        with open(progress_path(user_id), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("профиль не является объектом JSON")
        # мягкая миграция: у профилей, созданных до карты прогресса, ключа нет
        data.setdefault("completed_lessons", [])
        # ...и до системы повторения слов — тоже
        if not isinstance(data.get("vocabulary"), list):
            data["vocabulary"] = []
        return data
    except FileNotFoundError:
        return _empty_profile()
    except Exception as exc:
        print(f"⚠️ Профиль не прочитан ({exc}) — беру пустой")
        return _empty_profile()


def save(profile, user_id=None):
    """Сохраняет прогресс, отмечая конец занятия и +1 к числу занятий."""
    profile["last_lesson"] = datetime.now().isoformat()
    profile["total_lessons"] = profile.get("total_lessons", 0) + 1
    _write(profile, progress_path(user_id))
    return profile


def record_from_dialogue(user_text, jane_response, user_id=None):
    """Разбирает реплику Джейн и записывает ошибки/успехи в прогресс.

    Возвращает список заметок для чата (строки) — сам ничего не рисует,
    поэтому остаётся тестируемым без GUI.
    """
    notes = []
    profile = load(user_id)
    # гарантируем структуру: старые профили могли не иметь ключей
    profile.setdefault("mistakes", {"grammar": [], "vocabulary": [], "pronunciation": []})
    for key in ("grammar", "vocabulary", "pronunciation"):
        profile["mistakes"].setdefault(key, [])
    profile.setdefault("strengths", [])
    profile.setdefault("last_week_mistakes", [])

    low = (jane_response or "").lower()
    now = datetime.now().isoformat()

    if any(ind in low for ind in MISTAKE_INDICATORS):
        mistake_type = "general"
        if any(kw in low for kw in GRAMMAR_KEYWORDS):
            mistake_type = "grammar"
        if any(kw in low for kw in VOCAB_KEYWORDS):
            mistake_type = "vocabulary"
        if mistake_type not in profile["mistakes"]:
            mistake_type = "grammar"

        profile["mistakes"][mistake_type].append({
            "date": now,
            "user_text": user_text[:100],
            "jane_response": jane_response[:200],
            "type": mistake_type,
        })
        for key in profile["mistakes"]:
            profile["mistakes"][key] = profile["mistakes"][key][-MAX_ERRORS_PER_TYPE:]

        profile["last_week_mistakes"].append({"date": now, "type": mistake_type})
        profile["last_week_mistakes"] = profile["last_week_mistakes"][-MAX_WEEK_MISTAKES:]

        notes.append(f"📝 *Записано в профиль: ошибка типа '{mistake_type}'*")

    if any(ind in low for ind in PRAISE_INDICATORS) and len(user_text) > 10:
        profile["strengths"].append({
            "date": now,
            "user_text": user_text[:100],
            "jane_response": jane_response[:100],
        })
        profile["strengths"] = profile["strengths"][-MAX_STRENGTHS:]

    save(profile, user_id)
    return notes


def record_analysis(analysis, user_text, jane_response="", user_id=None,
                   count_session=True):
    """Записывает СТРУКТУРИРОВАННЫЙ разбор реплики (роль-Аналитик).

    В отличие от record_from_dialogue (эвристика по ключевым словам в ответе
    Джейн), здесь ошибки/темы берутся из готового JSON Аналитика. Возвращает
    список заметок для чата (строки) — сам ничего не рисует.

    analysis: словарь roles.analyst (move_type/move_status/errors/topics/note).
    """
    notes = []
    profile = load(user_id)
    profile.setdefault("mistakes", {"grammar": [], "vocabulary": [], "pronunciation": []})
    for key in ("grammar", "vocabulary", "pronunciation"):
        profile["mistakes"].setdefault(key, [])
    profile.setdefault("strengths", [])
    profile.setdefault("topics_passed", [])
    profile.setdefault("analysis_log", [])

    if not isinstance(analysis, dict):
        analysis = {}

    # §46: первый запуск — перенести ошибки, накопленные в JSON, в таблицу.
    # Делаем ДО записи новых: иначе база не пустая и старые записи потерялись бы.
    if getattr(config, "GAPS_ENABLED", True):
        try:
            stats_store.ensure_migrated(profile, user_id)
        except Exception as exc:
            print("Статистика: перенос старых ошибок не удался (%s)" % exc)

    now = datetime.now().isoformat()
    # куда пришла ошибка: обычный чат / описание фото / экзамен (§46)
    source = "photo" if analysis.get("photo") else (
        "exam" if analysis.get("exam") else "chat")
    lesson = str(analysis.get("lesson") or analysis.get("lesson_id") or "")[:40]
    stats_items = []          # те же ошибки — в stats_store (SQLite)
    move_type = str(analysis.get("move_type") or "O")
    move_status = str(analysis.get("move_status") or "N")
    errors = analysis.get("errors") or []

    recorded = 0
    for err in errors:
        if not isinstance(err, dict):
            continue
        etype = str(err.get("type") or "grammar").lower()
        if etype == "spelling":
            # в прогрессе нет отдельной «орфографии» — кладём к лексике
            etype = "vocabulary"
        if etype not in ("grammar", "vocabulary", "pronunciation"):
            etype = "grammar"
        wrong = str(err.get("wrong") or "")[:80]
        correct = str(err.get("correct") or "")[:80]
        note = str(err.get("note") or "")[:80]
        # §46: правило из ЗАКРЫТОГО списка. §55 (31.10.2026): слово модели
        # проверяем на ВОЗМОЖНОСТЬ (gaps.rule_fits). Был случай
        # `article | sily → silly` — артиклей в правке нет, ярлык невозможен;
        # теперь такой ярлык заменяется догадкой по паре слов. Правила нет
        # (правки из описания фото, старые записи) — тоже догадка.
        rule = gaps.pick_rule(wrong, correct, err.get("rule"))
        profile["mistakes"][etype].append({
            "date": now,
            "user_text": (user_text or "")[:100],
            "jane_response": (jane_response or "")[:200],
            "type": etype,
            "wrong": wrong,
            "correct": correct,
            "note": note,
            "rule": rule,
        })
        stats_items.append({
            "date": now, "wrong": wrong, "correct": correct, "note": note,
            "type": etype, "rule": rule, "source": source, "lesson": lesson,
        })
        profile["mistakes"][etype] = profile["mistakes"][etype][-MAX_ERRORS_PER_TYPE:]
        recorded += 1

    # похвала: попытка ответа принята и ошибок нет
    if move_type == "A" and move_status == "A" and not errors and len(str(user_text or "")) > 10:
        profile["strengths"].append({
            "date": now,
            "user_text": (user_text or "")[:100],
            "jane_response": (jane_response or "")[:100],
        })
        profile["strengths"] = profile["strengths"][-MAX_STRENGTHS:]

    for topic in (analysis.get("topics") or []):
        name = str(topic or "").strip()
        if name and name not in profile["topics_passed"]:
            profile["topics_passed"].append(name[:40])
    profile["topics_passed"] = profile["topics_passed"][-20:]

    profile["analysis_log"].append({
        "date": now,
        "move_type": move_type,
        "move_status": move_status,
        "errors": recorded,
        "note": str(analysis.get("note") or "")[:120],
    })
    profile["analysis_log"] = profile["analysis_log"][-ANALYSIS_LOG_LIMIT:]

    if count_session:
        save(profile, user_id)      # отмечает конец занятия (+1), как и раньше
    else:
        # §82: промах ВНУТРИ урока — не конец занятия. Иначе «Занятий» в
        # профиле росло бы на каждый промах перевода (5 заданий = +5).
        _write(profile, progress_path(user_id))

    if stats_items and getattr(config, "GAPS_ENABLED", True):
        try:
            stats_store.add_mistakes(stats_items, user_id)
        except Exception as exc:
            print("Статистика: ошибки не записались (%s)" % exc)

    # §55 шаг 2: новая ошибка по ОТРАБОТАННОМУ правилу возвращает его в работу
    if stats_items and getattr(config, "GAPS_ENABLED", True):
        try:
            mastered = stats_store.mastered_rules(user_id)
            for item in stats_items:
                lib = gaps.library_rule(item.get("wrong"), item.get("correct"))
                if lib and lib in mastered:
                    stats_store.drill_fail(lib, user_id)
                    print("🎯 Правило снова в работе: %s" % lib)
        except Exception as exc:
            print("Статистика: отметка «отработано» не снята (%s)" % exc)

    if recorded:
        notes.append("📝 *Разбор: %s/%s · ошибок %d*" % (move_type, move_status, recorded))
    return notes


def record_lesson_completed(lesson_id, user_id=None):
    """Отметить урок карты пройденным (карта прогресса, progress_map).

    ВАЖНО: урок — это НЕ «занятие», поэтому счётчик total_lessons не
    увеличиваем: пишем напрямую через _write, а не через save().
    Возвращает True, если урок добавлен впервые (иначе False).
    """
    lesson_id = str(lesson_id or "").strip()
    if not lesson_id:
        return False
    profile = load(user_id)
    done = profile.get("completed_lessons")
    if not isinstance(done, list):
        done = []
    profile["completed_lessons"] = done
    if lesson_id in done:
        return False
    done.append(lesson_id)
    _write(profile, progress_path(user_id))
    return True


def record_exam(lesson_id, score, passed, user_id=None):
    """Записать итог ЭКЗАМЕНА (проверки блока) в профиль.

    В профиль идёт ЛУЧШИЙ результат (решение ученика): пересдач без
    ограничений, а балл не может ухудшиться от новой попытки.
    Возвращает словарь записи этого экзамена: {"score","passed","attempts"}.
    """
    lesson_id = str(lesson_id or "").strip()
    if not lesson_id:
        return {}
    profile = load(user_id)
    exams = profile.get("exams")
    if not isinstance(exams, dict):
        exams = {}
    profile["exams"] = exams
    entry = exams.get(lesson_id)
    if not isinstance(entry, dict):
        entry = {"score": 0.0, "passed": False, "attempts": 0}
    try:
        new_score = float(score)
    except (TypeError, ValueError):
        new_score = 0.0
    try:
        best = max(float(entry.get("score") or 0.0), new_score)
    except (TypeError, ValueError):
        best = new_score
    entry["score"] = best
    entry["passed"] = bool(entry.get("passed")) or bool(passed)
    try:
        entry["attempts"] = int(entry.get("attempts") or 0) + 1
    except (TypeError, ValueError):
        entry["attempts"] = 1
    exams[lesson_id] = entry
    _write(profile, progress_path(user_id))
    return dict(entry)


def exam_result(lesson_id, user_id=None):
    """Сохранённый итог экзамена ({} — не сдавал)."""
    profile = load(user_id)
    exams = profile.get("exams")
    if not isinstance(exams, dict):
        return {}
    entry = exams.get(str(lesson_id or "").strip())
    return dict(entry) if isinstance(entry, dict) else {}


# Балл экзамена показываем из 10 (столько же, сколько в exam.score_text).
EXAM_MAX_SHOWN = 10


def exam_score_text(score):
    """«8/10» или «8.5/10» — балл без хвоста .0. Пусто — если это не число."""
    try:
        val = float(score)
    except (TypeError, ValueError):
        return ""
    if val != val or val < 0:          # NaN и отрицательные — «не сдавал»
        return ""
    val = min(val, float(EXAM_MAX_SHOWN))
    if abs(val - round(val)) < 1e-9:
        num = "%d" % int(round(val))
    else:
        num = "%.1f" % val
    return "%s/%d" % (num, EXAM_MAX_SHOWN)


def exam_badge(entry):
    """Плашка балла для карты и окна блока: «8/10 ✓», «5/10» или "" (не сдавал).

    Экзамен сдан — добавляем галочку. Балл в профиле ВСЕГДА лучший
    (см. record_exam), поэтому одна цифра = лучшая попытка.
    """
    if not isinstance(entry, dict):
        return ""
    text = exam_score_text(entry.get("score"))
    if not text:
        return ""
    return text + " ✓" if entry.get("passed") else text


def exam_badges(profile=None):
    """{lesson_id: плашка балла} по всему профилю ({} — экзаменов не было)."""
    if not isinstance(profile, dict):
        profile = load()
    exams = profile.get("exams")
    if not isinstance(exams, dict):
        return {}
    out = {}
    for lesson_id, entry in exams.items():
        badge = exam_badge(entry)
        if badge:
            out[str(lesson_id)] = badge
    return out

def vocabulary_cards(user_id=None):
    """Карточки слов для повторения активного ученика (список словарей)."""
    profile = load(user_id)
    cards = profile.get("vocabulary")
    if not isinstance(cards, list):
        return []
    return [card for card in cards if isinstance(card, dict)]


def add_vocabulary(word, meanings, user_id=None):
    """Запомнить значения РУССКОГО слова (перевод из экспресс-переводчика).

    Повторный перевод того же слова дубликатов не даёт, а уже выученное
    слово не трогается: карточка просто не создаётся заново.
    ВАЖНО: пишем через _write, а не через save() — перевод слова НЕ занятие,
    счётчик total_lessons расти не должен.

    Возвращает список НОВЫХ карточек (их может быть 0).
    """
    profile = load(user_id)
    cards = profile.get("vocabulary")
    if not isinstance(cards, list):
        cards = []
    added = vocabulary.add_meanings(cards, word, meanings,
                                    limit=getattr(config, "VOCAB_MAX_CARDS", 500))
    if not added:
        return []
    profile["vocabulary"] = cards
    _write(profile, progress_path(user_id))
    return added


def add_vocabulary_cards(cards, user_id=None):
    """Записать в прогресс ГОТОВЫЕ карточки (слова из банка уровней).

    Дубликаты (то же слово + то же значение) не добавляются: если слово уже
    есть в профиле, оно не сбрасывается. Пишем через _write — это не занятие,
    total_lessons расти не должен.
    Возвращает список реально добавленных карточек.
    """
    profile = load(user_id)
    stored = profile.get("vocabulary")
    if not isinstance(stored, list):
        stored = []
    existing = {vocabulary.card_key(c.get("word"), c.get("en"))
                for c in stored if isinstance(c, dict)}
    added = []
    for card in (cards or []):
        if not isinstance(card, dict):
            continue
        if not str(card.get("en") or "").strip():
            continue
        key = vocabulary.card_key(card.get("word"), card.get("en"))
        if key in existing:
            continue
        stored.append(dict(card))
        existing.add(key)
        added.append(stored[-1])
    if not added:
        return []
    vocabulary.trim(stored, getattr(config, "VOCAB_MAX_CARDS", 500))
    profile["vocabulary"] = stored
    _write(profile, progress_path(user_id))
    return added


def update_vocabulary_card(word, en, success, user_id=None):
    """Отметить ответ по карточке: успех (GOOD) или промах.

    Возвращает карточку после правки (или None, если такой нет).
    Пишем через _write — это не новое занятие.
    """
    profile = load(user_id)
    cards = profile.get("vocabulary")
    if not isinstance(cards, list):
        return None
    card = vocabulary.find_card(cards, word, en)
    if card is None:
        return None
    if success:
        vocabulary.register_success(card)
    else:
        vocabulary.register_miss(card)
    profile["vocabulary"] = cards
    _write(profile, progress_path(user_id))
    return card


def register_word_lesson_answer(word, en, success, user_id=None):
    """Ответ УРОКА СЛОВ (страница «Слова») → в словарь повторов.

    🔴 06.12.2026: до этой правки урок слов НЕ трогал словарь повторов, и
    уровень слова рос только при переводе в чате. Из-за этого ворота карты
    («усвоено 36 из 45») не могли открыться никогда: урок «помню» сдан, а
    подтверждённых слов ноль. Теперь верный ответ урока поднимает уровень
    карточки (0/1/3/7/21), промах — на завтра (как в повторении).

    Карточки нет (слово урока ещё не переводили) — создаём её сразу с
    уровнем 1/0, иначе подтверждать было бы нечего.
    """
    word = str(word or "").strip()
    en = str(en or "").strip()
    if not en:
        return None
    profile = load(user_id)
    cards = profile.get("vocabulary")
    if not isinstance(cards, list):
        cards = []
    card = vocabulary.find_card(cards, word or en, en)
    if card is None:
        card = vocabulary.new_card(word or en, en, "")
        cards.append(card)
    if success:
        vocabulary.register_success(card)
    else:
        vocabulary.register_miss(card)
    profile["vocabulary"] = cards
    _write(profile, progress_path(user_id))
    return card


def vocab_last_session(user_id=None):
    """Когда последний раз был заход повторения слов («ГГГГ-ММ-ДД» или "")."""
    profile = load(user_id)
    return str(profile.get("vocab_last_session") or "").strip()


def mark_vocab_session(day=None, user_id=None):
    """Отметить, что заход повторения сегодня был.

    Нужно, чтобы Джейн вытаскивала окно не чаще раза в день (проверка —
    vocabulary.session_today). Пишем через _write: повторение слов — это
    НЕ занятие, счётчик total_lessons расти не должен.
    Возвращает записанную дату.
    """
    text = str(day or "").strip() or datetime.now().strftime("%Y-%m-%d")
    profile = load(user_id)
    profile["vocab_last_session"] = text
    _write(profile, progress_path(user_id))
    return text


def record_level_test(result, answers, user_id=None):
    """Пишет итог теста уровня и разбор ответов в прогресс ученика.

    Уровень как «краткий итог» живёт в profiles/user_N.json (user_manager),
    а детальная история — ЗДЕСЬ, в profiles/user_N_progress.json: так её
    видит prompt_builder и может опираться на «слабые темы».

    result:  словарь из level_test.get_result();
    answers: список [{"date","topic","level","correct","question"}].
    Возвращает список слабых тем (для справки/тестов).
    """
    profile = load(user_id)
    profile.setdefault("level_tests", [])
    if isinstance(result, dict):
        profile["level_tests"].append({
            "date": result.get("date"),
            "level": result.get("level"),
            "difficulty": result.get("difficulty"),
            "correct": result.get("correct"),
            "total": result.get("total"),
            "breakdown": result.get("breakdown", {}),
            "answers": [dict(a) for a in (answers or []) if isinstance(a, dict)],
        })
        profile["level_tests"] = profile["level_tests"][-MAX_LEVEL_TESTS:]
    profile["weak_topics"] = _weak_topics(profile["level_tests"])
    _write(profile, progress_path(user_id))
    return profile["weak_topics"]


def _weak_topics(level_tests):
    """Слабые темы по всей истории тестов: где доля ошибок выше — выше в списке."""
    stats = {}
    for test in (level_tests or []):
        for ans in (test.get("answers") or []):
            topic = str(ans.get("topic") or "").strip()
            if not topic:
                continue
            cell = stats.setdefault(topic, {"topic": topic, "correct": 0, "total": 0})
            cell["total"] += 1
            if ans.get("correct"):
                cell["correct"] += 1
    weak = [c for c in stats.values() if c["correct"] < c["total"]]
    # сначала темы с наибольшим числом ошибок, при равенстве — где больше вопросов
    weak.sort(key=lambda c: (c["correct"] - c["total"], -c["total"]))
    return weak[:MAX_WEAK_TOPICS]


def pictures_used(user_id=None):
    """Ключи фото, которые ученик уже описывал (для круга по картинкам)."""
    profile = load(user_id)
    used = profile.get("pictures_used")
    return [str(k) for k in used] if isinstance(used, list) else []


def mark_picture_shown(key, user_id=None):
    """Запомнить показанное фото. НЕ трогает счётчик занятий (не save())."""
    key = str(key or "").strip()
    if not key:
        return pictures_used(user_id)
    profile = load(user_id)
    used = profile.get("pictures_used")
    if not isinstance(used, list):
        used = []
    used = [k for k in used if k != key]
    used.append(key)
    keep = max(4, int(getattr(config, "PICTURE_ROTATE_KEEP", 12)))
    profile["pictures_used"] = used[-keep:]
    _write(profile, progress_path(user_id))

LOOP_DONE_KEEP = 400      # сколько отработанных фраз петли помнить


def loop_done(user_id=None):
    """§135.1: фразы петли, которые ученик уже сказал ВЕРНО (правило+ru+en).

    Ученик 06.12.2026: «я в 1 петле их правильно ответил и нахера они
    появились во 2?» Петля — работа над ошибками, поэтому отработанное в
    план следующей петли не идёт, пока есть свежий материал.
    """
    profile = load(user_id)
    rows = profile.get("loop_done")
    if not isinstance(rows, list):
        return []
    return [str(k) for k in rows if str(k).strip()]


def mark_loop_done(key, user_id=None):
    """Запомнить отработанную фразу петли. НЕ трогает счётчик занятий."""
    key = str(key or "").strip()
    profile = load(user_id)
    rows = profile.get("loop_done")
    if not isinstance(rows, list):
        rows = []
    if not key:
        return [str(k) for k in rows]
    rows = [str(k) for k in rows if str(k) != key]
    rows.append(key)
    profile["loop_done"] = rows[-int(LOOP_DONE_KEEP):]
    _write(profile, progress_path(user_id))
    return profile["loop_done"]


def excursion_done(user_id=None):
    """§201: экскурс-гид по окну ЭТОТ ученик уже проходил (или пропустил)?

    Решение ученика 05.12.2026: «при первом запуске ЭКСКУРС». Флаг живёт в
    профиле ученика (profiles/user_N_progress.json) — у каждого свой: новый
    профиль получит экскурс заново. Ставит его excursion.mark_done().
    """
    profile = load(user_id)
    return bool(profile.get("excursion_done"))


def loop_carry(user_id=None):
    """§111: перенос процента петли — сколько не добрано в прошлый раз.

    Решение ученика (03.12.2026): «Часть процента не пройденной петли (а у
    нас это 20%) должно прибавляться к следующей петле следующего блока».
    Хранится ОДНО число на ученика: петля одна на ученика, а в каждом блоке —
    контрольная точка на том же наборе правил (§80).
    """
    profile = load(user_id)
    try:
        value = int(profile.get("loop_carry") or 0)
    except (TypeError, ValueError):
        value = 0
    return max(0, min(100, value))


def set_loop_carry(value, user_id=None):
    """Записать перенос. НЕ трогает счётчик занятий и дату урока (не save())."""
    try:
        value = max(0, min(100, int(value or 0)))
    except (TypeError, ValueError):
        value = 0
    profile = load(user_id)
    if int(profile.get("loop_carry") or 0) != value:
        profile["loop_carry"] = value
        _write(profile, progress_path(user_id))
    return value
    return profile["pictures_used"]

def _write(profile, path=None):
    path = path or progress_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(profile, fh, indent=4, ensure_ascii=False)
