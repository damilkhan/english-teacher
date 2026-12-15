# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_GRABLI.PY - проверка самого робота «Грабли»
# =========================================================
#   python tests\test_grabli.py
#
# docs/GRABLI.md - правила уроков, tools/grabli.py - их проверка.
# Робот бесполезен, если сам врёт: поэтому проверяем на ВЫДУМАННЫХ данных,
# что каждое правило ловится, а исправленный урок проходит молча.
#
#   1) помощники (слово с формой, тело метода, каталог картинок);
#   2) структура блока: экзамен, порядок фото-петля, название фото;
#   3) материал: аудирование без рассказа, короткий рассказ, ноль заданий;
#   4) вопросы: имя не из материала, «Who…?» при двух говорящих;
#   5) фразы: повтор эталона, отсутствие правила;
#   6) герои сцены в контексте распознавания;
#   7) охрана §105/§106/§110 на НАСТОЯЩЕМ ui/app.py;
#   8) настоящий план: структурных ошибок нет (599 уроков).
# Без Tk и без модели.
# =========================================================

import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import grabli                                             # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


# ---------------------------------------------------------
# Заглушки: карта и материал
# ---------------------------------------------------------
class FakeMap(object):
    def __init__(self, blocks, levels=None):
        self.blocks = blocks          # [(loc_id, point_dict)]
        self.levels = levels or {}    # {loc_id: "A0"} — для правила 1.6

    def location_ids(self):
        out = []
        for loc_id, _point in self.blocks:
            if loc_id not in out:
                out.append(loc_id)
        return out

    def points_of(self, loc_id):
        return [p for lid, p in self.blocks if lid == loc_id]

    def lessons_of(self, point_id):
        for _lid, point in self.blocks:
            if point.get("id") == point_id:
                return list(point.get("lessons") or [])
        return []

    def get_location(self, loc_id):
        return {"title": loc_id, "level": self.levels.get(loc_id)}


def material(**kw):
    base = {"topic": "", "title": "", "words": [], "scene": [], "ask": [],
            "phrases": [], "story": [], "picture": ""}
    base.update(kw)
    return base


def tasks_count(mat):
    count = len(mat.get("ask") or []) + len(mat.get("phrases") or [])
    if count:
        return count
    if mat.get("story") and not mat.get("scene"):
        return 1
    return 0


def install(blocks, materials):
    """Подменить карту и материал робота на выдуманные."""
    grabli.MAP = FakeMap(blocks)
    grabli.lesson_material = types.SimpleNamespace(
        get=lambda lid: materials.get(str(lid)),
        tasks_count=lambda lid: tasks_count(materials.get(str(lid)) or {}),
        load=lambda force=False: dict(materials))
    del grabli.ERRORS[:]
    del grabli.WARNINGS[:]


def point(pid, title, lessons):
    return {"id": pid, "block_title": title, "lessons": lessons}


def lesson(lid, kind, title):
    return {"id": lid, "code": lid, "type": kind, "title": title}


def errors_for(lid):
    return [text for row, text in grabli.ERRORS if row == lid]


def blocked_errors():
    return [(row, text) for row, text in grabli.ERRORS]


# =========================================================
def test_helpers():
    print("\n[1] Помощники робота")
    check("форма слова узнаётся (letters ~ letter)",
          grabli._seen("letters", {"letter"}) is True)
    check("другое слово не узнаётся",
          grabli._seen("pizza", {"letter", "phone"}) is False)
    check("слова текста по порядку",
          grabli.words_of("Hi, Tom!") == ["Hi", "Tom"],
          grabli.words_of("Hi, Tom!"))
    app = open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8").read()
    body = grabli.func_body(app, "_note_mistakes")
    check("тело метода найдено", "add_mistakes" in body, body[:80])
    check("тело чужого метода - пусто",
          grabli.func_body(app, "нет_такого_метода") == "")
    check("каталог картинок читается", isinstance(grabli.catalog(), dict))


