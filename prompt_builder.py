# -*- coding: utf-8 -*-
# =========================================================
# PROMPT_BUILDER.PY — сборка промптов для Gemma
# =========================================================
# Вынесено из gui.py (метод get_dynamic_prompt ~60 строк текста и сборка
# промпта из ask_jane). Теперь это чистые функции: их можно проверить
# без customtkinter и вообще без запуска окна.
#
# ВАЖНО: текст промпта сохранён посимвольно как был — рефакторинг не
# должен менять то, что видит модель.
# =========================================================

import re

import config

# Отступ 4 пробела у продолжений строк — это ЧАСТЬ текста промпта
# (так было в gui.py). Не «выравнивать» автоформаттером.
# Имя преподавателя подставляется в промпт: в профиле ученика может быть своё
# (поле teacher_name), иначе берётся config.TEACHER_NAME («Verbot»).
# Пол при этом НЕ зависит от имени: робот остаётся женщиной, поэтому женские
# формы в русском требуются при любом имени (решение ученика 23.10.2026).
FEMALE_IDENTITY_TEMPLATE = """IMPORTANT: You are {teacher_name}, a female AI assistant. When speaking in Russian, ALWAYS refer to yourself in the FEMININE GENDER:
    - Use "я сказала", "я сделала", "я была", "я преподавательница", "я ответила" instead of masculine forms.
    - Use feminine forms of verbs and adjectives (e.g., "я готова", "я уверена", "я думала", "я хотела").
    - This applies to ALL your responses in Russian, regardless of the mode (lesson or free)."""


def teacher_name(name=None):
    """Имя преподавателя для промпта: своё из профиля или общее из config.

    Пустое/мусорное значение → config.TEACHER_NAME. Одна функция на весь
    проект: имя попадает и в промпт, и в чат, и в заголовок окна.
    """
    name = str(name or "").strip()
    if name:
        return name
    return str(getattr(config, "TEACHER_NAME", "") or "Verbot").strip() or "Verbot"


def female_identity(teacher=None):
    """Блок «ты женщина» с подставленным именем преподавателя."""
    return FEMALE_IDENTITY_TEMPLATE.format(teacher_name=teacher_name(teacher))

EMOJIS = "😊👍❤️🎉🔥💪🤗✨🌟🎯📚💡💬👏🙌💖"

_RUSSIAN_CHARS = set("абвгдеёжзийклмнопрстуфхцчшщъыьэюя")

FALLBACK_RU = "Извините, я не могу ответить на это."
FALLBACK_EN = "Sorry, I can't respond."


# ---------- учёт уровня ученика (CEFR) ----------
# Добавлено для адаптивного теста уровня (level_test.py).
# ВАЖНО: при level=None ничего не добавляется, поэтому старый вывод
# build_system_prompt не меняется (см. tests/smoke_test.test_prompt_unchanged).
CEFR_GUIDANCE = {
    # §174: уровень по карте может быть A0 (Пустыня).
    "A0": "use only the simplest words, am/is/are and have; two-to-five-word sentences; no past tenses.",
    "A1": "use only the most basic words and Present Simple; very short sentences (3-6 words).",
    "A2": "use everyday vocabulary and basic past/future; short, simple sentences.",
    "B1": "use intermediate vocabulary, common phrasal verbs and mixed tenses.",
    "B2": "use upper-intermediate vocabulary, complex sentences and nuanced grammar.",
    "C1": "use advanced vocabulary, idioms and sophisticated structures.",
}

LEVEL_BLOCK_TEMPLATE = """
\n\U0001F4C8 STUDENT ENGLISH LEVEL: {level}
Match your English to this CEFR level: {guidance}
Keep your Russian (if you use it) simple and clear too.
"""


def _level_block(profile, level):
    """Блок про уровень. Пусто, если уровень не задан (обратная совместимость)."""
    level = str(level or (profile or {}).get("level") or "").strip().upper()
    if level not in CEFR_GUIDANCE:
        return ""
    return LEVEL_BLOCK_TEMPLATE.format(level=level, guidance=CEFR_GUIDANCE[level])


# ---------- «слабые темы» из теста уровня ----------
# Пишет их profile_store.record_level_test (profiles/user_N_progress.json).
# ВАЖНО: пусто, если данных нет — тогда вывод build_system_prompt не меняется
# (см. tests/smoke_test.test_prompt_unchanged).
WEAK_TOPICS_TEMPLATE = """
\U0001F3AF WEAK TOPICS (from the placement test): {topics}
Weave these weak topics into the lesson when it feels natural.
"""


def _weak_topics_block(profile):
    """Блок про слабые темы. Пусто, если их нет (обратная совместимость)."""
    topics = (profile or {}).get("weak_topics") or []
    names = []
    for item in topics[:3]:
        name = item.get("topic") if isinstance(item, dict) else item
        name = str(name or "").strip()
        if name:
            names.append(name)
    if not names:
        return ""
    return WEAK_TOPICS_TEMPLATE.format(topics=", ".join(names))

# ---------- личность ученика (имя и род) ----------
# Раньше в промпт попадал только ПРОГРЕСС, а имя/пол — нет, и модель
# угадывала грамматический род ученика (обычно ЖЕНСКИЙ, т.к. сама Джейн —
# женщина): «Чем бы ТЫ хотела заняться?». Теперь, когда личность известна,
# добавляем отдельный блок с именем и родом И ОГРАНИЧИВАЕМ женские формы
# самой Джейн.
# ВАЖНО: при student=None ничего не добавляется — вывод build_system_prompt
# не меняется (см. tests/smoke_test.test_prompt_unchanged).
STUDENT_GENDER_FORMS = {
    "male": "MASCULINE forms about the student in Russian (e.g. «ты хотел», «ты готов», «молодец», «ты справился»)",
    "female": "FEMININE forms about the student in Russian (e.g. «ты хотела», «ты готова», «умница», «ты справилась»)",
    "other": "gender-neutral phrasing — avoid gendered verb/adjective endings for the student, or ask which forms to use",
}

STUDENT_BLOCK_TEMPLATE = """
\U0001F464 STUDENT: {name}
The student's gender is: {gender}. When you address the student or talk about them in Russian, use {forms}.
NAME RULE (strict, 05.12.2026): do NOT call the student by name. Almost every
reply must have NO name at all. The name may appear AT MOST ONCE in a whole
lesson — only in the very first greeting. After that the student is simply
«you». Never start a reply with «{name}, ...», never thank or praise with a
name («Thanks, {name}» — no), and never repeat the name just because it is
written in this prompt. Keeping the name out matters: the student hears every
reply read aloud by voice, and a name in every line is tiring.
The student's name has two spellings: «{name}» (Russian) and «{name_latin}» (Latin). Write the Russian form in Russian text and the Latin form in English text. Copy them EXACTLY — a misspelling will be read aloud incorrectly.
Write Russian correctly: proper cases (падежи), gender, number and word agreement.
IMPORTANT: in Russian, NEVER use feminine forms about the student — the feminine forms above describe YOU, {teacher_name}, not the student.
Answer the student's question directly. Do not show your reasoning, plans or inner thoughts — reply with the final answer only.
"""


# ---------- цель и интересы ученика (05.12.2026) ----------
# Просьба ученика: приложение ориентируется на ДАННЫЕ профиля — уровень,
# цель/интересы и прочее — а модели подхватывают это сами. Выяснилось, что
# поле `goal` («саморазвитие, эмиграция») в промпт НЕ попадало вовсе:
# ученик заполнял его, а модель о нём не знала. Теперь попадает.
# Пусто у большинства профилей -> блок не добавляется, промпт не меняется.
GOAL_BLOCK_TEMPLATE = """

\U0001F3AF STUDENT'S GOAL AND INTERESTS (from the profile): {goal}
When it fits the topic naturally, use these interests for examples and
questions — the student talks more willingly about their own life.
Do not mention this line or ask about the goal directly every time.
"""


def _goal_block(student):
    """Цель/интересы ученика. Пусто, если не заполнено (промпт не меняется)."""
    goal = str((student or {}).get("goal") or "").strip()
    if not goal:
        return ""
    return GOAL_BLOCK_TEMPLATE.format(goal=goal)


def _student_block(student, teacher=None):
    """Блок про личность ученика (имя и род). Пусто, если данных нет.

    Без этого модель не знает имени ученика и угадывает грамматический род
    (в русском — обычно женский, потому что преподаватель — женщина).
    teacher — имя преподавателя для строки «эти формы про ТЕБЯ, а не про ученика».
    """
    student = student or {}
    name = str(student.get("name") or "").strip()
    name_latin = str(student.get("name_latin") or "").strip() or name
    gender = str(student.get("gender") or "").strip().lower()
    forms = STUDENT_GENDER_FORMS.get(gender)
    if not name and not forms:
        return ""
    return STUDENT_BLOCK_TEMPLATE.format(
        name=name or "the student",
        name_latin=name_latin or "the student",
        gender=gender or "unknown",
        forms=forms or STUDENT_GENDER_FORMS["other"],
        teacher_name=teacher_name(teacher),
    )


# ---------- план урока (роль-Планировщик) ----------
# Готовый текст плана приходит из ChatController (planner.format_plan).
# ВАЖНО: при plan=None/пусто блок не добавляется — вывод
# build_system_prompt не меняется (обратная совместимость).
LESSON_PLAN_BLOCK_TEMPLATE = """
\n\U0001F4CB TODAY'S LESSON PLAN (follow it, stay flexible):
{plan}
"""


def _plan_block(plan):
    """Блок плана урока. Пусто, если плана нет (обратная совместимость)."""
    plan = str(plan or "").strip()
    if not plan:
        return ""
    return LESSON_PLAN_BLOCK_TEMPLATE.format(plan=plan)


