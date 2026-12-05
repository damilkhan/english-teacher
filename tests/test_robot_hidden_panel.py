# -*- coding: utf-8 -*-
# =========================================================
# tests/test_robot_hidden_panel.py — робот уходит на время панели (05.12.2026)
# =========================================================
# Запуск:  python tests\test_robot_hidden_panel.py
#
# Живая проверка: при открытых «Настройках» карточка чата становится уже,
# pack сжимал робота до 100 px, а лицо рисуется в натуральную величину —
# ученик видел «морду наполовину». При окне 1040 робот не показывался вовсе.
#
# Здесь проверяем:
#   1) панель открыта — робот убран (не отрисован) и анимация стоит;
#   2) панель закрыта — робот вернулся на место в полную ширину;
#   3) «Пользователи» прячут и возвращают его так же;
#   4) после панели робот остаётся живым (idle), если открыта вкладка «Чат».
# =========================================================

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

PROBLEMS = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  -> %r" % (detail,)))
    if not ok:
        PROBLEMS.append(name)


def pump(app, times=30):
    for _ in range(times):
        app.window.update()
        time.sleep(0.02)


import tts                                                          # noqa: E402
tts.speak = lambda *a, **k: None                                    # без звука

from ui.app import EnglishTeacherApp                                 # noqa: E402

app = EnglishTeacherApp()
app.maybe_review_vocabulary = lambda: None
app._arm_auto_lesson = lambda: False
# 05.12.2026: приложение стартует с вкладки «Карта», а робот живёт в чате.
# Открываем чат, как это делает ученик, иначе робота не видно вообще.
app.tabs.set("Чат")
pump(app, 40)

host = getattr(app, "robot_host", None)
if host is None:
    print("ℹ️ Робота в этом окружении нет (нет картинок лица) — проверка пропущена.")
    sys.exit(0)

full_w = host.winfo_width()

print("[1] «Настройки» открыты — робот убран")
app.open_panel()
pump(app)
check("робот не отрисован", not host.winfo_ismapped(), host.winfo_ismapped())
check("ширина робота не сжалась", host.winfo_width() == full_w,
      (host.winfo_width(), full_w))
check("анимация остановлена",
      app.character is None or not app.character.animating,
      getattr(app.character, "animating", "нет робота"))

print("\n[2] «Настройки» закрыты — робот на месте")
app.close_panel()
pump(app)
check("робот снова отрисован", host.winfo_ismapped(), host.winfo_ismapped())
check("ширина прежняя", host.winfo_width() == full_w, host.winfo_width())

print("\n[3] «Пользователи» ведут себя так же")
app.open_users_panel()
pump(app)
check("робот убран и здесь", not host.winfo_ismapped(), host.winfo_ismapped())
app.close_panel()
pump(app)
check("вернулся после «Пользователей»", host.winfo_ismapped(), host.winfo_ismapped())

print("\n[4] Вкладка «Чат» — робот снова живой")
app.tabs.set("Чат")
pump(app)
def pump_anim(app, sec=0.6):
    end = time.time() + sec
    while time.time() < end:
        app.window.update()
        time.sleep(0.02)


pump(app)
pump_anim(app)
alive = app.character is not None and app.character.animating
check("idle-анимация идёт", alive, getattr(app.character, "animating", "нет робота"))

print("\n" + "=" * 60)
if PROBLEMS:
    print("❌ ПРОБЛЕМЫ: %d" % len(PROBLEMS))
    for name in PROBLEMS:
        print("   - " + name)
    sys.exit(1)
print("✅ ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")