def test_blocks():
    print("\n[2] Структура блока")
    good = point("p1", "Saying Hi", [
        lesson("1.1", "speaking", "Hello / Hi"),
        lesson("1.2", "words", "Words: Learn"),
        lesson("1.3", "photo", "Photo: Saying Hi"),
        lesson("1.4", "words_check", "Words: Recall"),
        lesson("1.5", "loop", "Работа над ошибками")])
    install([("desert", good)], {})
    grabli.check_blocks()
    check("правильный блок проходит молча",
          not errors_for("p1"), blocked_errors())

    with_check = point("p2", "Saying Hi", [
        lesson("2.1", "speaking", "Hello"),
        lesson("2.2", "check", "Проверка: Saying Hi"),
        lesson("2.3", "words", "Words: Learn"),
        lesson("2.4", "photo", "Photo: Saying Hi"),
        lesson("2.5", "words_check", "Words: Recall"),
        lesson("2.6", "loop", "Работа над ошибками")])
    install([("desert", with_check)], {})
    grabli.check_blocks()
    check("экзамен в блоке — ошибка",
          any("ЭКЗАМЕН" in t for t in errors_for("p2")), blocked_errors())

    swapped = point("p3", "Saying Hi", [
        lesson("3.1", "speaking", "Hello"),
        lesson("3.2", "words", "Words: Learn"),
        lesson("3.3", "photo", "Photo: Saying Hi"),
        lesson("3.4", "words_check", "Words: Recall"),
        lesson("3.5", "loop", "Работа над ошибками"),
        lesson("3.6", "speaking", "Лишний")])
    install([("desert", swapped)], {})
    grabli.check_blocks()
    check("петля не последняя — ошибка",
          any("петля НЕ последняя" in t for t in errors_for("p3")),
          blocked_errors())

    wrong_title = point("p4", "Saying Hi", [
        lesson("4.1", "speaking", "Hello"),
        lesson("4.2", "words", "Words: Learn"),
        lesson("4.3", "photo", "Photo: two men shake hands"),
        lesson("4.4", "words_check", "Words: Recall"),
        lesson("4.5", "loop", "Работа над ошибками")])
    install([("desert", wrong_title)], {})
    grabli.check_blocks()
    check("название фото не по теме — ошибка (§109)",
          any("не по теме" in t for t in errors_for("4.3")),
          blocked_errors())

    wrong_order = point("p5", "Saying Hi", [
        lesson("5.1", "speaking", "Hello"),
        lesson("5.2", "photo", "Photo: Saying Hi"),
        lesson("5.3", "words", "Words: Learn"),
        lesson("5.4", "words_check", "Words: Recall"),
        lesson("5.5", "loop", "Работа над ошибками")])
    install([("desert", wrong_order)], {})
    grabli.check_blocks()
    check("слова-учу не перед фото — ошибка порядка",
          any("порядок блока" in t for t in errors_for("p5")),
          blocked_errors())

def test_material():
    print("\n[3] Материал уроков")
    block = point("p1", "Saying Hi", [
        lesson("1.1", "listening", "Listening: At the door"),
        lesson("1.2", "listening", "Listening: Empty"),
        lesson("1.3", "listening", "Listening: Short"),
        lesson("1.4", "listening", "Listening: Good"),
        lesson("1.5", "speaking", "Hello")])
    good_story = material(title="Listening: Good", story=[
        "Anna is at home.", "Tom comes in.", "They say hello."], words=["hello"])
    short_story = material(title="Listening: Short", story=["Anna is at home."])
    empty_scene = material(title="Hello", words=["hello"])
    scene_only = material(title="Listening: Empty",
                          scene=[{"who": "Tom", "en": "Hello!"}],
                          words=["hello"])
    install([("desert", block)], {"1.2": scene_only, "1.3": short_story,
                                  "1.4": good_story, "1.5": empty_scene})
    grabli.check_material()
    check("аудирование без материала — Б1-39",
          any("БЕЗ МАТЕРИАЛА" in t for t in errors_for("1.1")),
          blocked_errors())
    check("материал без рассказа — ошибка (сцена есть, рассказа нет)",
          any("рассказа нет" in t for t in errors_for("1.2")),
          errors_for("1.2"))
    check("рассказ из одной строки — ошибка",
          any("короче 3 строк" in t for t in errors_for("1.3")),
          blocked_errors())
    check("нормальный рассказ проходит", not errors_for("1.4"),
          blocked_errors())
    check("материал без сцены и фраз — ошибка",
          any("ни сцены, ни фраз" in t for t in errors_for("1.5")),
          blocked_errors())