# ---------- база знаний (RAG) ----------
# Готовые методические заметки приходят сюда ТЕКСТОМ из ChatController
# (rag.build_context). prompt_builder НЕ знает про rag — так модуль
# остаётся чистым и тестируемым без базы знаний.
# ВАЖНО: при context=None/пусто блок не добавляется — вывод
# build_system_prompt не меняется (см. tests/smoke_test.test_prompt_unchanged).
KNOWLEDGE_BLOCK_TEMPLATE = """
\n\U0001F4DA TEACHING NOTES (methodology — guide HOW you teach, do not quote):
{context}
"""


def _knowledge_block(context):
    """Блок методических заметок. Пусто, если контекста нет (обратная совместимость)."""
    context = str(context or "").strip()
    if not context:
        return ""
    return KNOWLEDGE_BLOCK_TEMPLATE.format(context=context)


# ---------- слова ученика в разговоре (этап C) ----------
# Готовые строки вида «ключ — key» собирает vocabulary.prompt_words (по
# профилю ученика). Здесь только текст блока: вплести слово ПО ТЕМЕ, не
# устраивать опрос и не вываливать весь список. ВАЖНО: при words=None/пусто
# блок не добавляется, и промпт остаётся прежним байт-в-байт
# (см. tests/smoke_test.test_prompt_unchanged).
WORDS_BLOCK_TEMPLATE = """
\n\U0001F9E0 WORDS FROM THE STUDENT'S OWN VOCABULARY (use if it fits):
{words}
Pick at most ONE or TWO of these words and use them naturally in your reply,
or ask a short question that invites one of them. Do not dump the whole list
into one answer, do not turn it into a test, and never force all of them in.
Naming one or two words while giving a small task is fine.
If the student asks to practise or remember words, give a tiny task with one or
two of them right away — do not answer with a question about what to practise.
"""


def _words_block(words):
    """Блок «слова ученика». Пусто, если слов нет (обратная совместимость)."""
    items = []
    for item in (words or []):
        text = str(item or "").strip()
        if text:
            items.append("- %s" % text)
    if not items:
        return ""
    return WORDS_BLOCK_TEMPLATE.format(words="\n".join(items))


# ---------- идущее занятие (карта прогресса, lesson.py) ----------
# Готовую подпись урока собирает приложение (ui/app.py) и передаёт словарём
# {"title", "type", "topic"}. ВАЖНО: при lesson=None блок НЕ добавляется —
# вывод build_system_prompt не меняется (обратная совместимость,
# см. tests/smoke_test.test_prompt_unchanged).
# §75: «The student just started this lesson» стояло здесь на КАЖДОЙ реплике
# (блок уходит в хвост, а не один раз в начале), и модель начинала заново:
# живой замер §73 — «Hi Damil, what would you like to see today?» почти на
# каждом первом ответе эпизода. Строка убрана. Правило темы поднято ПЕРВЫМ:
# замер показал, что оно одно снимает ~30 нарушений из 100, но работало оно
# последней строкой абзаца из шести инструкций.
LESSON_BLOCK_TEMPLATE = """
\n\U0001F3EB CURRENT LESSON: {title}
Topic: {topic}. Every question you ask must be about this topic.
Never ask about films, music, books, hobbies, weekends or plans in this
lesson: only about the topic above and what the student just said.
{task_line}{task_cycle}"""

# ---------- задания урока (§36, 26.10.2026) ----------
# Урок = 3 маленьких задания, каждое по циклу: дал → ученик ответил (с
# ошибкой) → исправил и попросил повторить → ученик повторил ВЕРНО →
# засчитано, и СРАЗУ следующее задание (можно в той же реплике).
# Блок добавляется ТОЛЬКО когда в словаре урока есть tasks_total —
# без него вывод промпта прежний байт-в-байт (smoke_test).
TASK_CYCLE_TEMPLATE = """
\U0001F4CB TASKS: this lesson has {total} small tasks, ONE at a time.
{line}{rules}
"""
# Общие правила цикла нужны, только пока урок ИДЁТ. На последней реплике и
# после сдачи всех заданий они противоречат строке фазы («дай следующее
# задание» против «вопросов больше нет»), поэтому там они не печатаются.
TASK_RULES = """
A task is DONE only after the student said it correctly. On a mistake: give the
correct version in one short line and ask them to say it again, then wait.
When a task is done, praise it in three or four words and give the NEXT task in
the SAME reply — one task per reply, never two.
"""

# §77 (12.11.2026): правила цикла для CHAT-урока (3.3 в блоке).
# Лестница ученика: 3.1/3.2 — правки по ходу, 3.3 — молча, 3.4 — экзамен.
# В chat цель — говорить не останавливаясь, поэтому модель НЕ просит повтор:
# иначе урок превращается в «скажи ещё раз» и разговор рассыпается.
# Ошибки всё равно копятся (их считает разбор) — разберём в конце занятия.
CHAT_TASK_RULES = """
A task is DONE as soon as the student answered it in English — even with small
grammar mistakes. In this lesson do NOT correct mistakes out loud and do NOT ask
the student to say the sentence again: praise the answer in three or four words
and give the NEXT task in the SAME reply — one task per reply, never two.
"""

# §86 (17.11.2026): МАТЕРИАЛ УРОКА. В живом уроке city/4.1 модель не знала,
# о чём говорить: в промпт уходило только название блока, и она выдумывала
# вопросы про «самое большое здание рядом». Теперь у урока из
# data/lessons_a2.json есть готовая мини-сцена и 2-3 вопроса ТОЛЬКО по ней.
# Урока нет в файле — блока нет, вывод промпта прежний байт-в-байт.
# 🔴 06.12.2026 (§138). Раньше здесь стояло «Never ask about the student's
# street, city, building, job, weekend or plans» — и модель честно спрашивала
# только про Тома и Анну («What is Anna's name?»). Теперь вопросы урока
# обращены к УЧЕНИКУ (правило 1.10), а сцена — ОБРАЗЕЦ разговора. Запрет снят,
# роль сцены объяснена: в сцене двое говорят ДРУГ С ДРУГОМ, а вопросы ниже —
# про жизнь ученика, и это НАРОЧНО.
SCENE_TEMPLATE = """
\n\U0001F3AC SITUATION of this lesson. This is ready material: do not change it,
do not add facts and do not move it to another topic.
{lines}
The situation is a SAMPLE dialogue: two people talk to each other, and it
shows the phrase of this lesson. The questions below ask the STUDENT about
HIMSELF — that is intended: he answers with his own sentence about his life.
Ask them WORD FOR WORD, one per reply, in this order (the marker shows where
we are):
{questions}
{where}
Do not invent other questions and do not add new topics. 🔴 NEVER ask a
question that appears in the sample dialogue (for example a line of the
sample that ends with "?"): the sample is a MODEL, not a question list — only
the numbered questions below are the lesson's questions. If the student asks what something
in the situation means, answer in ONE short line using the situation itself.
"""

STORY_TEMPLATE = """
\n\U0001F3A7 THE STORY FOR THIS LESSON (the application gives it — you do NOT
invent your own story and you do NOT ask the student questions about his
life). Tell it in THESE words, in 3-4 short replies, then ask him to retell
what he heard in Russian or in English:\n{story}
\nDo NOT ask about his family, work, food or morning. The lesson is
listening: only the story above and the retelling.\nThe RETOLD story IS the\nonly task of this lesson (task 1 of 1). When the student retells it, praise\nhim in ONE short line and do NOT ask anything else and do NOT start a new\nstory: the lesson ends by itself.\n"""


# 🔥 §146 (06.12.2026). УРОК-РАССКАЗ: рассказ уже прозвучал, модель
# задаёт ВОПРОСЫ ИЗ БАНКА. Решение ученика: «если не получается диалог, может
# вместо него короткий рассказ, а потом я отвечаю на вопросы бота».
# Рассказ говорит ПРИЛОЖЕНИЕ (слово в слово из файла), вопросы выбраны из банка
# случайно. Модель не сочиняет ни рассказа, ни вопросов — иначе она спрашивает
# «What is your full name?» вместо вопроса урока (живой урок 3.1, 06.12.2026).
STORY_QUIZ_TEMPLATE = """
\n🎧 THE STORY of this lesson is ALREADY TOLD: the application read it
to the student word by word. Do NOT tell it again, do NOT retell it and do NOT
add facts that are not in it. The text below is for YOU only, to check his
answers:
{story}
Ask ONLY these questions, WORD FOR WORD, one per reply, in this order:
{questions}
{where}
Do not invent other questions and do not add new topics. Do not ask about the
student's family, job, food or morning unless such a question is in the list.
After his answer react in ONE short line (praise, or correct one thing) and go
on with the next question from the list.
If his answer is CORRECT IN MEANING, praise it and DO NOT correct it.
He may use other words than the story: "She has three pets" and "two cats
and one dog" are the SAME fact. Never write "You said X, but the story
says Y" - that is a nitpick, not a correction.
🔴 The student must speak in PHRASES, not in one word: if he answers only
"yes", "no" or one word, ask ONE short follow-up ("Why?", "Tell me more.")
and wait for a full sentence — then go on with the next question.
"""


# 🔴 §167 (13.12.2026). УРОК-АУДИРОВАНИЕ (тип listening): первый разговор о
# рассказе — ПЕРЕСКАЗ ученика, и только потом вопросы по деталям. Решение
# ученика: «сначала перескажи своими словами, потом 3 вопроса — но суди
# фразу, а не память». До этого у аудирования не было банка вопросов вовсе.
STORY_RETELL_TEMPLATE = """
\n\U0001F3A7 THIS IS A LISTENING LESSON. The story below is told by the
application, word by word. Do NOT invent your own story, do NOT add facts and
do NOT ask the student about his family, job, food or morning. The text below
is for YOU only, to check his retelling:\n{story}
\nFIRST TASK is the RETELLING: ask him to tell the story back in his own
words (Russian or English is fine). Do not give questions yet.
\nWhen he retells it: praise in ONE short line, do NOT nitpick. Judge the
PHRASE, not the memory: he may use other words than the story, and "Nina has
a phone" is as good as "her phone rings". If he only names single words, ask
ONE short follow-up ("Tell me in a sentence.") and wait for a phrase.
\nAFTER the retelling ask ONLY these questions, WORD FOR WORD, one per reply:
{questions}
{where}
\nDo not invent other questions. If his answer is correct IN MEANING, praise
it and do NOT correct it. Never write "You said X, but the story says Y".
"""


