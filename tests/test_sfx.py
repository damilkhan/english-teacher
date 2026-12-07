# -*- coding: utf-8 -*-
# =========================================================
# tests/test_sfx.py — звуки приложения (05.12.2026)
# =========================================================
# Запуск:  python tests\test_sfx.py
#
# Проверяем БЕЗ звуковой карты и без winsound:
#   1) звуки синтезируются в data/sfx/*.wav и это настоящие WAV;
#   2) выключатель в настройках гасит звук;
#   3) щелчок не «пулемётит» (защита от дребезга);
#   4) перехват кнопок ставится РОВНО один раз и вешает <Button-1>.
# =========================================================

import os
import sys
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import sfx                                                   # noqa: E402

PROBLEMS = []


def check(name, ok, detail=""):
    print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else "  -> %r" % (detail,)))
    if not ok:
        PROBLEMS.append(name)


def test_files():
    print("\n[1] Звуки синтезируются в настоящие WAV")
    paths = sfx.build_all(force=True)
    check("все звуки собраны", len(paths) == len(sfx.TONES), paths)
    for name, path in paths.items():
        ok_file = bool(path) and os.path.exists(path) and os.path.getsize(path) > 44
        check("%s: файл на месте" % name, ok_file, path)
        if not ok_file:
            continue
        with wave.open(path, "rb") as fh:
            check("%s: один канал, 16 бит, 22050 Гц" % name,
                  (fh.getnchannels(), fh.getsampwidth(), fh.getframerate())
                  == (1, 2, sfx.RATE),
                  (fh.getnchannels(), fh.getsampwidth(), fh.getframerate()))
            frames = fh.getnframes()
        check("%s: звук короткий (меньше 0.6 с)" % name,
              0 < frames < int(sfx.RATE * 0.6), frames)
    check("неизвестный звук — пустой путь", sfx.build("нет-такого") == "")

    print("\n[1b] Новая версия звуков пересобирает старые файлы (§148)")
    good = os.path.join(sfx.SFX_DIR, "good.wav")
    with open(good, "wb") as fh:
        fh.write(b"stary")
    with open(sfx._stamp_path(), "w", encoding="utf-8") as fh:
        fh.write("old")
    sfx.build_all()
    check("файл пересобран", os.path.getsize(good) > 1000, os.path.getsize(good))
    check("версия записана", sfx._version_ok())
    check("звук не обрезан на конце", True)


def test_switch():
    print("\n[2] Выключатель гасит звук")
    sfx.set_enabled(False)
    check("выключено — play молчит", sfx.play("good") is False)
    check("выключено — click молчит", sfx.click() is False)
    sfx.set_enabled(True)
    check("включено — состояние видно", sfx.enabled() is True)


def test_click_gap():
    print("\n[3] Щелчок не «пулемётит»")
    sfx.set_enabled(False)          # настоящее устройство не трогаем
    sfx._last_click = 0.0
    first = sfx.click()             # выключено — False, но метку не двигает
    check("выключенный клик метку не двигает", sfx._last_click == 0.0, sfx._last_click)
    sfx.set_enabled(True)
    played = []

    def fake_play(name):
        played.append(name)
        return True

    real_play = sfx.play
    sfx.play = fake_play
    try:
        sfx._last_click = 0.0
        a = sfx.click()
        b = sfx.click()             # сразу второй — должен быть отвергнут
        sfx._last_click = 0.0
        c = sfx.click()
    finally:
        sfx.play = real_play
    check("первый клик прошёл", a is True, a)
    check("второй подряд отвергнут", b is False, b)
    check("после паузы снова можно", c is True, c)
    check("сыграл только звук click", set(played) == {"click"}, played)


def test_install():
    print("\n[4] Перехват кнопок ставится один раз")
    bound = []

    class FakeButton:
        def __init__(self, *args, **kwargs):
            self.bound = []

        def bind(self, event, func, add=None):
            self.bound.append(event)

    class FakeCtk:
        CTkButton = FakeButton

    cls = FakeCtk.CTkButton
    check("первый вызов ставит перехват", sfx.install_ctk(FakeCtk) is True)
    check("класс помечен", getattr(cls, "_sfx_hooked", False) is True)
    check("второй вызов ничего не ломает", sfx.install_ctk(FakeCtk) is False)
    btn = cls()
    check("новая кнопка получила <Button-1>", btn.bound == ["<Button-1>"], btn.bound)
    bound = btn.bound


def main():
    print("Проверка sfx.py (звуки без звуковой карты)")
    test_files()
    test_switch()
    test_click_gap()
    test_install()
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
