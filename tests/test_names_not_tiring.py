# -*- coding: utf-8 -*-
# =========================================================
# tests/test_names_not_tiring.py — имена не надоедают (05.12.2026)
# =========================================================
# Запуск:  python tests\test_names_not_tiring.py
#
# Просьба ученика после живого урока 1.6: «очень надоедает произносить имена».
#
# Проверяем три вещи:
#   1) СЛОВА: в data/words_a0.json нет имён, КРОМЕ слова, которое само про имя
#      («меня зовут» — без имени фраза теряет смысл);
#   2) ФРАЗЫ и СЦЕНЫ уроков: нет обращений по имени («Hi, Tom!»), имя осталось
#      только там, где оно и есть содержание (знакомство, алфавит, фамилия);
#   3) ОТВЕТ бота: обращение по имени снимается в КОДЕ (strip_name_call),
#      а не только просьбой в промпте.
# =========================================================

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import prompt_builder                                               # noqa: E402

PROBLEMS = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  -> %r" % (detail,)))
    if not ok:
        PROBLEMS.append(name)


NAMES = re.compile(r"\b(Tom|Anna|John|Mary|Alex|Sam|Kate|Nick|Alice|Bob|Jack|Jane|Mike|Dan)\b")
# Обращение: имя после запятой в начале строки («Hi, Tom!») или в конце
# («Thanks, Anna!»). Именно оно и надоедает при проговаривании.
VOCATIVE = re.compile(r"(^|[.!?]\s+)[A-Z][a-z]+,\s*(Tom|Anna|John|Mary|Alex|Sam|Kate)\b"
                      r"|,\s*(Tom|Anna|John|Mary|Alex|Sam|Kate)\s*[.!?]")


def read_json(name):
    with open(os.path.join(ROOT, "data", name), encoding="utf-8") as fh:
        return json.load(fh)


print("[1] Слова: имена только там, где слово само про имя")
words = read_json("words_a0.json")
allowed_name_words = {"my name is"}
bad = []
for word in words["themes"]["point_1"]:
    texts = [word.get("example", "")] + list(word.get("contexts") or [])
    if any(NAMES.search(str(t)) for t in texts):
        if str(word.get("en", "")).strip().lower() not in allowed_name_words:
            bad.append((word.get("ru"), word.get("en")))
check("в словах point_1 нет лишних имён", not bad, bad)

print("\n[2] Фразы уроков: обращений по имени нет")
lessons = read_json("lessons_a0.json")["lessons"]
bad_phrases = []
for code, lesson in lessons.items():
    for phrase in lesson.get("phrases") or ():
        en = str(phrase.get("en", ""))
        if VOCATIVE.search(en):
            bad_phrases.append((code, en))
check("во фразах нет «Hi, Tom!» и подобного", not bad_phrases, bad_phrases)
name_phrases = [(c, p.get("en")) for c, l in lessons.items()
                for p in (l.get("phrases") or ()) if NAMES.search(str(p.get("en", "")))]
check("имя осталось только в уроках про имя",
      all(c.startswith("2.") for c, _ in name_phrases), name_phrases)

print("\n[3] Сцены: реплика без обращения к собеседнику")
bad_scene = []
for code, lesson in lessons.items():
    for line in lesson.get("scene") or ():
        en = str(line.get("en", ""))
        if VOCATIVE.search(en):
            bad_scene.append((code, en))
check("в репликах сцены нет обращений", not bad_scene, bad_scene)
with_name = sum(1 for l in lessons.values() for line in (l.get("scene") or ())
                if NAMES.search(str(line.get("en", ""))))
check("имён в сценах стало меньше половины реплик", with_name < 20, with_name)

print("\n[4] Ответ бота: обращение по имени снимается кодом")
cases = [
    ("Hi, Damil! How are you?", "Hi! How are you?"),
    ("That is correct, Damil.", "That is correct."),
    ("Damil, tell me your name.", "Tell me your name."),
    ("Good job, Damil! Now say it again.", "Good job! Now say it again."),
    ("Отлично, Дамиль! Теперь скажи это.", "Отлично! Теперь скажи это."),
    ("Дамиль, повтори, пожалуйста.", "Повтори, пожалуйста."),
]
for src, want in cases:
    got = prompt_builder.strip_name_call(src, ("Дамиль", "Damil"))
    check("«%s» -> «%s»" % (src, want), got == want, got)
check("«My name is Damil.» — тема урока, не обращение",
      prompt_builder.strip_name_call("My name is Damil.", ("Дамиль", "Damil"))
      == "My name is Damil.")
check("чистая фраза не меняется",
      prompt_builder.strip_name_call("Hi! How are you?", ("Дамиль", "Damil"))
      == "Hi! How are you?")
check("короткое имя не трогаем (случайное совпадение)",
      prompt_builder.strip_name_call("Hi, Li!", ("Li",)) == "Hi, Li!")

print("\n" + "=" * 60)
if PROBLEMS:
    print("❌ ПРОБЛЕМЫ: %d" % len(PROBLEMS))
    for name in PROBLEMS:
        print("   - " + name)
    sys.exit(1)
print("✅ ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")