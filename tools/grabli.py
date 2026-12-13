# -*- coding: utf-8 -*-
# =========================================================
# TOOLS/GRABLI.PY - проверка уроков на старые грабли
# =========================================================
#   python tools\grabli.py            # ошибки и предупреждения
#   python tools\grabli.py --all      # + инвентарь материала
#   python tools\grabli.py 1.5 2.4    # только эти уроки
#
# Правила лежат в docs/GRABLI.md. Здесь ловится то, что видно КОДУ: дырка в
# материале, вопрос про то, чего нет, повтор фразы, забытый герой в контексте
# распознавания, сломанный порядок в блоке и откат правил §105/§106/§110.
#
# Чего этот робот НЕ умеет (и врать про это не будем):
#   * не слышит звук и не видит окно;
#   * не судит смысл ответов (для этого tools/lesson_audit.py с моделью);
#   * не ловит двусмысленный вопрос наверняка — только ПОДСКАЗЫВАЕТ, где
#     смотреть (правило 1.4).
#
# Код возврата 1 - есть ОШИБКИ. Предупреждения код не меняют.
# =========================================================

import json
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

import lesson_material
import level_spec                                    # noqa: E402
import loop_tasks                                         # noqa: E402
import progress_map                                       # noqa: E402
import stt_context                                        # noqa: E402

MAP = progress_map.ProgressMap(os.path.join(ROOT, "knowledge_base"))

ERRORS = []
WARNINGS = []

QUESTION_WORDS = frozenset(
    "who what where when why how which whose english russian".split())

# Слова вопроса, которые не ищем в материале: служебные и «вопросные».
# §146.3: служебные слова, которые в рассказе искать бессмысленно
# («What is the classroom LIKE?» — «like» есть в вопросе, но его нет в тексте).
FUNCTION_WORDS = frozenset(("like from with about into over than then very "
                            "much many also only just").split())

STOP = frozenset("""a an the is am are was were be and or but not no yes do does
did i you he she it we they me him her us them my your his its our their this
that these those there here what who where when why how which whose say says
said tell tells name names year old many much some any can could will would
shall should may might must have has had one two three four five six seven
eight nine ten first last""".split())


# Правило 1.10 (06.12.2026): вопрос урока — УЧЕНИКУ, а не викторина по
# сцене. Живой урок 3.1: бот показал сцену, где Анна говорит «My name is
# Anna», и следом спросил «What is Anna's name?» — ответ стоял строкой выше.
# Решение ученика: «я такое проходить не буду».
TASK_VERBS = frozenset("say tell ask put count spell open give show listen "
                       "read repeat".split())
THIRD_PERSON = frozenset("he she his her they them their".split())
HERE_NOW = frozenset("you your now today here".split())


# 🔴 §149 (07.12.2026). ЖАЛОБА УЧЕНИКА: «на такие вопросы, которые задаёт
# бот, часто приходится отвечать только yes. Можно переделать вопросы так,
# чтобы ученик не отвечал односложно да или нет, а это подвигало его на чуть
# более развёрнутый ответ».
#
# Вопрос, который начинается со служебного глагола (Is/Are/Do/Does/Did/Can…),
# закрывается одним словом. Такой вопрос НЕ заставляет говорить. Нужен
# открытый вопрос: What / Where / When / Who / Why / How / Which.
YN_START = ("is", "are", "was", "were", "am", "do", "does", "did", "can",
            "could", "have", "has", "had", "will", "would", "shall", "should",
            "may", "might", "must")


def is_yes_no(question):
    """Вопрос закрывается словом «да»/«нет»? (первое слово — служебный глагол)"""
    words = re.findall(r"[A-Za-z']+", str(question or "").strip())
    return bool(words) and words[0].lower() in YN_START


def yes_no_problems(questions, where="урок"):
    """Замечания по закрытым вопросам: один вопрос = одна строка."""
    out = []
    for question in (questions or ()):
        q = str(question or "").strip()
        if q and is_yes_no(q):
            out.append("%s: вопрос закрывается словом «да»/«нет» (§149): %r "
                       "- нужен открытый (What/Where/When/Who/Why/How/Which)"
                       % (where, q))
    return out


