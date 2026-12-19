"""Материал урока: мини-сцена, вопросы по ней, фразы (17.11.2026).

Зачем: в живом уроке city/4.1 (16.11.2026) модель НЕ знала, о чём говорить —
в промпт уходило только название блока («Comparing Things»), и она выдумывала
вопросы («какое самое большое здание рядом»). Теперь материал лежит в
data/lessons_<уровень>.json (a0, a1, a2 …): короткая сцена (4-6
реплик), 2-3 вопроса ТОЛЬКО по сцене и фразы, которые ученик должен уметь
сказать сам. С 24.11.2026 читаются ВСЕ такие файлы, а не только a2.

Тексты пишет человек, модель их НЕ сочиняет (решение 67). Урока нет в файле —
поведение прежнее, байт-в-байт (smoke_test).

Фразы идут в формате data/tasks_a2.json (ru / en / rule / why), поэтому
их читает translate_task — приложение само сверяет ответ с эталоном.
"""

import config as _config
import json
import os
import random

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
# Первый файл материала — для обратной совместимости (и для проб в logs/).
LESSONS_PATH = os.path.join(DATA_DIR, "lessons_a2.json")

_cache = {"stamp": None, "lessons": {}}
# §146 (06.12.2026): вопросы, выбранные из БАНКА (quiz) на ЭТОТ запуск урока.
# {id урока: [вопрос, ...]}. Пусто — урок идёт на всём банке.
_runs = {}


def new_run(lesson_id):
    """Новый запуск урока: из БАНКА случайно выбираем N вопросов (§146).

    Банк вопросов лежит в файле урока (поле quiz), N — config.LESSON_QUIZ_COUNT.
    Банк короче N — берём весь. Нет банка — ничего не делаем (прежнее
    поведение: вопросы из поля ask, все и по порядку).
    """
    lid = str(lesson_id or "")
    material = load().get(lid) or {}
    bank = [str(q).strip() for q in (material.get("quiz") or ())
            if str(q).strip()]
    if not bank:
        _runs.pop(lid, None)
        return []
    if material.get("listen_steps"):
        # §184 (17.12.2026): «слушаем по фразе» — вопросы идут ПО ПОРЯДКУ
        # рассказа и ВСЕ: пропустишь один — фраза не прозвучит.
        _runs[lid] = list(bank)
        return list(bank)
    try:
        count = int(getattr(_config, "LESSON_QUIZ_COUNT", 0) or 0)
    except (TypeError, ValueError):
        count = 0
    picked = random.sample(bank, count) if 0 < count < len(bank) else list(bank)
    _runs[lid] = picked
    return list(picked)


def clear_runs():
    """Забыть выбор вопросов (тесты)."""
    _runs.clear()


def material_files():
    """Все файлы материала по порядку: data/lessons_<уровень>.json.

    РЕШЕНИЕ 24.11.2026: материал больше НЕ лежит в одном файле. Раньше путь
    был жёстко `lessons_a2.json`, и уроки Пустыни (A0) пришлось бы писать в
    файл с именем «a2» — файл врал бы о своём содержимом. Теперь читаются
    ВСЕ `data/lessons_*.json` по алфавиту (a0, a1, a2 …); если id встретился
    дважды, побеждает файл, прочитанный позже.
    """
    try:
        names = sorted(n for n in os.listdir(DATA_DIR)
                       if n.startswith("lessons_") and n.endswith(".json"))
    except OSError:
        return []
    return [os.path.join(DATA_DIR, n) for n in names]


