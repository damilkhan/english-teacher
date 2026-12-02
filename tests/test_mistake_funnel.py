# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_MISTAKE_FUNNEL.PY — все правки, которые ученик ВИДИТ,
# попадают в ИТОГ урока (§110)
# =========================================================
#   python tests\test_mistake_funnel.py
#
# Решение ученика (03.12.2026): «это должно быть правилом, я не должен каждый
# урок или блок или карту это исправлять».
#
# Поэтому правки стекаются в ОДИН слив _note_corrections, а в сессию пишет
# только _note_mistakes. Проверяем:
#   1) в ui/app.py есть РОВНО одно место, которое пишет в сессию;
#   2) ВСЕ пути правок зовут слив (Аналитик, фото, разбор сцены, дрилл,
#      петля/эталон фразы) — и в каждой ветке «👉 Correct» тоже;
#   3) одна правка = одна запись: та же пара в той же реплике не считается
#      дважды, а в другой реплике — считается;
#   4) разбор сцены (whole=True) не повторяет то, что уже в итоге.
# Без Tk.
# =========================================================

import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from ui.app import EnglishTeacherApp as App             # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


SRC = open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8").read()


def body(fname):
    """Текст функции по имени: от def до следующего «    def »."""
    start = SRC.find("    def " + fname + "(")
    if start < 0:
        return ""
    end = SRC.find("\n    def ", start + 10)
    return SRC[start:end if end > 0 else len(SRC)]


class FakeSession(object):
    def __init__(self, lesson_id="1.1", active=True):
        self.lesson_id = lesson_id
        self.replies = 1
        self.is_active = active
        self.mistakes = 0

    def add_mistakes(self, count=1):
        self.mistakes += int(count)
        return self.mistakes


def make_app(session):
    app = types.SimpleNamespace()
    app.lesson = types.SimpleNamespace(current=lambda: session)
    app._note_mistakes = types.MethodType(App._note_mistakes, app)
    app._correction_store = types.MethodType(App._correction_store, app)
    app._correction_pairs = App._correction_pairs
    app._note_corrections = types.MethodType(App._note_corrections, app)
    return app


print("=== [1] в сессию пишет РОВНО ОДНО место ===")
writes = SRC.count("self._note_mistakes(")
check("_note_mistakes зовётся один раз (из слива)", writes == 1, writes)
check("слив реально пишет в сессию",
      "session.add_mistakes(" in body("_note_mistakes"))
check("слив _note_corrections существует", bool(body("_note_corrections")))

print("=== [2] все пути правок зовут слив ===")
paths = {"описание фото": "_apply_picture_check",
         "разбор Аналитика": "_on_analysis",
         "разбор сцены": "_apply_scene_review",
         "эталон фразы/петля": "_translate_miss",
         "дрилл (одна фраза)": "_drill_miss_single",
         "дрилл (пары)": "_drill_reply",
         "дрилл перед сценой": "_scene_drill_fail"}
for label, fname in paths.items():
    text = body(fname)
    check("%s → _note_corrections" % label,
          bool(text) and "_note_corrections" in text, fname)

# каждая ветка, где ученик видит эталон (строка «👉 …»), должна считать
# правку: смотрим на функцию, в которой эта строка живёт. Логи в print — не
# в счёт: их ученик не видит.
lines = SRC.split("\n")
starts = [(i, ln) for i, ln in enumerate(lines) if ln.startswith("    def ")]
missed = []
checked = 0
for i, line in enumerate(lines):
    if "\U0001F449" not in line:
        continue
    stripped = line.strip()
    if stripped.startswith("print(") or stripped.startswith("#"):
        continue
    owner = [s for s in starts if s[0] < i]
    if not owner:
        continue
    fname = owner[-1][1].strip()[4:].split("(")[0]
    checked += 1
    text = body(fname)
    if "_note_corrections" not in text:
        missed.append((i + 1, fname, stripped[:50]))
check("ветки с эталоном проверены", checked >= 3, checked)
check("у каждого эталона есть учёт правки", not missed, missed[:4])

print("=== [3] одна правка = одна запись ===")

print("-- та же пара в ТОЙ ЖЕ реплике (Аналитик + фото) считается раз")
s = FakeSession()
a = make_app(s)
pair = [{"wrong": "I has", "right": "I have"}]
a._note_corrections(pair, stage="анализ")
a._note_corrections(pair, stage="описание фото")
check("первый путь посчитал", s.mistakes == 1, s.mistakes)
check("второй путь не задвоил", s.mistakes == 1, s.mistakes)

print("-- та же пара в ДРУГОЙ реплике — это новая ошибка")
s.replies = 2
a._note_corrections(pair, stage="анализ")
check("другая реплика считается", s.mistakes == 2, s.mistakes)

print("-- разные пары в одной реплике считаются по отдельности")
s2 = FakeSession()
a2 = make_app(s2)
a2._note_corrections([{"wrong": "a", "right": "b"},
                      {"wrong": "c", "right": "d"}], stage="анализ")
check("две правки = два очка ошибок", s2.mistakes == 2, s2.mistakes)

print("-- разные имена полей: said/fix (разбор сцены)")
s3 = FakeSession()
a3 = make_app(s3)
a3._note_corrections([{"said": "he go", "fix": "he goes"}], stage="сцена")
check("said/fix разобраны", s3.mistakes == 1, s3.mistakes)

print("=== [4] разбор сцены не повторяет уже учтённое ==="
      
      )
s4 = FakeSession()
a4 = make_app(s4)
scene = [{"said": "he go", "fix": "he goes"},
         {"said": "two man", "fix": "two men"}]
a4._note_corrections(scene, stage="анализ")
check("по ходу сцены: 2", s4.mistakes == 2, s4.mistakes)
a4._note_corrections(scene, stage="разбор сцены", whole=True)
check("разбор сцены ничего не задвоил", s4.mistakes == 2, s4.mistakes)
a4._note_corrections([{"said": "my name anna", "fix": "my name is Anna"},
                      {"said": "he go", "fix": "he goes"}],
                     stage="разбор сцены", whole=True)
check("новая правка разбора добавлена одна", s4.mistakes == 3, s4.mistakes)

print("=== [5] мусор и неактивный урок не ломают итог ===")
s5 = FakeSession()
a5 = make_app(s5)
a5._note_corrections(None)
a5._note_corrections(["строка", 5, None])
a5._note_corrections([{}])
check("мусор не считается", s5.mistakes == 0, s5.mistakes)
s6 = FakeSession(active=False)
a6 = make_app(s6)
a6._note_corrections([{"wrong": "a", "right": "b"}])
check("вне урока ничего не пишется", s6.mistakes == 0, s6.mistakes)

print("=== [6] новый урок — новая копилка ===")
s7 = FakeSession(lesson_id="1.1")
a7 = make_app(s7)
a7._note_corrections([{"wrong": "a", "right": "b"}])
old = s7.lesson_id
s7.lesson_id = "1.2"
a7._note_corrections([{"wrong": "a", "right": "b"}])
check("в прошлом уроке копилка не мешает", s7.mistakes == 2,
      (old, s7.mistakes))

print()
if FAILED:
    print("\u274c ПРОВАЛОВ: %d" % len(FAILED))
    for name in FAILED:
        print("   - " + name)
    sys.exit(1)
print("\u2705 Все проверки зелёные")