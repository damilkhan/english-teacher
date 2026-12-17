# -*- coding: utf-8 -*-
# =========================================================
# LESSON.PY — логика ЗАНЯТИЯ по карте (без Tk)
# =========================================================
# Здесь только «правила игры», без интерфейса и без модели:
#   * какие каналы ответа разрешены у урока (голос/текст);
#   * сколько реплик ученика нужно, чтобы занятие считалось отработанным;
#   * состояние сессии (идёт / завершено / прервано).
#
# ВАЖНО про термины (их легко перепутать):
#   * РЕЖИМ (mode) — как ведёт себя Джейн: "lesson" | "free" (это в config);
#   * ЗАНЯТИЕ (lesson session) — конкретный урок с карты (например «1.1»),
#     который ученик открыл из окна блока. Это ДРУГАЯ вещь.
#
# Типы уроков: speaking (только голос), chat (только текст),
# listening (только голос, Джейн начинает с аудио). mixed в UI не
# используется, оставлен только для совместимости данных.
#
# Модуль чистый: ни Tk, ни потоков — тестируется напрямую.
# =========================================================

from __future__ import annotations

import difflib
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    import phrases                    # библиотека смысловых пар (§55)
except Exception:                         # pragma: no cover
    phrases = None

_log = logging.getLogger(__name__)

# ---------- типы уроков ----------
SPEAKING = "speaking"
CHAT = "chat"
LISTENING = "listening"
# ПРОВЕРОЧНОЕ занятие в конце каждого блока: Джейн НЕ учит новому,
# а проверяет, закрепился ли материал блока (см. §8 снимка проекта).
CHECK = "check"
MIXED = "mixed"                 # не используем в UI (совместимость данных)
# Шаг 3 (02.11.2026): СЦЕНА — урок-диалог по жизненной ситуации (ресторан).
# Реплики участника (официанта) ведёт ПРИЛОЖЕНИЕ: готовые вопросы берутся из
# scenes.py по номеру шага, модель в сцене не зовётся совсем (вариант А).
SCENE = "scene"
# §80 (15.11.2026): ПЕТЛЯ — «работа над ошибками» ВМЕСТО экзамена (4-й урок
# блока). Задания даёт приложение (loop_tasks по правилам из пробелов),
# урок идёт, пока loop_progress.progress()["pass"] не станет True.
LOOP = "loop"
# §107 (02.12.2026): ФОТО — отдельный урок блока («опиши, что видишь»).
# Решение ученика: у фото свой номер (у Пустыни — 1.6), а не хвост
# последнего урока. Задание ведёт ПРИЛОЖЕНИЕ: порог букв, проверка, зачёт.
PHOTO = "photo"
# 04.12.2026 (решение ученика): УРОКИ СЛОВ, ДВА ЭТАПА.
#   WORDS       — «Words: Learn»: слово ВИДНО, ученик говорит фразу.
#                 Это обучение: порога нет, баллов не даёт.
#   WORDS_CHECK — «Words: Recall»: слово СКРЫТО, вспоминает сам. Работает
#                 как петля: порог и прогресс-бар, не сдал — петля закрыта.
WORDS = "words"
WORDS_CHECK = "words_check"

KNOWN_TYPES = (SPEAKING, CHAT, LISTENING, CHECK, MIXED, SCENE, LOOP, PHOTO,
               WORDS, WORDS_CHECK)
DEFAULT_TYPE = SPEAKING

TYPE_LABELS = {
    SPEAKING: "говорение",
    CHAT: "текст",
    LISTENING: "аудирование",
    CHECK: "проверка",
    MIXED: "смешанный",
    SCENE: "сцена",
    LOOP: "петля",
    PHOTO: "фото",
    WORDS: "слова: учу",
    WORDS_CHECK: "слова: помню",
}

# Каналы ответа (наборы), по типам уроков.
_VOICE = {"voice"}
_TEXT = {"text"}

# ---------- сколько реплик — «занятие отработано» ----------
# Значение берём из config (одна точка настройки), с безопасным дефолтом.
try:
    import config as _config
    DEFAULT_REPLY_TARGET = max(1, int(getattr(_config, "LESSON_REPLY_TARGET", 12) or 12))
except Exception:                                     # pragma: no cover
    DEFAULT_REPLY_TARGET = 12
# Проверка блока = ЭКЗАМЕН: ровно 10 вопросов (решение ученика 24.10.2026).
# Число живёт в exam.py (там же балл и проходной), здесь только читаем —
# чтобы не было двух разных «10» в проекте.
try:
    import exam as _exam
    CHECK_REPLY_TARGET = max(1, int(_exam.QUESTIONS))
except Exception:                                     # pragma: no cover
    CHECK_REPLY_TARGET = 10

# ---------- задания внутри урока (§36, 26.10.2026) ----------
# Обычный урок = несколько маленьких заданий, каждое по циклу:
# дал задание → ученик ответил (с ошибкой) → исправил и попросил повторить →
# ученик повторил ВЕРНО → задание засчитано → сразу следующее.
# Значения берём из config (одна точка настройки), дефолт — безопасный.
try:
    TASKS_PER_LESSON = max(0, int(getattr(_config, "LESSON_TASKS", 3)))
except Exception:                                     # pragma: no cover
    TASKS_PER_LESSON = 3
try:
    MAX_TASK_ATTEMPTS = max(1, int(getattr(_config, "LESSON_TASK_ATTEMPTS", 3)))
except Exception:                                     # pragma: no cover
    MAX_TASK_ATTEMPTS = 3

# Фаза задания:
#   TASK_ASK  — задание дано, ждём первый ответ ученика;
#   TASK_FIX  — ответ с ошибкой, ждём ВЕРНЫЙ ПОВТОР исправления;
#   TASK_DONE — все задания сделаны (урок закрывается).
TASK_ASK = "ask"
TASK_FIX = "fix"
TASK_DONE = "done"
# §55 (31.10.2026): первое задание урока — ДРИЛЛ по ПРОШЛОЙ ошибке ученика.
# От «fix» отличается только тем, КТО попросил повтор: там ошибка случилась
# сейчас, здесь — пара «было -> стало» взята из базы ошибок (gaps.top_pair).
TASK_DRILL = "drill"
# Шаг 3 (02.11.2026): фаза СЦЕНЫ. Вопросы задаёт приложение (scenes.py),
# ученик отвечает; шаг считается пройденным, когда отвечен его последний
# вопрос. Задание урока = ШАГ сцены (6 шагов = 6 заданий).
TASK_SCENE = "scene"
# §144 (06.12.2026): фаза ЖИВОГО РАЗГОВОРА. Вопросы урока прозвучали —
# дальше бот просто разговаривает с учеником: спрашивает по его словам и по
# теме урока, ученик отвечает голосом. Решение ученика: «убрать таски, мы и
# так тренируем говорение по пути диалога».
TASK_TALK = "talk"
# Сколько раз повторяем ОДИН вопрос сцены, если ответа на английском нет
# (молчание или русский текст), прежде чем идти дальше с пометкой.
SCENE_TRIES = 1

# §82 (15.11.2026): фаза ПЕРЕВОДА. Задание даёт ПРИЛОЖЕНИЕ (data/tasks_a2.json):
# ученик видит РУССКУЮ фразу и строит английскую сам. Модель фразу не сочиняет —
# иначе она менялась бы от урока к уроку, и сверять было бы не с чем.
TASK_TRANSLATE = "translate"
# §80: фаза ПЕТЛИ. Пункт плана даёт приложение (loop_tasks), ответ
# сверяется как перевод, зачёт двигает серию правила.
TASK_LOOP = "loop"
TASK_WORDS = "words"      # 04.12.2026: урок слов (этап 1 или 2)

# Что вернул Аналитик про ответ ученика (вариант Б, §36).
ANSWER_CORRECT = "correct"      # ответ по заданию и без реальных ошибок
ANSWER_NEEDS_FIX = "needs_fix"  # пытался, но есть что исправлять
ANSWER_REPEAT_OK = "repeat_ok"  # это тот самый верный повтор исправления
ANSWER_UNCLEAR = "unclear"      # не понять (вопрос, комментарий, не по теме)
ANSWER_STATES = (ANSWER_CORRECT, ANSWER_NEEDS_FIX, ANSWER_REPEAT_OK,
                 ANSWER_UNCLEAR)

# Насколько похожим должен быть повтор (вариант В, без модели).
REPEAT_RATIO = 0.80
# §55: дрилл по ПРОШЛОЙ ошибке строже. «go to lay down» и «go to lie down»
# отличаются одной буквой (похожесть 0.87), поэтому обычный порог засчитывал
# бы ученику сам его старый неверный вариант.
DRILL_RATIO = 0.95
# §55 шаг 2: сколько раз даём попробовать ОДНУ фразу дрилла, прежде чем
# показать эталон и пойти дальше (иначе ученик застревает на фразе).
DRILL_TRIES = 2


# =========================================================
# Чистые функции по типу урока
# =========================================================
def normalize_type(value: Any) -> str:
    """Тип урока к одному из KNOWN_TYPES. Неизвестное/пустое → speaking."""
    name = str(value or "").strip().lower()
    return name if name in KNOWN_TYPES else DEFAULT_TYPE


def allowed_inputs(lesson_type: Any) -> Set[str]:
    """Какие каналы ответа разрешены: {'voice'}, {'text'} или оба.

    speaking / listening → только голос (главная цель проекта — говорение);
    chat → только текст; mixed → и голос, и текст.
    """
    name = normalize_type(lesson_type)
    if name == CHAT:
        return set(_TEXT)
    if name in (MIXED, SCENE, LOOP, WORDS, WORDS_CHECK):
        # сцена-пилот: на время проверки отвечаем и голосом, и текстом
        # (решение ученика 02.11.2026), чтобы быстрее поймать баги.
        # §80: в петле — так же: материал повторный, текст не мешает.
        return set(_VOICE) | set(_TEXT)
    if name == LISTENING:
        # §106 (решение ученика 02.12.2026): урок-аудирование — ОТВЕТ =
        # ПЕРЕСКАЗ, и пересказать можно и голосом, и ТЕКСТОМ, по-русски или
        # по-английски. Раньше здесь стоял только голос, и напечатать пересказ
        # было нельзя вовсе, а русский текст уходил в переводчик.
        return set(_VOICE) | set(_TEXT)
    if name == PHOTO:
        # §107: описать фото можно и голосом, и текстом — счётчик букв
        # считает одинаково (решение ученика 26.10.2026).
        return set(_VOICE) | set(_TEXT)
    # speaking / check — только голос
    return set(_VOICE)