def _parse_file(path):
    """Материал одного файла: {id урока: разобранный материал}.

    Битый файл не роняет остальные: печатаем предупреждение и идём дальше.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        print("\u26a0\ufe0f Материал уроков не прочитался (%s): %s"
              % (os.path.basename(path), exc))
        return {}
    raw = data.get("lessons") if isinstance(data, dict) else {}
    out = {}
    for lesson_id, item in (raw or {}).items():
        if not isinstance(item, dict):
            continue
        scene = []
        for line in (item.get("scene") or ()):
            if not isinstance(line, dict):
                continue
            en = str(line.get("en") or "").strip()
            if en:
                scene.append({"who": str(line.get("who") or "").strip(),
                              "en": en})
        ask = [str(q).strip() for q in (item.get("ask") or ()) if str(q).strip()]
        # §146 (06.12.2026): БАНК вопросов по РАССКАЗУ. Из него каждый
        # запуск урока берёт N случайных (см. new_run).
        quiz = [str(q).strip() for q in (item.get("quiz") or ())
                if str(q).strip()]
        phrases = []
        for row in (item.get("phrases") or ()):
            if not isinstance(row, dict):
                continue
            ru = str(row.get("ru") or "").strip()
            en = str(row.get("en") or "").strip()
            if ru and en:
                phrases.append({"ru": ru, "en": en,
                                "rule": str(row.get("rule") or "").strip().lower(),
                                "why": str(row.get("why") or "").strip()})
        # §97.2 (30.11.2026): урок-аудирование (тип listening). Материал даёт
        # ГОТОВЫЙ текст рассказа: живой урок 1.5 обещал историю «про встречу
        # у двери», а модель вместо рассказа начала допрашивать ученика про
        # завтрак и работу. Идея одна, а вышло другое — нестыковка.
        story = []
        for line in (item.get("story") or ()):
            if isinstance(line, dict):
                text = str(line.get("en") or "").strip()
            else:
                text = str(line or "").strip()
            if text:
                story.append(text)
        if not scene and not ask and not story and not quiz:
            continue        # ни сцены, ни вопросов, ни рассказа — как раньше
        out[str(lesson_id)] = {
            # §152 (07.12.2026): вид урока. "basics" — урок-ОСНОВА: вопросы
            # разрешают you/your, потому что отрабатывается конструкция.
            "kind": str(item.get("kind") or "").strip().lower(),
            "topic": str(item.get("topic") or "").strip(),
            "title": str(item.get("title") or "").strip(),
            "words": [str(w).strip() for w in (item.get("words") or ())
                      if str(w).strip()],
            "scene": scene,
            "ask": ask,
            "quiz": quiz,
            # §146: готовые ответы на вопросы банка (для аудита уроков)
            "answers": {str(k).strip(): str(v).strip()
                        for k, v in (item.get("answers") or {}).items()},
            "phrases": phrases,
            "story": story,
            # §167 (13.12.2026): аудирование — пересказ ИДЁТ ПЕРВЫМ, вопросы
            # после него. Без этого поля поля не хватало: материал проходил
            # через разбор, а retell терялся, и урок вёл себя как рассказ.
            "retell": bool(item.get("retell")),
            # §184 (17.12.2026): аудирование «слушаем по фразе» — фраза
            # рассказа звучит перед своим вопросом, вопросы идут по порядку.
            "listen_steps": bool(item.get("listen_steps")),
            "picture": str(item.get("picture") or "").strip(),
        }
    return out


def load(force=False):
    """{id урока: материал} из ВСЕХ файлов data/lessons_*.json.

    Кэш по mtime: правишь любой файл — видно сразу.
    """
    paths = material_files()
    if not paths:
        return {}
    stamp = []
    for one in paths:
        try:
            stamp.append((one, os.path.getmtime(one)))
        except OSError:
            pass
    stamp = tuple(stamp)
    if not force and _cache["stamp"] == stamp:
        return _cache["lessons"]
    out = {}
    for one in paths:
        out.update(_parse_file(one))
    _cache["stamp"] = stamp
    _cache["lessons"] = out
    return out


def get(lesson_id):
    """Материал урока или None (урок идёт как раньше).

    §146 (06.12.2026): если урок уже ЗАПУЩЕН и из банка выбраны вопросы,
    поле ask отдаём ВЫБРАННЫМ списком. Тогда весь прежний механизм (промпт,
    ask_done, зачёт только за вопрос из файла, счёт заданий) работает без
    правок, а вопросы каждый запуск разные.
    """
    lid = str(lesson_id or "")
    material = load().get(lid)
    if material is None:
        return None
    picked = _runs.get(lid)
    if picked is None:
        return material
    merged = dict(material)
    merged["ask"] = list(picked)
    return merged


def has(lesson_id):
    """Есть ли у урока готовая сцена (иначе промпт прежний)."""
    return get(lesson_id) is not None


def scene_lines(lesson_id):
    """Реплики сцены [{"who","en"}] — для промпта и для чата."""
    return list((get(lesson_id) or {}).get("scene") or [])


def ask(lesson_id):
    """Вопросы урока: для урока с банком — выбранные на этот запуск (§146)."""
    return [str(q).strip() for q in ((get(lesson_id) or {}).get("ask") or ())
            if str(q).strip()]


def story_lines(lesson_id):
    """Рассказ урока (текст пишет человек, модель его НЕ сочиняет)."""
    return [str(x).strip() for x in ((get(lesson_id) or {}).get("story") or ())
            if str(x).strip()]


def has_quiz(lesson_id):
    """У урока есть БАНК вопросов по рассказу (§146)."""
    return bool(((load().get(str(lesson_id or "")) or {}).get("quiz") or ()))


def retell_first(lesson_id):
    """§167: у урока-АУДИРОВАНИЯ пересказ идёт ПЕРВЫМ, вопросы — после.

    Поле "retell": true в материале. Заданий тогда 1 (пересказ) + столько,
    сколько вопросов выбрано из банка. Без этого поля урок с банком вопросов
    считается уроком-рассказом: пересказа нет вовсе.
    """
    return bool((load().get(str(lesson_id or "")) or {}).get("retell"))


def listen_steps(lesson_id):
    """§184: аудирование «слушаем по фразе» (вопрос на каждую фразу)."""
    return bool((load().get(str(lesson_id or "")) or {}).get("listen_steps"))


def phrases(lesson_id):
    """Фразы урока в формате tasks_a2.json (ru / en / rule / why)."""
    return list((get(lesson_id) or {}).get("phrases") or [])


def picture(lesson_id):
    """Ключ фото по теме урока (пусто — фото берётся случайное)."""
    return str((get(lesson_id) or {}).get("picture") or "")


def scene_text(lesson_id):
    """Сцена одной строкой для чата: \"Ann: ...  /  Jack: ...\"."""
    rows = []
    for line in scene_lines(lesson_id):
        who = line.get("who") or ""
        rows.append(("%s: %s" % (who, line.get("en"))) if who else line.get("en"))
    return "\n".join(rows)