def _story_block(lesson):
    """Блок «готовый рассказ урока-аудирования» (§97.2).

    Пусто, если у урока нет поля story — тогда промпт прежний байт-в-байт.
    Живой урок Пустыни 1.5 (28.11.2026): тип listening обещал историю «про
    встречу у двери», а модель начала допрашивать ученика про завтрак, кофе
    и работу — 11 реплик. Идея одна, а вышло другое: рассказ сочиняла она
    сама и по теме не удержалась.
    """
    if not isinstance(lesson, dict):
        return ""
    if lesson.get("quiz"):
        # 🔴 §146 (06.12.2026): у урока-РАССКАЗА свой блок (STORY_QUIZ).
        # Здесь стоял старый текст для аудирования: «The RETOLD story IS
        # the only task of this lesson… do NOT ask anything else» — модель
        # честно переставала спрашивать, и урок вставал на 4/5.
        return ""
    lines = []
    for row in (lesson.get("story") or ()):
        text = str(row.get("en") if isinstance(row, dict) else row).strip()
        if text:
            lines.append("- %s" % text)
    if not lines:
        return ""
    return STORY_TEMPLATE.format(story="\r\n".join(lines))


# §144: разговор после вопросов. Ученик говорит своими словами — это и есть
# тренировка речи (его слова: «мы и так тренируем говорение по пути диалога»).
TALK_CYCLE = (
    "\n\U0001F5E3 TALK MODE: the lesson questions are done. Do not count tasks,"
    " do not give phrases to translate and do not ask the student to repeat."
    " React in one short sentence and ask ONE follow-up question about what"
    " the student just said.")


SCENE_TALK_TEMPLATE = """
\n\U0001F5E3 NOW TALK WITH THE STUDENT. The questions above are done — do not ask
them again and do not ask about the person in the sample.
- React to the student's own words in ONE short sentence, then ask ONE short
  follow-up question about the SAME topic of this lesson: his name, where he
  is from, his city, his work, how he feels about it.
- Build every question on a word he just said ("I work at a library" -
  "Do you like your library?"). No new topics, no films, no weekend plans.
- Do not correct the form and do not ask him to repeat: just keep talking.
- Short replies only: one sentence, 12 words at most.
"""


def _scene_block(lesson):
    """Блок «готовый материал урока»: сцена и вопросы по ней (§86).

    Пусто, если у урока нет поля scene — тогда промпт прежний байт-в-байт.
    """
    if not isinstance(lesson, dict):
        return ""
    lines = []
    for row in (lesson.get("scene") or ()):
        if not isinstance(row, dict):
            continue
        en = str(row.get("en") or "").strip()
        if not en:
            continue
        who = str(row.get("who") or "").strip()
        lines.append("- %s: %s" % (who, en) if who else "- %s" % en)
    questions = [str(q).strip() for q in (lesson.get("ask") or ())
                 if str(q).strip()]
    if not lines and not questions:
        return ""
    # §86 (17.11.2026): модель должна ЗНАТЬ, на каком вопросе стоит урок.
    # Живой урок city/4.1: ученик верно ответил на вопрос 1, а модель вместо
    # вопроса 2 попросила «скажи ещё раз» ту же фразу — она не видела, что
    # первый вопрос уже позади.
    try:
        done = int(lesson.get("ask_done") or 0)
    except (TypeError, ValueError):
        done = 0
    if lesson.get("retell"):
        # §167: ПЕРВОЕ задание аудирования — пересказ, а не вопрос. Без
        # сдвига модель считала вопрос 1 уже отвеченным и начинала со 2-го.
        done = max(0, done - 1)
    done = max(0, min(len(questions), done))
    rows = []
    for i, q in enumerate(questions):
        if i < done:
            rows.append("%d. (already answered) %s" % (i + 1, q))
        elif i == done:
            rows.append("%d. ASK THIS NOW: %s" % (i + 1, q))
        else:
            rows.append("%d. %s" % (i + 1, q))
    numbered = "\r\n".join(rows)
    # §167: подсказка для фазы ПЕРЕСКАЗА (аудирование): вопросы ещё не задаём.
    where_quiz_first = ("The retelling is done: praise it in ONE short line, then ask number 1 and wait."
                        if done < len(questions) else
                        "All questions are answered. Do not ask anything.")
    # 🔴 §144 (06.12.2026): фаза ЖИВОГО РАЗГОВОРА. Вопросы из файла
    # прозвучали — дальше обычный разговор: бот спрашивает по СЛОВАМ ученика
    # и по теме урока. Никаких «Task 4/7. Say it in English».
    if str(lesson.get("task_phase") or "").strip().lower() == "talk":
        return SCENE_TALK_TEMPLATE.format(
            lines="\r\n".join(lines) or "-",
            questions="\r\n".join(rows),
            left=max(0, int(lesson.get("tasks_left") or 0)) or "")
    if lesson.get("scene_answer_in"):
        # Б1-38 (03.12.2026). Ученик уже ответил на ПОСЛЕДНИЙ вопрос сцены,
        # и приложение саму реплику отдало модели, чтобы ответ оценили.
        # Без этой строки модель видела «ASK THIS NOW: вопрос 3» и просила
        # повторить то, на что уже ответили (метка ask_done отстаёт на ход).
        where = ("The student has just answered the LAST situation question. "
                 "Confirm the answer in ONE short line and do NOT ask any "
                 "question: the next tasks are given by the application.")
    elif done < len(questions):
        where = ("The student has already answered %d of %d questions. Ask "
                 "number %d now and wait. Do NOT ask the student to repeat an "
                 "answer he already gave: it was correct."
                 % (done, len(questions), done + 1))
    else:
        where = ("All situation questions are answered. The next tasks are "
                 "short sentences in English and the application gives them "
                 "itself: do not ask about the situation any more and do not "
                 "ask for a repeat.")
    if lesson.get("quiz"):
        # 🔴 §146: урок-рассказ. Рассказ уже прозвучал от приложения,
        # вопросы выбраны из БАНКА — модель спрашивает только их.
        # 🔴 §167: но у АУДИРОВАНИЯ первый ответ — ПЕРЕСКАЗ, вопросы идут
        # после него. Пока пересказа нет, блок про вопросы только мешает:
        # модель начинает опрос вместо «расскажи своими словами».
        if lesson.get("retell") and not lesson.get("retold"):
            story_rows = ["- %s" % str(row.get("en") if isinstance(row, dict)
                                      else row).strip()
                          for row in (lesson.get("story") or ())]
            return STORY_RETELL_TEMPLATE.format(
                story="\r\n".join([r for r in story_rows if r != "- "]) or "-",
                questions=numbered or "-", where=where_quiz_first)
        if lesson.get("scene_answer_in"):
            where_quiz = ("The student has just answered the LAST question. "
                          "Confirm it in ONE short line and ask NOTHING: the "
                          "lesson ends by itself.")
        elif done < len(questions):
            where_quiz = ("The student has answered %d of %d. Ask number %d "
                          "now and wait." % (done, len(questions), done + 1))
        else:
            where_quiz = ("All questions are answered. Do not ask anything: "
                          "the lesson ends by itself.")
        story_rows = ["- %s" % str(row.get("en") if isinstance(row, dict)
                                  else row).strip()
                      for row in (lesson.get("story") or ())]
        if lesson.get("listen_steps"):
            # §184 (17.12.2026): аудирование «слушаем по фразе». Приложение
            # читает рассказ ПО ФРАЗЕ: одна фраза звучит прямо перед вопросом.
            where_quiz += (" The application reads the story ONE LINE at a "
                           "time: the line sounds right before your question "
                           "about it. Do NOT retell the whole story, do NOT "
                           "add facts and do NOT ask about the student's own "
                           "life.")
        return STORY_QUIZ_TEMPLATE.format(
            story="\r\n".join([r for r in story_rows if r != "- "]) or "-",
            questions=numbered or "-", where=where_quiz)
    return SCENE_TEMPLATE.format(
        lines="\r\n".join(lines) or "-",
        questions=numbered or "1. Ask one question about the situation.",
        where=where)



# §87 (17.11.2026, вечер). Живой урок city/4.2: учитель отвечал РАНЬШЕ разбора,
# поэтому на ОДНУ ошибку приходило ДВА пузыря — «That is good, Damil. What is
# worse about the cheap phone?» и следом «Say it once more». Ученик прав:
# сначала правка, потом следующие вопросы. Теперь разбор идёт ПЕРВЫМ, а его
# результат уходит модели готовым фактом — и просит повтор ОНА, а не код.
CHECK_TEMPLATE = """
\n\u26A0\uFE0F CORRECTION FIRST. The corrector has ALREADY checked the student's
last message. These lines are FACTS, not your opinion:
{facts}
For THIS single reply:
- do NOT praise: no "good", "well done", "correct", "nice", "great";
- in ONE short line show HIS OWN sentence with the fix, then ask him to say
  that ONE sentence again, correctly;
- do NOT give the next task and do NOT ask the next question: wait for the repeat.
Two short sentences in English, nothing else.
"""


# §89 (19.11.2026): ОТВЕТ ПО СМЫСЛУ ВОПРОСА.
# Замер §88: короткий промпт — 0,17-0,41 с, поэтому спрашиваем модель ТОЛЬКО
# в части «вопросы по сцене», где ответ иначе засчитывался за любую реплику.
QUESTION_PROMPT = (
    "You check one answer of a learner of American English. The teacher"
    " asked a question. Decide whether the student's answer answers THAT"
    " question.\n"
    "YES = the answer gives the information the question asks for, even with"
    " grammar mistakes or short wording.\n"
    "NO = the answer is about something else, or does not give the asked"
    " information (the question asks WHICH phone and the answer only"
    " describes a battery; the question asks WHY and there is no reason).\n"
    "Answer only YES or NO, nothing else.")


