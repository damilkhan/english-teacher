# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_NAMES_VARIETY.PY — имена в уроках РАЗНЫЕ (§154)
# =========================================================
#   python tests\test_names_variety.py     (без окна, без модели, ~1 с)
#
# Ученик 08.12.2026: «Почему везде только Том и Анна? Почему бы для
# разнообразия не использовать другие имена?» Оказалось: 46 уроков из 49 —
# про Тома и Анну. Имя в каждом уроке примелькается за неделю.
#
# Проверяем:
#   1) имя не встречается больше чем в половине уроков;
#   2) имён в материале много (а не два на весь курс);
#   3) страж grabli.name_variety() ловит перекос.
# =========================================================

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import grabli                                                  # noqa: E402
import lesson_material                                         # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def usage():
    """{имя: в скольких уроках}, и сколько уроков с именами."""
    out = {}
    lessons = 0
    for lid, mat in lesson_material.load().items():
        parts = [str(x.get("en") or "") for x in (mat.get("scene") or ())]
        parts += [str(x.get("who") or "") for x in (mat.get("scene") or ())]
        parts += [str(x) for x in (mat.get("story") or ())]
        parts += [str(x) for x in (mat.get("quiz") or ())]
        parts += [str(v) for v in (mat.get("answers") or {}).values()]
        names = grabli.lesson_names(" ".join(parts))
        if not names:
            continue
        lessons += 1
        for one in names:
            out[one] = out.get(one, 0) + 1
    return out, lessons


def main():
    print("=" * 62)
    print("Имена в уроках разные (§154)")
    print("=" * 62)

    stat, lessons = usage()
    limit = max(3, int(lessons * grabli.NAME_LIMIT))

    print("\n[1] Одно имя — не везде")
    check("уроков с именами больше 30", lessons > 30, lessons)
    hot = {n: c for n, c in stat.items() if c > limit}
    check("перекоса нет (потолок %d уроков на имя)" % limit, not hot, hot)

    print("\n[2] Имён много")
    # Реальные имена: не служебные слова и не начало фразы («Good», «That»)
    real = {n: c for n, c in stat.items()
            if n.lower() not in ("good", "that", "this", "tom", "anna")}
    check("разных имён 12+", len(real) >= 12, len(real))
    top = sorted(stat.items(), key=lambda kv: -kv[1])[:5]
    print("      самые частые:", ", ".join("%s (%d)" % kv for kv in top))

    print("\n[3] Страж ловит перекос")
    bad = grabli.name_variety()
    check("на текущем материале страж молчит", not bad, bad[:2])
    saved = grabli.NAME_LIMIT
    try:
        grabli.NAME_LIMIT = 0.01          # «перекос» нарочно
        check("страж ловит перекос", bool(grabli.name_variety()),
              grabli.name_variety()[:1])
    finally:
        grabli.NAME_LIMIT = saved

    print("\n" + "=" * 62)
    if FAILED:
        print("ПРОВАЛЕНО:", len(FAILED))
        for name in FAILED:
            print("  -", name)
        return 1
    print("ВСЁ ЗЕЛЁНОЕ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