def scene_bridge(lesson_id):
    """Связка между сценой и вопросами: сцена — ОБРАЗЕЦ, вопросы — про ученика.

    🔴 06.12.2026 (§138). Живой урок 3.1: бот показал сцену про Тома и Анну и
    сразу спросил «Hi! What is your name?». Ученик: «почему бот спрашивает,
    как меня зовут, но при этом текст про Тома и Анну?» Вопрос верный: без
    связки сцена выглядит как задание «перескажи», а вопрос — как ошибка.

    Связку говорит ПРИЛОЖЕНИЕ, а не модель: одно предложение, всегда одно и
    то же, повторить его модель не может.
    """
    material = get(lesson_id) or {}
    if not material.get("ask"):
        return ""
    return ("🧩 Это образец разговора — так говорят двое между собой. "
            "Дальше я спрошу про ТЕБЯ: отвечай про себя, по-английски.")

def _phrases_on():
    """Идут ли в уроке ФРАЗЫ НА ПЕРЕВОД после вопросов (§144)."""
    return bool(getattr(_config, "LESSON_PHRASES", True))


def tasks_count(lesson_id):
    """Сколько заданий в уроке: вопросы по сцене + фразы на перевод.

    Урок-аудирование (есть `story`, нет сцены и фраз) — ОДНО задание:
    пересказ. Решение ученика 01.12.2026 (вариант Б): «рассказал — задание
    сдано». Без этого у 1.5 было НОЛЬ заданий, `🏁 Все задания сданы` не
    наступало никогда, и урок кончался без итога и без фото (Б1-20).
    """
    count = len(ask(lesson_id)) + len(phrases(lesson_id))
    if count:
        # 🔴 §146 (06.12.2026): урок-РАССКАЗ. Заданий ровно столько,
        # сколько вопросов выбрано из банка: рассказ услышал —
        # отвечаешь на вопросы по нему. Живого разговора тут нет.
        if has_quiz(lesson_id):
            # §167: аудирование — сначала пересказ (одно задание), потом
            # вопросы по деталям. Раньше здесь стоял только len(ask), и
            # пересказ в счёт не попадал.
            if retell_first(lesson_id):
                return 1 + len(ask(lesson_id))
            return len(ask(lesson_id))
        # §144 (06.12.2026): фразы на перевод выключены — урок идёт диалогом.
        # Заданий столько же, сколько ВОПРОСОВ, плюс реплики разговора.
        if not _phrases_on():
            talk = int(getattr(_config, "LESSON_TALK_TURNS", 0) or 0)
            return len(ask(lesson_id)) + max(0, talk)
        return count
    material = get(lesson_id) or {}
    if material.get("story") and not material.get("scene"):
        return 1
    return 0