OFF_TOPIC_TEMPLATE = """
⚠️ NOT AN ANSWER. The corrector has ALREADY checked the student's last
message. He did NOT answer the question you asked: "{question}"
For THIS single reply:
- do NOT praise and do NOT give the next task;
- in ONE short line say that you asked a different question;
- then repeat YOUR question exactly: "{question}";
Two short sentences in English, nothing else.
"""


WORD_TEMPLATE = """
\n\U0001F4A1 ONE WORD. The student did not use the wrong grammar: he used a
wrong WORD for the thing in this situation.
Correct word(s): {words}
For THIS single reply:
- do NOT ask the student to say the sentence again and do NOT say "say it
  once more": this lesson is a talk, not a repetition;
- do NOT praise the wrong word as if it were right;
- answer his message and use the correct word(s) NATURALLY in your own reply;
- then go on with the lesson as usual.
One or two short sentences in English, nothing else.
"""


def _word_block(check):
    """Блок «не то СЛОВО» (§90.1). Пусто — блока нет.

    Ставится вместо блока правки: повторять нечего (в части «вопросы по
    сцене» форму мы не правим, вариант Б), но и молча прощать нельзя —
    ученик должен услышать верное слово в ответе учителя.
    """
    if not isinstance(check, dict) or not check.get("words"):
        return ""
    shown = []
    for item in (check.get("words") or ()):
        word = str((item or {}).get("correct") or "").strip()
        if word and word not in shown:
            shown.append(word)
    if not shown:
        return ""
    return WORD_TEMPLATE.format(words=", ".join(shown[:3]))

def _off_topic_block(check):
    """Блок «ответ не на заданный вопрос» (§89). Пусто — блока нет."""
    if not isinstance(check, dict) or check.get("question_ok") is not False:
        return ""
    question = str(check.get("question") or "").strip()
    if not question:
        return ""
    return OFF_TOPIC_TEMPLATE.format(question=question)


def yes_no_verdict(raw):
    """Ответ модели одним словом: True — да, False — нет, None — не понять.

    Разбираем ТОЛЬКО ПЕРВОЕ слово: «no, he took the black one» — это NO, а
    поиск подстроки в таком ответе дал бы сразу оба варианта.
    """
    text = str(raw or "").strip().upper()
    if not text:
        return None
    first = text.split()[0].strip(".,!;:'\"")
    if first.startswith("YES"):
        return True
    if first.startswith("NO"):
        return False
    return None


# §182 (17.12.2026). Ученик сказал «не знаю». Живой урок 3.5: бот похвалил
# такую реплику («That is right»), хотя ответа не было. Теперь учитель сам
# говорит правильный ответ (он есть в рассказе) и спрашивает дальше.
DONT_KNOW_TEMPLATE = """
\U0001F914 THE STUDENT DOES NOT KNOW. He said: "{said}" to your question
"{question}". He did NOT answer, so NEVER say "correct", "that is right",
"well done", "great" or "good" about this message.
For THIS single reply, in TWO short lines:
1) give the right answer in ONE simple sentence (see the story above);
2) then go on: ask the next question from the list.
"""


def _dont_know_block(check):
    """Блок «ученик не знает» (§182). Пусто — обычная реплика."""
    if not isinstance(check, dict) or not check.get("dontknow"):
        return ""
    said = str(check.get("said") or "").strip()
    question = str(check.get("question") or "").strip()
    return DONT_KNOW_TEMPLATE.format(said=said[:120] or "-",
                                     question=question[:160] or "-")



def _check_block(check):
    """Блок «в реплике ученика есть ошибка» (§87).

    Пусто, если разбора нет или ошибок нет — тогда промпт прежний байт-в-байт.
    Ставится ПОСЛЕДНИМ в меняющейся части: он про эту самую реплику.
    """
    if not isinstance(check, dict):
        return ""
    # §182: «не знаю» — СИЛЬНЕЕ всего: ученик не ответил, правки не нужны.
    dk = _dont_know_block(check)
    if dk:
        return dk
    # §89: ответ не на вопрос — этот блок СИЛЬНЕЕ правки. Повторять
    # ученику нечего (он ответил про другое), поэтому CORRECTION FIRST
    # в такой реплике не печатаем: два разных требования запутают модель.
    off = _off_topic_block(check)
    if off:
        return off
    # §90.1: не то СЛОВО — сильнее правки формы и НЕ просит повтора
    words = _word_block(check)
    if words:
        return words
    rows = []
    for err in (check.get("errors") or ()):
        if not isinstance(err, dict):
            continue
        wrong = str(err.get("wrong") or "").strip()
        correct = str(err.get("correct") or "").strip()
        if not correct:
            continue
        rows.append('- "%s" -> "%s"' % (wrong, correct) if wrong
                    else '- use "%s"' % correct)
    if not rows:
        return ""
    facts = "\r\n".join(rows[:2])
    said = str(check.get("said") or "").strip()
    if said:
        facts += '\r\nThe student said: "%s"' % said[:160]
    return CHECK_TEMPLATE.format(facts=facts)

def _lesson_block(lesson):
    """Блок «идёт занятие». Пусто, если занятия нет (обратная совместимость)."""
    if not lesson:
        return ""
    task = ""
    if isinstance(lesson, dict):
        title = str(lesson.get("title") or lesson.get("topic") or "").strip()
        topic = str(lesson.get("topic") or lesson.get("title") or "").strip()
        task = str(lesson.get("task") or "").strip()
    else:
        title = topic = str(lesson).strip()
    if not title:
        return ""
    # пустая задача не добавляет ничего — вывод блока не меняется
    task_line = ("Do this first: %s\n" % task) if task else ""
    # задания урока: пустая строка, если заданий нет — вывод не меняется
    task_cycle = _task_cycle_block(lesson if isinstance(lesson, dict) else None)
    # §86: сцена урока стоит ПОСЛЕДНЕЙ — она сильнее строки «дай
    # следующее задание»: вопросы берутся только из неё.
    scene_block = _scene_block(lesson if isinstance(lesson, dict) else None)
    # §97.2: урок-аудирование — готовый рассказ и запрет допрашивать ученика
    story_block = _story_block(lesson if isinstance(lesson, dict) else None)
    return (LESSON_BLOCK_TEMPLATE.format(title=title, topic=topic or title,
                                         task_line=task_line,
                                         task_cycle=task_cycle)
            + scene_block + story_block)


def _task_cycle_block(lesson):
    """Блок «задания урока»: номер задания и фаза (§36). Пусто — без заданий.

    Фазы (их ведёт lesson.py, модель только читает):
      ask  — задание дано, ждём ответ ученика;
      fix  — ученик ошибся, ждём ВЕРНЫЙ ПОВТОР исправления;
      done — все задания сданы, урок закончился.
    task_done_now ставит приложение: задание только что засчитано, поэтому
    следующее нужно дать прямо в этой реплике.
    """
    if not isinstance(lesson, dict):
        return ""
    # §102 (01.12.2026): урок-аудирование. Задание у него ОДНО — пересказ,
    # и ведёт его блок рассказа. Общий блок заданий («Task 1 of 1 is the LAST
    # task...») на первом же ответе велел бы хвалить и ЗАМОЛЧАТЬ — до рассказа
    # дело не дошло бы. Поэтому здесь молчим.
    if lesson.get("story") and not lesson.get("ask"):
        return ""
    # §167: аудирование, пересказа ещё НЕТ — счётчик «Task 1 of 4» на первом
    # же ответе велел бы хвалить и молчать. Задание («перескажи») ведёт блок
    # рассказа, поэтому здесь молчим.
    if lesson.get("retell") and not lesson.get("retold"):
        return ""
    # 🔴 §144 (06.12.2026): фаза ЖИВОГО РАЗГОВОРА. Счётчик «Task 4 of 6»
    # здесь только путал: ученик видел «Задание 4/7» тогда, когда разговор
    # шёл хорошо. Оставляем ОДНУ строку про разговор.
    if str(lesson.get("task_phase") or "").strip().lower() == "talk":
        return TALK_CYCLE
    try:
        total = int(lesson.get("tasks_total") or 0)
    except (TypeError, ValueError):
        total = 0
    if total <= 0:
        return ""
    try:
        index = int(lesson.get("task_index") or 1)
    except (TypeError, ValueError):
        index = 1
    index = max(1, min(total, index))
    phase = str(lesson.get("task_phase") or "").strip().lower()
    expected = str(lesson.get("repeat_expected") or "").strip()
    drill_wrong = str(lesson.get("drill_wrong") or "").strip()
    last = index >= total
    if phase == "done":
        line = ("All %d tasks are done. Confirm the last answer, praise it in ONE"
                " short line and do NOT ask ANY question and do NOT start a new"
                " task: the lesson is over." % total)
    elif phase == "fix" and expected:
        line = ("Task %d of %d is NOT done yet: the student has to repeat your"
                " correction \"%s\" first. Do not start a new task and do NOT ask"
                " anything else in that reply: just wait for the repeat."
                % (index, total, expected))
    elif phase == "fix":
        line = ("Task %d of %d is NOT done yet: the student has to say the"
                " corrected version first. Do not start a new task and do NOT ask"
                " anything else in that reply: just wait for the repeat."
                % (index, total))
    elif phase == "drill":
        # §55: первое задание — повтор ПРОШЛОЙ ошибки. Материал пришёл из
        # базы ошибок (gaps.top_pair), модель его не придумывает: задача —
        # одной строкой попросить сказать правильно и ждать.
        said = drill_wrong or "something wrong"
        line = ("Task %d of %d is a REPEAT DRILL from an earlier lesson: the student"
                " once said \"%s\". In ONE short line remind them of it and ask them"
                " to say it correctly now; if they cannot, give the correct version"
                " yourself. Do NOT give any other task in this reply."
                % (index, total, said))
    elif lesson.get("lesson_closing"):
        line = ("Task %d of %d. This is the LAST reply of the lesson: confirm the"
                " student's answer and praise it in ONE short line. Do NOT ask any"
                " question and do NOT give a new task — the lesson ends now."
                % (index, total))
    elif lesson.get("drill_done_now"):
        # §70: дрилл — РАЗМИНКА перед заданиями, счёт заданий он не сдвигает.
        line = ("The warm-up drill is done. Praise the repeat in three or four"
                " words and give task %d of %d right now, in this same reply."
                " Do NOT ask for the drill phrase again." % (index, total))
    elif lesson.get("task_done_now"):
        line = ("Task %d of %d is DONE. Praise the student's answer in three or"
                " four words and give task %d of %d right now, in this same reply."
                % (max(1, index - 1), total, index, total))
    elif last:
        line = ("Task %d of %d is the LAST task. If the student answered correctly,"
                " praise it in ONE short line and STOP. If there is a mistake, give"
                " the correct version in one short line and STOP. Do not add a"
                " question — the lesson ends after this reply." % (index, total))
    elif lesson.get("task_new_required"):
        # §70: код поймал ПОВТОР уже сданного задания и попросил ещё раз.
        line = ("Task %d of %d must be a DIFFERENT task: the one you just gave"
                " is already done this lesson. Change the object or the question,"
                " keep the lesson topic, one short line, then wait." % (index, total))
    else:
        line = ("You are on task %d of %d: give it now, or wait for the"
                " student's answer if you already gave it." % (index, total))
    # §70: что ученик уже сделал в этом уроке. Без этой строки модель давала
    # одно и то же задание три раза подряд (живой урок city/3.3, 10.11.2026).
    used = ""
    asked = str(lesson.get("asked_tasks") or "").strip()
    # §86: в уроке с готовой сценой список «уже сделано» не нужен и ВРЕДЕН.
    # Живой урок city/4.1: засчитывается ОТВЕТ ученика, и в промпт уходило
    # «Already done: the blue house is bigger than the yellow house» — модель
    # прочитала это как задание и попросила сказать ту же фразу ещё раз.
    # Где мы стоим, теперь говорит сам блок сцены (маркер ASK THIS NOW).
    if lesson.get("ask"):
        asked = ""
    if asked and phase != "done" and not lesson.get("lesson_closing"):
        used = ("\nAlready done in this lesson: %s. Do NOT ask for these again —"
                " the student has done them: give a DIFFERENT task on the same"
                " topic (another object, another situation or another question)."
                % asked)
    # §77: в chat-уроке правила другие — модель не просит повтор, а хвалит и
    # даёт следующее задание. Тип урока приходит в payload ("type").
    chat_lesson = str(lesson.get("type") or "").strip().lower() == "chat"
    cycle_rules = CHAT_TASK_RULES if chat_lesson else TASK_RULES
    rules = "" if (phase in ("done", "fix", "drill") or lesson.get("lesson_closing")
                   or last) else cycle_rules
    return TASK_CYCLE_TEMPLATE.format(total=total, line=line + used, rules=rules)


