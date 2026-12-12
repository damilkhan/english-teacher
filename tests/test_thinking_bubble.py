# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_THINKING_BUBBLE.PY — облачко над роботом (§161–§162)
# =========================================================
#   python tests\test_thinking_bubble.py     (без окна, без модели, ~1 с)
#
# §161: «когда бот думает — пусть над анимацией робота появится небольшое
# облачко с надписью на английском типа — "wait, i'm thinking"».
# §162: «когда бот подводит итоги урока, облачко должно указывать, что он
# делает на данный момент, а то ученик не поймёт, что урок окончен, и выйдет,
# не дождавшись… надо дать понять, что программа не висит, а происходит тот
# или иной фоновый процесс».
#
# Проверяем без Tk (заглушки Canvas и робота — как в других тестах):
#   1) полоса над роботом заложена в размер холста и в reserve;
#   2) облачко рисуется английским текстом и убирается одной меткой;
#   3) светлая тема — свои цвета;
#   4) «думает» → облачко, ответ пришёл → убрать;
#   5) РАЗНЫЕ процессы — РАЗНЫЕ тексты (итог, урок, пробуждение модели);
#   6) конец ответа модели НЕ стирает чужое облачко (итог урока);
#   7) облачко снимает себя по таймеру (страховка от зависания).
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


class FakeWindow:
    """Заглушка окна: помнит отложенные вызовы (after)."""

    def __init__(self):
        self.jobs = []

    def after(self, delay, fn=None):
        self.jobs.append((delay, fn))
        return len(self.jobs)

    def after_cancel(self, job):
        self.cancelled = getattr(self, "cancelled", [])
        self.cancelled.append(job)

    def run_last(self):
        delay, fn = self.jobs[-1]
        if fn is not None:
            fn()
        return delay


def make_app(text_shown=None):
    """Приложение-заглушка с настоящими методами облачка (§161–§162)."""
    from ui.app import EnglishTeacherApp

    class FakeChar:
        available = True

        def __init__(self):
            self.text = ""
            self.busy = None

        def show_bubble(self, text=None):
            self.text = text
            return True

        def hide_bubble(self):
            self.text = None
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
    app.window = FakeWindow()
    app._character_state = EnglishTeacherApp._character_state.__get__(app)
    app._bubble = EnglishTeacherApp._bubble.__get__(app)
    app._bubble_off = EnglishTeacherApp._bubble_off.__get__(app)
    app._bubble_expire = EnglishTeacherApp._bubble_expire.__get__(app)
    app._thinking_bubble = EnglishTeacherApp._thinking_bubble.__get__(app)
    app._summary_bubble = EnglishTeacherApp._summary_bubble.__get__(app)
    app._set_busy = EnglishTeacherApp._set_busy.__get__(app)
    return app


def main():
    print("=" * 62)
    print("Облачко над роботом: «что я делаю сейчас» (§161–§162)")
    print("=" * 62)

    print("\n[1] Полоса над головой заложена заранее")
    check("BUBBLE_ROOM > 0", int(character.BUBBLE_ROOM) > 0,
          character.BUBBLE_ROOM)
    check("текст по умолчанию английский",
          "thinking" in character.BUBBLE_TEXT.lower()
          and character.BUBBLE_TEXT.startswith("Wait"),
          character.BUBBLE_TEXT)
    char = make_character()
    reserve_w, reserve_h = char.reserve
    check("reserve выше робота на полосу облачка",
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

    print("\n[4] Думает → облачко, ответил → убрать")
    from ui.app import BUBBLE_SUMMARY, BUBBLE_THINKING

    app = make_app()
    app._set_busy(True)                       # модель думает
    check("пока ждём модель — облачко показано",
          app.character.text == BUBBLE_THINKING, app.character.text)
    check("лицо при этом «думает»", app.character.state == "thinking",
          app.character.state)
    app._set_busy(False)                      # ответ пришёл
    check("ответ пришёл — облачко убрано", app.character.text is None,
          app.character.text)

    print("\n[5] Разные процессы — разные тексты (§162)")
    app = make_app()
    app._summary_bubble()
    check("итог урока — своё облачко",
          app.character.text == BUBBLE_SUMMARY, app.character.text)
    check("в тексте итога сказано про результат",
          "result" in BUBBLE_SUMMARY.lower(), BUBBLE_SUMMARY)
    check("текст англоязычный и короткий",
          BUBBLE_SUMMARY.isascii() and len(BUBBLE_SUMMARY.split()) <= 8,
          BUBBLE_SUMMARY)

    app2 = make_app()
    app2._bubble("Wait, I'm getting the lesson ready...")
    check("подготовка урока — свой текст",
          "lesson" in (app2.character.text or ""), app2.character.text)

    print("\n[6] Конец ответа модели НЕ стирает чужое облачко")
    app3 = make_app()
    app3._summary_bubble()                    # показывает «пишу итог»
    app3._set_busy(False)                     # модель закончила отвечать
    check("облачко итога осталось", app3.character.text == BUBBLE_SUMMARY,
          app3.character.text)
    app3._set_busy(True)                      # но «думаю» его заменяет
    check("новый процесс перекрывает старое облачко",
          app3.character.text == BUBBLE_THINKING, app3.character.text)

    print("\n[7] Страховка: облачко снимает себя по таймеру")
    app4 = make_app()
    app4._summary_bubble()
    check("таймер поставлен", bool(app4.window.jobs), app4.window.jobs)
    delay = app4.window.run_last()
    check("ожидание не больше минуты", 0 < delay <= 60000, delay)
    check("по таймеру облачко убрано", app4.character.text is None,
          app4.character.text)

    app5 = make_app()
    app5._summary_bubble()
    token = app5._bubble_token
    app5._set_busy(True)                      # новое облачко перебило старое
    app5._bubble_expire(token)                # старый таймер сработал позже
    check("старый таймер не стирает новое облачко",
          app5.character.text == BUBBLE_THINKING, app5.character.text)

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
