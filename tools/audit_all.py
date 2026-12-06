# -*- coding: utf-8 -*-
"""tools/audit_all.py — ОДНА команда: все стражи проекта в одной сводке.

    python tools\\audit_all.py            # быстро: правила + материал (~10 с)
    python tools\\audit_all.py --full     # плюс прогон уроков (210 прогонов)

Что проверяет:
  1) grabli            — правила уроков, слова по норме уровня (1.8), вопросы;
  2) материал словарей  — tests/test_words_material.py (структура карточек);
  3) материал уроков    — tests/test_lesson_material.py (сцены, фразы, правила);
  3б) вопросы уроков     — tests/test_lesson_questions.py (1.10: спрашиваем
                          УЧЕНИКА, а не сцену: ни имён героев, ни третьего лица);
  3в) счёт вопросов      — tests/test_ask_count_by_material.py (§141: ответ на
                          вопрос модели не съедает место вопроса из файла);
  3г) личность и переход — tests/test_identity_and_flow.py (§142: «ты
                          преподаватель, а не модель»; связка перед фразами);
  4) карта и планы      — tests/test_locations.py (833 урока, порядок блоков);
  5) только с --full:   — lesson_audit.py (уроки × 6 характеров).

Итог — одна строка «чисто / есть замечания» и список того, что смотреть.
Зачем: ученику не надо запускать по файлу руками, а мне — помнить, что где.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PY = sys.executable


def run(cmd, timeout=1800):
    """Запустить шаг и вернуть (код, весь вывод)."""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace",
                              timeout=timeout, cwd=ROOT)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "таймаут"
    except OSError as exc:
        return 127, str(exc)


def tail(text, lines=6):
    rows = [r for r in (text or "").splitlines() if r.strip()]
    return rows[-lines:]


def main(argv):
    full = "--full" in argv
    results = []

    print("=" * 70)
    print("СВОДКА ПРОВЕРОК%s" % (" (с прогоном уроков)" if full else ""))
    print("=" * 70)

    # 1) правила уроков
    code, out = run([PY, os.path.join("tools", "grabli.py")])
    errors = re.search(r"\[ошибки\]\s*(\d+)", out)
    warns = re.search(r"\[предупреждения\]\s*(\d+)", out)
    ok = (code == 0) and (errors and errors.group(1) == "0")
    results.append(("правила уроков (grabli)", ok,
                    "ошибок %s, предупреждений %s"
                    % (errors.group(1) if errors else "?",
                       warns.group(1) if warns else "?")))
    for row in tail(out, 8):
        if "слов/блоки" in row or "предупреждении" in row or "Ошибок" in row:
            results.append(("", None, "   " + row.strip()))

    # 2-4) тесты
    for title, path in (("материал словарей", "test_words_material.py"),
                        ("материал уроков", "test_lesson_material.py"),
                        ("вопросы уроков (1.10)", "test_lesson_questions.py"),
                        ("счёт вопросов (§141)", "test_ask_count_by_material.py"),
                        ("личность и переход (§142)", "test_identity_and_flow.py"),
                        ("ошибки не выдуманы (§143)", "test_mistakes_not_invented.py"),
                        ("урок диалогом (§144)", "test_talk_phase.py"),
                        ("карта и планы", "test_locations.py")):
        code, out = run([PY, os.path.join("tests", path)])
        bad = [r.strip() for r in out.splitlines() if "❌" in r]
        results.append((title, code == 0,
                        ("замечаний %d" % len(bad)) if bad else "чисто"))
        for row in bad[:4]:
            results.append(("", None, "   " + row))

    # 5) прогон уроков (долго)
    if full:
        code, out = run([PY, os.path.join("tools", "lesson_audit.py")],
                        timeout=3600)
        total = re.search(r"итог:\s*(\d+)\s*прогонов,\s*(\d+)\s*с замечаниями", out)
        results.append(("прогон уроков × 6 характеров", code == 0,
                        ("%s прогонов, %s с замечаниями"
                         % (total.group(1), total.group(2))) if total
                        else "не выполнился"))
        for row in out.splitlines():
            if "FAIL" in row:
                results.append(("", None, "   " + row.strip()))
    else:
        results.append(("прогон уроков", None, "пропущен (нужен --full)"))

    print()
    clean = True
    for title, ok, note in results:
        if not title:
            print("%-34s %s" % ("", note))
            continue
        mark = "✅" if ok else ("…" if ok is None else "❌")
        if ok is False:
            clean = False
        print("%-34s %s %s" % (title, mark, note))

    print("\n" + "=" * 70)
    if clean:
        print("ИТОГ: чисто — можно заниматься")
    else:
        print("ИТОГ: есть замечания — смотри строки с ❌ выше")
    return 0 if clean else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