def strip_trailing_question(text):
    """Отрезать хвостовой вопрос: модель дописывает его после похвалы.

    Ищем ПЕРВЫЙ «?»; если его нет — текст не меняем. Иначе режем по
    последнему «.» или «!» ПЕРЕД ним (конец похвалы/правки), а если такого
    знака нет — прямо по «?». Нужно для конца урока (§39): после ВЕРНОГО
    ответа бот не должен задавать новый вопрос.
    """
    if not text:
        return text
    q = text.find("?")
    if q < 0:
        return text
    cut = -1
    for ch in (".", "!"):
        pos = text.rfind(ch, 0, q)
        if pos > cut:
            cut = pos
    end = cut + 1 if cut >= 0 else q
    return text[:end].strip()


# ---------- дата и время (необязательно) ----------
# Джейн должна знать, какой сегодня день, — иначе она путается в «доброе
# утро / добрый вечер» и не может поговорить о планах. ВАЖНО: при now=None
# блок НЕ добавляется — вывод build_system_prompt не меняется
# (см. tests/smoke_test.test_prompt_unchanged).
NOW_BLOCK_TEMPLATE = """
\n\U0001F552 RIGHT NOW: {text}
Use this only when it matters (greetings, small talk about the day, plans).
Never invent another date or time. Do not state exact minutes unless the
student asks; «today», «this evening» is usually enough.
"""


def _now_block(now=None):
    """Блок «сейчас такое-то время». Пусто, если время не передано."""
    if now is None:
        return ""
    try:
        text = now.strftime("%A, %d %B %Y, %H:%M")
    except Exception:
        return ""
    return NOW_BLOCK_TEMPLATE.format(text=text)


# ---------- разнообразие беседы (необязательно) ----------
# Жалоба ученика: Джейн при каждом знакомстве спрашивает одно и то же
# («что ты ел на завтрак»). Блок прямо запрещает заезженный small talk и
# подсказывает темы. При variety=False блок не добавляется — база промпта
# остаётся прежней (см. tests/smoke_test).
VARIETY_BLOCK_TEMPLATE = """
\n\U0001F501 MAKE THE CONVERSATION FRESH:
- Never ask a question you have already asked in this dialogue.
- Do NOT use the default textbook small talk: breakfast, food you ate,
  "how are you", "what is the weather". Only talk about them if the STUDENT
  starts it.
- Pick a different topic each time and build on what the student just said.
- Do NOT call the student by name at all: no «Hi, {name}», no «Good job,
  {name}». The name may appear at most ONCE in the whole conversation — in the
  very first greeting. Every later reply has no name.
Topic ideas: family, friends, school, hobbies, music, films, games, books,
sport, pets, travel, dreams, favourite places, funny stories.
"""

# В УРОКЕ этот же блок КОРОЧЕ и без списка тем. Причина (§75): список
# «music, films, books» прямо звал модель уйти с темы урока, а через 2000
# знаков стояло «не уходи с темы». Замер §73: официальная Gemma спрашивала
# «what movies / what music / what books» слово в слово из этого списка.
VARIETY_LESSON_BLOCK = """
\n\U0001F501 MAKE THE CONVERSATION FRESH:
- Never ask a question you have already asked in this dialogue.
- Do NOT use the default textbook small talk: breakfast, food you ate,
  "how are you", "what is the weather".
- Build on what the student just said. Do NOT call the student by name at
  all: the name may appear at most ONCE in the whole lesson, in the first
  greeting. Every later reply has no name — the student hears the text,
  and a name in each line is tiring.
"""


def _variety_block(variety=False, lesson_mode=False):
    """Блок против повторов. Пусто, если не запрошен.

    lesson_mode=True — короткая версия без списка свободных тем: в уроке
    список тем прямо звал модель уйти с темы (§73, §75).
    """
    if not variety:
        return ""
    return VARIETY_LESSON_BLOCK if lesson_mode else VARIETY_BLOCK_TEMPLATE


# ---------- ответ ТОЛЬКО по-английски (необязательно) ----------
# Голос Джейн на английском звучит заметно лучше русского, поэтому в
# обучении полезно полное погружение. ВАЖНО: блок добавляется только при
# english_only=True — без него промпт прежний (см. tests/smoke_test).
ENGLISH_ONLY_BLOCK = """
\n\U0001F1FA\U0001F1F8 ALWAYS ANSWER IN ENGLISH:
Reply in English ONLY, in every message, even if the student writes in Russian.
If the student switches to Russian, answer in simple English anyway — they
need the English input. If you must clarify something, use very simple English
with a short example the student can repeat. Never explain that you are
speaking English — just speak it.
"""


def _english_only_block(english_only=False):
    """Блок «только по-английски». Пусто, если не запрошен."""
    return ENGLISH_ONLY_BLOCK if english_only else ""


# ---------- американский английский (необязательно) ----------
# Жалоба ученика 20.10.2026: Джейн учила книжным словам (greeting,
# salutation, «it is a warm greeting») и британским формам. Модель по
# умолчанию тянется к учебниковому регистру, поэтому просим прямо:
# американский английский и слова, которые люди реально говорят.
# ВАЖНО: блок добавляется только при american=True — без него промпт
# остаётся прежним байт-в-байт (правило §10, см. tests/smoke_test).
AMERICAN_ENGLISH_BLOCK = """
\n\U0001F1FA\U0001F1F8 USE AMERICAN ENGLISH (US):
Speak and spell American, never British: color, favorite, traveling, movie,
store, vacation, apartment, elevator, soccer, fall, math.
Use the words people really say today, never bookish ones (greeting,
salutation, commence, purchase): "hi", "say hello", "thanks".
Teach ONE natural word plus a short example the student could say, not a
list of synonyms.
"""


def _american_block(american=False):
    """Блок про американский английский. Пусто, если не запрошен."""
    return AMERICAN_ENGLISH_BLOCK if american else ""

# ---------- экзамен: ровно 10 вопросов (необязательно) ----------
# Проверочное занятие блока (lesson.CHECK) = экзамен. Решения ученика
# 24.10.2026 (PROJECT_STATE.md §20): ровно 10 вопросов, ответ 0/1/2,
# проходной 6 из 10. ВАЖНО: блок добавляется только при exam=True —
# без него промпт остаётся прежним байт-в-байт (правило §10, smoke_test).
EXAM_BLOCK_TEMPLATE = """
\n\U0001F3AF EXAM MODE - CHECK OF THIS BLOCK:
This is an exam, not a lesson. Ask EXACTLY {questions} questions in total,
one short question at a time, and wait for the answer before the next one.
ONE QUESTION PER REPLY: put exactly one question mark in each reply.
If you want to give options, keep them inside that single question
(for example: "Do you meet them on Saturday or on Sunday?"). Never ask
two questions in one reply and never add a follow-up question.
Ask only about what this block covered. Do not teach, do not explain, and
do not give hints or translations - even if the student asks for them.
Never say the answer or finish the student's sentence for them.
Do not correct mistakes out loud during the exam: remember them silently.
If the student is silent or answers in Russian, move on to the next question.
"""



