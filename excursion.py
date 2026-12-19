# -*- coding: utf-8 -*-
"""excursion.py — ЭКСКУРС-ГИД при первом запуске (§201).

Решение ученика 05.12.2026: «при первом запуске ЭКСКУРС». Новый ученик
садится за программу и не знает, где что: где писать, где говорить, где
карта, где слова, где настройки. Экскурс — десять коротких шагов: бот
говорит, ЧТО это, и подсвечивает это в окне.

Здесь — ТОЛЬКО логика, без tkinter (её легко проверить тестом):
  * STEPS        — список шагов: id, anchor (что подсветить), title, text;
  * steps()      — шаги;
  * count()      — сколько шагов;
  * anchor_of()  — якорь шага по номеру;
  * is_done(uid) — пройден ли экскурс ЭТИМ учеником;
  * mark_done(uid) — запомнить, что пройден (или пропущен).

Флаг живёт в профиле ученика (`profiles/user_N_progress.json`, поле
`excursion_done`) — у каждого свой: новый профиль получит экскурс заново.
Окно и подсветку рисует `ui/widgets/excursion.py`.
"""

# Якоря, которые окно умеет подсветить (см. ui/app.py::_excursion_targets).
ANCHORS = ("chat", "input", "record", "clear", "users", "settings",
           "map", "vocab", "lesson_bar", "exit")

STEPS = (
    {"id": "chat", "anchor": "chat", "title": "Чат",
     "text": "Здесь мы разговариваем: я пишу задание, ты отвечаешь. "
             "Я проверю ответ и подскажу, как сказать правильно."},
    {"id": "input", "anchor": "input", "title": "Поле ввода",
     "text": "Ответ пиши сюда и нажимай Enter. Если не знаешь, как "
             "сказать по-английски, — спроси, я помогу."},
    {"id": "record", "anchor": "record", "title": "Запись",
     "text": "Кнопка «Запись»: нажми и держи, скажи фразу вслух, "
             "отпусти — она отправится в чат."},
    {"id": "clear", "anchor": "clear", "title": "Очистить",
     "text": "«Очистить» начинает разговор заново."},
    {"id": "users", "anchor": "users", "title": "Пользователи",
     "text": "Тут профили учеников: выбрать, поправить, пройти тест "
             "уровня."},
    {"id": "settings", "anchor": "settings", "title": "Настройки",
     "text": "Тут режим работы, голос и тема оформления."},
    {"id": "map", "anchor": "map", "title": "Вкладка «Карта»",
     "text": "Карта — весь путь: миры, блоки и уроки. Уроки открываются "
             "по очереди, за пройденный загорается точка."},
    {"id": "vocab", "anchor": "vocab", "title": "Вкладка «Слова»",
     "text": "Тут твои слова: сколько знаешь и что пора повторить."},
    {"id": "lesson_bar", "anchor": "lesson_bar", "title": "Полоса урока",
     "text": "Когда начнётся урок, над полем ввода появится полоса: "
             "«\U0001F393 Урок 1.1 · говорение · Задание 1/5»."},
    {"id": "exit", "anchor": "exit", "title": "Кнопка «Выйти»",
     "text": "«Выйти» в этой полосе прерывает урок — он не засчитается. "
             "Экскурс на этом всё — приятной учёбы!"},
)


def steps():
    """Шаги экскурса (копии — чтобы окно не портило список)."""
    return [dict(row) for row in STEPS]


def count():
    """Сколько шагов в экскурсе."""
    return len(STEPS)


def anchor_of(index):
    """Якорь шага по номеру (0 — первый). Нет такого — пусто."""
    try:
        return str(STEPS[int(index)].get("anchor") or "")
    except (IndexError, TypeError, ValueError):
        return ""


def is_done(user_id=None):
    """Экскурс-гид ЭТОГО ученика пройден (или пропущен)?"""
    try:
        import profile_store
        profile = profile_store.load(user_id) or {}
    except Exception:                       # noqa: BLE001
        return False
    return bool(profile.get("excursion_done"))


def mark_done(user_id=None):
    """Запомнить: экскурс пройден. Счётчик занятий не трогаем."""
    try:
        import profile_store
        profile = profile_store.load(user_id) or {}
        profile["excursion_done"] = True
        profile_store._write(profile, profile_store.progress_path(user_id))
    except Exception as exc:                 # noqa: BLE001
        print("⚠️ Экскурс: флаг не записался: %s" % exc)
        return False
    return True


def has_progress(user_id=None):
    """У ученика уже есть пройденные уроки? (значит, он тут не новичок)"""
    try:
        import profile_store
        profile = profile_store.load(user_id) or {}
    except Exception:                       # noqa: BLE001
        return False
    done = profile.get("completed_lessons")
    return bool(isinstance(done, list) and done)


def should_show(user_id=None):
    """Показывать экскурс этому ученику?

    Только НОВОМУ: флага нет И пройденных уроков нет. Решение ученика
    05.12.2026 — «при первом запуске». У Дамиля (40 уроков) и у «Теста»
    экскурс не появится: они в приложении не первый день.
    """
    if is_done(user_id):
        return False
    if has_progress(user_id):
        return False
    return True