def quiz_problems(quiz, answers, story, level="A0", basics=False):
    """Замечания к БАНКУ вопросов урока-рассказа (§146.3). Пусто — годный.

    🔴 07.12.2026, живой урок 3.1: бот спросил «Is your school big or small?»,
    а в рассказе сказано «The classroom is big and light» — про размер школы
    в тексте нет ни слова. Ученик: «перепроверь банк вопросов, исправь
    нестыковки».

    Робот смысл не судит, но формальные нестыковки ловит честно:
      1) в вопросе нет «?» — приложение его не узнает;
      2) вопрос про жизнь УЧЕНИКА (you/your) — это не вопрос по содержанию;
      3) имя из вопроса не встречается в рассказе (придуманный герой);
      4) СЛОВО вопроса или АВТОРА ОТВЕТА не встречается в рассказе —
         это и есть «школа вместо класса»: слово «школа» в рассказе есть,
         а «big школа» — нет; полный ответ такую нестыковку показывает.
      5) нет готового ответа на вопрос — аудит уроков не сможет его сыграть.
    """
    import level_spec
    story_text = " ".join(str(x or "") for x in (story or ()))
    low = story_text.lower()
    tokens = set(re.findall(r"[a-z]+", low))
    names = set(w.lower() for w in re.findall(r"\b[A-Z][a-z]{2,}\b",
                                              story_text))
    cap = int(level_spec.of(level).get("max_phrase") or 6) + 2
    out = []
    pairs = dict(answers or {})
    for question in (quiz or ()):
        q = str(question or "").strip()
        if not q:
            continue
        if not q.endswith("?"):
            out.append("вопрос банка без «?»: %r" % q)
        words = [w.lower() for w in re.findall(r"[A-Za-z']+", q)]
        if is_yes_no(q):
            out.append("вопрос банка закрывается словом «да»/«нет» "
                       "(§149) — нужен открытый: %r" % q)
        # 🔴 §155 (08.12.2026, жалоба ученика): «модель заебала меня
        # спрашивать, как будто я Том или Анна». В уроке с РАССКАЗОМ вопросы
        # только про персонажей и текст — и в основах тоже. Исключение §152
        # (basics=True) отменено.
        if any(w in ("you", "your", "yours") for w in words):
            out.append("вопрос банка про жизнь УЧЕНИКА (you/your) — урок "
                       "проверяет понимание рассказа: %r" % q)
        if len(q.split()) > cap:
            out.append("вопрос банка длиннее уровня %s: %d слов (потолок %d): "
                       "%r" % (level, len(q.split()), cap, q))
        for name in re.findall(r"\b[A-Z][a-z]{2,}\b", " ".join(q.split()[1:])):
            if name.lower() in QUESTION_WORDS or name.lower() in STOP:
                continue
            if name.lower() not in low:
                out.append("имени %r нет в рассказе: %r" % (name, q))
        for word in [w for w in words if len(w) >= 4 and w not in STOP
                     and w not in FUNCTION_WORDS]:
            if not _word_in(word, tokens):
                out.append("слова %r нет в рассказе: %r" % (word, q))
        if answers is None:
            continue        # поле answers не задано — сверять нечего
        answer = ""
        for key, value in pairs.items():
            if key.strip().lower() == q.lower():
                answer = str(value or "")
                break
        if not answer:
            out.append("нет готового ответа на вопрос %r" % q)
            continue
        # 🔴 §169 (13.12.2026): апостроф рвал слово на проверку целиком
        # («o'clock» искали как «o'clo») и робот ругался на слово, которое
        # в рассказе ЕСТЬ. Части слова проверяем по отдельности.
        for word in [w.lower() for w in re.findall(r"[A-Za-z]+", answer)]:
            if len(word) < 4 or word in STOP:
                continue
            if word in ("yes", "its", "like", "from", "with"):
                continue
            if not _word_in(word, tokens):
                out.append("в ОТВЕТЕ есть слово %r, которого нет в рассказе "
                           "(нестыковка): %r -> %r" % (word, q, answer))
    return out


def _word_in(word, tokens):
    """Слово есть в рассказе (по началу: letters / letter, smiles / smile)."""
    if word in tokens:
        return True
    stem = word[:max(3, len(word) - 2)]
    return any(tok.startswith(stem) for tok in tokens)


def ask_problems(question, speakers, level="A0"):
    """Замечания к вопросу урока по правилу 1.10 (пусто — годный).

    Робот НЕ судит смысл: только формальные признаки викторины по сцене —
    имя героя, третье лицо, отсутствие обращения к ученику, длина.
    """
    import level_spec
    q = str(question or "").strip()
    words = [w.lower() for w in re.findall(r"[A-Za-z']+", q)]
    out = []
    is_task = bool(words) and words[0] in TASK_VERBS
    # «?» обязателен: приложение узнаёт вопрос только по нему
    # (reply_checks.question_of). Задание без «?» = вопрос не прозвучал.
    if not q.endswith("?"):
        out.append("вопрос без «?» (приложение такой не увидит): %r" % q)
    names = [str(n).strip().lower() for n in (speakers or ())
             if str(n).strip()]
    hit = [w for w in words if w in names]
    if hit:
        out.append("вопрос про ГЕРОЯ сцены, а не про ученика (1.10): %r - %s"
                   % (q, ", ".join(hit)))
    third = [w for w in words if w in THIRD_PERSON]
    if third:
        out.append("вопрос про третье лицо - это викторина по сцене (1.10): "
                   "%r - %s" % (q, ", ".join(third)))
    if not any(w in HERE_NOW for w in words) and not is_task:
        out.append("вопрос не обращён к ученику (нет you/your, 1.10): %r" % q)
    cap = int(level_spec.of(level).get("max_phrase") or 6) + 2
    if len(words) > cap:
        out.append("вопрос длиннее уровня %s: %d слов (потолок %d): %r"
                   % (level, len(words), cap, q))
    return out