def test_questions():
    print("\n[4] Вопросы по сцене")
    scene = [{"who": "Tom", "en": "Hello, Anna!"},
             {"who": "Anna", "en": "I am fine, thanks."}]
    block = point("p1", "Saying Hi", [lesson("1.1", "speaking", "Hello")])
    install([("desert", block)], {"1.1": material(
        scene=scene,
        ask=["How are you today?",          # нормальный (§138: про ученика)
             "Who says hello first?",       # двое говорящих -> предупреждение
             "Does Maria say hello?"])})    # имени нет в сцене
    grabli.check_questions()
    errs = errors_for("1.1")
    check("вопрос про отсутствующее имя — ошибка",
          any("Мария" in t or "Maria" in t for t in errs), errs)
    # 🔴 §138/§155 (06-08.12.2026): вопросы урока — УЧЕНИКУ. Старое ожидание
    # («How is Anna today?» — нормальный вопрос по сцене) устарело: теперь
    # это ошибка «вопрос про героя сцены». Нормальный — тот, что про ученика.
    check("нормальный вопрос не ругается",
          not any("How are you today" in t for t in errs), errs)
    warns = [t for row, t in grabli.WARNINGS if row == "1.1"]
    check("«Who…?» при двух говорящих — предупреждение (Б1-40)",
          any("Б1-40" in t for t in warns), warns)
    check("робот не выдумывает второй верный ответ сам",
          "два верных" not in " ".join(warns), warns)


def test_phrases():
    print("\n[5] Фразы урока")
    block = point("p1", "Saying Hi", [lesson("1.1", "speaking", "Hello")])
    install([("desert", block)], {"1.1": material(phrases=[
        {"ru": "Привет!", "en": "Hi!", "rule": "word_choice"},
        {"ru": "Привет ещё раз", "en": "Hi!", "rule": "word_choice"},
        {"ru": "Как дела?", "en": "How are you?", "rule": ""}])})
    grabli.check_phrases()
    errs = errors_for("1.1")
    check("повтор эталона — ошибка (Б1-11)",
          any("повторяется" in t for t in errs), errs)
    warns = [t for row, t in grabli.WARNINGS if row == "1.1"]
    check("фраза без правила — предупреждение",
          any("нет правила" in t for t in warns), warns)


def test_stt_names():
    print("\n[6] Герои сцены в контексте распознавания")
    block = point("p1", "Saying Hi", [lesson("1.1", "speaking", "Hello")])
    install([("desert", block)], {"1.1": material(scene=[
        {"who": "Tom", "en": "Hello!"},
        {"who": "Anna", "en": "Hi!"}])})
    grabli.check_stt_names()
    check("Том и Анна попали в контекст", not errors_for("1.1"),
          blocked_errors())
    only_one = material(scene=[{"who": "Tom", "en": "Hello!"}],
                        ask=["How is Anna?"])
    install([("desert", block)], {"1.1": only_one})
    grabli.check_stt_names()
    check("герой только из вопроса тоже попадает", not errors_for("1.1"),
          blocked_errors())


def test_loop_level():
    print("\n[6b] Петля не выше уровня карты (правило 1.6)")
    only_a2 = {"A2": ["tasks_a2.json", "loop_a2.json"]}
    real = grabli._loop_material_levels
    loop = lesson("1.7", "loop", "Работа над ошибками")
    block_a0 = point("p1", "Saying Hi", [loop])

    # карта A0, а материал только A2 — дырка: ученик ответить не сможет
    grabli.MAP = FakeMap([("desert", block_a0)], {"desert": "A0"})
    grabli._loop_material_levels = lambda: only_a2
    del grabli.ERRORS[:]
    grabli.check_loop_level()
    errs = errors_for("desert/петля")
    check("A0-карта без материала своего уровня — ошибка",
          any("НЕ ВЫШЕ уровня" in t for t in errs), errs)

    # появился материал A0 — дырки нет
    grabli._loop_material_levels = lambda: {"A0": ["loop_a0.json"],
                                            "A2": ["tasks_a2.json"]}
    del grabli.ERRORS[:]
    grabli.check_loop_level()
    check("есть материал A0 — молчит", not grabli.ERRORS, blocked_errors())

    # карта A2 с материалом A2 — совпало
    block_a2 = point("p1", "Arrangements",
                     [lesson("city/1.5", "loop", "Работа над ошибками")])
    grabli.MAP = FakeMap([("city", block_a2)], {"city": "A2"})
    grabli._loop_material_levels = lambda: only_a2
    del grabli.ERRORS[:]
    grabli.check_loop_level()
    check("A2-карта с материалом A2 — молчит", not grabli.ERRORS,
          blocked_errors())

    # карта B1: материал A2 ПРОЩЕ — не брак (правило про «не сложнее»)
    grabli.MAP = FakeMap([("coast", block_a2)], {"coast": "B1"})
    del grabli.ERRORS[:]
    grabli.check_loop_level()
    check("B1-карта с материалом A2 — не ошибка", not grabli.ERRORS,
          blocked_errors())

    # нет петли в блоке — правило не про него
    only_speaking = point("p1", "Saying Hi", [lesson("1.1", "speaking", "Hello")])
    grabli.MAP = FakeMap([("desert", only_speaking)], {"desert": "A0"})
    del grabli.ERRORS[:]
    grabli.check_loop_level()
    check("карта без петли не проверяется", not grabli.ERRORS,
          blocked_errors())

    grabli._loop_material_levels = real

