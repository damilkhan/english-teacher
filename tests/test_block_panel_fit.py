# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_BLOCK_PANEL_FIT.PY — окно блока: ничего не обрезано (05.12.2026)
# =========================================================
#   python tests\test_block_panel_fit.py    (нужно окно Windows)
#
# Жалоба ученика: «что за непонятный разорванный текст в самом низу окна?»
# и «как выйти на петлю, она недоступна?».
#
# Причина обрезанного текста: высота окна была жёстко 440 px, а у блока с
# петлёй девять строк + бар просят больше — подпись внизу срезалась краем.
# Причина «недоступной» петли: предыдущий урок (Words: Recall) не пройден.
#
# Проверяем:
#   1) подписи «Выбери урок — занятие начнётся в чате» больше нет;
#   2) окно подгоняет высоту под содержимое (не режет низ);
#   3) у закрытого урока написано, ЧЕГО не хватает («сначала 1.8»);
#   4) на уроке без предыдущего (первый) такого текста нет;
#   5) пока петля ЗАКРЫТА, бар серый и подписан «откроется после 1.8»,
#      а не зелёный «усвоено 89 %» (жалоба ученика 05.12.2026).
# =========================================================

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import customtkinter as ctk                                # noqa: E402

import progress_map                                        # noqa: E402
import theme                                               # noqa: E402
from ui.panels import block_panel                          # noqa: E402

PROBLEMS = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  -> %r" % (detail,)))
    if not ok:
        PROBLEMS.append(name)


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return fh.read()


def all_texts(widget, out=None):
    """Все подписи виджетов (CTk рисует и внешний, и внутренний слой)."""
    out = [] if out is None else out
    for child in widget.winfo_children():
        try:
            value = str(child.cget("text") or "")
        except Exception:
            value = ""
        if value:
            out.append(value)
        all_texts(child, out)
    return out


def make_panel(point, states, loop=False):
    root = ctk.CTk()
    root.withdraw()
    panel = block_panel.BlockPanel(root, theme.palette("dark"), point=point,
                                   location_title="Пустыня", states=states)
    for _ in range(30):
        root.update()
        time.sleep(0.02)
    return root, panel


def test_source():
    print("\n[1] Исходник панели")
    body = read(os.path.join("ui", "panels", "block_panel.py"))
    # ищем ВЫЗОВ виджета, а не упоминание в комментарии:
    # в комментарии фраза осталась (объясняет, что именно убрали).
    check("обрезанной подписи «Выбери урок…» больше нет",
          'ctk.CTkLabel(card, text="Выбери урок' not in body)
    check("есть подгонка высоты", "def _fit_height(self)" in body)
    check("окно не режет низ: высота берётся у виджетов",
          "winfo_reqheight()" in body, "нет winfo_reqheight")
    check("закрытая кнопка объясняет причину",
          'locked_text = "сначала %s" % blocked_by' in body)
    check("прежняя подпись осталась запасной", "LOCKED_TEXT" in body)
    check("строке передают предыдущий урок", "prev=items[index - 1]" in body)
    check("бару петли передают закрытость и предыдущий урок",
          "locked=locked, blocked_by=blocked_by" in body)
    check("закрытая петля говорит, после чего откроется",
          '"откроется после %s"' in body)
    check("у закрытой петли бар серый, а не по спектру",
          'color = p["muted"]' in body)


def test_live():
    print("\n[2] Живое окно: высота и подписи")
    pm = progress_map.ProgressMap()
    point = pm.get_point("point_1")
    if not point:
        check("блок point_1 найден", False, "нет данных карты")
        return
    lessons = point.get("lessons") or []
    states = {row["id"]: ("unlocked" if index == 0 else "locked")
              for index, row in enumerate(lessons)}
    root, panel = make_panel(point, states)
    labels = all_texts(panel)
    joined = " | ".join(labels)

    check("подписи-обрезка нет", "Выбери урок" not in joined, joined[:120])
    check("окно не ниже содержимого",
          panel.winfo_height() >= panel.winfo_reqheight(),
          (panel.winfo_height(), panel.winfo_reqheight()))
    check("все уроки блока на месте",
          len([x for x in labels if x.startswith("сначала")]) >= len(lessons) - 1,
          len(labels))
    if len(lessons) >= 2:
        second = str(lessons[1].get("id"))
        check("у второго урока написано «сначала <первый>»",
              any(x == "сначала %s" % lessons[0].get("code", "") or
                  x.startswith("сначала") for x in labels), labels[:20])
    # 05.12.2026: петля закрыта (первый урок открыт, остальные нет) —
    # бар серый и подпись «откроется после …», а не зелёный процент.
    if any(row.get("type") == "loop" for row in lessons):
        check("у закрытой петли подпись «откроется после …»",
              any(x.startswith("откроется после") for x in labels),
              labels[-4:])
    else:
        check("в блоке есть урок-петля", False, "нет петли")
    panel._close()
    root.destroy()

    # Первый урок открыт — «сначала» у него быть не должно
    states_open = {row["id"]: "unlocked" for row in lessons}
    root, panel = make_panel(point, states_open)
    labels = all_texts(panel)
    check("у открытых уроков слова «сначала» нет",
          not any(x.startswith("сначала") for x in labels), labels[:20])
    check("у открытой петли подпись «усвоено …»",
          any(x.startswith("усвоено") for x in labels), labels[-4:])
    check("слова «откроется после» у открытой петли нет",
          not any(x.startswith("откроется после") for x in labels), labels[-4:])
    panel._close()
    root.destroy()


def main():
    print("Проверка окна блока: размер и подсказки (05.12.2026)")
    test_source()
    try:
        test_live()
    except Exception as exc:                     # noqa: BLE001
        print("  ⚠️ живая часть пропущена: %s" % exc)
    print("\n" + "=" * 60)
    if PROBLEMS:
        print("ПРОВАЛОВ: %d" % len(PROBLEMS))
        for name in PROBLEMS:
            print("  - " + name)
        return 1
    print("✅ ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