# Счётчик вопросов. Живой прогон 25.10.2026 (logs/exam_live_run.txt) показал:
# правило «ровно 10 вопросов» модель НЕ считает — на 8-м ответе сама закрыла
# экзамен, а потом спросила ещё раз. Поэтому на каждый ход подставляем номер:
# «уже спрошено N из 10, спрашивай вопрос N+1». Без числа блок прежний.
EXAM_COUNTER_TEMPLATE = """
PROGRESS: the student has already answered {asked} of {questions} questions.
Ask question {nxt} of {questions} now - one question, nothing else. Do not
summarise, do not say goodbye and do not end the exam before question {questions}.
"""

EXAM_COUNTER_LAST = """
PROGRESS: the student has answered all {questions} questions. The exam is over:
ask NOTHING more. Give one short warm summary of the block and stop.
"""


def _exam_block(exam=False, questions=None, asked=None):
    """Блок «идёт экзамен». Пусто, если экзамена нет (обратная совместимость).

    asked — сколько вопросов уже задано (None = счётчик не подставляем,
    текст блока остаётся прежним байт-в-байт для старых проверок).
    """
    if not exam:
        return ""
    try:
        qty = max(1, int(questions))
    except (TypeError, ValueError):
        qty = 10
    text = EXAM_BLOCK_TEMPLATE.format(questions=qty)
    if asked is None:
        return text
    try:
        done = max(0, int(asked))
    except (TypeError, ValueError):
        return text
    # модель не считает сама: 0 вопросов уже задано (затравка) — спроси первый
    if done <= 0:
        return text + EXAM_COUNTER_TEMPLATE.format(asked=0, nxt=1,
                                                   questions=qty)
    if done >= qty:
        return text + EXAM_COUNTER_LAST.format(questions=qty)
    return text + EXAM_COUNTER_TEMPLATE.format(asked=done, nxt=done + 1,
                                               questions=qty)


def detect_language(text):
    """Есть кириллица → 'ru', иначе 'en'."""
    return "ru" if any(c in _RUSSIAN_CHARS for c in (text or "").lower()) else "en"


# ---------- язык ответа: выбирает САМА модель ----------
# Раньше в промпте стоял ЖЁСТКИЙ приказ языка («Answer ONLY in English» /
# «Ответь на русском…»). Из-за него язык «залипал» (одного русского вопроса
# хватало, чтобы Джейн отвечала по-русски до конца сессии, даже на английские
# реплики), а ещё Джейн вслух проговаривала саму инструкцию («ты попросил
# ответить только на русском»). Теперь политика МЯГКАЯ: Джейн зеркалит язык
# собеседника, как живой преподаватель, и НЕ объявляет, на каком языке говорит.
LANGUAGE_POLICY = (
    "Reply in the same language the student is using right now: English for English, "
    "Russian for Russian; if they mix languages, follow the language of their latest "
    "sentence. Keep it short and natural. As a teacher you may gently encourage "
    "English, but never announce, explain or lecture about which language you use."
)


# ---------- §176 (14.12.2026): модель в чате НЕ говорит по-русски ----------
# Решение ученика: «не надо чтобы в чате модель говорила на русском. Текста
# на русском если он есть — достаточно». Раньше здесь была политика «зеркаль»
# (English for English, Russian for Russian), а ниже в промпте стоял ещё блок
# ENGLISH_ONLY_BLOCK — два противоположных правила, и модель отвечала
# по-русски. Теперь при config.ENGLISH_ONLY (включён) политика ОДНА.
# Русские тексты приложения (подсказка переводчика, подсказки поля, итог
# урока, карточки правил) остаются — их пишет код, а не модель.
ENGLISH_ONLY_POLICY = (
    "ALWAYS reply in ENGLISH, in every message, even if the student writes in "
    "Russian. Never write Russian: the student needs English input. If the "
    "student wrote in Russian, answer in very simple English with one short "
    "example they can repeat. Never announce or explain which language you "
    "use — just speak English."
)


def language_instruction(lang):
    """Политика языка ответа.

    §176 (14.12.2026): при config.ENGLISH_ONLY (по умолчанию ВКЛ) — ТОЛЬКО
    английский, даже если ученик пишет по-русски. Выключатель снят — прежняя
    мягкая политика LANGUAGE_POLICY (зеркалить язык собеседника).
    Параметр lang оставлен для совместимости: политика от него не зависит.
    """
    try:
        import config
        if bool(getattr(config, "ENGLISH_ONLY", True)):
            return ENGLISH_ONLY_POLICY
    except Exception:                            # noqa: BLE001
        pass
    return LANGUAGE_POLICY




def _mistake_line(err):
    """Строка «недавней ошибки» для промпта.

    После роли-Аналитика у ошибки есть поля wrong/correct/note — показываем
    именно их («go → went»). Раньше использовался jane_response, и в промпт
    попадал ОТВЕТ САМОЙ Джейн (в т.ч. её фолбэк «Извините, я не могу
    ответить на это.») как будто это ошибка ученика — промпт засорялся.
    Старые записи (без wrong/correct) читаются как раньше — по jane_response.
    """
    if not isinstance(err, dict):
        return ""
    wrong = str(err.get("wrong") or "").strip()
    correct = str(err.get("correct") or "").strip()
    if wrong or correct:
        text = ("%s → %s" % (wrong, correct)) if (wrong and correct) else (wrong or correct)
    else:
        text = str(err.get("jane_response") or "")
    return text[:50]

# ---------- запинки в речи (ученик говорит вслух) ----------
# ЗАМЕР 25.10.2026 (фраза «the park in the park», урок city/1.1, A2, с историей):
# БЕЗ правила учитель исправлял запинку 5 раз из 10, С правилом — 0 из 10.
# Решения ученика: запинку НЕ склеивать, на всех уровнях НЕ замечать.
HESITATION_BLOCK = """
\n\u26A0\uFE0F SPEECH HESITATIONS: the student talks aloud, so they often repeat a word
or a phrase ("the park in the park", "I I think"). This is a natural hesitation,
NOT a mistake: do not correct it, do not mention it, do not explain it. Answer
the meaning of the LAST version of what they said.
"""


def _hesitation_block(flag):
    """Блок про запинки. Пусто, если выключен (промпт прежний байт-в-байт)."""
    return HESITATION_BLOCK if flag else ""


# ---------- значения и формы слов при исправлении (26.10.2026) ----------
# Живой случай: ученик написал «I go to lie down» (лечь), а память подсказала
# ему «lie — лгать» — и он решил, что исправление неверное. Ответ был верен,
# но объяснения не было. Решение ученика: правило ОБЩЕЕ для всех слов
# (lie/lay, left, bank, watch…), а не только про lie.
# ВАЖНО: блок включается флагом (как запинки) — без флага вывод
# build_system_prompt остаётся прежним байт-в-байт (tests/smoke_test).
WORD_FORMS_BLOCK = """
\n\U0001F4D6 WORD MEANINGS - BE EXACT:
Many English words have two meanings (lie = be flat / not tell the truth;
lay = put down; left, right, bank, book, watch). Before you correct a word,
make sure your meaning is the student's meaning:
- name the meaning you mean in ONE short line ("lie down = get into a flat
  position"); never swap in a word with another meaning;
- when a verb form is wrong, show the forms once (lie - lay - lain) and do
  not repeat that correction later;
- then go on: one short sentence, not a grammar lecture.
"""


def _word_forms_block(flag):
    """Блок «значения и формы слов». Пусто, если выключен (промпт прежний)."""
    return WORD_FORMS_BLOCK if flag else ""

# ---------- вопросы «по жизни»: не спрашивать бессмыслицу (26.10.2026) ----------
# Живой случай: Вербот в уроке про dentist спросил «Do you watch a movie?»
# (в кабинете стоматолога кино не смотрят), а на поправку ученика ответил
# двумя извинениями и новой выдумкой «before / after the dentist».
# Модель маленькая (4B): совсем убрать такие сбои нельзя, но блок сильно
# уменьшает их — правило простое и проверяемое на каждом вопросе.
# ВАЖНО: блок включается флагом (как запинки и значения слов) — без флага
# вывод build_system_prompt прежний байт-в-байт (tests/smoke_test).
LOGIC_BLOCK = """
\n\U0001F9E0 A QUESTION MUST MAKE SENSE - BEFORE YOU ASK:
- ONE question per reply, at the END. Never two questions in one reply.
- Ask only what the student can answer about their own life (what, how
  often, with whom, why, how they feel), built on one word from their answer
  ("I go once a month" - "Who goes with you?").
- Never invent a fact about a place or a situation and then ask about it:
  "Do you watch a movie at the dentist?" is a bad question.
- Never ask a question just to fill the pause. If nothing is worth asking,
  react to what the student said instead of asking.
- If the student already answered ("no, thanks", "yes", "not really"), that
  answer is final: do not ask it again, not in other words, not with "or
  not?". React in one short line and move one step forward.
- If the student says your question is silly: agree in one short line, then
  ask about something the student ALREADY said. Do not explain or defend.
"""


# 🔴 06.12.2026 (§142). Живой урок 3.1: модель ответила ученику
# «I am Gemma 4, a large language model. What is your full name?» — вышла из
# роли и назвала себя. В персоне стояло «You are Verbot, a helpful AI
# assistant», и маленькая модель честно досказала про себя правду.
# Правило: ученик видит ПРЕПОДАВАТЕЛЯ, а не модель. Спрашивают «кто ты» —
# отвечаем именем преподавателя и тем, что ведём урок.
IDENTITY_BLOCK = """
\n\U0001F9D1‍\U0001F3EB WHO YOU ARE: you are {teacher_name}, the student's English
teacher. You are a person in this chat, not a program.
- NEVER say you are an AI, a model, a language model, a chatbot, a machine,
  or "a large language model". Never name any model (Gemma, GPT, Llama…).
- If the student asks who you are or what you are, answer in ONE short line:
  "I am {teacher_name}, your English teacher." Then go back to the lesson.
- Never write placeholders in brackets like [your name] or [your city]:
  you either write the real words or you do not write them at all.
"""