def needs_microphone(lesson_type: Any) -> bool:
    """Нужен ли микрофон для этого урока."""
    return "voice" in allowed_inputs(lesson_type)


def needs_text(lesson_type: Any) -> bool:
    """Разрешён ли текстовый ввод на этом уроке."""
    return "text" in allowed_inputs(lesson_type)


def type_label(lesson_type: Any) -> str:
    """Человеческая подпись типа урока («говорение», «текст»…)."""
    return TYPE_LABELS.get(normalize_type(lesson_type), TYPE_LABELS[DEFAULT_TYPE])


# Что Джейн делает в САМОМ НАЧАЛЕ урока — зависит от типа.
# Для listening это «режим рассказа»: короткая история на уровне ученика,
# а потом просьба пересказать её (по-русски или по-английски).
OPENING_TASKS = {
    SPEAKING: ("Greet the student and give the FIRST small speaking task "
               "(one thing at a time)."),
    CHAT: ("Greet the student and ask the FIRST small written question "
           "(the student answers by typing)."),
    LISTENING: ("Tell a SHORT, simple story (5-7 short sentences) that fits "
                "the topic and the student's level. Tell it warmly, with a "
                "beginning and an ending. Then ask the student to RETELL what "
                "they heard — in Russian or in English, as they prefer."),
    PHOTO: ("Greet the student in ONE short sentence: the photo task comes "
            "next (the app shows the picture itself)."),
    CHECK: ("This is a CHECK lesson: the student has already finished all the "
            "lessons of this block. Do NOT teach anything new and do not "
            "explain rules. Ask ONE question at a time from this block's "
            "topics and let the student answer; keep each question short. "
            "If the answer is wrong, do not correct at once — first give one "
            "more chance with a simpler question. Near the end say in two "
            "sentences what went well and what needs practice."),
}


def opening_task(lesson_type: Any) -> str:
    """Инструкция для первой реплики урока (пусто для неизвестного типа)."""
    return OPENING_TASKS.get(normalize_type(lesson_type), "")


def is_story_lesson(lesson_type: Any) -> bool:
    """Урок-рассказ (аудирование): слушаем историю и пересказываем."""
    return normalize_type(lesson_type) == LISTENING


def is_words_lesson(lesson_type: Any) -> bool:
    """Урок СЛОВ (04.12.2026): этап «учу» или «помню» (words_check).

    Такой урок идёт СТРАНИЦЕЙ во вкладке «Слова», а не в чате, поэтому
    объявление урока пишется на саму страницу (см. _begin_lesson).
    """
    return normalize_type(lesson_type) in (WORDS, WORDS_CHECK)


def is_photo_lesson(lesson_type: Any) -> bool:
    """Урок «опиши фото» (§107) — задание ведёт приложение, модель молчит."""
    return normalize_type(lesson_type) == PHOTO


def is_check_lesson(lesson_type: Any) -> bool:
    """ПРОВЕРОЧНОЕ занятие в конце блока: не учим, а проверяем."""
    return normalize_type(lesson_type) == CHECK


def allows_dictionary(lesson_type: Any, exam_lesson: Any = None) -> bool:
    """Работает ли словарь-подсказка на этом занятии.

    Обычный урок — работает: подсказка это учёба, за неё не наказывают.
    Экзамен (проверка блока) — НЕ работает: подсказок нет вообще
    (решение ученика 24.10.2026), иначе балл становится фиктивным.
    exam_lesson: True/False/None — уточнение от окна, если известно.
    """
    if exam_lesson is False:
        return True
    return not is_check_lesson(lesson_type)


def locked_hint(lesson_type: Any) -> str:
    """Подсказка в поле ввода во время урока «только голосом» (single source).

    Замок отнимает ОТПРАВКУ английского текста, но НЕ ввод: ученик может
    написать слово по-русски и получить перевод — ответить он всё равно
    должен вслух (решение ученика 23.10.2026).
    """
    name = normalize_type(lesson_type)
    if name == LISTENING:
        # §106: с 02.12.2026 текстовый ввод в аудировании РАЗРЕШЁН, поэтому
        # эту строку никто не увидит — оставлена как честное описание.
        return ("🎧 Слушай и перескажи — голосом или текстом, "
                "по-русски или по-английски")
    if name == CHECK:
        # ЭКЗАМЕН: подсказок нет вообще (решение ученика) — ни перевода,
        # ни вставки ↺. Слово по-русски здесь не просим.
        return "🎯 Экзамен: отвечай вслух по-английски · подсказок нет"
    return "🎤 Говори в микрофон · слово по-русски → перевод"


def voice_hint(lesson_type: Any) -> str:
    """Подсказка к кнопке записи для голосовых уроков."""
    name = normalize_type(lesson_type)
    if name == LISTENING:
        return "🎧 Ответь голосом"
    if name == CHECK:
        return "📝 Ответь голосом"
    return "🎤 Ответь голосом"


# ---------- задания: кто и как решает «сдано» (§36) ----------

# Слова, которые не делают задание «тем же самым» (11.11.2026).
# Нужно для правила «не спрашивай то, что ученик уже сделал».
_TASK_STOP_WORDS = frozenset(
    """the a an and or but to of in on at for with from by is are am was were
    be been you your yours i me my we our us he she it they them his her its this
    that these those do does did have has had can could would should will shall
    may might must please now then again say told tell repeat think want like
    about what who where when why how one two three four five six seven eight
    nine ten very really just also more most some any all not no yes ok okay
    good great nice well done right correct wrong another else thing things
    """.split())


def task_words(text: Any) -> set:
    """Смысловые слова задания: по ним видно, что задание ПОВТОРЯЕТСЯ."""
    return {w for w in _flat(text).split()
            if len(w) > 2 and w not in _TASK_STOP_WORDS}


def same_task(first: Any, second: Any) -> bool:
    """Одно и то же задание? (§70, 11.11.2026: «это что, молитва?»)

    Сравнение по СМЫСЛОВЫМ словам, а не по тексту: живой урок city/3.3 —
    модель дала `i bought a hat at the store`, засчитала, а потом попросила
    `i bought a hat` ещё раз (и это уже третье задание урока).
    Порог 0,5 подобран на этом же уроке: пересечение {bought, hat} = 1,0,
    а «What did you buy yesterday?» с ним не пересекается вовсе.
    """
    one = task_words(first)
    two = task_words(second)
    if not one or not two:
        return False
    common = len(one & two)
    return common >= 2 and common / float(min(len(one), len(two))) >= 0.5


def tasks_for(lesson_type: Any) -> int:
    """Сколько заданий в уроке: 0 — считаем по репликам, как раньше.

    Экзамен (check) и аудирование (listening) в цикл заданий НЕ входят:
    у экзамена свои 10 вопросов (exam.QUESTIONS, §30), у рассказа —
    пересказ целиком, его на «повтори фразу» не разложишь.
    """
    if normalize_type(lesson_type) in (CHECK, LISTENING):
        return 0
    # §107: у фото-урока ОДНО задание — описать картинку. Зачёт ставит
    # приложение по порогу букв (_picture_reply), модель не участвует.
    if normalize_type(lesson_type) == PHOTO:
        return 1
    return TASKS_PER_LESSON


# §77 (12.11.2026): ГДЕ ПРАВИМ ПО ХОДУ, А ГДЕ МОЛЧА.
# Лестница внутри блока (решение ученика 12.11.2026):
#   3.1/3.2 speaking — правим СРАЗУ: правка целевой фразы и есть обучение;
#   3.3 chat        — молчим и копим: цель chat-урока — говорить не
#                     останавливаясь, ошибки уйдут в базу и в конец занятия;
#   3.4 check       — экзамен: подсказок нет вовсе (у него свой путь).
# Значение по умолчанию True: неизвестный тип ведёт себя как раньше.
CORRECTS_ON_THE_FLY = {SPEAKING: True, CHAT: False, LISTENING: False,
                       CHECK: False}


def corrects_on_the_fly(lesson_type: Any) -> bool:
    """Просить верный повтор СРАЗУ (True) или копить ошибки до конца (False)?"""
    return bool(CORRECTS_ON_THE_FLY.get(normalize_type(lesson_type), True))


def _flat(text: Any) -> str:
    """Текст без регистра, знаков и лишних пробелов — чтобы сравнивать «то же».

    Та же нормализация, что у Аналитика (roles/analyst.py): сравнение повтора
    не должно зависеть от точки в конце и большой буквы.
    """
    value = str(text or "").lower()
    keep = []
    for ch in value:
        keep.append(ch if (ch.isalnum() or ch == "'") else " ")
    return " ".join("".join(keep).split())


def _latin_words(text: Any) -> List[str]:
    """Английские слова в ответе (латиница). Пусто — английского нет.

    Нужно сцене: на вопрос официанта ученик может ответить по-русски или
    молчанием — такой ответ не принимаем, вопрос повторяем (решение ученика:
    сцена — это практика говорения, а не перевод).
    """
    words = []
    for chunk in str(text or "").split():
        word = "".join(ch for ch in chunk if ch.isalpha())
        if word and all("a" <= ch.lower() <= "z" for ch in word):
            words.append(word.lower())
    return words