def test_code_guards():
    print("\n[7] Охрана правил §105/§106/§110 в настоящем ui/app.py")
    del grabli.ERRORS[:]
    grabli.check_code_guards()
    check("в настоящем коде ошибок нет", not grabli.ERRORS, blocked_errors())


def test_hard_level_guard():
    print("\n[7b] Уровень НЕ вшит в промпт (правило 05.12.2026)")
    del grabli.WARNINGS[:]
    grabli.check_no_hard_level()
    left = [w for w in grabli.WARNINGS if "вшит" in w[1]]
    check("в настоящем коде жёсткого уровня нет", not left, left)

    # ловим ли мы нарушение? временный файл-пустышка с «A2» в промпте
    import tempfile
    folder = tempfile.mkdtemp(prefix="et_grabli_")
    fake = os.path.join(folder, "cloud_chat.py")
    with open(fake, "w", encoding="utf-8") as fh:
        fh.write("FREE = (\"You talk to an A2 student.\")\n")
        fh.write("# A1 в комментарии - не промпт\n")
        fh.write("CEFR_GUIDANCE = {\n    \"A1\": \"basic\",\n}\n")
        fh.write("LEVEL = \"{level}\"\n")
    real_root = grabli.ROOT
    grabli.ROOT = folder
    del grabli.WARNINGS[:]
    try:
        grabli.check_no_hard_level()
    finally:
        grabli.ROOT = real_root
    hits = [w for w in grabli.WARNINGS if "вшит" in w[1]]
    check("нарушение поймано", len(hits) == 1, hits)
    check("комментарий не считается промптом",
          not any("# A1" in w[1] for w in hits), hits)
    check("таблица уровней CEFR не считается промптом",
          not any("guide" in w[1].lower() for w in hits), hits)
    check("подстановка {level} не считается промптом",
          not any("LEVEL =" in w[1] for w in hits), hits)


def test_real_plan():

    print("\n[8] Настоящий план: структура в порядке")
    import progress_map
    grabli.MAP = progress_map.ProgressMap(os.path.join(ROOT, "knowledge_base"))
    grabli.lesson_material = __import__("lesson_material")
    del grabli.ERRORS[:]
    grabli.check_blocks()
    check("599 уроков: ни одного экзамена, петля последняя, фото по теме",
          not grabli.ERRORS, blocked_errors()[:4])
    # Б1-39: НИ ОДНОГО урока-аудирования без материала (было 8 пустых)
    del grabli.ERRORS[:]
    grabli.check_material()
    check("все уроки-аудирования с рассказом (§97.2, Б1-39)",
          not grabli.ERRORS, blocked_errors()[:4])
    del grabli.ERRORS[:]
    grabli.WARNINGS[:]
    grabli.check_questions()
    grabli.check_phrases()
    grabli.check_stt_names()
    check("вопросы и фразы настоящего материала без ошибок",
          not grabli.ERRORS, blocked_errors()[:4])


def main():
    print("=" * 62)
    print("ТЕСТ РОБОТА «ГРАБЛИ» (tools/grabli.py)")
    print("=" * 62)
    test_helpers()
    test_blocks()
    test_material()
    test_questions()
    test_phrases()
    test_stt_names()
    test_loop_level()
    test_code_guards()
    test_hard_level_guard()
    test_real_plan()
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
