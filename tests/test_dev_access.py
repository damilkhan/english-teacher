# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_DEV_ACCESS.PY — «режим разработки»: вся карта открыта (§177)
# =========================================================
#   python tests\test_dev_access.py     (без окна, без модели, ~1 с)
#
# Просьба ученика 15.12.2026: «во время разработки дай мне доступ ко всем
# уровням… чтобы я мог проверять отдельные блоки, карты и уроки».
#
# Флаг живёт В ПРОФИЛЕ УЧЕНИКА (`dev`) — галочка в форме редактирования
# профиля. Обычные профили его не имеют и ведут себя как раньше (§173:
# карта открывается только после предыдущей).
#
# Проверяем:
#   1) без флага всё по-старому: Лес закрыт;
#   2) с флагом открыты ВСЕ локации, блоки и уроки (пройденное — completed);
#   3) автозапуск (next_lesson) флаг НЕ меняет;
#   4) ворота слов в режиме разработки не мешают;
#   5) user_manager: флаг сохраняется, create_user его принимает;
#   6) форма профиля отдаёт `dev`, и набор полей сходится с create_user.
# =========================================================

import inspect
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import progress_map                                              # noqa: E402
import user_manager                                              # noqa: E402
import word_gate                                                 # noqa: E402
from progress_map import (ProgressMap, COMPLETED, UNLOCKED, LOCKED)  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def profile(done=None, dev=None):
    prof = {"completed_lessons": list(done or []), "level": "A0"}
    if dev is not None:
        prof["dev"] = bool(dev)
    return prof


def main():
    print("=" * 62)
    print("Режим разработки: вся карта открыта по галочке в профиле (§177)")
    print("=" * 62)
    pm = ProgressMap()

    keys = pm._location_order
    print("\n[1] Без флага — всё как было (§173)")
    plain = profile()
    check("Пустыня открыта", pm.get_location_state("desert", plain) == UNLOCKED,
          pm.get_location_state("desert", plain))
    check("Лес ЗАКРЫТ", pm.get_location_state("forest", plain) == LOCKED,
          pm.get_location_state("forest", plain))
    check("первый блок Леса закрыт",
          pm.get_point_state("forest/point_1", plain) == LOCKED,
          pm.get_point_state("forest/point_1", plain))
    check("урок Леса закрыт", pm.get_lesson_state("forest/1.1", plain) == LOCKED,
          pm.get_lesson_state("forest/1.1", plain))
    check("флаг по умолчанию отсутствует", "dev" not in plain)

    print("\n[2] С флагом dev=True — открыто ВСЁ")
    dev = profile(dev=True)
    states = {loc: pm.get_location_state(loc, dev) for loc in keys}
    check("все %d локаций открыты" % len(keys),
          all(s == UNLOCKED for s in states.values()), states)
    block_states = []
    for loc in keys:
        for pid in pm._location_points.get(loc, []):
            block_states.append(pm.get_point_state(pid, dev))
    check("все блоки открыты", block_states and all(s == UNLOCKED for s in block_states),
          [s for s in block_states if s != UNLOCKED][:5])
    lesson_states = [pm.get_lesson_state(lid, dev) for lid in pm._lesson_order]
    check("все уроки открыты", lesson_states and all(s == UNLOCKED for s in lesson_states),
          [s for s in lesson_states if s != UNLOCKED][:5])
    done_dev = profile(done=["1.1"], dev=True)
    check("пройденный урок остаётся COMPLETED",
          pm.get_lesson_state("1.1", done_dev) == COMPLETED,
          pm.get_lesson_state("1.1", done_dev))
    check("пройденная локация не перестаёт быть пройденной",
          pm.get_point_state("point_1", profile(
              done=[l.get("id") for l in pm.lessons_of("point_1")],
              dev=True)) == COMPLETED)

    print("\n[3] Автозапуск флаг не меняет")
    check("next_lesson тот же, что и без флага",
          pm.next_lesson(dev) == pm.next_lesson(plain),
          (pm.next_lesson(dev), pm.next_lesson(plain)))
    check("и это не 1.1 (идём по обычному плану)",
          pm.next_lesson(profile(done=["1.1"], dev=True)) != "1.1",
          pm.next_lesson(profile(done=["1.1"], dev=True)))

    print("\n[4] Ворота слов в режиме разработки не мешают")
    import json
    cur = json.load(open(os.path.join(ROOT, "knowledge_base", "curriculum.json"),
                         encoding="utf-8"))
    desert = [l for l in cur["locations"] if l.get("id") == "desert"][0]
    lessons = desert["points"][0]["lessons"]
    gate = word_gate.gate_state(dev, lessons, "1.6", "desert/point_1")
    check("dev: ворот нет (needed=False)", gate.get("needed") is False, gate)
    check("dev: пропуск открыт (passed=True)", gate.get("passed") is True, gate)
    gate_plain = word_gate.gate_state(
        dict(plain, vocabulary=[{"en": "where are you from", "level": 0},
                                {"en": "country", "level": 0},
                                {"en": "city", "level": 0},
                                {"en": "Russia", "level": 0},
                                {"en": "I am from", "level": 0}]),
        lessons, "1.6", "desert/point_1")
    check("обычный профиль: ворота при созревших словах есть",
          gate_plain.get("needed") is True, gate_plain)

    print("\n[5] user_manager: флаг живёт в профиле")
    norm_dev = user_manager._normalize({"name": "Тест", "dev": True}, 2)
    check("_normalize сохраняет dev", norm_dev.get("dev") is True, norm_dev.get("dev"))
    norm_plain = user_manager._normalize({"name": "Дамиль"}, 1)
    check("_normalize без флага → False", norm_plain.get("dev") is False,
          norm_plain.get("dev"))
    sig = inspect.signature(user_manager.create_user)
    check("create_user принимает dev", "dev" in sig.parameters, list(sig.parameters))

    print("\n[6] Форма профиля отдаёт dev и сходится с create_user")
    from ui.app import EnglishTeacherApp
    form = {"name": "Тест", "name_latin": "Test", "gender": "other", "age": 20,
            "goal": "", "avatar": "🙂", "teacher_name": "", "dev": True}
    fields = EnglishTeacherApp._form_profile(form)
    check("_form_profile содержит dev=True", fields.get("dev") is True, fields)
    rest = [p for p in sig.parameters if p not in ("dev",)]
    check("все поля формы — параметры create_user",
          all(k in sig.parameters for k in fields),
          [k for k in fields if k not in sig.parameters])
    check("create_user(**поля формы) не падает на подписи",
          all(k in sig.parameters for k in fields) and "dev" in sig.parameters,
          sorted(set(fields) - set(sig.parameters)))

    print("\n[7] _active_profile кладёт флаг из профиля ученика")
    app = EnglishTeacherApp.__new__(EnglishTeacherApp)
    app.current_user = {"id": 1, "dev": True, "level": None}
    app.progress_map = pm
    app._student_level = lambda user=None, profile=None: "A0"
    real_load = __import__("profile_store").load
    try:
        __import__("profile_store").load = lambda uid=None: {"completed_lessons": []}
        prof = EnglishTeacherApp._active_profile(app)
        check("в профиле для карты dev=True", prof.get("dev") is True, prof)
        app.current_user = {"id": 1, "level": None}
        prof2 = EnglishTeacherApp._active_profile(app)
        check("без галочки dev=False", prof2.get("dev") is False, prof2)
    finally:
        __import__("profile_store").load = real_load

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