def covered_lessons():
    """Для каких уроков материал уже написан (проверка полноты)."""
    return sorted(load().keys())

# =========================================================
# §160 (12.12.2026): ГОТОВЫЙ ОТВЕТ ИЗ ФАЙЛА — второй взгляд на ответ ученика
# =========================================================
# Живой урок 1.2: на вопрос «What is in the bag?» ученик сказал «the book is
# in a bag» — по смыслу ВЕРНО (в рассказе «There is a book in the bag»), а
# модель-судья §89 ответила «нет». Задание не засчиталось, и урок встал на
# 4/5. Словами ответ с вопросом не сверить, но у нас ЕСТЬ готовый ответ —
# его написал человек в поле answers. Если ответ ученика называет те же
# предметы, что и готовый ответ, считаем, что он ответил по существу.
_STOP = frozenset("""
    a an the is am are was were be been at in on of to for with from by
    and or but not no yes do does did so if then than too very as about
    i you he she it we they me him her us them my your his its our their
    this that these those there here what who where when why how which
    can could will would shall should may might must have has had
""".split())


def _norm_question(text):
    """Ключ вопроса: без знаков, регистра и лишних пробелов."""
    import re
    value = re.sub(r"[^a-z0-9 ]+", " ", str(text or "").lower())
    return " ".join(value.split())


def prepared_answer(lesson_id, question):
    """Готовый ответ из файла урока на ЭТОТ вопрос. Пусто — вопроса нет."""
    mat = get(lesson_id) or {}
    answers = mat.get("answers") or {}
    key = _norm_question(question)
    if not key:
        return ""
    for text, value in answers.items():
        if _norm_question(text) == key:
            return str(value or "").strip()
    return ""


def content_words(text):
    """Значимые слова: длина 3+, не служебные, без повторов."""
    import re
    out = []
    for word in re.findall(r"[a-z']+", str(text or "").lower()):
        word = word.strip("'")
        if len(word) < 3 or word in _STOP or word in out:
            continue
        out.append(word)
    return out


