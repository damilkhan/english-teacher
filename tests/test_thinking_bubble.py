# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_THINKING_BUBBLE.PY — облачко «думаю» над роботом (§161)
# =========================================================
#   python tests\test_thinking_bubble.py     (без окна, без модели, ~1 с)
#
# Просьба ученика 12.12.2026: «когда бот думает — пусть над анимацией робота
# появится небольшое облачко с надписью на английском типа — "wait, i'm
# thinking"».
#
# Проверяем без Tk (заглушка Canvas — как в других тестах):
#   1) полоса над роботом заложена в размер холста и в reserve (окно не
#      прыгает, когда облачко появляется);
#   2) облачко рисуется текстом ИМЕННО на английском и с меткой bubble;
#   3) hide_bubble убирает его одной меткой;
#   4) приложение показывает облачко, пока «думает» (busy), и убирает после.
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

import character                                               # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


class FakeCanvas:
    """Заглушка Canvas: запоминает, что нарисовали и что удалили."""

    def __init__(self, bg="#1A1E2A"):
        self.bg = bg
        self.created = []
        self.deleted = []

    def cget(self, key):
        if key == "bg":
            return self.bg
        raise KeyError(key)

    def delete(self, tag):
        self.deleted.append(tag)

    def _add(self, kind, kwargs):
        self.created.append((kind, kwargs))

    def create_polygon(self, *args, **kwargs):
        self._add("polygon", kwargs)

    def create_oval(self, *args, **kwargs):
        self._add("oval", kwargs)

    def create_text(self, *args, **kwargs):
        self._add("text", kwargs)

    def create_image(self, *args, **kwargs):
        self._add("image", kwargs)

    def itemconfigure(self, *args, **kwargs):
        pass


def make_character(bg="#1A1E2A"):
    """Робот без окна: только то, что нужно облачку."""
    char = character.Character.__new__(character.Character)
    char.canvas = FakeCanvas(bg)
    char._bubble_room = character.BUBBLE_ROOM
    char._canvas_size = (170, 160 + character.BUBBLE_ROOM)
    char._bubble_on = False
    char._bubble_text = character.BUBBLE_TEXT
    char.gap = 0
    char._inset_right = 0
    char.width = 170
    char.height = 160
    return char


def main():
    print("=" * 62)
    print("Облачко «думаю» над роботом (§161)")
    print("=" * 62)

    print("\n[1] Полоса над головой заложена заранее")
    check("BUBBLE_ROOM > 0", int(character.BUBBLE_ROOM) > 0,
          character.BUBBLE_ROOM)
    check("текст облачка английский",
          "thinking" in character.BUBBLE_TEXT.lower()
          and character.BUBBLE_TEXT.startswith("Wait"),
          character.BUBBLE_TEXT)
    char = make_character()
    reserve_w, reserve_h = char.reserve
    check("reserve выше робота на полосу облачка",
          reserve_h == char.height + char._bubble_room or
          reserve_h > char.height, (reserve_h, char.height))

    print("\n[2] Показ и скрытие")
    char.canvas.created = []
    check("show_bubble вернул True", char.show_bubble() is True)
    check("облачко помечено видимым", char.bubble_visible)
    texts = [k for kind, k in char.canvas.created if kind == "text"]
    check("текст нарисован", len(texts) == 1, len(texts))
    check("текст = «Wait, I'm thinking...»",
          texts and texts[0].get("text") == character.BUBBLE_TEXT, texts)
    check("у всех элементов метка bubble",
          all(str(k.get("tags")) == "bubble"
              for _, k in char.canvas.created), char.canvas.created[:2])
    check("рисовали контур и хвостик",
          any(kind == "polygon" for kind, _ in char.canvas.created)
          and any(kind == "oval" for kind, _ in char.canvas.created),
          [kind for kind, _ in char.canvas.created])

    check("hide_bubble вернул True", char.hide_bubble() is True)
    check("облачко больше не видно", not char.bubble_visible)
    check("удалено по метке bubble", "bubble" in char.canvas.deleted,
          char.canvas.deleted)

    print("\n[3] Светлая тема — свой цвет (не белый текст на белом)")
    light = make_character(bg="#F4F5FB")
    light.show_bubble()
    fill, outline, ink = light._bubble_colors()
    check("цвета подобраны", bool(fill) and bool(outline) and bool(ink),
          (fill, outline, ink))
    check("на светлом фоне текст тёмный", ink.lower() != "#e7e9f0", ink)

    print("\n[4] Приложение: думает → облачко, ответил → убрать")
    from ui.app import EnglishTeacherApp

    class FakeChar:
        available = True

        def __init__(self):
            self.shown = 0
            self.hidden = 0
            self.busy = None

        def show_bubble(self):
            self.shown += 1
            return True

        def hide_bubble(self):
            self.hidden += 1
            return True

        def set_state(self, state):
            self.busy = state
            return True

        @property
        def state(self):
            return self.busy

    app = types.SimpleNamespace()
    app.character = FakeChar()
    app.input_bar = types.SimpleNamespace(set_busy=lambda v: None)
    app._character_state = EnglishTeacherApp._character_state.__get__(app)
    app._thinking_bubble = EnglishTeacherApp._thinking_bubble.__get__(app)
    EnglishTeacherApp._set_busy(app, True)       # модель думает
    check("пока ждём модель — облачко показано", app.character.shown == 1,
          app.character.shown)
    check("лицо при этом «думает»", app.character.state == "thinking",
          app.character.state)
    EnglishTeacherApp._set_busy(app, False)      # ответ пришёл
    check("ответ пришёл — облачко убрано", app.character.hidden == 1,
          app.character.hidden)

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