# ---------------------------------------------------------------------------
# §65 (10.11.2026): «НЕ ПРИДИРАТЬСЯ» — сравнение по СМЫСЛУ, а не по буквам
# ---------------------------------------------------------------------------
# Решение ученика 109: одну мысль можно сказать по-разному, и зачёт должен
# быть, если сказано ТО ЖЕ САМОЕ. Живой случай 10.11.2026: задание просило
# «would like to see», ученик сказал «I want to see» — и слышал «Not quite».
# Без модели приводим «чуть другое» к одной форме: сокращения, разговорные
# стяжки, вежливые вставки, порядок слов.
_CONTRACTIONS = (
    ("won't", "will not"), ("can't", "cannot"),
    ("i'm", "i am"), ("i've", "i have"), ("i'll", "i will"),
    ("i'd", "i would"), ("you're", "you are"), ("you've", "you have"),
    ("you'll", "you will"), ("you'd", "you would"),
    ("we're", "we are"), ("we've", "we have"), ("we'll", "we will"),
    ("they're", "they are"), ("they've", "they have"),
    ("they'll", "they will"), ("he's", "he is"), ("she's", "she is"),
    ("it's", "it is"), ("that's", "that is"), ("what's", "what is"),
    ("there's", "there is"), ("let's", "let us"),
    ("isn't", "is not"), ("aren't", "are not"), ("wasn't", "was not"),
    ("weren't", "were not"), ("don't", "do not"), ("doesn't", "does not"),
    ("didn't", "did not"), ("haven't", "have not"), ("hasn't", "has not"),
    ("hadn't", "had not"), ("wouldn't", "would not"),
    ("couldn't", "could not"), ("shouldn't", "should not"),
)
# §120 (05.12.2026): СТЯЖКИ БЕЗ АПОСТРОФА. Ученик и STT часто пишут «ive»,
# «weve», «dont» — смысл тот же, но код стяжку не узнавал: набор значимых
# слов не сходился, и верная фраза уходила к модели (лишний шаг, иногда
# промах). Такой же словарь уже есть у Аналитика
# (roles/analyst.py::_NO_APOSTROPHE) — здесь он для сверки СМЫСЛА.
_NO_APOSTROPHE = (
    ("ive", "i have"), ("im", "i am"), ("youre", "you are"),
    ("youve", "you have"), ("weve", "we have"), ("we re", "we are"),
    ("theyre", "they are"), ("theyve", "they have"),
    ("theres", "there is"), ("thats", "that is"), ("whats", "what is"),
    ("dont", "do not"), ("doesnt", "does not"), ("didnt", "did not"),
    ("isnt", "is not"), ("arent", "are not"), ("wasnt", "was not"),
    ("werent", "were not"), ("havent", "have not"), ("hasnt", "has not"),
    ("hadnt", "had not"), ("wont", "will not"), ("cant", "cannot"),
    ("couldnt", "could not"), ("wouldnt", "would not"),
    ("shouldnt", "should not"),
)
# Разговорные стяжки: в речи звучат так же, как полная форма.
_SPOKEN = (("wanna", "want to"), ("gonna", "going to"),
           ("gotta", "got to"), ("kinda", "kind of"),
           ("lemme", "let me"), ("gimme", "give me"))
# Вежливые вставки, которые смысла не меняют. «just»/«like»/«so» сюда НЕ
# входят: они бывают частью фразы («just looking», «I'd like»).
_FILLERS = frozenset(("please", "well", "um", "uh", "erm", "hmm",
                      "oh", "ah", "eh", "yeah", "ok", "okay"))
# Служебные слова: артикли, местоимения-подлежащие, формы be. Их пропуск
# смысла не меняет: «Looking for a jacket» и «I'm looking for a jacket» —
# одна мысль (решение 109: придираться к мелочам не надо). Отрицание
# («not») из списка СНАРУЖИ — его отдельно сверяет same_meaning.
_NEGATIONS = frozenset(("not", "no", "never", "nothing", "nobody"))
_SKIP = frozenset(("a", "an", "the", "i", "you", "we", "they", "he", "she",
                   "it", "am", "is", "are", "was", "were", "be"))


def _meaning_words(text: Any) -> List[str]:
    """Слова фразы в ОДНОЙ форме: сокращения раскрыты, вставки убраны."""
    value = " " + _flat(text) + " "
    for short, full in _CONTRACTIONS:
        value = value.replace(" " + short + " ", " " + full + " ")
    for short, full in _SPOKEN:
        value = value.replace(" " + short + " ", " " + full + " ")
    for short, full in _NO_APOSTROPHE:
        value = value.replace(" " + short + " ", " " + full + " ")
    return [w for w in value.split()
            if w and w not in _FILLERS and w not in _SKIP]


# §87.1-2 (18.11.2026): ПОРЯДОК служебных слов — тоже смысл.
# Живой урок city/4.2 засчитал без модели две ОШИБКИ:
#   «this one is cheaper, but not is better» вместо «but IS NOT better»;
#   «which is a phone better for you» вместо «which phone is better».
# Сравнение «все значимые слова на месте» этого не видит: ведь
# служебные слова из сравнения выбрасываются. Скелет — всё, КРОМЕ
# значимых слов; его порядок и состав сверяем строго. Спорные
# случаи уходят к модели (MAYBE), а не в ложный зачёт.
_SKELETON = frozenset((
    "a", "an", "the", "not", "no", "never", "nothing", "nobody",
    "am", "is", "are", "was", "were", "be", "been",
    "do", "does", "did", "will", "would", "shall", "should", "can",
    "could", "may", "might", "must", "have", "has", "had",
    "what", "which", "who", "whom", "whose", "where", "when", "why", "how",
    "there",
))


def _skeleton(text: Any) -> List[str]:
    """Служебные слова фразы ПО ПОРЯДКУ (§87)."""
    return _skeleton_words(_flat(text).split())


# Слова, которые не стоит называть подсказкой: сами по себе
# они не ответ (а весь смысл всё равно не подскажут).
_HINT_STOP = frozenset(("than", "that", "to", "of", "for", "in", "on", "at",
                        "and", "but", "or", "with", "as", "from", "by", "so"))


def missing_words(said: Any, want: Any) -> List[str]:
    """Значимые слова эталона, которых в ответе НЕТ (§87.3).

    Нужно для подсказки после второго промаха: ученик услышит САМО СЛОВО,
    а не только название правила. Эталон целиком по-прежнему приходит
    только на пределе попыток: подсказка не должна быть готовым ответом.
    """
    have = set(_meaning_words(said))
    out = []
    for w in _meaning_words(want):
        if w in have or w in _HINT_STOP or len(w) < 2 or w in out:
            continue
        out.append(w)
    return out


# §90.1 (21.11.2026): ПРОМАХ ПО СЛОВУ — не то же, что промах по ФОРМЕ.
# Решение ученика (вариант Б): в части «вопросы по сцене» форму не правим.
# Но «poor» вместо «bad», «incheap» вместо «cheap» — это НЕ форма, это
# нехватка слова. Такое нельзя молча прощать: ученик должен услышать верное
# слово и получить его в словарь, а не в пробелы по грамматике (§88, находка 5).
#
# Чьи ярлыки: закрытый список правил Аналитика (roles/analyst.py).
# word_choice — не то слово или не та форма слова; spelling — буквы.
WORD_RULES = frozenset(("word_choice", "spelling"))


def lesson_words(lesson: Any) -> Set[str]:
    """Слова МАТЕРИАЛА урока в нижнем регистре: сцена, вопросы, слова темы.

    Нужны как фильтр от выдумок: «верное» слово, которого нет ни в сцене, ни
    в вопросе, ни в словах урока, — это догадка модели, а не словарь ученика.
    """
    out: Set[str] = set()
    if not isinstance(lesson, dict):
        return out
    chunks: List[str] = []
    for word in (lesson.get("words") or ()):
        chunks.append(str(word or ""))
    for row in (lesson.get("scene") or ()):
        if isinstance(row, dict):
            chunks.append(str(row.get("en") or ""))
    for question in (lesson.get("ask") or ()):
        chunks.append(str(question or ""))
    for chunk in chunks:
        out.update(re.findall(r"[a-z']+", chunk.lower()))
    return out


def _same_short_word(one: Any, two: Any) -> bool:
    """ok / okay — ОДНО слово в уроке (§97).

    Нужно для правила «слово ученика есть в материале»: «OK» в уроке и
    «okay» в ответе — это вариация записи, а не другое слово. Короткие
    обрубки («a», «is») сюда не пускаем: от двух букв.
    """
    first, second = str(one or "").lower(), str(two or "").lower()
    if len(first) < 2 or len(second) < 2:
        return False
    return first.startswith(second) or second.startswith(first)


def is_word_miss(err: Any, known: Optional[Set[str]] = None) -> bool:
    """Это промах по СЛОВУ, а не по форме? known — слова материала урока.

    Три условия, все обязательны:
      1) ярлык правила из «словарных» (word_choice / spelling);
      2) правка НЕ та же самая строка (иначе это не правка);
      3) каждое значимое слово правки ЕСТЬ в материале урока. Условие 3 —
         фильтр от выдумок: на верной фразе «the battery is worse» модель
         выдавала «worse -> bad», а слова bad в уроке нет.
    """
    if not isinstance(err, dict):
        return False
    rule = str(err.get("rule") or "").strip().lower()
    if rule not in WORD_RULES:
        return False
    wrong = _flat(err.get("wrong"))
    correct = _flat(err.get("correct"))
    if not correct or wrong == correct:
        return False
    want = [w for w in _meaning_words(correct) if w not in _HINT_STOP]
    if not want:
        return False
    if known:
        known = {str(w).lower() for w in known}
        if not all(w in known for w in want):
            return False
        # 30.11.2026 (§97): СЛОВО УЧЕНИКА ТОЖЕ ЕСТЬ В УРОКЕ — не промах.
        # Живой урок 1.3: вопрос «Is Tom fine or OK?», ученик ответил
        # «tom is okay», Аналитик сказал «ответ по вопросу — да». Бот всё
        # равно «исправил» okay -> fine и попросил повторить. Но OK стоит в
        # самом вопросе и в словах урока — ученик выбрал ВТОРОЙ вариант из
        # тех, что предложил материал. Это не нехватка слова.
        # Сравниваем и короткие пары (ok / okay): одно — начало другого.
        # ⚠️ Берём СЫРЫЕ слова, а не _meaning_words: «okay» и «ok» лежат в
        # _FILLERS, и фильтр вставок выбросил бы как раз живой случай.
        for word in re.findall(r"[a-z']+", str(wrong).lower()):
            if word in _HINT_STOP:
                continue
            if word in known or any(_same_short_word(word, item)
                                    for item in known):
                return False
    return True


def word_misses(errors: Any, lesson: Any = None) -> List[Dict[str, str]]:
    """Промахи по СЛОВУ из разбора: [{"wrong": ..., "correct": ...}] (§90.1)."""
    known = lesson_words(lesson)
    out: List[Dict[str, str]] = []
    for err in (errors or ()):
        if not is_word_miss(err, known):
            continue
        item = {"wrong": str(err.get("wrong") or "").strip(),
                "correct": str(err.get("correct") or "").strip()}
        if item not in out:
            out.append(item)
    return out


def mark_word_misses(analysis: Any, lesson: Any = None) -> Any:
    """Промах по слову записать как vocabulary, а не как грамматику (§90.1).

    Так он попадает в СЛОВАРЬ и в «Работу над ошибками» по слову, а не в
    пробелы по правилу: лечится он не правилом, а словом.
    """
    if not isinstance(analysis, dict):
        return analysis
    errors = [e for e in (analysis.get("errors") or ()) if isinstance(e, dict)]
    if not errors:
        return analysis
    known = lesson_words(lesson)
    out = []
    changed = False
    for err in errors:
        item = err
        if (is_word_miss(err, known)
                and str(err.get("type") or "").strip().lower() != "vocabulary"):
            item = dict(err)
            item["type"] = "vocabulary"
            changed = True
        out.append(item)
    if not changed:
        return analysis
    data = dict(analysis)
    data["errors"] = out
    return data