def problem(lesson_id, text):
    ERRORS.append((str(lesson_id), text))


def warning(lesson_id, text):
    WARNINGS.append((str(lesson_id), text))


def plan_rows():
    """Все уроки плана: (локация, блок, урок)."""
    for loc_id in MAP.location_ids():
        for point in MAP.points_of(loc_id):
            for row in MAP.lessons_of(point["id"]):
                if isinstance(row, dict):
                    yield loc_id, point, row


def catalog():
    path = os.path.join(ROOT, "assets", "pictures", "pictures.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return dict((data or {}).get("pictures") or {})


def func_body(source, name):
    """Тело метода по имени: от def до следующего «    def »."""
    start = source.find("    def " + name + "(")
    if start < 0:
        return ""
    end = source.find("\n    def ", start + 10)
    return source[start:end if end > 0 else len(source)]


def words_of(text):
    return re.findall(r"[A-Za-z']+", str(text or ""))


def _seen(word, tokens):
    """Есть ли слово (или его форма) среди слов материала."""
    if word in tokens:
        return True
    stem = word[:4]
    return any(tok.startswith(stem) or word.startswith(tok[:4])
               for tok in tokens if len(tok) >= 4)


# =========================================================
# 1. Структура блока (§111, §107, §109)
# =========================================================
def check_blocks():
    pics = catalog()
    for loc_id in MAP.location_ids():
        for point in MAP.points_of(loc_id):
            pid = str(point.get("id"))
            rows = MAP.lessons_of(pid)
            types = [str((r or {}).get("type")) for r in rows]
            # 🔴 §152 (07.12.2026): блок «Основы» — тренировочный. В нём
            # только уроки-основы: без слов, фото и петли НАРОЧНО.
            if str(point.get("kind") or "") == "basics":
                continue
            if "check" in types:
                problem(pid, "в блоке остался ЭКЗАМЕН (check) - §111: его "
                             "место заняла петля")
            if not types or types[-1] != "loop":
                problem(pid, "петля НЕ последняя (последний: %s)" % (types[-1:],))
            # 04.12.2026: порядок блока — уроки -> «Слова: учу» -> фото ->
            # «Слова: помню» -> петля. Нарастающая трудность: сначала слово
            # видно, потом скрыто, и только потом петля (ворота блока).
            if types.count("loop") != 1:
                problem(pid, "петель в блоке %d - должна быть одна" % types.count("loop"))
            if types.count("photo") != 1:
                problem(pid, "фото-уроков в блоке %d - должен быть один" % types.count("photo"))
            if types.count("words") != 1:
                problem(pid, "этап «Слова: учу» (words) в блоке %d - нужен один"
                        % types.count("words"))
            if types.count("words_check") != 1:
                problem(pid, "этап «Слова: помню» (words_check) в блоке %d - нужен один"
                        % types.count("words_check"))
            if "photo" not in types or "words" not in types or "words_check" not in types:
                continue
            i_words, i_photo = types.index("words"), types.index("photo")
            i_check = types.index("words_check")
            if not (i_words < i_photo < i_check < len(types) - 1):
                problem(pid, "порядок блока: слова-учу -> фото -> слова-помню -> "
                             "петля (сейчас: %s)" % ",".join(types))
            photo = rows[i_photo]
            topic = str(point.get("block_title") or "")
            title = str(photo.get("title") or "")
            if title != "Photo: " + topic:
                problem(photo.get("id"), "название фото-урока не по теме блока "
                                         "(§109): %r вместо %r" % (title, "Photo: " + topic))
            key = str(photo.get("picture") or "")
            if not key:
                problem(photo.get("id"), "у фото-урока нет ключа картинки")
            elif key not in pics:
                problem(photo.get("id"), "ключ картинки %r нет в каталоге" % key)

# =========================================================
# 2. Материал урока (правила 1.1 - 1.3)
# =========================================================
# 🔴 §146.1 (06.12.2026, жалоба ученика): «ты опять создал диалог и вот эти
# постоянно фразы says, says, says… уже заебало». Рассказ урока-РАССКАЗА
# обязан быть ПОВЕСТВОВАНИЕМ. Диалог («Tom says: Hello!») — брак: это не
# рассказ, а сцена в кавычках, и вопросов по нему не задать.
DIALOG_MARKERS = (" says:", " asks:", " tells:", " answers:", " replied:")


def story_problems(story, dialogue_ok=False):
    """Замечания к рассказу: пусто — это рассказ, не диалог.

    🔴 §167 (13.12.2026): у урока-АУДИРОВАНИЯ рассказ — это ДИАЛОГ, и так
    и надо: ученик СЛУШАЕТ разговор, текста на экране нет. Раньше проверка
    «рассказ написан диалогом» включалась у любого урока с банком вопросов,
    и три аудирования нельзя было снабдить вопросами по деталям.
    dialogue_ok=True — урок типа listening: диалог в рассказе разрешён.
    """
    out = []
    if dialogue_ok:
        return out
    for line in (story or ()):
        text = str(line or "").strip()
        low = " " + text.lower()
        hit = [m.strip() for m in DIALOG_MARKERS if m in low]
        if hit:
            out.append("рассказ написан ДИАЛОГОМ (%s): %r - нужен рассказ от "
                       "третьего лица" % (", ".join(hit), text[:60]))
    says = sum(1 for line in (story or ())
               if " says " in (" " + str(line or "").lower()))
    if says > 2:
        out.append("в рассказе %d раз повторяется «says» - переписать "
                   "повествованием" % says)
    return out


# 🔴 §154 (08.12.2026, жалоба ученика): «Почему везде только Том и Анна?
# Почему бы для разнообразия не использовать другие имена?» Оказалось: 46
# уроков из 49 — про Тома и Анну. Ученик прав: одно и то же имя в каждом
# уроке примелькается за неделю.
NAME_LIMIT = 0.5          # доля уроков, где имя ещё допустимо


def lesson_names(text):
    """Имена из текста урока (с заглавной буквы, не служебные слова)."""
    out = set()
    for word in re.findall(r"\b[A-Z][a-z]{2,}\b", str(text or "")):
        if word.lower() in STOP or word.lower() in QUESTION_WORDS:
            continue
        out.add(word)
    return out


def name_variety():
    """Проверить, что имена в материале РАЗНЫЕ: одно имя — не везде."""
    usage = {}
    lessons = 0
    for lid, mat in lesson_material.load().items():
        parts = [str(x.get("en") or "") for x in (mat.get("scene") or ())]
        parts += [str(x.get("who") or "") for x in (mat.get("scene") or ())]
        parts += [str(x) for x in (mat.get("story") or ())]
        parts += [str(x) for x in (mat.get("quiz") or ())]
        parts += [str(v) for v in (mat.get("answers") or {}).values()]
        names = lesson_names(" ".join(parts))
        if not names:
            continue
        lessons += 1
        for name in names:
            usage[name] = usage.get(name, 0) + 1
    if not lessons:
        return []
    limit = max(3, int(lessons * NAME_LIMIT))
    hot = [(name, count) for name, count in usage.items() if count > limit]
    out = []
    for name, count in sorted(hot, key=lambda kv: -kv[1]):
        out.append("имя %r в %d уроках из %d (потолок %d) - нужны другие имена "
                   "(§154)" % (name, count, lessons, limit))
    return out


# 🔴 §156 (09.12.2026, живой лог basics/0.1): вопрос «How old is Lily?»
# отвечен «She is ten years old», а в рассказе возраст назван ТОЛЬКО у Бена.
# Сверка слов такое не ловит: все слова в тексте есть, а ФАКТА нет.
AGE_Q = re.compile(r"\bhow old is\b", re.I)


def fact_problems(quiz, answers, story):
    """Вопросы, на которые в рассказе НЕТ ответа (возраст и подобное)."""
    text = " ".join(str(x or "") for x in (story or ()))
    low = text.lower()
    out = []
    for question in (quiz or ()):
        q = str(question or "").strip()
        if not q:
            continue
        if AGE_Q.search(q):
            # «How old is <Имя>?» — в рассказе должно быть «<Имя> ... years old»
            name = ""
            words = re.findall(r"[A-Za-z']+", q)
            for word in words[3:]:
                if word[:1].isupper():
                    name = word
                    break
            if not name:
                continue
            for sentence in re.split(r"(?<=[.!?])\s+", text):
                if name.lower() in sentence.lower() and "years old" in sentence.lower():
                    break
            else:
                out.append("вопрос про возраст %r, а в рассказе его нет: %r "
                           "(§156)" % (name, q))
    return out


def check_material():
    for loc_id, point, row in plan_rows():
        lid = str(row.get("id"))
        kind = str(row.get("type"))
        mat = lesson_material.get(lid)
        if kind == "listening":
            if not mat:
                problem(lid, "урок-аудирование БЕЗ МАТЕРИАЛА: ни рассказа, ни "
                             "вопросов (Б1-39) - ученику нечего слушать")
                continue
            story = mat.get("story") or []
            if not story:
                problem(lid, "обещает рассказ, а рассказа нет (название: %r)"
                        % row.get("title"))
            elif len(story) < 3:
                problem(lid, "рассказ короче 3 строк - пересказывать нечего "
                             "(строк: %d)" % len(story))
            if (mat.get("quiz")):
                for one in story_problems(story, dialogue_ok=True):
                    problem(lid, one)
            if not lesson_material.tasks_count(lid):
                problem(lid, "в уроке НОЛЬ заданий - закрыть его нечем")
        if kind == "photo" and not mat:
            continue
        if kind in ("speaking", "chat") and mat:
            # §152: у урока-основы вместо сцены РАССКАЗ и банк вопросов.
            if mat.get("quiz") and mat.get("story"):
                continue
            if not (mat.get("scene") or mat.get("phrases")):
                problem(lid, "материал есть, но в нём ни сцены, ни фраз - "
                             "урок поведёт модель")


# Уровни по возрастанию (правило 1.6). Материал ВЫШЕ уровня карты — брак.
LEVELS = ("A0", "A1", "A2", "B1", "B2", "C1", "C2")


def level_rank(value):
    """Номер уровня в лестнице A0…C2. Не разобрали — None."""
    text = str(value or "").strip().upper()
    return LEVELS.index(text) if text in LEVELS else None


def _loop_material_levels():
    """{уровень: [файлы]} — материал петли, разложенный по уровням.

    Отдельная функция, чтобы тест подменял её без файлов на диске.
    """
    out = {}
    for kind in ("tasks", "loop"):
        for level, path in loop_tasks.level_files(kind):
            out.setdefault(level, []).append(os.path.basename(path))
    return out

def check_loop_level():
    """Правило 1.6: петля карты уровня X берёт материал НЕ ВЫШЕ X.

    Материал выше уровня петле теперь просто не отдаётся (loop_tasks.fits),
    поэтому проверяем ДЫРКУ: карта с петлёй, у которой нет ни одного файла
    своего уровня или проще. Тогда петля попросит то, чего ученик не проходил.
    """
    material = _loop_material_levels()
    if not material:
        return
    for loc_id in MAP.location_ids():
        point_ids = [str(p.get("id")) for p in MAP.points_of(loc_id)]
        loops = [row for pid in point_ids for row in MAP.lessons_of(pid)
                 if str((row or {}).get("type")) == "loop"]
        if not loops:
            continue                     # петли нет — правило не про него
        loc_level = str((MAP.get_location(loc_id) or {}).get("level")
                        or "").strip().upper()
        rank = level_rank(loc_level)
        if rank is None:
            continue
        usable = []
        for level, files in sorted(material.items()):
            other = level_rank(level)
            if other is not None and other <= rank:
                usable.append(level)
        if usable:
            continue
        problem("%s/петля" % loc_id,
                "петля карты %s без материала НЕ ВЫШЕ уровня: есть только %s "
                "- ученик этого ещё не проходил (правило 1.6)"
                % (loc_level, ", ".join(sorted(material))))

# =========================================================
# 2b. Слов в блоке хватает? (решение ученика 04.12.2026)
# =========================================================
def check_words():
    """Хватает ли в блоке НОВЫХ слов до цели уровня.

    У каждой локации в плане есть `per_block` — сколько новых слов должен
    дать блок (это доля словарного запаса уровня, см. LEVEL_WORDS в
    tools/build_curriculum.py). Считаем РАЗНЫЕ слова из материала уроков
    блока (поле `words`) и сравниваем.

    Пустой блок без материала НЕ ошибка этого правила: дырка в материале
    видна в инвентаре (--all). Здесь ловим другое — блок УЖЕ написан, а слов
    в нём меньше цели: ученик не наберёт запас к концу карты.
    """
    short = []
    ready = 0
    for loc_id in MAP.location_ids():
        need = int((MAP.get_location(loc_id) or {}).get("per_block") or 0)
        if need <= 0:
            continue
        for point in MAP.points_of(loc_id):
            pid = str(point.get("id"))
            rows = MAP.lessons_of(pid)
            words = set()
            filled = False
            for row in rows:
                lid = str((row or {}).get("id") or "")
                mat = lesson_material.get(lid)
                if not mat:
                    continue
                filled = True
                for word in (mat.get("words") or ()):
                    text = str(word or "").strip().lower()
                    if text:
                        words.add(text)
            if not filled:
                continue                     # блока нет вовсе — не про это правило
            ready += 1
            if len(words) < need:
                short.append((pid, len(words), need))
    if short:
        worst = short[:5]
        warning("слов/блоки",
                "в %d блок(ах) слов меньше цели уровня: %s (правило 1.8)"
                % (len(short),
                   "; ".join("%s: %d из %d" % row for row in worst)))
    print("\n[слова] блоков с материалом: %d, из них хватает слов: %d"
          % (ready, ready - len(short)))

# =========================================================
# 3. Вопросы по сцене (правила 1.3, 1.4)
# =========================================================
# §149: какие уроки ещё держат закрытые вопросы («Is your city big?»)
CLOSED_QUESTIONS = []

def check_questions():
    seen_questions = {}
    for loc_id, point, row in plan_rows():
        lid = str(row.get("id"))
        mat = lesson_material.get(lid)
        if not mat:
            continue
        scene = mat.get("scene") or []
        # Имена берём и из реплик (en), и из подписей (who): «Is Tom fine?»
        # верен, даже если в тексте реплики Тома нет - он есть в сцене.
        body = " ".join([str(x.get("en") or "") for x in scene]
                        + [str(x.get("who") or "") for x in scene]
                        + [str(x or "") for x in (mat.get("story") or [])])
        low = body.lower()
        # слова материала: реплики + подписи + рассказ + список слов урока
        corpus = " ".join([body] + [str(w or "") for w in (mat.get("words") or [])])
        low_tokens = set(re.findall(r"[a-z]+", corpus.lower()))
        level = str((MAP.get_location(loc_id) or {}).get("level") or "A0")
        speakers = []
        for line in scene:
            who = str(line.get("who") or "").strip()
            if who and who not in speakers:
                speakers.append(who)
        # 🔴 §146.3 (07.12.2026): урок-РАССКАЗ. Вопросы у него — по
        # СОДЕРЖАНИЮ рассказа, и правило 1.10 («спрашивай ученика»)
        # к ним не подходит: там герои и третье лицо — так и надо.
        # Вместо него свой страж: вопрос и ответ только из текста.
        if mat.get("quiz"):
            for why in quiz_problems(mat.get("quiz"),
                                     mat.get("answers"),
                                     mat.get("story"), level,
                                     basics=bool(mat.get("kind") == "basics")):
                problem(lid, why)
            continue
        # 🔴 §149 (07.12.2026): закрытые вопросы («Is your city big?»)
        # закрываются словом «да». Старые уроки пока ПРЕДУПРЕЖДЕНИЕ:
        # переписать 73 вопроса сразу — отдельная работа, но видеть их
        # надо. Новый материал пишем только открытыми.
        closed = [str(q) for q in (mat.get("ask") or ())
                  if str(q).strip() and is_yes_no(q)]
        if closed:
            CLOSED_QUESTIONS.append((lid, closed))
        for question in mat.get("ask") or ():
            q = str(question or "").strip()
            if not q:
                continue
            # Первое слово вопроса - служебное (Does/Is/Was/What):
            # имя ищем ТОЛЬКО со второго слова.
            tail = " ".join(q.split()[1:])
            # 06.12.2026: «Hello! Are you a student?» — «Are» после «!»
            # попадает в шаблон имени. Имя — только слово, которого нет среди
            # служебных (STOP) и «вопросных».
            names = [w for w in re.findall(r"\b[A-Z][a-z]{2,}\b", tail)
                     if w.lower() not in QUESTION_WORDS
                     and w.lower() not in STOP]
            missing = [n for n in names if n.lower() not in low]
            if missing:
                problem(lid, "вопрос про то, чего нет в материале (§91.7): "
                             "%r - нет: %s" % (q, ", ".join(missing)))
            content = [w for w in re.findall(r"[a-z]+", q.lower())
                       if len(w) >= 4 and w not in STOP]
            # Грубая, но честная сверка: слово вопроса ищем по началу
            # (letters / letter, spells / spell) - иначе робот ругался бы на
            # любую форму и его перестали бы читать.
            # 06.12.2026: проверку «слова вопроса есть в материале» для
            # ЛИЧНЫХ вопросов убрал. Правило 1.10 требует спрашивать ученика
            # («Is your phone better than your old phone?»), а слов его жизни
            # в материале урока не будет никогда. Слова о СЦЕНЕ по-прежнему
            # ловит проверка имён выше.
            # Б1-40: смысл робот не судит, поэтому здесь ПРЕДУПРЕЖДЕНИЕ:
            # при двух говорящих «Who …?» слишком легко получает два верных
            # ответа (в сцене 2.2 и Том, и Анна пишут имя по буквам, а вопрос
            # был «Who spells the name?»). Проверить глазами - одно действие.
            first = seen_questions.get(q.lower())
            if first and first != lid:
                problem(lid, "этот вопрос уже есть в уроке %s (один вопрос — "
                             "одна ситуация): %r" % (first, q))
            seen_questions.setdefault(q.lower(), lid)
            for why in ask_problems(q, speakers, level):
                problem(lid, why)
            if q.lower().startswith("who ") and len(speakers) >= 2:
                warning(lid, "«Who ...?» при двух говорящих (%s) - проверь, "
                             "один ли верный ответ (Б1-40): %r"
                        % (", ".join(speakers), q))


def report_closed_questions():
    """Одно предупреждение на весь проект: где ещё закрытые вопросы (§149).

    Раньше писали предупреждение на КАЖДЫЙ урок — их 32, и сводка тонула.
    """
    if not CLOSED_QUESTIONS:
        return
    total = sum(len(items) for _, items in CLOSED_QUESTIONS)
    where = ", ".join("%s (%d)" % (lid, len(items))
                      for lid, items in CLOSED_QUESTIONS[:4])
    if len(CLOSED_QUESTIONS) > 4:
        where += " и ещё %d уроков" % (len(CLOSED_QUESTIONS) - 4)
    # 🔴 §149.1 (07.12.2026): все 117 вопросов переписаны на открытые —
    # теперь закрытый вопрос это ОШИБКА: в материал он не пройдёт.
    problem("вопросы", "%d вопрос(ов) в %d уроках закрываются словом "
                         "«да»/«нет» (§149) - нужен открытый вопрос: %s"
            % (total, len(CLOSED_QUESTIONS), where))



# =========================================================
# 4. Фразы урока (правило 1.5)
# =========================================================
GLOBAL_PHRASES = {}


def check_phrases():
    for loc_id, point, row in plan_rows():
        lid = str(row.get("id"))
        mat = lesson_material.get(lid)
        if not mat:
            continue
        level = str((MAP.get_location(loc_id) or {}).get("level") or "A0")
        seen = {}
        # Правило 1.6 (уровень): длина фразы сверяется с лестницей уровней.
        # 06.12.2026 выяснилось, что level_spec.check_phrases() написана, но
        # НИ ОДНОЙ проверкой не вызывалась: у Пустыни (потолок A0 — 6 слов)
        # висели фразы на 7-8 слов. Теперь вызов есть.
        for why in level_spec.check_phrases(level, mat.get("phrases") or ()):
            problem(lid, why)
        for phrase in mat.get("phrases") or ():
            en = str(phrase.get("en") or "").strip()
            ru = str(phrase.get("ru") or "").strip()
            if not en:
                continue
            key = en.lower().strip(" .!?")
            if key in seen:
                problem(lid, "фраза повторяется - счёт добирается повтором "
                             "(Б1-11): %r" % en)
            seen[key] = True
            # 06.12.2026: одна и та же английская фраза в ДВУХ уроках —
            # ученик учит одно и то же дважды («My name is Tom.» в 2.1 и 3.1).
            # §152: в уроке-основе фраза НАРОЧНО повторяет фразу обычного
            # урока (это та же конструкция) — предупреждение не нужно.
            first = None if mat.get("kind") == "basics" else GLOBAL_PHRASES.get(key)
            if first and first != lid:
                warning(lid, "фраза уже есть в уроке %s (один смысл - один "
                             "урок): %r" % (first, en))
            if mat.get("kind") != "basics":
                GLOBAL_PHRASES.setdefault(key, lid)
            if en.lower() == ru.lower():
                warning(lid, "фраза-эталон = русский текст: %r" % en)
            if not str(phrase.get("rule") or "").strip():
                warning(lid, "у фразы нет правила (петле нечего взять): %r" % en)


# =========================================================
# 5. Герои урока в контексте распознавания (правило 3.2)
# =========================================================
def check_stt_names():
    for loc_id, point, row in plan_rows():
        lid = str(row.get("id"))
        mat = lesson_material.get(lid)
        if not mat:
            continue
        try:
            names, _words = stt_context.collect(mat)
        except Exception as exc:
            problem(lid, "контекст STT не собрался: %s" % exc)
            continue
        have = set(str(n).lower() for n in names)
        for line in mat.get("scene") or ():
            who = str(line.get("who") or "").strip()
            if who and who.lower() not in have:
                problem(lid, "герой сцены %r не попал в контекст STT (§100) - "
                             "Whisper запишет его как услышал" % who)


# =========================================================
# 6. Охрана правил, которые уже стоят в коде (§105, §106, §110)
# =========================================================
def check_code_guards():
    path = os.path.join(ROOT, "ui", "app.py")
    try:
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
    except OSError as exc:
        problem("ui/app.py", "не прочитался: %s" % exc)
        return

    if "self._speech_q = queue.Queue()" not in src:
        problem("ui/app.py", "пропала ОЧЕРЕДЬ реплик (§105) - похвала за "
                             "прошлое снова обгонит новое задание")
    body = func_body(src, "_say_after_current")
    if not body:
        problem("ui/app.py", "нет метода _say_after_current (§105)")
    elif "sleep" in body or "while " in body:
        problem("ui/app.py", "в _say_after_current снова ОЖИДАНИЕ - вернётся "
                             "баг §105 (новое задание раньше похвалы)")

    off = func_body(src, "_translation_off")
    if not off:
        problem("ui/app.py", "нет метода _translation_off (§106)")
    elif "listening" not in off and "story" not in off:
        problem("ui/app.py", "_translation_off больше не смотрит на ТИП урока "
                             "и на рассказ (§106) - правило привязано к номеру")

    writes = src.count("self._note_mistakes(")
    if writes != 1:
        problem("ui/app.py", "в сессию пишут %d мест вместо одного (§110) - "
                             "правки снова могут не попасть в итог" % writes)


# =========================================================
# 6b. Уровень ученика НЕ вшит в код (правило 05.12.2026)
# =========================================================
# Решение ученика: приложение делается для учеников РАЗНОГО уровня, поэтому
# жёсткий «A2» в промптах — брак: ученик A1 получит слишком сложную речь,
# ученик B2 — слишком простую. Уровень обязан приходить из ПРОФИЛЯ.
# Здесь ищем именно вшитый уровень, а не данные: файлы data/*.json — это
# материал по уровням, к ним претензий нет.
CODE_FILES_LEVEL = ("prompt_builder.py", "cloud_chat.py", "lesson.py",
                    "roles/analyst.py", "controllers/chat_controller.py")
LEVEL_IN_TEXT = re.compile(r"\b(A1|A2|B1|B2|C1|C2)\b")


def _skip_regions(lines):
    """Номера строк, которые НЕ считаются промптом: комментарии, докстринги
    и таблица уровней CEFR_GUIDANCE (она и есть лестница уровней)."""
    skip = set()
    in_doc = None
    in_cefr = False
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if in_cefr:
            skip.add(number)
            if stripped.startswith("}"):
                in_cefr = False
            continue
        if stripped.startswith("CEFR_GUIDANCE"):
            in_cefr = True
            skip.add(number)
            continue
        if in_doc:
            skip.add(number)
            if in_doc in stripped:
                in_doc = None
            continue
        if stripped.startswith("#"):
            skip.add(number)
            continue
        for quote in ('"""', "'''"):
            if stripped.count(quote) == 1:
                in_doc = quote
                skip.add(number)
                break
    return skip


def check_no_hard_level():
    """Нет ли «A2» прямо в тексте промпта (уровень — только из профиля)."""
    for rel in CODE_FILES_LEVEL:
        path = os.path.join(ROOT, *rel.split("/"))
        try:
            with open(path, encoding="utf-8") as fh:
                lines = fh.read().splitlines()
        except OSError:
            continue
        skip = _skip_regions(lines)
        for number, line in enumerate(lines, 1):
            if number in skip:
                continue
            match = LEVEL_IN_TEXT.search(line)
            if not match:
                continue
            # строка ДОЛЖНА собирать уровень подстановкой или брать из профиля
            if "{level}" in line or "level" in line.lower():
                continue
            warning(rel, "%d: уровень %s вшит в текст промпта - ученик другого"
                         " уровня получит не то (правило 05.12.2026)"
                    % (number, match.group(1)))


# =========================================================
# 7. Инвентарь материала (--all): что ещё не написано
# =========================================================
def inventory():
    total = 0
    covered = 0
    by_loc = {}
    for loc_id, point, row in plan_rows():
        total += 1
        lid = str(row.get("id"))
        if lesson_material.get(lid):
            covered += 1
            by_loc[loc_id] = by_loc.get(loc_id, 0) + 1
    print("\n[инвентарь] материал есть у %d из %d уроков (%.0f %%)"
          % (covered, total, 100.0 * covered / max(1, total)))
    for loc_id in MAP.location_ids():
        title = str((MAP.get_location(loc_id) or {}).get("title") or loc_id)
        print("   %-22s %2d" % (title, by_loc.get(loc_id, 0)))


def main(argv):
    only = [a for a in argv[1:] if not a.startswith("-")]
    show_all = "--all" in argv

    check_blocks()
    check_material()
    for why in name_variety():
        warning("имена", why)
    check_words()
    check_loop_level()
    check_questions()
    report_closed_questions()
    check_phrases()
    check_stt_names()
    check_code_guards()
    check_no_hard_level()

    if only:
        wanted = set(only)
        ERRORS[:] = [e for e in ERRORS if e[0] in wanted]
        WARNINGS[:] = [w for w in WARNINGS if w[0] in wanted]

    print("=" * 62)
    print("ГРАБЛИ: проверка уроков (правила в docs/GRABLI.md)")
    print("=" * 62)

    if show_all:
        inventory()

    print("\n[ошибки] %d" % len(ERRORS))
    for lesson_id, text in ERRORS:
        print("   %-14s %s" % (lesson_id, text))

    print("\n[предупреждения] %d" % len(WARNINGS))
    for lesson_id, text in WARNINGS:
        print("   %-14s %s" % (lesson_id, text))

    print("\n" + "=" * 62)
    if ERRORS:
        print("ЕСТЬ ОШИБКИ: %d. Их надо починить до выпуска урока."
              % len(ERRORS))
        return 1
    print("Ошибок нет. Предупреждений: %d (это не приговор, а «посмотри»)."
          % len(WARNINGS))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
