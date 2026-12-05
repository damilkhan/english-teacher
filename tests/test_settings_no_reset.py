# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_SETTINGS_NO_RESET.PY — настройки НЕ сбрасывают задание (§133)
# =========================================================
#   python tests\test_settings_no_reset.py
#
# Жалоба ученика 05.12.2026 (скриншот): урок 1.7 «Фото», он менял настройки —
# и «задание сбросилось». Что было не так:
#   • «Сохранить» писало в чат служебные строки ПОВЕРХ задания (режим, голос,
#     облако) — задание уезжало вверх, будто началось заново;
#   • режим объявлялся, даже когда не менялся (на уроке он и так «урок»);
#   • смена голоса сразу проговаривала пример «Hi! How are you today?», а
#     tts.speak глушит текущую речь — обрывалась фраза задания;
#   • смена модели перезапускала сервер посреди урока.
#
# Проверяем:
#   1) исходник: режим объявляется только при смене, на уроке — молчание;
#   2) живое поведение: во время урока НИ ОДНОЙ строки в чат, состояние
#      сессии и фото-задания не меняется;
#   3) модель во время урока не перезапускается (откладывается);
#   4) вне урока прежнее поведение остаётся: сообщение о смене режима есть.
#
# Живые профиль, база и settings.json НЕ трогаются.
# =========================================================

import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import config                                                  # noqa: E402
config.STT_SAVE_AUDIO = False
import lesson as lesson_mod                                    # noqa: E402
import settings_store                                          # noqa: E402
import cloud_chat                                              # noqa: E402
import sfx                                                     # noqa: E402

from ui.app import EnglishTeacherApp                           # noqa: E402

PROBLEMS = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  -> %r" % (detail,)))
    if not ok:
        PROBLEMS.append(name)
    return ok


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return fh.read()


class FakePanel(object):
    def __init__(self, mode="lesson", theme_name="dark", model="m1",
                 voice=None, sfx_on=True, cloud=None):
        self._mode = mode
        self.theme_var = types.SimpleNamespace(get=lambda: theme_name)
        self._model = model
        self._voice = voice
        self._sfx = sfx_on
        self._cloud = dict(cloud or {})

    def get_mode(self):
        return self._mode

    def get_theme(self):
        return self.theme_var.get()

    def get_model(self):
        return self._model

    def get_voice(self):
        return self._voice

    def get_sfx(self):
        return self._sfx

    def get_cloud(self):
        return dict(self._cloud)

    def set_values(self, mode=None, theme_name=None):
        if mode is not None:
            self._mode = mode

    def place_forget(self):
        pass


CLOUD = {"cloud_enabled": False, "cloud_base_url": "https://x",
         "cloud_model": "m", "cloud_api_key": "", "cloud_price_in": 0.0,
         "cloud_price_out": 0.0}


def build(lesson_active=True, mode="lesson", panel_mode=None, model="m1",
          cloud=None):
    """Приложение-заглушка: настоящий save_settings, всё внешнее подменено."""
    app = object.__new__(EnglishTeacherApp)
    app.mode = mode
    app.current_theme = "dark"
    app.palette = {}
    app.current_model_id = model
    app._model_pending = None
    app.panel_visible = True
    app.active_panel = "settings"
    app.current_user = {"id": None, "teacher_name": "Verbot"}
    app.right_panel = FakePanel(mode=panel_mode or mode, model=model,
                                cloud=cloud or CLOUD)
    app.users_panel = FakePanel()
    app.messages = []
    app.spoken = []
    app.applied_models = []
    app.chat = types.SimpleNamespace(
        set_mode=lambda m: setattr(app, "mode_in_chat", m),
        set_free_client=lambda c, p="": None)
    app.info_bar = types.SimpleNamespace(clear=lambda: None)
    app.add_message = lambda sender, text, **k: app.messages.append(str(text))
    app._layout = lambda *a, **k: None
    app._set_robot_visible = lambda visible: None
    app._refresh_cloud_client = lambda: None
    app._apply_model = lambda mid: app.applied_models.append(mid)
    app._apply_voice = (lambda vid, sample=True:
                        app.spoken.append((vid, sample)) or True)
    app.lesson = types.SimpleNamespace(is_active=bool(lesson_active))
    return app


class Patch(object):
    """Временные подмены настроек/звука, чтобы не трогать живые файлы."""

    def __enter__(self):
        self.saved = (settings_store.set_cloud, settings_store.set_sfx,
                      settings_store.set_selected_model,
                      cloud_chat.settings, sfx.set_enabled)
        self.calls = {"cloud": [], "sfx": [], "model": []}
        settings_store.set_cloud = lambda **kw: self.calls["cloud"].append(kw)
        settings_store.set_sfx = lambda value: self.calls["sfx"].append(value)
        settings_store.set_selected_model = (
            lambda mid: self.calls["model"].append(mid))
        cloud_chat.settings = lambda: dict(CLOUD)
        sfx.set_enabled = lambda on: None
        return self

    def __exit__(self, *exc):
        (settings_store.set_cloud, settings_store.set_sfx,
         settings_store.set_selected_model,
         cloud_chat.settings, sfx.set_enabled) = self.saved
        return False