# §91.6 (22.11.2026): ПРИНИМАЕМ ТО, ЧЕМУ УЧИМ.
# Замер на живых ответах ученика (logs/_probe_sm.py): код отдавал модели
# 6 фраз из 8, и 4 из них модель судила НЕВЕРНО. Причина — буквальное
# сравнение служебных слов: скелет «Is there a cheaper phone?» = (is, there,
# a), а у ответа «is there any cheaper phone?» = (is, there): артикль
# заменился на any — и верный ответ объявлен чужим. Так же ломались
# this/that и четыре способа спросить «есть ли у вас X».
#
# Правило (живая речь, а не учебник):
#   • any / some / a — ОДНО И ТО ЖЕ в вопросе о наличии: «do you have any
#     cheaper phone», «is there a cheaper phone», «have you got some»;
#   • the ↔ a — РАЗНОЕ и остаётся разным: «the small phone» (тот самый) и
#     «a small phone» (какой-то) — это настоящая ошибка, а не вариант;
#   • this / that (и these / those) при выборе из двух — одно и то же;
#     единственное и множественное — РАЗНОЕ (this ≠ these).
_DEMO = {"this": "dem", "that": "dem", "these": "dem_pl", "those": "dem_pl"}
_DET_ONE = {"any": "a", "some": "a"}
_POSSESSION = (("is there ", "have "), ("are there ", "have "),
               ("there is ", "have "), ("there are ", "have "),
               ("do you have ", "have "), ("do they have ", "have "),
               ("have you got ", "have "), ("have you any ", "have a "))


def _canon_words(text: Any) -> List[str]:
    """Слова фразы в ОДНОЙ форме: стяжки, «есть ли», any/some, указательные.

    §91.6. Нужна только для СВЕРКИ СМЫСЛА; в подсказках (missing_words)
    остаются настоящие слова ученика — иначе подсказка называла бы «a»
    вместо «any» и путала.
    """
    value = " " + _flat(text) + " "
    for short, full in _CONTRACTIONS:
        value = value.replace(" " + short + " ", " " + full + " ")
    for short, full in _SPOKEN:
        value = value.replace(" " + short + " ", " " + full + " ")
    for short, full in _NO_APOSTROPHE:
        value = value.replace(" " + short + " ", " " + full + " ")
    for short, full in _POSSESSION:
        value = value.replace(short, full)
    return [_DEMO.get(w, _DET_ONE.get(w, w)) for w in value.split() if w]


def _canon_meaning(text: Any) -> List[str]:
    """Значимые слова в канонической форме (§91.6)."""
    return [w for w in _canon_words(text)
            if w not in _FILLERS and w not in _SKIP]


def _skeleton_words(words: List[str], loose: bool = False) -> List[str]:
    """Служебные слова ПО ПОРЯДКУ (§87). loose — артикли не в счёт (§91.6)."""
    keep = _SKELETON - frozenset(_ARTICLES) if loose else _SKELETON
    return [w for w in words if w in keep]


def same_meaning(said: Any, want: Any, rule: Any = None) -> bool:
    """Сказано ТО ЖЕ САМОЕ, пусть и другими словами? (решение 109)

    §91.6 (22.11.2026): «есть ли», any/some/a и this/that сравниваются как
    одно и то же (см. _canon_words), а the ↔ a остаётся ошибкой.
    rule принимается для совместимости и будущих правил: сейчас сверка от
    него НЕ зависит — мягкость одна для всех уроков.


    Правило простое: все значимые слова эталона есть в ответе, порядок не
    важен, сокращения и вежливые вставки не считаются. Чего этот путь НЕ
    умеет — настоящие синонимы («see» / «watch»): их решает модель, но только
    в момент промаха (ui/app.py::_meaning_second_look), а не на каждом ответе.

    Отрицание сверяется ОТДЕЛЬНО: «I do» и «I don't» дают одинаковый набор
    значимых слов, и без этой проверки промах засчитывался бы как верный.
    """
    want_all = _canon_words(want)
    said_all = _canon_words(said)
    want_words = [w for w in want_all
                  if w not in _FILLERS and w not in _SKIP]
    if not want_words:
        return False
    said_words = [w for w in said_all
                  if w not in _FILLERS and w not in _SKIP]
    # §91.7 (22.11.2026): живой урок 4.3 — ученик сказал «this one is expensive
    # than that one» вместо «It is more expensive than that one». Смысл тот же:
    # при «than» слово more — только маркер сравнения, а не отдельное слово.
    # Без «than» НЕ трогаем: «more expensive» и «expensive» — разный смысл.
    if "than" in said_all and "than" in want_all:
        want_words = [w for w in want_words if w != "more"]
        said_words = [w for w in said_words if w != "more"]
    if not said_words:
        return False
    bad = sum(1 for w in said_words if w in _NEGATIONS)
    if bad != sum(1 for w in want_words if w in _NEGATIONS):
        return False
    if _skeleton_words(said_all) != _skeleton_words(want_all):
        return False
    have = set(said_words)
    return all(w in have for w in want_words)


# §76 (11.11.2026): МИНИМУМ ФРАЗЫ, а не слова.
# Живой урок city/3.3: Аналитик вернул правку одним словом (sell, buy, bought),
# код попросил «say it once more: bought», и урок превратился в словарный
# тренажёр. Ученик: «нахера мне учить по одному слову, мне нужны фразы,
# построения фраз». Отдельно для слов есть занятие «Слова».
# Правило: просим повторить ФРАЗУ — свою же реплику ученика с исправленным
# словом. Одно слово не просим никогда.
MIN_PHRASE_WORDS = 3


def _words_count(text: Any) -> int:
    """Сколько в куске СЛОВ (включая «a», «i» — иначе «i want a jacket» = 2)."""
    return len([w for w in _flat(text).split() if w])


# Слова вежливости и согласия — сами по себе НЕ ответ по заданию.
FILLER_WORDS = {
    "ok", "okay", "yes", "yeah", "no", "nope", "thanks", "thank", "please",
    "hi", "hello", "bye", "well", "fine", "sure", "right", "good", "great",
    "mm", "hmm", "ah", "oh",
}


# §93 (24.11.2026): ЧИСТЫЙ ШУМ. Подтверждение Аналитика такие слова не спасает:
# «ok», «hmm», «мм» — не ответ на вопрос, даже если разбор ошибся.
NOISE_WORDS = {"ok", "okay", "hmm", "mm", "mmm", "ah", "oh", "uh", "well",
               "eh", "hm"}


def looks_like_answer(said: Any) -> bool:
    """Похоже ли это на ОТВЕТ ПО ЗАДАНИЮ, а не на случайное слово.

    §76 (11.11.2026), живой урок city/3.3: урок засчитал задание за реплику
    «bye», а до этого за «bolger» и «buy» — распознанный мусор и одно слово.
    Зачёт за мусор хуже незачёта: ученик видит «сделано», а не сделал ничего.

    Правило: минимум ДВА слова, и хотя бы одно из них — не вежливость
    («no, thanks» ответом по заданию не считается, «i want a card» — считается).
    """
    words = [w for w in _flat(said).split() if len(w) >= 2]
    if len(words) < 2:
        return False
    return any(word not in FILLER_WORDS for word in words)


# §97.1 (30.11.2026): одиночные слова, которые ответом по заданию НЕ бывают.
# Отличие от NOISE_WORDS: тут ещё вежливость («bye», «thanks»). А «no»,
# «yes», «hi», «hello», «fine» остаются ПРОВЕРЯЕМЫМИ: на A0 «no» —
# законный ответ на «Does Anna ask Tom about his day?» (живой урок 1.3).
_CHECK_SKIP = frozenset(NOISE_WORDS | {"thanks", "thank", "please",
                                    "bye", "goodbye", "sir", "madam"})


def answer_needs_check(said: Any) -> bool:
    """Стоит ли спрашивать модель, ответил ли ученик по заданию (§97.1).

    Живой урок Пустыни 1.1 (28.11.2026): вопрос «Who says hello first?»,
    ученик сказал «tom» — верно. Вопрос даже НЕ ПРОВЕРЯЛСЯ: в
    ``chat_controller._question_check`` стояла старая защита §76
    (``looks_like_answer``, нужно ДВА слова), она возвращала False, и
    ``question_ok`` оставался пустым. Дальше §93 засчитать не мог: ему
    нечего подтверждать. Итог — «Не ответ по заданию» на верном ответе.

    Правило: длинную реплику проверяем как раньше. Короткую — ТОЖЕ, если
    это не чистый шум: «ok», «hmm» вопросом не проверяются (робот 24.11
    поймал зачёт за «ok»). Мусор отсеет сама модель: она отвечает «нет».
    """
    if looks_like_answer(said):
        return True
    words = [w for w in _flat(said).split() if w]
    if not words or len(words) > 3:
        return False
    if all(word in NOISE_WORDS for word in words):
        return False
    if all(word in _CHECK_SKIP for word in words):
        return False
    return any(len(word) >= 2 and word.isalpha() for word in words)


# §182 (17.12.2026). Живой урок 3.5: ученик ответил «я не знаю» — приложение
# засчитало это как ответ (4/6), а учитель похвалил. «Не знаю» — не ответ:
# это отказ. Слова ловим регуляркой по русской и английской речи.
_DONT_KNOW_RE = re.compile(
    r"(?:^|\s)(?:я\s+)?не\s+знаю(?:\s|$)"
    r"|(?:^|\s)не\s+помню(?:\s|$)"
    r"|(?:^|\s)не\s+могу\s+вспомнить(?:\s|$)"
    r"|(?:^|\s)без\s+понятия(?:\s|$)"
    r"|(?:^|\s)не\s+уверен[а]?(?:\s|$)"
    r"|(?:^|\s)забыл[а]?(?:\s|$)"
    r"|(?:^|\s)i\s+(?:do\s+not|don'?t|dont)\s+know(?:\s|$)"
    r"|(?:^|\s)don'?t\s+know(?:\s|$)"
    r"|(?:^|\s)(?:i\s+)?(?:have\s+)?no\s+idea(?:\s|$)"
    r"|(?:^|\s)i\s+(?:do\s+not|don'?t|dont)\s+remember(?:\s|$)"
    r"|(?:^|\s)i\s+(?:can'?t|cannot)\s+remember(?:\s|$)"
    r"|(?:^|\s)i\s+forgot(?:\s|$)"
)


