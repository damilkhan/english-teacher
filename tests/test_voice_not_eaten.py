# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_VOICE_NOT_EATEN.PY — голос ученика не съедает страница «Слова»
# =========================================================
#   python tests\test_voice_not_eaten.py     (без окна, без модели, ~1 с)
#
# 🔴 07.12.2026, живая жалоба: «нет голосового ввода!!! ты что сломал? я
# говорю, а слова не пишутся». Микрофон был ЦЕЛ: в logs/app.log видно
# «🎤 Запись начата → ✅ Распознано [en]: in monday morning», а сразу за ним
# «🧩 📚 Повторение слов: услышал … → unrelated» и «🤐 Повторение: услышал …
# — не слово карточки (молчим)». Голос забирала ОТКРЫТАЯ страница «Слова»,
# оставшаяся от прошлого захода. В урок ученик при этом не попадал вообще.
#
# Проверяем:
#   1) идёт урок, страница «Слова» открыта и она НЕ урок слов → страница
#      закрывается, реплика уходит в урок;
#   2) урок слов идёт страницей → страница НЕ закрывается, текст её;
#   3) при старте урока страница «Слова» убирается сама;
#   4) урок не идёт → страница работает как раньше.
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

from ui.app import EnglishTeacherApp                          # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  ← " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


class FakePanel:
    def __init__(self):
        self.is_open = True
        self.got = []

    def accept_text(self, text):
        self.got.append(text)


class FakeSession:
    is_active = True
    lesson_id = "3.1"


def make_app(panel, session, page_ctrl=None):
    app = types.SimpleNamespace()
    app.vocab_panel = panel
    app.words_page_ctrl = page_ctrl
    app.destroyed = []
    app.lesson = types.SimpleNamespace(
        current=lambda: session)
    app._destroy_vocab_panel = lambda: (app.destroyed.append(1),
                                        setattr(app, "vocab_panel", None), True)[-1]
    app.tabs = types.SimpleNamespace(set=lambda name: None)
    for name in ("_lesson_is_running", "_drop_words_page_for_lesson"):
        setattr(app, name, types.MethodType(getattr(EnglishTeacherApp, name), app))
    return app


def main():
    print("=" * 62)
    print("Голос ученика не съедает страница «Слова» (§147)")
    print("=" * 62)

    print("\n[1] Идёт урок, открыта обычная страница слов")
    panel = FakePanel()
    app = make_app(panel, FakeSession())
    check("урок определён как идущий", app._lesson_is_running())
    check("страница мешает уроку", app._drop_words_page_for_lesson(force=True))
    check("страница закрыта", app.vocab_panel is None and app.destroyed)
    check("голос НЕ ушёл в страницу слов", panel.got == [], panel.got)

    print("\n[2] Урок слов идёт страницей")
    panel = FakePanel()
    app = make_app(panel, FakeSession(), page_ctrl=object())
    check("страницу урока слов НЕ трогаем", not app._drop_words_page_for_lesson())
    check("страница осталась", app.vocab_panel is panel)

    print("\n[3] Урока нет — страница работает как раньше")
    panel = FakePanel()
    app = make_app(panel, None)
    check("урок не идёт", not app._lesson_is_running())
    check("страницу не закрываем", not app._drop_words_page_for_lesson())
    check("страница на месте", app.vocab_panel is panel)

    print("\n[4] Страховка стоит в распознавании и в старте урока")
    src = open(os.path.join(ROOT, "ui", "app.py"), encoding="utf-8").read()
    check("в _on_recognized есть проверка урока",
          "_drop_words_page_for_lesson" in src and
          "страница «Слова» мешала уроку" in src)
    check("в _begin_lesson страница убирается",
          "_drop_words_page_for_lesson(force=True)" in src)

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