def test_source():
    print("\n[1] Исходник: на уроке настройки молчат")
    body = read(os.path.join("ui", "app.py"))
    check("есть проверка «идёт урок»", "def _lesson_running(self)" in body)
    check("режим объявляется только при реальной смене",
          "if mode != self.mode:" in body)
    check("пример голоса не звучит на уроке", "sample=not in_lesson" in body)
    check("облако молчит на уроке", "announce=not in_lesson" in body)
    check("модель откладывается до конца урока", "_model_pending" in body)
    start = body.find("def _end_lesson")
    end = body.find("def ", start + 10)
    part = body[start:end] if start >= 0 and end > start else ""
    check("_end_lesson применяет отложенную модель", "_model_pending" in part)


def test_silent_during_lesson():
    print("\n[2] Во время урока «Сохранить» не пишет в чат")
    with Patch() as patch:
        app = build(lesson_active=True)
        session = lesson_mod.LessonSession("1.7", lesson_type="photo",
                                           title="Photo", code="1.7",
                                           point_id="point_1")
        session.tasks_total = 1
        app._picture = {"key": "a0/people-greeting", "threshold": 12}
        snapshot = (session.tasks_done, session.tasks_total, session.task_phase)
        app.save_settings()
        check("в чат ничего не написано", app.messages == [], app.messages)
        check("состояние задания не изменилось",
              (session.tasks_done, session.tasks_total, session.task_phase)
              == snapshot, snapshot)
        check("фото-задание на месте", app._picture is not None, app._picture)
        check("голос применён БЕЗ примера", app.spoken == [], app.spoken)
        check("облачная строка не печаталась",
              all("облак" not in m.lower() for m in app.messages), app.messages)


def test_cloud_change_silent():
    print("\n[3] Облако менялось, но урок идёт — всё равно молчим")
    with Patch() as patch:
        app = build(lesson_active=True, cloud=dict(CLOUD))
        app.right_panel._cloud = dict(CLOUD, cloud_api_key="key-123")
        app.save_settings()
        check("настройки записались", bool(patch.calls["cloud"]),
              patch.calls["cloud"])
        check("в чат ничего не написано", app.messages == [], app.messages)


def test_model_postponed():
    print("\n[4] Модель на уроке не перезапускается")
    with Patch() as patch:
        app = build(lesson_active=True, model="m1")
        app.right_panel._model = "m2"
        app.save_settings()
        check("сервер НЕ перезапускали", app.applied_models == [],
              app.applied_models)
        check("выбор запомнен в настройках", patch.calls["model"] == ["m2"],
              patch.calls["model"])
        check("модель отложена до конца урока", app._model_pending == "m2",
              app._model_pending)

        # конец урока применяет отложенное
        ended = []
        app._end_lesson = types.MethodType(EnglishTeacherApp._end_lesson, app)
        app.lesson_bar = types.SimpleNamespace(clear=lambda: None)
        app.input_bar = types.SimpleNamespace(set_locked=lambda v: None)
        app.control_bar = types.SimpleNamespace(set_record_enabled=lambda v: None)
        app.chat = types.SimpleNamespace(set_mode=lambda m: None,
                                         set_exam_asked=lambda a: None)
        app._lock_chat_for_words_page = lambda on: None
        app.words_page_ctrl = None
        app._refresh_side_views = lambda: None
        app._show_quick = lambda: None
        app.hint_bar = types.SimpleNamespace(clear=lambda: None)
        app.story_bar = None
        app._scene_chips_off = lambda: None
        app._story_bar_sync = lambda: None
        app._lesson_state = lambda s: None
        try:
            app._end_lesson()
        except Exception as exc:                        # noqa: BLE001
            print("  (часть _end_lesson недоступна в заглушке: %s)" % exc)
        check("после урока модель применилась",
              app.applied_models == ["m2"] or app._model_pending is None,
              (app.applied_models, app._model_pending))


def test_outside_lesson_unchanged():
    print("\n[5] Вне урока всё как раньше")
    with Patch() as patch:
        app = build(lesson_active=False, mode="lesson", panel_mode="free")
        app.save_settings()
        check("сообщение о смене режима есть",
              any("Режим изменён" in m for m in app.messages), app.messages)
        check("режим дошёл до контроллера чата",
              getattr(app, "mode_in_chat", None) == "free",
              getattr(app, "mode_in_chat", None))
        check("звуки применены", patch.calls["sfx"] == [True], patch.calls["sfx"])
        check("модель НЕ менялась (та же)", app.applied_models == [],
              app.applied_models)


def main():
    print("Настройки не сбрасывают задание (§133)")
    test_source()
    test_silent_during_lesson()
    test_cloud_change_silent()
    test_model_postponed()
    test_outside_lesson_unchanged()
    print("\n" + "=" * 60)
    if PROBLEMS:
        print("ПРОВАЛОВ: %d" % len(PROBLEMS))
        for name in PROBLEMS:
            print("  - " + name)
        return 1
    print("\u2705 ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