def says_dont_know(said: Any) -> bool:
    """Ученик сказал, что НЕ ЗНАЕТ ответа (§182). True — это не ответ.

    «Я не знаю», «не помню», «не могу вспомнить», «I don't know»,
    «no idea», «I don't remember» — отказ, а не ответ на вопрос урока.
    """
    return bool(_DONT_KNOW_RE.search(_flat(said)))


def answer_or_confirmed(said: Any, question_ok: Any = None) -> bool:
    """Ответ по заданию? Короткий ответ тоже, если Аналитик подтвердил.

    §93 (24.11.2026). Живой урок Пустыни 1.1: учитель попросил «Can you say
    "Hello" to me?», ученик сказал «hello» — ДВА раза «⏭️ Не ответ по
    заданию», хотя модель уже сказала «That is correct». Ученик слышал
    похвалу и видел, что задание стоит.

    Причина: ``looks_like_answer`` требует ДВА слова и выбрасывает
    hello/hi/yes/ok/fine (§76, защита от мусора вида «bolger»). На A0 верный
    ответ ЧАСТО одно слово: «hello», «red», «seven», «Monday».

    Правило: мусорную защиту оставляем, но она НЕ спорит с Аналитиком.
    ``question_ok is True`` значит «Аналитик посчитал, что это ответ на
    заданный вопрос» — тогда короткий ответ засчитывается.
    """
    if looks_like_answer(said):
        return True
    # Шум подтверждением не лечится: «ok» / «hmm» — не ответ, даже если
    # Аналитик ошибся. Робот (24.11.2026) поймал это на характере «молчун»:
    # за «ok» задание засчитывалось. До предела попыток (3) урок дойдёт сам.
    words = [w for w in _flat(said).split() if w]
    if len(words) == 1 and words[0] in NOISE_WORDS:
        return False
    return question_ok is True


def fix_sentence(said: Any, wrongs: Any, corrections: Any) -> str:
    """Реплика ученика с исправленной ошибкой — то, что просим повторить.

    «i don't sell anything» + wrong «sell» -> correct «buy» даёт
    «i don't buy anything»: ученик повторяет СВОЮ фразу целиком, а не слово.
    Возвращает пустую строку, если собрать фразу не вышло.
    """
    text = str(said or "").strip()
    if not text:
        return ""
    result = text
    pairs = list(zip(list(wrongs or []), list(corrections or [])))
    for wrong, correct in pairs:
        bad = str(wrong or "").strip()
        good = str(correct or "").strip()
        if not bad or not good:
            continue
        # меняем целым словом/куском, без учёта регистра первого символа
        pattern = re.compile(r"(?<![\w'])" + re.escape(bad) + r"(?![\w'])",
                             re.IGNORECASE)
        if pattern.search(result):
            result = pattern.sub(good, result, count=1)
    if _words_count(result) < MIN_PHRASE_WORDS:
        return ""
    return result.strip()


# §85 (16.11.2026): АРТИКЛЬ РЕШАЕТ. Живой урок city/4.1: ученик сказал
# «that is a biggest house» вместо «that is the biggest house» — задание
# засчитано, потому что сравнение по смыслу выбрасывает служебные слова.
# Для урока, где как раз артикль и отрабатывается, это ложный зачёт.
_ARTICLES = ("a", "an", "the")


def _articles(text: Any):
    """Список артиклей в тексте — по порядку (для строгой сверки)."""
    return [w for w in _flat(text).split() if w in _ARTICLES]


def same_function_words(said: Any, want: Any) -> bool:
    """Служебные слова совпадают? Сейчас строго про артикли a/an/the."""
    return _articles(said) == _articles(want)


def says_fix(student_text: Any, corrections) -> bool:
    """Ученик ПОВТОРИЛ исправление? Проверка без модели (вариант В, §36).

    Быстрый путь: Аналитик уже назвал правильные куски (`errors[].correct`),
    мы их запомнили и сравниваем текст ученика:
      * правильный кусок есть в сказанном целиком («went» в «I went home»);
      * или фраза похожа на нужную (difflib ≥ REPEAT_RATIO) — на случай,
        когда просили повторить целое предложение.
    ВАЖНО: пустой список исправлений → False. Иначе зачёт был бы бесплатным.
    Ограничение честное: смысл не понимаем, поэтому синонимы («I'm gonna»)
    этот путь НЕ ловит — для них есть Аналитик (вариант Б).
    """
    said = _flat(student_text)
    if not said:
        return False
    wanted = [_flat(item) for item in (corrections or [])]
    wanted = [item for item in wanted if item]
    if not wanted:
        return False
    for want in wanted:
        # §85: «a» вместо «the» — это НЕ тот же ответ, повтора не засчитываем.
        if not same_function_words(said, want):
            return False
        if want in said:
            continue
        # §65 (решение 109): та же мысль другими словами — тоже зачёт
        if same_meaning(student_text, want):
            continue
        # §87.1 (18.11.2026): похожесть прощала ОДНО неверное слово:
        # «the cheap phone has a poor battery» засчитывалось как повтор
        # «...a bad battery» (0,87 похожести). Живой урок city/4.2: задание 2/9
        # было засчитано за ответ без нужной правки. Теперь похожесть
        # работает, только если ВСЕ значимые слова эталона в ответе есть.
        if missing_words(student_text, want):
            return False
        if difflib.SequenceMatcher(None, said, want).ratio() >= REPEAT_RATIO:
            continue
        return False
    return True