def answer_matches(lesson_id, question, said, need=0.6):
    """Ответ ученика называет то же, что и ГОТОВЫЙ ответ из файла?

    Сравниваем только значимые слова и по началу слова (book / books,
    orange / oranges) — как страж grabli. Порог: 60 % слов готового ответа
    (минимум одно). Готового ответа нет — молчим: пусть решает модель.
    """
    prepared = prepared_answer(lesson_id, question)
    if not prepared:
        return False
    want = content_words(prepared)
    if not want:
        return False
    heard = [w.strip("'") for w in str(said or "").lower().split()]
    heard_words = []
    import re
    for word in re.findall(r"[a-z']+", str(said or "").lower()):
        heard_words.append(word.strip("'"))
    have = 0
    for word in want:
        stem = word[:4]
        if any(item.startswith(stem) for item in heard_words if item):
            have += 1
    if have == 0:
        return False
    need_count = 1 if len(want) == 1 else max(1, int(round(len(want) * need)))
    return have >= need_count

def _material_parts(lesson_id):
    """Тексты урока, с которыми не должна спорить правка (§163, §188).

    Рассказ + готовые ответы + РЕПЛИКИ СЦЕНЫ. У уроков СО СЦЕНОЙ
    (1.7–1.10, 2.1–2.3) рассказа нет вовсе, и сторож §163 молчал —
    сверять было не с чем. Сцена — тот же образец речи урока (§138).
    """
    mat = get(lesson_id) or {}
    parts = [str(line or "") for line in (mat.get("story") or ())]
    parts.extend(str(value or "") for value in (mat.get("answers") or {}).values())
    for line in (mat.get("scene") or ()):
        if isinstance(line, dict):
            parts.append(str(line.get("en") or ""))
        else:
            parts.append(str(line or ""))
    return [part for part in parts if str(part).strip()]


def contradicts_material(lesson_id, wrong, correct, min_chars=3):
    """Правка ПРОТИВОРЕЧИТ тексту урока? (§163)

    Живой урок 1.4 (12.12.2026). На вопрос «Who has the phone?» ученик верно
    ответил «Sam has the phone» — ровно как в рассказе. Аналитик предложил
    «the phone -> a phone» с пояснением «Needs an article before 'phone'».
    Правка ушла в базу и в итог: у ученика «Ошибок: 4» на уроке, где он
    ошибся дважды.

    Проверка узкая и честная: если фрагмент, названный ОШИБКОЙ, есть в
    материале урока буквально, а «исправление» — нет, значит Аналитик спорит
    с уроком, а не с учеником. Смысл робот не судит — только это.
    """
    wrong = " ".join(str(wrong or "").lower().split())
    correct = " ".join(str(correct or "").lower().split())
    if len(wrong) < int(min_chars) or not correct:
        return False
    parts = _material_parts(lesson_id)
    if not parts:
        return False
    text = " ".join(" ".join(part.lower().split()) for part in parts)
    if not text:
        return False
    return wrong in text and correct not in text

def said_matches_material(lesson_id, said, phrase, min_words=2):
    """Фрагмент правки лежит в предложении, которое ЕСТЬ в материале? (§163)

    Живой урок 1.4 (12.12.2026): ученик ответил «Sam has the phone» — дословно
    как в рассказе. Аналитик предложил «the phone -> a phone» («Needs an
    article before 'phone'»), и это ушло в базу и в итог.

    Если предложение ученика дословно взято из урока, то правка ВНУТРИ него —
    спор с уроком, а не ошибка ученика. Ищем по предложениям, чтобы вторая,
    ошибочная половина реплики не пряталась за первой, верной.
    """
    import re
    phrase = " ".join(str(phrase or "").lower().split())
    if not phrase:
        return False
    parts = _material_parts(lesson_id)
    if not parts:
        return False
    text = " ".join(" ".join(part.lower().split()) for part in parts)
    # точки/запятые в материале мешают поиску: убираем знаки, оставляем слова
    text = re.sub(r"[^a-z0-9' ]+", " ", text)
    text = " ".join(text.split())
    if not text:
        return False
    for sentence in re.split(r"[.!?;]+", str(said or "")):
        clean = re.sub(r"[^a-z0-9' ]+", " ", sentence.lower())
        clean = " ".join(clean.split())
        if len(clean.split()) < int(min_words):
            continue
        if phrase not in clean:
            continue
        if clean in text:
            return True
    return False