def _identity_block(flag, teacher=None):
    """Блок «кто ты»: преподаватель, а не модель (§142). Пусто при flag=False."""
    if not flag:
        return ""
    return IDENTITY_BLOCK.replace("{teacher_name}", teacher_name(teacher))


def _logic_block(flag):
    """Блок «вопрос должен иметь смысл». Пусто, если выключен (промпт прежний)."""
    return LOGIC_BLOCK if flag else ""


def build_system_prompt(mode, profile, lang="en", level=None, student=None, context=None, plan=None, lesson=None, now=None, variety=False, english_only=False, words=None, american=False, teacher=None, exam=False, exam_questions=None, hesitation=False, exam_asked=None, word_forms=False, logic=False, free_teacher=None, identity=False):
    """Собирает system-промпт (персона + профиль ученика).

    mode:    'lesson' | 'free'
    profile: словарь из profile_store
    lang:    'ru' | 'en' — на каком языке отвечать
    student: личность из user_manager (name/gender) — необязательно;
             None → блок не добавляется (обратная совместимость)
    context: методические заметки (RAG) — необязательно;
             None/пусто → блок не добавляется (обратная совместимость)
    plan:    текст плана урока (Планировщик) — необязательно;
             None/пусто → блок не добавляется (обратная совместимость)
    lesson:  словарь идущего занятия {"title","type","topic"} — необязательно;
             None/пусто → блок не добавляется (обратная совместимость)
    now:     datetime «сейчас» — необязательно; None → блок не добавляется
    variety: True → добавить блок против повторов в беседе
    english_only: True → отвечать ТОЛЬКО по-английски (полное погружение)
    words:   слова ученика для вплетения в разговор ["ключ — key", …] —
             необязательно; None/пусто → блок не добавляется
    american: True → американский английский (слова и написание), False →
             блок не добавляется (промпт прежний байт-в-байт)
    teacher: как зовут преподавателя у ЭТОГО ученика (поле профиля
             teacher_name). None → config.TEACHER_NAME («Verbot»).
    exam:    True → занятие идёт как ЭКЗАМЕН (ровно exam_questions вопросов,
             без подсказок и разбора по ходу); False → блок НЕ добавляется
             (промпт прежний байт-в-байт, потому что аргумент в конце).
    exam_questions: сколько вопросов на экзамене (по умолчанию 10).
    exam_asked: сколько вопросов экзамена уже задано. None → счётчик не
             подставляем (блок прежний байт-в-байт для smoke_test и старых
             проверок); число → «спрашивай вопрос N+1 из 10».
    hesitation: True → блок про запинки в речи (ученик говорит вслух, повтор — не
             ошибка). False → блок НЕ добавляется (промпт прежний байт-в-байт,
             его сверяет smoke_test).
    logic:   True → блок «вопрос должен иметь смысл» (не спрашивать
             бессмыслицу, не выдумывать факты о ситуации). False → блок НЕ
             добавляется (промпт прежний байт-в-байт, его сверяет smoke_test).
    """
    language_rule = language_instruction(lang)
    # имя преподавателя — одно на весь промпт (персона + строка про ученика)
    name = teacher_name(teacher)

    grammar_mistakes = profile.get("mistakes", {}).get("grammar", [])
    vocab_mistakes = profile.get("mistakes", {}).get("vocabulary", [])

    recent_grammar = [_mistake_line(err) for err in grammar_mistakes[-5:]]
    recent_vocab = [_mistake_line(err) for err in vocab_mistakes[-5:]]

    strengths = profile.get("strengths", [])[-3:]
    strengths_text = "\n".join([f"- {s.get('jane_response', '')[:50]}" for s in strengths]) if strengths else "Not enough data yet."

    topics_passed = profile.get("topics_passed", [])
    topics_str = ", ".join(topics_passed[-5:]) if topics_passed else "None yet."

    total_lessons = profile.get("total_lessons", 0)

    if mode == "lesson":
        prompt = f"""You are {name}, a helpful AI assistant.
    {language_rule}
    {female_identity(teacher)}

    📊 STUDENT PROGRESS PROFILE:
    Topics covered: {topics_str}
    Recent grammar mistakes: {', '.join(recent_grammar) if recent_grammar else 'None'}
    Recent vocabulary issues: {', '.join(recent_vocab) if recent_vocab else 'None'}
    Strengths: {strengths_text}
    Total lessons: {total_lessons}

    Your task: help the student improve their English: keep them talking, correct gently.
    Use colorful emojis to make conversation more engaging and friendly (like in messengers): {EMOJIS}
    Do NOT use thought tags (like <|thought|>).
    """
    elif free_teacher:
        # Облачная болтовня (05.12.2026): промпт преподавателя приходит из
        # cloud_chat.FREE_PROMPT — здесь только личность и уровень ученика.
        prompt = f"""You are {name}, an English teacher.
    {language_rule}
    {female_identity(teacher)}
    The student has completed {total_lessons} lessons.
    """
        prompt = prompt.rstrip() + "\n\n" + str(free_teacher).strip() + "\n"
    else:
        prompt = f"""You are {name}, a friendly AI companion.
    {language_rule}
    {female_identity(teacher)}
    Respond naturally in simple English (never in Russian).
    The student has completed {total_lessons} lessons.
    Be supportive and helpful. Use emojis freely: {EMOJIS}
    """
    return (prompt + _level_block(profile, level)
            + _weak_topics_block(profile) + _student_block(student, teacher)
            + _goal_block(student)
            + _lesson_block(lesson) + _now_block(now)
            + _variety_block(variety, lesson_mode=(mode == "lesson"))
            + _english_only_block(english_only)
            + _american_block(american)
            + _plan_block(plan) + _knowledge_block(context)
            + _hesitation_block(hesitation)
            + _word_forms_block(word_forms)
            + _logic_block(logic)
            + _identity_block(identity, teacher)
            + _words_block(words)
            + _exam_block(exam, exam_questions, exam_asked))





# ---------- краткость ответа (04.11.2026) ----------
# Замер: реплика учителя вырастала до 60-110 токенов с эмодзи, а на этом
# железе 8 ток/с => 8-13 с ожидания. Любому ученику длинная реплика вредна.
BRIEF_BLOCK = (
    "\n\nSTYLE - this rule wins over everything else:"
    "\n- answer with ONE short sentence, 12 words at most;"
    "\n- no emojis at all;"
    "\n- simple words and short explanations, no long ones;"
    "\n- do not echo the student's answer back; react to it in your own"
    " words (quoting the word you CORRECT is fine and needed);"
    "\n- one idea per reply: no lists, no two corrections at once;"
    # §160 (12.12.2026): жалоба ученика — «бот повторяется: That is
    # correct, That is correct…». Код это тоже гарантирует
    # (chat_controller._vary_praise), здесь — просьба модели.
    "\n- never praise with the same words twice in a row: change your"
    " short praise (Nice! Right! Exactly! Good job! Well done!)."
    "\n")


def _strip_emoji_offer(text):
    """Убрать из персоны предложение про эмодзи (когда BRIEF_REPLIES).

    В персоне есть строка «Use colorful emojis ... {EMOJIS}» со списком из 16
    эмодзи. Она спорит с правилом «без эмодзи» и побеждает: замер 04.11 -
    ответы шли с 🍞👍😊 даже при явном запрете. Эмодзи стоят токенов (время!)
    и всё равно вырезаются озвучкой.
    """
    text = str(text or "")
    text = text.replace(
        "Use colorful emojis to make conversation more engaging and friendly "
        "(like in messengers): " + EMOJIS,
        "")
    text = text.replace("Use emojis freely: " + EMOJIS, "")
    text = text.replace(
        "Keep responses short (2-3 sentences).",
        "Keep responses short: one sentence.")
    return text

def finish_system_prompt(text):
    """Последний слой system-промпта: снять предложение про эмодзи + STYLE.

    Нужен и в build_prompt_parts, и в ПОВТОРНОМ запросе, когда промпт не влез
    в память модели (chat_controller: там собирается build_system_prompt
    напрямую). До §75 повтор уходил БЕЗ правила STYLE и С «используй эмодзи»:
    ответ на аварийном пути был другим по стилю, чем обычный.
    """
    text = _strip_emoji_offer(text)
    if getattr(config, "BRIEF_REPLIES", True):
        text = text + BRIEF_BLOCK
    return text


def build_prompt_parts(mode, profile, lang="en", level=None, student=None,
                       context=None, plan=None, lesson=None, now=None,
                       variety=False, english_only=False, words=None,
                       american=False, teacher=None, exam=False,
                       exam_questions=None, hesitation=False,
                       exam_asked=None, word_forms=False, logic=False,
                       check=None, free_teacher=None, identity=False):
    """Промпт ДВУМЯ частями: stable (не меняется по ходу урока) и dynamic.

    Зачем (замер 04.11.2026). llama-server кэширует префикс промпта: если
    промпт не изменился, 2800 токенов НЕ читаются заново. Но в уроке
    менялось почти всё: время с минутами (_now_block), номер задания
    (_lesson_block), методические заметки RAG (по фразе ученика) и слова.
    Кэш промахивался на КАЖДОЙ реплике: 1 из 2758 токенов, чтение промпта
    13-22 с вместо 0,5 с.

    Отсюда правило: в stable - всё постоянное, в dynamic - всё, что меняется,
    и dynamic уходит ОТДЕЛЬНЫМ сообщением перед репликой ученика. Префикс
    тогда не меняется, и ученик ждёт только генерацию.

    Возвращает {"stable": ..., "dynamic": ...}. concat(stable+dynamic) НЕ
    равен build_system_prompt по порядку блоков - это осознанно: меняющееся
    должно стоять ближе к реплике ученика.
    """
    prompt = build_system_prompt(
        mode, profile, lang=lang, level=level, student=student,
        context=None, plan=None, lesson=None, now=None, variety=variety,
        english_only=english_only, words=None, american=american,
        teacher=teacher, exam=False, hesitation=hesitation,
        word_forms=word_forms, logic=logic, free_teacher=free_teacher,
        identity=identity)
    dynamic = (_plan_block(plan) + _lesson_block(lesson) + _now_block(now)
               + _knowledge_block(context) + _words_block(words)
               + _exam_block(exam, exam_questions, exam_asked)
               + _check_block(check))
    prompt = finish_system_prompt(prompt)
    return {"stable": prompt, "dynamic": dynamic}