# =========================================================
# Сессия занятия
# =========================================================
class LessonSession:
    """Состояние одного занятия по карте (урок из окна блока).

    Считает реплики УЧЕНИКА: голос и текст одинаково. Когда набрано
    reply_target реплик — помечается завершённым. Если ученик вышел
    раньше — прервано (не засчитывается, но прогресс уже записан).

    С 26.10.2026 (§36) у обычного урока есть ещё ЗАДАНИЯ (tasks_total):
    урок закрывается, когда сданы ВСЕ задания, а счётчик реплик остаётся
    страховкой от зависания. Экзамен и аудирование живут по репликам.
    """

    def __init__(self, lesson_id: str, point_id: Optional[str] = None,
                 lesson_type: Any = SPEAKING, title: str = "", topic: str = "",
                 block_number: Optional[int] = None, block_title: str = "",
                 reply_target: Optional[int] = None, code: str = "") -> None:
        self.lesson_id = str(lesson_id or "").strip()
        # code — короткий номер для экрана («1.1»). id уникален во всём
        # плане («forest/1.1»), но ученику такое показывать незачем.
        self.code = str(code or "").strip() or self.lesson_id
        self.point_id = str(point_id or "").strip() or None
        self.lesson_type = normalize_type(lesson_type)
        self.title = str(title or "").strip() or self.lesson_id
        self.topic = str(topic or "").strip() or self.title
        self.block_number = block_number
        self.block_title = str(block_title or "").strip()
        # 0 — это НЕ «нет значения»: явный лимит доводим до минимума 1,
        # а дефолт берём только когда лимит не задан вовсе (None).
        if reply_target is None:
            # проверочное занятие по умолчанию длиннее обычного урока
            target = (CHECK_REPLY_TARGET if self.lesson_type == CHECK
                      else DEFAULT_REPLY_TARGET)
        else:
            target = reply_target
        try:
            target = int(target)
        except (TypeError, ValueError):
            target = DEFAULT_REPLY_TARGET
        self.reply_target = max(1, target)

        self.replies = 0
        # Счётчики ДЛЯ ИТОГА занятия (решение ученика 23.10.2026: накопленное
        # не показываем по ходу, только в конце).
        #   hints    — подсказки переводчика, которые ученик ПРОИЗНЁС вслух;
        #   mistakes — сумма ошибок от Аналитика за занятие.
        self.hints = 0
        self.mistakes = 0
        self.finished = False
        self.aborted = False
        # ---------- задания (§36) ----------
        # tasks_total = 0 — урок считается по репликам, как раньше
        # (экзамен, аудирование, или LESSON_TASKS = 0).
        self.tasks_total = tasks_for(self.lesson_type)
        self.tasks_done = 0
        self.tasks_marked = 0        # сколько заданий засчитано «с подсказкой»
        self.task_attempts = 0       # неудачных повторов в ТЕКУЩЕМ задании
        self.task_phase = TASK_ASK if self.tasks_total else ""
        # что просили повторить (вариант В): правильные куски из разбора
        self.repeat_expected = []    # type: List[str]
        # §62: что было НЕПРАВИЛЬНО в исходной ошибке. Нужно, чтобы в фазе
        # «ждём повтор» засчитывать ТОЛЬКО целевую правку: посторонняя
        # мелочь (артикль, заглавная) больше не валит верный повтор.
        self.repeat_wrong = []       # type: List[str]
        self.last_credited = ""      # текст, за который задание уже засчитано
        # §92 (23.11.2026, ученик-робот): за какую РЕПЛИКУ он засчитан.
        # Без номера реплики одинаковый ответ («ok», «I like pizza») блокировал
        # зачёт на СЛЕДУЮЩЕМ задании, и урок вставал навсегда.
        self.last_credited_reply = -1
        # §70: ЧТО уже сделано в уроке (эталон, а не текст ученика).
        # По этому списку промпт и контроллер не дают попросить то же самое
        # второй раз: «одна фраза три раза — это что, молитва?».'«
        self.asked_tasks = []        # type: List[str]
        # §55: материал дрилла (что ученик сказал раньше и как надо)
        self.drill_wrong = ""
        self.drill_correct = ""
        # §55 шаг 2: дрилл на 3 фразы из библиотеки (phrases.py).
        # Пустая очередь = старый режим «одна фраза» (совместимость).
        self.drill_rule = ""         # id правила библиотеки (a2.lay_lie)
        self.drill_phrases = []      # type: List[Dict[str, Any]]
        self.drill_words = []        # type: List[str]
        self.drill_pos = 0           # сколько фраз уже сделано
        self.drill_errors = 0        # промахов за весь дрилл
        self.drill_tries = 0         # промахов в ТЕКУЩЕЙ фразе
        self.drill_why = ""          # объяснение последней фразы
        # Шаг 3: позиция в СЦЕНЕ (ресторан). Тексты вопросов — в scenes.py,
        # здесь только «где мы стоим» и счётчики для итога.
        self.scene_id = ""           # a2.restaurant ("" — это не сцена)
        self.scene_step = 1          # номер шага, 1..N
        self.scene_q = 0             # индекс вопроса ВНУТРИ шага (0..)
        self.scene_counts = []       # type: List[int] вопросов в каждом шаге
        self.scene_tries = 0         # осечек на ТЕКУЩЕМ вопросе
        self.scene_answers = 0       # принятых ответов за сцену
        self.scene_skipped = 0       # вопросов, брошенных после двух осечек
        self.scene_step_skipped = 0  # брошенных вопросов В ТЕКУЩЕМ шаге
        self.scene_said = []         # ответы ученика: [{q, a, step}] для разбора
        # §80: план петли (пункты по правилам) и место в нём
        self.loop_items = []         # type: List[Dict[str, Any]]
        self.loop_rules = []         # type: List[str]
        # 04.12.2026: уроки слов — два этапа (учу / помню)
        self.word_items = []         # type: List[Dict[str, Any]]
        self.word_show = True        # этап 1: слово видно
        self.word_correct = 0        # сколько верных ответов

    # ---------- свойства ----------
    @property
    def progress(self) -> Tuple[int, int]:
        """(реплик сделано, сколько нужно)."""
        return (self.replies, self.reply_target)

    @property
    def hard_reply_limit(self) -> int:
        """Страховочный предел реплик для урока С ЗАДАНИЯМИ.

        reply_target (12) — это ПЛАН занятия. Раньше он же был обрывом: на
        12-й реплике урок закрывался, даже если ученик стоял посреди задания,
        и бот «сбегал» из темы (живой баг 26.10.2026: «скажи Hi иначе» → итог
        и фото). Теперь сверх плана есть запас (LESSON_HARD_REPLY_EXTRA):
        диалог не рвётся, но и бесконечным не становится.
        """
        if not self.has_tasks:
            return self.reply_target
        try:
            extra = max(0, int(getattr(_config, "LESSON_HARD_REPLY_EXTRA", 8)))
        except (TypeError, ValueError):
            extra = 8
        return self.reply_target + extra

    @property
    def should_finish(self) -> bool:
        """Пора завершать: все задания сданы ИЛИ набран страховочный предел.

        Для урока с заданиями лимит-план реплик НЕ закрывает занятие: иначе
        бот бросает текущее задание на полуслове. Экзамен и аудирование
        (заданий нет) живут по репликам, как раньше.
        """
        if self.has_tasks:
            return self.all_tasks_done or self.replies >= self.hard_reply_limit
        return self.replies >= self.reply_target

    @property
    def has_tasks(self) -> bool:
        """Урок считается по ЗАДАНИЯМ (а не по репликам)."""
        return self.tasks_total > 0

    @property
    def all_tasks_done(self) -> bool:
        """Все задания сданы."""
        return self.has_tasks and self.tasks_done >= self.tasks_total

    @property
    def task_index(self) -> int:
        """Номер ТЕКУЩЕГО задания (1..tasks_total); 0 — заданий нет."""
        if not self.has_tasks:
            return 0
        return min(self.tasks_total, self.tasks_done + 1)

    @property
    def is_active(self) -> bool:
        """Занятие идёт (не завершено и не прервано)."""
        return not (self.finished or self.aborted)

    # ---------- каналы ответа ----------
    def allowed_inputs(self) -> Set[str]:
        return allowed_inputs(self.lesson_type)

    def allows_voice(self) -> bool:
        return "voice" in self.allowed_inputs()

    def allows_text(self) -> bool:
        return "text" in self.allowed_inputs()

    def needs_microphone(self) -> bool:
        return needs_microphone(self.lesson_type)

    def locked_hint(self) -> str:
        return locked_hint(self.lesson_type)

    def allows_dictionary(self) -> bool:
        """Можно ли подсказку-перевод (на экзамене — нельзя)."""
        return allows_dictionary(self.lesson_type)

    # ---------- счётчики для итога ----------
    def use_hint(self) -> int:
        """Ученик подглядел перевод И произнёс его вслух.

        Считаем ТОЛЬКО удачную подсказку (решение ученика): набранное слово,
        которое так и не прозвучало, подсказкой не считается. Возвращает
        новое число подсказок за занятие.
        """
        if self.is_active:
            self.hints += 1
        return self.hints

    def add_mistakes(self, count: int = 1) -> int:
        """Учесть ошибки разбора Аналитика (сумма за занятие)."""
        try:
            n = max(0, int(count))
        except (TypeError, ValueError):
            n = 0
        if self.is_active:
            self.mistakes += n
        return self.mistakes

    # ---------- ход занятия ----------
    def register_reply(self) -> Dict[str, Any]:
        """Учесть ОДНУ реплику ученика. Возвращает снимок состояния."""
        if not self.is_active:
            return self.state()
        self.replies += 1
        # Урок С ЗАДАНИЯМИ закрывает ПРИЛОЖЕНИЕ — после ответа и зачёта
        # задания. Если закрыть здесь, `is_active` станет False и зачёт
        # последнего задания не сработает: ученик отвечает верно, а в итоге
        # «Заданий: 2 из 3» (живой баг 26.10.2026).
        if self.has_tasks:
            return self.state()
        # ЭКЗАМЕН закрывает НЕ счётчик реплик, а _finish_exam() в окне — уже
        # ПОСЛЕ разбора Аналитика: там считается балл последнего ответа.
        # Раньше сессия закрывалась прямо здесь на 10-й реплике — окно
        # видело урок без итога экзамена и показывало ОБЫЧНЫЙ итог плюс
        # фото-задание (живой баг 31.10.2026), а модель успевала задать
        # лишний вопрос: флаг «реплика закрывает урок» уже не ставился.
        if self.lesson_type == CHECK:
            return self.state()
        # аудирование живёт по репликам — как раньше
        if self.should_finish:
            self.finished = True
        return self.state()

    # ---------- задания (§36) ----------
    def start_drill(self, wrong, correct, phrases=None, rule_id="",
                    words=None) -> bool:
        """Первое задание урока = ДРИЛЛ по ПРОШЛОЙ ошибке ученика (§55).

        Два режима:
          * одна фраза (phrases пусто) — старый: материал «было -> стало»,
            зачёт по тексту через says_fix;
          * очередь фраз (1..3) — шаг 2: фразы берутся из библиотеки
            phrases.py, модель их НЕ сочиняет, ответ проверяет drill_check().
        Дрилл занимает ТОЛЬКО первое из трёх заданий урока.
        """
        want = str(correct or "").strip()
        if not want or not self.is_active or not self.has_tasks:
            return False
        self.drill_wrong = str(wrong or "").strip()
        self.drill_correct = want
        self.repeat_expected = [want]
        self.task_phase = TASK_DRILL
        self.task_attempts = 0
        self.drill_rule = str(rule_id or "").strip()
        self.drill_words = [str(w).strip() for w in (words or []) if str(w).strip()]
        queue = []                                   # type: List[Dict[str, str]]
        for item in (phrases or []):
            if isinstance(item, dict) and item.get("en"):
                queue.append({"ru": str(item.get("ru") or "").strip(),
                              "en": str(item.get("en") or "").strip(),
                              "why": str(item.get("why") or "").strip(),
                              "hint2": str(item.get("hint2") or "").strip()})
        self.drill_phrases = queue
        self.drill_pos = 0
        self.drill_errors = 0
        self.drill_tries = 0
        self.drill_why = ""
        if queue:
            self.repeat_expected = [queue[0]["en"]]
        return True

    # ---------- дрилл на 3 фразы (§55, шаг 2) ----------
    @property
    def drill_total(self) -> int:
        """Сколько фраз в дрилле (0 — режим одной фразы)."""
        return len(self.drill_phrases)

    @property
    def drill_clean(self) -> bool:
        """Все фразы сделаны и промахов не было ни одного."""
        return (self.drill_total > 0 and self.drill_errors == 0
                and self.drill_pos >= self.drill_total)

    def drill_current(self) -> Optional[Dict[str, Any]]:
        """Фраза, которую спрашиваем СЕЙЧАС (None — дрилл кончился)."""
        if not self.drill_phrases or self.drill_pos >= len(self.drill_phrases):
            return None
        item = self.drill_phrases[self.drill_pos]
        return {"ru": item["ru"], "en": item["en"], "why": item["why"],
                "hint2": item["hint2"], "index": self.drill_pos + 1,
                "total": len(self.drill_phrases)}

    def _drill_other_side(self, said: str, want: str) -> bool:
        """Сказал ДРУГУЮ сторону пары? (Lay вместо lie — ошибка, решение 79.)

        Смотрим только ключевые слова правила: одно есть в эталоне, другое —
        в сказанном. Без похожести на эталон это просто промах, а не подмена.
        """
        if phrases is None:
            return False
        words = [w for w in (self.drill_words or []) if w]
        if len(words) < 2:
            return False
        for mine in words:
            if not phrases.has_word(want, mine):
                continue
            for other in words:
                if other == mine:
                    continue
                if (phrases.has_word(said, other)
                        and not phrases.has_word(said, mine)):
                    return True
        return False

    def _drill_report(self, result: str, phrase: Dict[str, Any],
                      why: str = "") -> Dict[str, Any]:
        """Что окну делать дальше: result, текущая фраза, следующая, why."""
        total = self.drill_total
        finished = self.drill_pos >= total
        nxt = self.drill_current()
        self.repeat_expected = [nxt["en"]] if nxt else []
        self.drill_why = why
        return {"result": result, "phrase": phrase, "next": nxt, "why": why,
                "done": min(self.drill_pos, total), "total": total,
                "next_index": (nxt["index"] if nxt else total),
                "errors": self.drill_errors, "finished": finished}

    def drill_check(self, student_text: Any) -> Dict[str, Any]:
        """Ответ на текущую фразу дрилла, без модели.

        Результаты:
          ok          — сказал эталон, перешли к следующей фразе;
          wrong_side  — сказал ДРУГУЮ сторону пары: объяснение сразу (79);
          miss        — не то; после DRILL_TRIES промахов — reveal;
          reveal      — попытки кончились, эталон показан, идём дальше;
          done        — все фразы сделаны.
        """
        phrase = self.drill_current()
        if phrase is None:
            return {"result": "none", "finished": self.drill_total > 0}
        said = _flat(student_text)
        want = _flat(phrase.get("en"))
        old = _flat(self.drill_wrong)

        def fail(kind: str, why: str = "") -> Dict[str, Any]:
            self.drill_errors += 1
            self.drill_tries += 1
            if self.drill_tries >= DRILL_TRIES:
                # попытки кончились: эталон показываем и идём дальше,
                # иначе ученик застревает на одной фразе
                self.drill_pos += 1
                self.drill_tries = 0
                return self._drill_report("reveal", phrase, why or phrase["why"])
            return self._drill_report(kind, phrase, why)

        if not said:
            return fail("miss")
        # 1) эталон целиком прозвучал — зачёт
        if want and want in said:
            self.drill_pos += 1
            self.drill_tries = 0
            done = self.drill_pos >= self.drill_total
            return self._drill_report("done" if done else "ok", phrase,
                                      phrase["why"])
        # 2) старая ошибка внутри фразы — зачёта нет (§55, DRILL_RATIO)
        if old and old in said:
            return fail("miss")
        # 3) ДРУГАЯ сторона пары — ошибка и объяснение сразу (решение 79).
        #    Проверяем ДО порога похожести: «Lay down…» и «Lie down…»
        #    отличаются одним словом и иначе прошли бы как верный ответ.
        ratio = difflib.SequenceMatcher(None, said, want).ratio()
        if ratio >= 0.60 and self._drill_other_side(said, want):
            return fail("wrong_side", phrase["why"])
        # 4) §65: та же мысль другими словами — зачёт (решение ученика 109).
        #    Стоит ПОСЛЕ проверок старой ошибки и другой стороны пары: иначе
        #    «advise to me» прошло бы как верное к «advise me».
        if same_meaning(student_text, phrase.get("en")):
            self.drill_pos += 1
            self.drill_tries = 0
            done = self.drill_pos >= self.drill_total
            return self._drill_report("done" if done else "ok", phrase,
                                      phrase["why"])
        if ratio >= DRILL_RATIO:
            self.drill_pos += 1
            self.drill_tries = 0
            done = self.drill_pos >= self.drill_total
            return self._drill_report("done" if done else "ok", phrase,
                                      phrase["why"])
        return fail("miss")

    def expect_repeat(self, corrections, wrongs=None, said="") -> List[str]:
        """Запомнить, что просили повторить, и перейти в фазу «ждём повтор».

        corrections — правильные куски из разбора Аналитика
        (`errors[].correct`). Пустой список тоже переводит в фазу «ждём
        повтор»: сравнивать будет нечего (вариант В молчит), но попытки
        считаются и через MAX_TASK_ATTEMPTS задание засчитается с пометкой.
        """
        if not self.is_active or not self.has_tasks:
            return []
        items = []                                    # type: List[str]
        for raw in (corrections or []):
            text = str(raw or "").strip()
            if text and text not in items:
                items.append(text)
        bad = []                                      # type: List[str]
        for raw in (wrongs or []):
            text = str(raw or "").strip()
            if text and text not in bad:
                bad.append(text)
        # §76: одно слово не просим повторять — превращаем правку во фразу
        # ученика («i don't sell anything» -> «i don't buy anything»).
        sentence = fix_sentence(said, bad, items) if said else ""
        if sentence:
            items = [sentence]
        self.repeat_expected = items
        self.repeat_wrong = bad
        self.task_phase = TASK_FIX
        self.task_attempts = 0
        return items

    def says_fix(self, student_text: Any) -> bool:
        """Ученик повторил исправление? Мгновенно, без модели (вариант В)."""
        if self.task_phase not in (TASK_FIX, TASK_DRILL):
            return False
        if self.task_phase == TASK_DRILL and self.drill_phrases:
            # дрилл на 3 фразы: ответ принимает окно (drill_check),
            # случайная реплика в чате задание НЕ засчитывает
            return False
        if self.task_phase == TASK_DRILL and self.drill_correct:
            # §55: фраза должна совпасть почти точно, а СТАРАЯ ошибка в
            # сказанном не должна звучать (иначе дрилл засчитывает сам промах)
            said = _flat(student_text)
            want = _flat(self.drill_correct)
            wrong = _flat(self.drill_wrong)
            if not said:
                return False
            if want in said:
                return True
            if wrong and wrong in said:
                return False
            if same_meaning(student_text, self.drill_correct):
                return True            # §65: та же мысль другими словами
            return difflib.SequenceMatcher(None, said, want).ratio() >= DRILL_RATIO
        return says_fix(student_text, self.repeat_expected)

    def target_repeated(self, student_text: Any) -> bool:
        """Повторил ли ученик ИМЕННО ту правку, которую просили (§62).

        Живой урок 2.3 (07.11.2026): дрилл был на «advise me», ученик сказал
        «i advise people to eat for dinner hamburger.» — целевая правка на месте,
        но Аналитик нашёл ДРУГУЮ ошибку (артикль), и задание снова ушло в
        «ждём повтор». Так ученик три раза повторял одно и то же.

        Правило: в фазе «ждём повтор» зачёт даёт ЦЕЛЕВАЯ правка. Посторонние
        ошибки в той же реплике — отдельная тема (их разберёт обычный урок),
        но верный повтор они не отменяют.

        Старая ошибка в реплике всё равно блокирует зачёт («advise to me»
        рядом с «advise me» — значит не исправил).
        """
        if not self.is_active or not self.has_tasks:
            return False
        if self.task_phase not in (TASK_FIX, TASK_DRILL):
            return False
        said = _flat(student_text)
        if not said:
            return False
        for bad in (self.repeat_wrong or []):
            mark = _flat(bad)
            if mark and mark in said:
                return False        # старая ошибка звучит снова
        if self.task_phase == TASK_DRILL:
            return self.says_fix(student_text)
        return says_fix(student_text, self.repeat_expected)

    def note_task_attempt(self) -> int:
        """Ещё один неудачный повтор. Возвращает их число в задании."""
        if self.is_active and self.has_tasks:
            self.task_attempts += 1
        return self.task_attempts

    def already_credited(self, student_text: Any) -> bool:
        """За ЭТУ реплику задание уже засчитали (защита от двойного зачёта).

        Нужна потому, что зачёт приходит ДВАЖДЫ: сразу по тексту (вариант В,
        до ответа учителя) и позже разбором Аналитика (вариант Б).
        """
        # §92 (23.11.2026): сравниваем ещё и НОМЕР РЕПЛИКИ. Иначе один и тот
        # же неверный ответ («ok», «I like pizza») на следующем задании
        # считался «уже засчитанным» — и урок не двигался (робот-«молчун»
        # вставал на 1/9, ученик повторял неверное и не получал нового).
        return (bool(self.last_credited)
                and _flat(student_text) == self.last_credited
                and self.replies == self.last_credited_reply)

    def credit_task(self, student_text: Any = "", marked: bool = False) -> Dict[str, Any]:
        """Засчитать ТЕКУЩЕЕ задание и перейти к следующему.

        marked=True — засчитано «с подсказкой»: ученик так и не повторил
        верно (MAX_TASK_ATTEMPTS попыток), но урок держать открытым нельзя.
        После последнего задания сессия сразу считается завершённой.
        """
        if not self.is_active or not self.has_tasks:
            return self.state()
        if self.already_credited(student_text):
            return self.state()
        self.tasks_done += 1
        if marked:
            self.tasks_marked += 1
        self.last_credited = _flat(student_text)
        self.last_credited_reply = self.replies
        self._remember_asked(self.drill_correct or student_text)
        self.repeat_expected = []
        self.repeat_wrong = []
        self.task_attempts = 0
        self.drill_wrong = ""
        self.drill_correct = ""
        self.drill_phrases = []
        self.drill_pos = 0
        self.drill_tries = 0
        self.drill_why = ""
        if self.all_tasks_done:
            self.task_phase = TASK_DONE
            self.finished = True
        elif self.task_phase == TASK_TALK:
            # §144: зачёт реплики разговора НЕ возвращает урок к вопросам
            self.task_phase = TASK_TALK
        else:
            self.task_phase = TASK_ASK
        return self.state()

    def _remember_asked(self, text: Any) -> None:
        """Запомнить ЭТАЛОН того, что в уроке уже отработано (§70).

        Живой урок city/3.3 (10.11.2026): три задания подряд об одном и том же
        («i bought a hat»), потому что модель не знала, ЧТО она уже дала.
        Держим последние шесть: промпт не должен пухнуть.
        """
        value = str(text or "").strip()
        if not value:
            return
        if value not in self.asked_tasks:
            self.asked_tasks.append(value)
        del self.asked_tasks[:-6]

    def set_tasks_total(self, total: Any) -> bool:
        """Сколько заданий в уроке (§86, 17.11.2026).

        У урока с готовым материалом (data/lessons_a2.json) заданий больше,
        чем обычные для speaking: сначала вопросы по сцене, потом фразы на
        перевод. Ставится ОДИН раз при старте, до первого задания.
        """
        if not self.is_active:
            return False
        try:
            value = int(total)
        except (TypeError, ValueError):
            return False
        if value <= 0:
            return False
        self.tasks_total = value
        return True


    def start_talk(self) -> bool:
        """§144: перейти к ЖИВОМУ РАЗГОВОРУ (вместо фраз на перевод).

        Решение ученика 06.12.2026: таски убрать, разговором и так
        тренируется говорение. Вопросы урока прозвучали — дальше бот
        спрашивает по словам ученика, ученик отвечает голосом.
        Каждая реплика-ответ засчитывается как шаг разговора.
        """
        if not self.is_active or not self.has_tasks:
            return False
        if self.all_tasks_done:
            return False
        self.task_phase = TASK_TALK
        self.task_attempts = 0
        self.repeat_expected = []
        self.repeat_wrong = []
        return True


    def start_translate(self) -> bool:
        """§82: урок-«выявление пробелов» — фразу даёт ПРИЛОЖЕНИЕ, не модель.

        Фаза нужна, чтобы приложение знало, чей ответ слушает: реплика идёт
        не в модель, а в сверку с эталоном (translate_task.check). Зачёт
        задания возвращает фазу в TASK_ASK — поэтому её ставят заново.
        """
        if not self.is_active or not self.has_tasks:
            return False
        self.task_phase = TASK_TRANSLATE
        return True

    # ---------- петля: работа над ошибками (§80) ----------
    @property
    def is_loop(self) -> bool:
        """Урок-петля (работа над ошибками вместо экзамена)."""
        return self.lesson_type == LOOP

    def start_words(self, items=None, show=True):
        """Включить урок слов: этап «учу» (show=True) или «помню» (False).

        Этап 1 — слово ВИДНО, это обучение: порога нет.
        Этап 2 — слово СКРЫТО, работает как петля: порог и прогресс-бар.
        """
        if not self.is_active or not self.has_tasks:
            return False
        if items is not None:
            self.word_items = [dict(it) for it in (items or ()) if it]
            self.tasks_total = max(1, len(self.word_items))
            self.word_show = bool(show)
            self.word_correct = 0
        self.task_phase = TASK_WORDS
        return True

    def word_current(self):
        """Пункт урока слов, который сейчас на экране (None — кончились)."""
        index = self.tasks_done
        if 0 <= index < len(self.word_items):
            return self.word_items[index]
        return None

    def start_loop(self, items=None) -> bool:
        """Включить петлю и задать план пунктов (порядок — loop_tasks).

        items не задан — только вернуть фазу (зачёт задания её сбрасывает
        в TASK_ASK, а пункт петли всё тот же).
        """
        if not self.is_active or not self.has_tasks:
            return False
        if items is not None:
            self.loop_items = [dict(it) for it in (items or ()) if it]
            self.tasks_total = max(1, len(self.loop_items))
            self.loop_rules = []
            for item in self.loop_items:
                rule = str(item.get("rule") or "")
                if rule and rule not in self.loop_rules:
                    self.loop_rules.append(rule)
        self.task_phase = TASK_LOOP
        return True

    def loop_current(self):
        """Пункт петли, который сейчас на экране (None — план кончился)."""
        index = self.tasks_done
        if 0 <= index < len(self.loop_items):
            return self.loop_items[index]
        return None


    def finish_drill(self, clean: bool = True) -> bool:
        """Дрилл пройден — задание НЕ засчитывается: это разминка (§70).

        Ученик 10.11.2026: «за этот урок мы отработали всего лишь одну фразу
        "I bought a hat", одна фраза это не серьёзно». Дрилл занимал первое
        из трёх заданий, и на тему урока оставалось два. Теперь дрилл идёт
        ПЕРЕД заданиями: счёт заданий не сдвигается.
        """
        if not self.is_active or not self.has_tasks:
            return False
        if self.task_phase != TASK_DRILL:
            return False
        self._remember_asked(self.drill_correct)
        self.repeat_expected = []
        self.repeat_wrong = []
        self.task_attempts = 0
        self.drill_wrong = ""
        self.drill_correct = ""
        self.drill_phrases = []
        self.drill_pos = 0
        self.drill_tries = 0
        self.drill_why = ""
        self.task_phase = TASK_ASK       # задание 1 из N ещё НЕ сдано
        return True


    def credit_rest(self, marked: bool = True) -> int:
        """Засчитать НЕДОДЕЛАННЫЕ задания, когда урок упирается в предел.

        Живой баг 26.10.2026: урок закрылся по страховочному пределу реплик,
        в итоге «Заданий: 2 из 3», а блок всё равно засчитан — цифры не
        сходились. Решение ученика (вариант Б): остаток засчитываем С
        ПОМЕТКОЙ «с подсказкой». Тогда в итоге честно «3 из 3
        (с подсказкой: 1)», и урок не застревает навсегда.

        Возвращает, сколько заданий добрали.
        """
        if not self.is_active or not self.has_tasks:
            return 0
        added = 0
        # потолок — сами задания: защита от бесконечного цикла
        while not self.all_tasks_done and added <= self.tasks_total:
            before = self.tasks_done
            self.credit_task("", marked=marked)
            if self.tasks_done == before:
                break
            added += 1
        return added


    def task_prompt(self) -> Dict[str, Any]:
        """Что рассказать модели про задания (пусто — заданий нет).

        Словарь уходит в промпт урока (`prompt_builder._lesson_block`).
        Для экзамена и аудирования он ПУСТОЙ — промпт там прежний.
        """
        if not self.has_tasks:
            return {}
        payload = {
            "tasks_total": self.tasks_total,
            "tasks_done": self.tasks_done,
            "task_index": self.task_index,
            "task_phase": self.task_phase,
            "repeat_expected": ", ".join(self.repeat_expected),
        }
        # §70: «не проси то же самое второй раз». Эталоны уже
        # отработанного — по ним модель выбирает НОВОЕ задание.
        if self.asked_tasks:
            payload["asked_tasks"] = " · ".join(self.asked_tasks)
            payload["last_task_done"] = self.asked_tasks[-1]
        # §55: в фазе дрилла промпту нужно, ЧТО ученик сказал неправильно
        if self.task_phase == TASK_DRILL and self.drill_wrong:
            payload["drill_wrong"] = self.drill_wrong
        return payload

    # ---------- сцена-диалог (шаг 3, 02.11.2026) ----------
    def start_scene(self, scene_id: Any, counts=None) -> bool:
        """Начать сцену: ШАГИ становятся заданиями урока (6 шагов = 6 заданий).

        Вопросы и карточку роли даёт scenes.py — модель сюда не допускается
        (вариант А: выдумкам неоткуда взяться).
        """
        if not self.is_active:
            return False
        rows = []
        for value in (counts or []):
            try:
                number = int(value)
            except (TypeError, ValueError):
                continue
            if number > 0:
                rows.append(number)
        if not str(scene_id or "").strip() or not rows:
            return False
        self.scene_id = str(scene_id).strip()
        self.scene_counts = rows
        self.scene_step = 1
        self.scene_q = 0
        self.scene_tries = 0
        self.scene_answers = 0
        self.scene_skipped = 0
        self.scene_step_skipped = 0
        self.scene_said = []
        self.tasks_total = len(rows)
        self.tasks_done = 0
        self.tasks_marked = 0
        self.task_attempts = 0
        self.task_phase = TASK_SCENE
        return True

    @property
    def is_scene(self) -> bool:
        """Урок идёт как СЦЕНА (диалог по жизненной ситуации)."""
        return bool(self.scene_id)

    @property
    def scene_total_steps(self) -> int:
        """Сколько шагов в сцене."""
        return len(self.scene_counts)

    def scene_check(self, text: Any) -> Dict[str, Any]:
        """Разобрать ответ ученика в сцене (без модели).

        Результаты:
          ok        — ответ на английском принят, идём дальше;
          retry     — пусто/по-русски: вопрос повторяем (SCENE_TRIES раз);
          skip      — осечек больше, чем SCENE_TRIES: вопрос пропускаем.

        Вопрос в ответе — ОБЫЧНЫЙ ответ: ученик мог пытаться сказать фразу и
        ошибиться («are we two persons?»). Знак «?» больше ничего не решает:
        ошибки ищет разбор в конце сцены, а не проверка знака.
        """
        said = _flat(text)
        result = "ok"
        if not said or not _latin_words(text):
            self.scene_tries += 1
            result = "retry" if self.scene_tries <= SCENE_TRIES else "skip"
            if result == "skip":
                # вопрос бросили: шаг засчитаем, но С ОГОВОРКОЙ
                self.scene_skipped += 1
                self.scene_step_skipped += 1
        else:
            self.scene_answers += 1
            self.scene_tries = 0
        return {"result": result, "step": self.scene_step,
                "tries": self.scene_tries}

    def scene_advance(self) -> Dict[str, Any]:
        """Ответ принят: следующий вопрос шага или конец шага.

        Шаг засчитывает ОКНО (_scene_credit), поэтому здесь только позиция.
        """
        rows = self.scene_counts or []
        limit = rows[self.scene_step - 1] if 0 <= self.scene_step - 1 < len(rows) else 0
        if self.scene_q + 1 < limit:
            self.scene_q += 1
            self.scene_tries = 0
            return {"step_done": False, "step": self.scene_step}
        return {"step_done": True, "step": self.scene_step}

    def scene_note(self, question: Any, said: Any) -> bool:
        """Запомнить ответ ученика для разбора В КОНЦЕ сцены (шаг 4).

        Вызывается ДО scene_advance: вопрос ещё текущий. Пустые ответы и
        русские реплики не храним — разбирать там нечего.
        """
        text = str(said or "").strip()
        if not text or not _latin_words(text):
            return False
        self.scene_said.append({"q": str(question or "").strip()[:200],
                                "a": text[:200], "step": self.scene_step})
        return True

    def scene_credit(self, marked: Optional[bool] = None) -> bool:
        """Засчитать ШАГ сцены и встать на первый вопрос следующего.

        marked=None — решает САМ шаг: если в нём был брошенный вопрос, шаг
        идёт с оговоркой (иначе ученик получал бы «чисто» за пропуск).
        """
        if not self.is_active or not self.has_tasks:
            return False
        if marked is None:
            marked = self.scene_step_skipped > 0
        self.tasks_done += 1
        if marked:
            self.tasks_marked += 1
        self.scene_step_skipped = 0
        self.scene_step += 1
        self.scene_q = 0
        self.scene_tries = 0
        if self.all_tasks_done:
            self.task_phase = TASK_DONE
            self.finished = True
        return True

    def finish(self) -> None:
        """Завершить занятие успешно (дошёл до конца)."""
        self.finished = True
        self.aborted = False

    def abort(self) -> None:
        """Прервать занятие (ученик вышел раньше). НЕ засчитывается."""
        self.aborted = True
        self.finished = False

    # ---------- подписи ----------
    def label(self) -> str:
        """«Урок 1.1 · Hello / Hi» (короткий номер, без префикса локации)."""
        return "Урок %s · %s" % (self.code, self.title)

    def progress_text(self) -> str:
        """Счётчик для полосы урока: «Задание 2/3» или «4/12».

        Урок с заданиями показывает ЗАДАНИЯ (решение ученика 26.10.2026:
        задания не должны считаться по репликам). Экзамен, аудирование и
        урок с LESSON_TASKS = 0 — по-прежнему реплики.
        """
        if self.has_tasks:
            if self.is_scene:
                return "Шаг %d/%d" % (self.task_index, self.tasks_total)
            if self.task_phase == TASK_DRILL:
                return "Разминка"
            if self.task_phase == TASK_TRANSLATE:
                return "Перевод %d/%d" % (self.task_index, self.tasks_total)
            if self.task_phase == TASK_LOOP:
                return "Петля %d/%d" % (self.task_index, self.tasks_total)

            return "Задание %d/%d" % (self.task_index, self.tasks_total)
        return "%d/%d" % (self.replies, self.reply_target)
    def state(self) -> Dict[str, Any]:
        """Снимок состояния (для колбэков и тестов)."""
        return {
            "lesson_id": self.lesson_id,
            "code": self.code,
            "point_id": self.point_id,
            "type": self.lesson_type,
            "title": self.title,
            "replies": self.replies,
            "target": self.reply_target,
            "tasks_total": self.tasks_total,
            "tasks_done": self.tasks_done,
            "tasks_marked": self.tasks_marked,
            "task_index": self.task_index,
            "task_phase": self.task_phase,
            "repeat_expected": list(self.repeat_expected),            "hints": self.hints,
            "mistakes": self.mistakes,
            "exam": self.lesson_type == CHECK,
            "dictionary": allows_dictionary(self.lesson_type),
            "finished": self.finished,
            "aborted": self.aborted,
            "active": self.is_active,
        }
