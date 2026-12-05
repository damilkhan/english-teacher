# -*- coding: utf-8 -*-
# =========================================================
# tests/test_settings_panel_fit.py — панель «Настройки» не обрезана (05.12.2026)
# =========================================================
# Запуск:  python tests\test_settings_panel_fit.py
#
# Живая проверка нашла: после секций «ЗВУКИ» и «ОБЛАКО» панель запрашивала
# 1270 px, а в окне ей дают 728 — кнопки «Сохранить»/«Закрыть» и поля облака
# уезжали за нижний край. Закрыть настройки было НЕЧЕМ.
#
# Здесь проверяем:
#   1) секции живут в ПРОКРУТКЕ, а кнопки — вне её;
#   2) при окне 760 и при минимальном 620 кнопки целиком внутри панели;
#   3) содержимое прокрутки выше видимой части (есть что прокручивать).
# =========================================================

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import customtkinter as ctk                                          # noqa: E402
import theme                                                         # noqa: E402
from ui.panels.settings_panel import SettingsPanel                   # noqa: E402

PROBLEMS = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  -> %r" % (detail,)))
    if not ok:
        PROBLEMS.append(name)


CLOUD = {"cloud_enabled": True, "cloud_base_url": "https://api.deepseek.com",
         "cloud_model": "deepseek-chat", "cloud_api_key": "sk-test",
         "cloud_price_in": 0.27, "cloud_price_out": 1.10}


def build(height):
    root = ctk.CTk()
    root.geometry("1160x%d" % height)
    theme.resolve_fonts(root)
    p = theme.palette("dark")
    panel = SettingsPanel(root, p, mode="lesson", theme_name="dark",
                          on_save=lambda: None, on_close=lambda: None,
                          models=[{"label": "gemma-4-E4B", "id": "gemma"}],
                          model="gemma", voices=[("en", "Aria")], voice="en",
                          cloud=CLOUD, cloud_status="balance ok",
                          on_cloud_check=None, sfx_on=True)
    pad = theme.PAGE_PAD
    panel.place(x=1160 - pad - 320, y=pad,
                relwidth=320 / 1160.0, relheight=(height - 2 * pad) / float(height))
    root.update()
    return root, panel


def bottom_in_panel(panel, widget):
    """Нижний край виджета ВНУТРИ панели (координаты окна, без прокрутки)."""
    top = widget.winfo_rooty() - panel.winfo_rooty()
    return top + widget.winfo_height() <= panel.winfo_height()


print("[1] Секции — в прокрутке, кнопки — вне прокрутки")
root, panel = build(760)
check("у панели есть прокручиваемое тело", hasattr(panel, "body"))
for name, block in (("ОФОРМЛЕНИЕ", panel.theme_frame), ("ЗВУКИ", panel.sfx_frame),
                    ("ОБЛАКО", panel.cloud_frame)):
    check("секция «%s» внутри прокрутки" % name, block.master is panel.body)
check("переключателей режима в панели НЕТ",
      not hasattr(panel, "mode_var") and not hasattr(panel, "mode_frame"))
check("режим панель всё равно помнит", panel.get_mode() == "lesson", panel.get_mode())
panel.set_values(mode="free")
check("set_values меняет сохранённый режим", panel.get_mode() == "free", panel.get_mode())
check("«Сохранить» вне прокрутки", panel.save_btn.master is panel)
check("«Закрыть» вне прокрутки", panel.close_btn.master is panel)
root.destroy()

print("\n[2] Кнопки целиком видны в окне 760 и в минимальном 620")
for height in (760, 620):
    root, panel = build(height)
    check("окно %d: «Закрыть» виден" % height, bottom_in_panel(panel, panel.close_btn))
    check("окно %d: «Сохранить» виден" % height, bottom_in_panel(panel, panel.save_btn))
    root.destroy()

print("\n[3] Содержимое прокрутки выше видимой части")
root, panel = build(620)
canvas = panel.body._parent_canvas
region = canvas.cget("scrollregion")
try:
    total = float(str(region).split()[3])
except Exception:
    total = 0
visible = panel.body._parent_canvas.winfo_height()
check("есть что прокручивать", total > visible, (total, visible))
yview = canvas.yview()
check("прокрутка стоит в начале", abs(yview[0]) < 0.001, yview)
root.destroy()

print("\n" + "=" * 60)
if PROBLEMS:
    print("❌ ПРОБЛЕМЫ: %d" % len(PROBLEMS))
    for p_ in PROBLEMS:
        print("   - " + p_)
    sys.exit(1)
print("✅ ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")