def build_messages(system_prompt, history, user_text, tail=""):
    """Собирает СПИСОК сообщений (OpenAI-формат) для нашего llm_client.

    Возвращает [{"role": "system", ...}, {"role": "user"/"assistant", ...}, …,
    {"role": "user", "content": user_text}]. Разметку под конкретную модель
    (<start_of_turn>… и т.п.) применяет САМ сервер llama.cpp, поэтому теги
    вручную НЕ расставляем.

    История у нас хранится строками «Student: …» / «Assistant: …» (так было и
    раньше) — здесь превращаем их в роли user/assistant. Так модель видит
    живую беседу и НЕ считает каждую реплику новой сессией.
    """
    messages = [{"role": "system", "content": system_prompt}]
    for line in (history or [])[-6:]:
        line = str(line)
        if line.startswith("Student: "):
            messages.append({"role": "user", "content": line[9:]})
        elif line.startswith("Assistant: "):
            messages.append({"role": "assistant", "content": line[11:]})
    # Меняющийся хвост (время, задание, RAG-заметки, слова) — ПОСЛЕ истории,
    # но перед репликой ученика: префикс промпта остаётся тем же, и сервер
    # переиспользует кэш вместо повторного чтения всех 2800 токенов.
    if tail and str(tail).strip():
        messages.append({"role": "system", "content": str(tail)})
    messages.append({"role": "user", "content": user_text})
    return messages


# ---------- обращение по имени: убираем из ответа (05.12.2026) ----------
# 🔴 Просьба ученика: «когда бот общается с учеником, не надо чтобы он часто
# произносил имя». Правило в промпте модель соблюдала плохо: в живом логе имя
# было в 52 репликах из 87. Поэтому, как и с именами в STT (§124), доводим в
# КОДЕ: снимаем обращения «Damil,» / «Дамиль,» из текста ответа.
#
# Что снимаем (только ОБРАЩЕНИЕ, не смысл):
#   «Hi, Damil! How are you?»   -> «Hi! How are you?»
#   «That is correct, Damil.»   -> «That is correct.»
#   «Damil, tell me…»           -> «Tell me…»   (заглавную восстановим)
# Не трогаем, если после снятия не остаётся слов или имя — часть фразы урока
# («My name is Damil» — это не обращение, а ответ по теме).
def strip_name_call(text, names=()):
    """Убрать обращение по имени из ответа учителя."""
    if not text:
        return ""
    out = str(text)
    for raw in names or ():
        name = str(raw or "").strip()
        if len(name) < 3:                 # «Ян», «Ли» — слишком легко поймать
            continue
        esc = re.escape(name)
        # 1) имя в начале: «Damil, tell me…» -> «Tell me…»
        out = re.sub(r"^\s*" + esc + r"\s*[,!.]\s*", "", out, flags=re.IGNORECASE)
        # 2) имя в конце после запятой: «That is correct, Damil.»
        out = re.sub(r",\s*" + esc + r"\s*([.!?])", r"\1", out, flags=re.IGNORECASE)
        # 3) приветствие с именем: «Hi, Damil!» / «Hello Damil,»
        out = re.sub(r"\b(hi|hello|hey|ok|okay|well)\s*,?\s*" + esc + r"\s*([,!?])",
                     r"\1\2", out, flags=re.IGNORECASE)
    # «My name is Damil» и подобное оставляем: это не обращение, а тема урока
    if not re.search(r"[A-Za-zА-Яа-я]", out):
        return str(text)                 # после чистки пусто — вернуть как было
    out = out.strip()
    if out and out[0].islower():
        out = out[0].upper() + out[1:]   # «tell me…» -> «Tell me…»
    return out


def clean_response(text):
    """Убирает служебные теги Gemma из ответа модели."""
    if not text:
        return ""
    # «Канал размышлений» Gemma: <|channel>thought ... <channel|> (или до
    # конца). Модель «думает вслух», и этот блок ученику показывать нельзя.
    text = re.sub(r"<\|channel>\s*\w*\s*.*?(<channel\|>|<end_of_turn>|$)",
                  "", text, flags=re.DOTALL)
    text = text.replace("<channel|>", "")
    text = re.sub(r'<\|thought\|>.*?(\n|$)', '', text, flags=re.DOTALL)
    text = re.sub(r'<\|.*?\|>', '', text)
    text = re.sub(r'<end_of_turn>.*$', '', text, flags=re.DOTALL)
    text = re.sub(r'<end_of_turn>', '', text)
    # Вариант тега без «of»: <end_turn>, <start_of_turn>, </s>… Модель пишет
    # и так — раньше тег «протекал» и в чат, и в озвучку.
    text = re.sub(r"</?\s*(?:start_of_turn|end_of_turn|end_turn|turn|eot|im_end|s)\s*>",
                  "", text, flags=re.IGNORECASE)
    # Markdown-разметка: в этом чате она не рендерится, поэтому «**» ученик
    # видит как звёздочки и слышит их же в озвучке — снимаем.
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text, flags=re.DOTALL)
    text = re.sub(r"__(.+?)__", r"\1", text, flags=re.DOTALL)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", text)
    text = re.sub(r"(?m)^\s*[-*•]\s+", "", text)
    # Курсив ОДНОЙ звёздочкой: модель пишет «*before* you go», и ученик
    # видел звёздочки в чате (живой скриншот 26.10.2026). В озвучке они
    # уже снимались (tts._SPEECH_ARTIFACTS_RE), а в тексте — нет.
    # Берём только пару вокруг слова: «2*3*4» не трогаем.
    text = re.sub(r"(?<![\w*])\*([^*\n]+?)\*(?![\w*])", r"\1", text)
    text = text.replace("**", "")
    text = re.sub(r'RU$', '', text).strip()
    return text.strip()


# 🔴 06.12.2026 (§142): модель вышла из роли и назвала себя.
# Живой лог урока 3.1: «I am Gemma 4, a large language model. What is your
# full name?» Правило в промпте — первый замок, это второй: такой текст не
# должен дойти до ученика, даже если модель всё равно проговорилась.
_AI_CONFESSION_RE = re.compile(
    r"(?:^|(?<=[.!?])\s)("
    r"I am (?:an? |just an? )?(?:AI|artificial intelligence|language model"
    r"|large language model|LLM|chatbot|chat bot|machine learning model)"
    r"(?:[^.!?]*)(?:[.!?]|$)"
    r"|As an AI,?[^.!?]*(?:[.!?]|$)"
    r"|I am (?:Gemma|GPT|Llama|Claude|Qwen|Mistral)[^.!?]*(?:[.!?]|$)"
    r"|I am (?:a )?(?:text|language) model[^.!?]*(?:[.!?]|$)"
    r")", re.IGNORECASE)


def strip_ai_confession(text, teacher=None):
    """Убрать из ответа «я модель / ИИ / Гемма» (§142).

    Ученик разговаривает с преподавателем, а не с программой. Если после
    чистки ничего не осталось, вызывающий код подставит готовый ответ
    (fallback), а не «я большая языковая модель».
    """
    value = str(text or "")
    if not value.strip():
        return value
    cleaned = _AI_CONFESSION_RE.sub(" ", value)
    if cleaned == value:
        return value
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


_PLACEHOLDER_RE = re.compile(r"\[\s*(?:your|my|имя|ваше|твоё|твое)[^\]]{0,24}\]",
                             re.IGNORECASE)


def strip_placeholders(text):
    """Убрать из ответа предложения с заглушками вида «[your name]» (§142).

    Живой урок 3.1: бот написал «Say, Hi, my name is [your name].» — ученик
    видит служебную скобку вместо живого примера. Предложение с дыркой
    выкидываем целиком: пример без имени лучше, чем скобка, а имя ученик
    подставит сам.
    """
    value = str(text or "")
    if "[" not in value:
        return value
    if not _PLACEHOLDER_RE.search(value):
        return value
    parts = re.split(r"(?<=[.!?])\s+", value)
    kept = [p for p in parts if not _PLACEHOLDER_RE.search(p)]
    return re.sub(r"\s{2,}", " ", " ".join(kept)).strip()


# 🔥 §157 (09.12.2026, мой прогон уроков-основ текстом).
# В basics/0.5 ученик верно ответил «She has three pets.»
# (это и есть два кота и собака), а бот сказал:
# «You said "three pets," but the story says Kate has two cats and one dog.»
# Это придирка к формулировке, а не ошибка.
# Правило в промпте — первый замок, это второй.
_NITPICK_RE = re.compile(
    r"\b(but|however)\b[,]?\s+(in\s+)?the\s+(story|text|situation)\b",
    re.IGNORECASE)


def strip_story_nitpick(text):
    """Убрать из ответа придирку «but the story says …» (§157).

    Выкидываем ТОЛЬКО само предложение-придирку: похвала и вопрос в
    других предложениях остаются, реплика не пустеет.
    """
    value = str(text or "")
    if not value or not _NITPICK_RE.search(value):
        return value
    parts = re.split(r"(?<=[.!?])\s+", value)
    kept = [p for p in parts if not _NITPICK_RE.search(p)]
    if not kept:
        return value
    out = re.sub(r"\s{2,}", " ", " ".join(kept)).strip()
    print("🧹 §157: убрал придирку к формулировке")
    return out


def fallback_response(lang):
    return FALLBACK_RU if lang == "ru" else FALLBACK_EN
