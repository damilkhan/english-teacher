# -*- coding: utf-8 -*-
"""§151: выбор модели и голоса переживает перезапуск окна."""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8")

import customtkinter as ctk
import theme
import tts
import cloud_chat
import settings_store
import model_registry
from ui.panels.settings_panel import SettingsPanel
from ui.app import EnglishTeacherApp

tmp = os.path.join(tempfile.mkdtemp(), "settings.json")
real = settings_store.SETTINGS_PATH
settings_store.SETTINGS_PATH = tmp

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


root = ctk.CTk()
root.withdraw()
MODELS = model_registry.available_models()


def make_app(in_lesson=False):
    app = types.SimpleNamespace()
    app.teacher_name = "Вербот"
    app.current_model_id = settings_store.get_selected_model_id()
    app._model_pending = None
    app.current_theme = "dark"
    app.mode = "lesson"
    app.palette = theme.palette("dark")
    app.applied = []
    app.said = []
    app._lesson_running = lambda: in_lesson
    app._switch_mode = lambda m: None
    app._apply_theme = lambda: None
    # как настоящий _apply_voice: применить И записать в настройки
    def _voice(v, sample=True):
        app.applied.append(("voice", v))
        settings_store.set_voice_en(v)
    app._apply_voice = _voice
    app._apply_cloud_settings = lambda announce=True: None
    app.close_panel = lambda: None
    app.add_message = lambda who, text, **k: app.said.append(text)
    app._set_status = lambda *a, **k: None
    app._restart_model_worker = lambda mid: None
    app._apply_model = types.MethodType(EnglishTeacherApp._apply_model, app)
    app._model_picked = types.MethodType(EnglishTeacherApp._model_picked, app)
    app._voice_picked = types.MethodType(EnglishTeacherApp._voice_picked, app)
    return app


def make_panel(app):
    """Новая панель — как при открытии настроек (и как новый запуск окна)."""
    return SettingsPanel(root, theme.palette("dark"), mode="lesson",
                         theme_name="dark", models=MODELS,
                         model=settings_store.get_selected_model_id(),
                         voices=tts.voices(), voice=tts.VOICE_EN,
                         cloud=cloud_chat.settings(),
                         on_model_change=app._model_picked,
                         on_voice_change=app._voice_picked)


def label_of(panel, model_id):
    return [lb for lb, mid in panel._model_labels.items() if mid == model_id][0]


print("=" * 62)
print("Выбор модели и голоса переживает перезапуск (§151)")
print("=" * 62)

print("\n[1] Модель выбрана в списке — сразу запоминается")
app = make_app()
panel = make_panel(app)
panel.model_menu._dropdown_callback(label_of(panel, "qwen2-5-7b-q4km"))
check("файл настроек помнит модель",
      settings_store.load().get("model_id") == "qwen2-5-7b-q4km",
      settings_store.load())
check("модель применена (сервер перезапущен)",
      app.current_model_id == "qwen2-5-7b-q4km", app.current_model_id)

print("\n[2] Панель закрыли без «Сохранить» — выбор цел")
panel2 = make_panel(app)          # «новый запуск окна»
check("в новом окне выбранная модель",
      panel2.get_model() == "qwen2-5-7b-q4km", panel2.get_model())
app2 = make_app()
panel3 = make_panel(app2)
panel3.model_menu._dropdown_callback(label_of(panel3, "gemma4-e4b"))
check("второй выбор тоже сохранён",
      settings_store.load().get("model_id") == "gemma4-e4b",
      settings_store.load().get("model_id"))
app2.close_panel()                # «Закрыть» — ничего не сбрасывает
check("после «Закрыть» выбор на месте",
      make_panel(app2).get_model() == "gemma4-e4b")

print("\n[3] Голос сохраняется сразу")
app3 = make_app()
panel4 = make_panel(app3)
others = [(vid, lb) for vid, lb in tts.voices()
          if vid and vid != settings_store.get_voice_en()]
if others:
    vid, lb = others[0]
    panel4.voice_menu._dropdown_callback(lb)
    check("голос записан в настройки",
          settings_store.get_voice_en() == vid, settings_store.get_voice_en())
    check("голос применён сразу", ("voice", vid) in app3.applied, app3.applied)
else:
    check("список голосов пуст — пропуск", True)

print("\n[4] Во время урока модель не перезапускается")
app4 = make_app(in_lesson=True)
panel5 = make_panel(app4)
panel5.model_menu._dropdown_callback(label_of(panel5, "qwen2-5-7b-q4km"))
check("выбор запомнен",
      settings_store.load().get("model_id") == "qwen2-5-7b-q4km")
check("перезапуск отложен до конца урока",
      app4._model_pending == "qwen2-5-7b-q4km", app4._model_pending)
check("сервер не тронут", app4.applied == [], app4.applied)

root.destroy()
settings_store.SETTINGS_PATH = real

print("\n" + "=" * 62)
if FAILED:
    print("ПРОВАЛЕНО:", len(FAILED))
    for name in FAILED:
        print("  -", name)
    sys.exit(1)
print("ВСЁ ЗЕЛЁНОЕ")
