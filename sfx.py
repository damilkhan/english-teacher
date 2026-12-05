# -*- coding: utf-8 -*-
# =========================================================
# SFX.PY — короткие звуки приложения (просьба ученика 05.12.2026)
# =========================================================
# Ученик попросил: звук при нажатии кнопок, ОДИН звук на верный ответ,
# ПОХОЖИЙ, но другой — на промах, отдельный — на конец урока.
#
# Как сделано: звуки НЕ лежат в git и не качаются из сети. Модуль сам
# синтезирует короткие WAV в data/sfx/ при первом обращении и проигрывает
# их асинхронно (winsound на Windows). Нет звуковой карты, нет winsound,
# звук выключен в настройках — просто тихо молчим, приложение не падает.
#
# Проверяется тестом tests/test_sfx.py (генерация файлов, без звука).
# =========================================================

import math
import os
import struct
import time
import wave

ROOT = os.path.dirname(os.path.abspath(__file__))
SFX_DIR = os.path.join(ROOT, "data", "sfx")

RATE = 22050          # частота дискретизации: хватает для коротких сигналов
# Громкость задана в долях полной шкалы; клики тихие, ответы — заметнее.
TONES = {
    # --- клик по кнопке: самый короткий и тихий ---
    # 🔴 05.12.2026 (живая проверка): было 30 мс и 15 % громкости — ученик
    # щелчка НЕ СЛЫШАЛ. Стало 70 мс и 50 %: короткий «тик» из двух нот,
    # слышно, но не бьёт по ушам при частых нажатиях.
    "click": (0.50, [(1250, 0.030), (880, 0.040)]),
    # --- верно: вверх (мажорная терция) ---
    "good": (0.42, [(660, 0.080), (990, 0.130)]),
    # --- промах: вниз, ТА ЖЕ «краска», только обратный ход ---
    "miss": (0.42, [(560, 0.090), (374, 0.150)]),
    # --- урок сдан: три ноты вверх ---
    "done": (0.48, [(523, 0.090), (659, 0.090), (784, 0.210)]),
    # --- запись: старт/стоп (тихие, чтобы не лезли в микрофон) ---
    "record_on": (0.22, [(880, 0.045)]),
    "record_off": (0.22, [(620, 0.045)]),
    # --- слово выучено ---
    "learned": (0.45, [(784, 0.080), (1047, 0.080), (1319, 0.180)]),
}

_enabled = True          # выключатель из настроек
_installed = False       # перехват кнопок уже включён
_last_click = 0.0        # защита от «пулемёта» при дребезге нажатий
CLICK_GAP = 0.05         # не чаще 20 кликов в секунду
_ready = {}              # имя -> путь к готовому WAV


# ---------------------------------------------------------
# Синтез
# ---------------------------------------------------------
def _wave_samples(freq, seconds, volume):
    """Одна нота: синус с мягкой атакой и затуханием (без щелчков)."""
    count = max(1, int(RATE * seconds))
    attack = max(1, int(RATE * 0.006))     # 6 мс
    release = max(1, int(RATE * 0.030))    # 30 мс
    out = []
    for i in range(count):
        t = i / float(RATE)
        # лёгкая вторая гармоника: звук «стеклянный», а не писк
        value = math.sin(2.0 * math.pi * freq * t)
        value += 0.25 * math.sin(4.0 * math.pi * freq * t)
        value /= 1.25
        edge = 1.0
        if i < attack:
            edge = i / float(attack)
        elif i > count - release:
            edge = max(0.0, (count - i) / float(release))
        out.append(value * volume * edge)
    return out


def _write_wav(path, notes, volume):
    """Собрать WAV из нот [(частота, длительность)]."""
    samples = []
    for freq, seconds in notes:
        samples.extend(_wave_samples(freq, seconds, volume))
    data = b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767))
                    for s in samples)
    tmp = path + ".tmp"
    with wave.open(tmp, "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(RATE)
        fh.writeframes(data)
    os.replace(tmp, path)
    return path


def build(name, force=False):
    """Путь к WAV для звука `name` (создаёт файл при первом обращении)."""
    key = str(name or "")
    if key not in TONES:
        return ""
    if not force and key in _ready and os.path.exists(_ready[key]):
        return _ready[key]
    path = os.path.join(SFX_DIR, "%s.wav" % key)
    if force or not os.path.exists(path):
        try:
            os.makedirs(SFX_DIR, exist_ok=True)
            volume, notes = TONES[key]
            _write_wav(path, notes, volume)
        except Exception as exc:                # noqa: BLE001
            print("⚠️ Звук %s не собрался: %s" % (key, exc))
            return ""
    _ready[key] = path
    return path


def build_all(force=False):
    """Собрать все звуки разом (вызывается один раз при старте окна)."""
    return {name: build(name, force=force) for name in TONES}


# ---------------------------------------------------------
# Проигрывание
# ---------------------------------------------------------
def set_enabled(on):
    """Включить/выключить звуки (значение из настроек)."""
    global _enabled
    _enabled = bool(on)
    return _enabled


def enabled():
    return bool(_enabled)


def play(name):
    """Проиграть звук. True — сигнал ушёл в устройство, False — молчали."""
    if not _enabled:
        return False
    path = build(name)
    if not path:
        return False
    try:
        import winsound
    except Exception:                           # не Windows — молчим
        return False
    try:
        winsound.PlaySound(path, winsound.SND_FILENAME
                           | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except Exception as exc:                    # noqa: BLE001
        print("⚠️ Звук %s не проигрался: %s" % (name, exc))
        return False


def click():
    """Щелчок по кнопке (с защитой от дребезга)."""
    global _last_click
    if not _enabled:
        return False          # выключено — даже метку не трогаем
    now = time.monotonic()
    if now - _last_click < CLICK_GAP:
        return False
    _last_click = now
    return play("click")


def install_ctk(ctk_module):
    """Повесить щелчок на ВСЕ кнопки приложения (одно место на весь проект).

    Перехватываем CTkButton.__init__: каждую кнопку — свой <Button-1>. Так
    звук получают и кнопки панелей (карта, слова, настройки), и нижние.
    Второй раз не ставим: модуль класс может быть создан заново (тесты).
    """
    global _installed
    if _installed:
        return False
    base = getattr(ctk_module, "CTkButton", None)
    if base is None or getattr(base, "_sfx_hooked", False):
        return False
    original = base.__init__

    def patched(self, *args, **kwargs):
        original(self, *args, **kwargs)
        try:
            self.bind("<Button-1>", lambda _e: click(), add="+")
        except Exception:
            pass

    base.__init__ = patched
    base._sfx_hooked = True
    _installed = True
    return True
