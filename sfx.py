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
import random
import struct
import time
import wave

ROOT = os.path.dirname(os.path.abspath(__file__))
SFX_DIR = os.path.join(ROOT, "data", "sfx")

RATE = 22050          # частота дискретизации: хватает для коротких сигналов
# Громкость задана в долях полной шкалы; клики тихие, ответы — заметнее.
# Рецепты звуков (§148). Каждая нота — (частота, задержка от начала).
# Колокольчик сам делает затухание, поэтому длительность задаётся задержкой
# последней ноты + хвост 0.26 с (все звуки короче 0.6 с — требование теста).
TONES = {
    # --- клик по кнопке: короткий «тук», не нота ---
    "click": {"vol": 0.50, "kind": "tick", "echo": False},
    # --- верно: две ноты вверх, мягкий колокольчик (A5 -> E6) ---
    "good": {"vol": 0.55, "notes": [(880.00, 0.000), (1318.51, 0.085)]},
    # --- промах: те же ноты вниз, но ГЛУШЕ (мягче, без звона) ---
    "miss": {"vol": 0.50, "notes": [(587.33, 0.000), (440.00, 0.095)],
             "muffle": True},
    # --- урок сдан: три ноты вверх (G5 -> B5 -> D6) ---
    "done": {"vol": 0.55, "notes": [(783.99, 0.000), (987.77, 0.090),
                                    (1174.66, 0.180)]},
    # --- запись: старт/стоп, тихие и короткие ---
    "record_on": {"vol": 0.30, "notes": [(1046.50, 0.000)], "echo": False},
    "record_off": {"vol": 0.30, "notes": [(783.99, 0.000)], "echo": False},
    # --- слово выучено: четыре ноты «искрами» (G5 -> C6 -> E6 -> G6) ---
    "learned": {"vol": 0.55, "notes": [(783.99, 0.000), (1046.50, 0.070),
                                       (1318.51, 0.140), (1567.98, 0.210)]},
}

_enabled = True          # выключатель из настроек
_installed = False       # перехват кнопок уже включён
_last_click = 0.0        # защита от «пулемёта» при дребезге нажатий
CLICK_GAP = 0.05         # не чаще 20 кликов в секунду
_ready = {}              # имя -> путь к готовому WAV


# ---------------------------------------------------------
# Синтез
# ---------------------------------------------------------
# 🔴 §148 (07.12.2026). Жалоба ученика: «какое-то однобитное пиликанье».
# Причина была не в битности, а в синтезе: чистая синусоида, обрубленная
# через 30-40 мс. Такой звук физически слышится как писк.
# Теперь:
#   • КОЛОКОЛЬЧИК — частотная модуляция (FM) + экспоненциальное затухание:
#     звук «тает», как маримба или колокольчик, а не обрывается;
#   • ЩЕЛЧОК — короткий шумовой всплеск через фильтр: звук нажатия, не нота;
#   • ЭХО — три затухающих отражения (комната), чтобы звуки не были «в лоб»;
#   • нормировка по пику и плавный вход/выход — без щелчков на краях.

_ECHO = ((0.021, 0.28), (0.037, 0.18), (0.056, 0.11))


def _bell(freq, seconds, amp, muffle=False):
    """Одна нота-колокольчик: FM-синтез с затуханием (звук «тает»)."""
    count = max(1, int(RATE * seconds))
    attack = max(1, int(RATE * 0.004))      # 4 мс — мягкий вход
    index = 0.9 if muffle else 1.9          # «глухой» промах, «звонкий» успех
    ratio = 2.0 if not muffle else 1.5
    body = 0.16 if not muffle else 0.08
    out = []
    for i in range(count):
        t = i / float(RATE)
        # модулятор ТОЖЕ затухает: в начале звук ярче, в конце — мягче
        mod = math.sin(2.0 * math.pi * freq * ratio * t) * index * \
            math.exp(-t / (seconds * 0.30))
        value = math.sin(2.0 * math.pi * freq * t + mod)
        value += body * math.sin(4.0 * math.pi * freq * t) * math.exp(
            -t / (seconds * 0.18))
        env = math.exp(-t / (seconds * 0.42))
        if i < attack:
            env *= i / float(attack)
        out.append(value * env * amp)
    return out


def _tick(seconds, amp):
    """Щелчок: короткий шумовой всплеск, сглаженный фильтром (не нота)."""
    count = max(1, int(RATE * seconds))
    rnd = random.Random(20261207)      # одинаковый щелчок каждый раз
    out = []
    low = 0.0
    for i in range(count):
        noise = rnd.uniform(-1.0, 1.0)
        low = low * 0.62 + noise * 0.38       # мягкий фильтр: «тук», не «дзынь»
        env = math.exp(-(i / float(RATE)) / (seconds * 0.28))
        out.append(low * env * amp)
    return out


def _mix(base, add, delay_seconds, gain):
    """Наложить второй звук на первый со сдвигом (для аккордов и эха)."""
    shift = max(0, int(RATE * delay_seconds))
    need = shift + len(add)
    if len(base) < need:
        base.extend([0.0] * (need - len(base)))
    for i, value in enumerate(add):
        base[shift + i] += value * gain
    return base


def _render(name):
    """Собрать звук `name` по его рецепту (список нот и задержек)."""
    recipe = TONES[name]
    volume = float(recipe.get("vol") or 0.5)
    kind = str(recipe.get("kind") or "bell")
    if kind == "tick":
        samples = _tick(0.055, volume)
    else:
        samples = []
        tail = 0.26 if not recipe.get("muffle") else 0.30
        for freq, delay in recipe.get("notes") or ():
            note = _bell(freq, tail, volume, muffle=bool(recipe.get("muffle")))
            _mix(samples, note, delay, 1.0)
    # ЭХО: помещения в звуке ещё не было — добавляем «комнату»
    if recipe.get("echo", True):
        for delay, gain in _ECHO:
            _mix(samples, list(samples[:int(RATE * 0.12)]), delay, gain)
    # нормировка по пику: громкость задаёт рецепт, а не сумма нот.
    # Поднимаем ТИХОЕ (щелчок из шума был вдвое тише колокольчиков), но не
    # больше чем втрое — иначе шум стал бы резким.
    peak = max((abs(s) for s in samples), default=0.0) or 1.0
    scale = min(3.0, volume / peak)
    samples = [s * scale for s in samples]
    # плавный вход и выход: без щелчка на краях файла
    fade = max(1, int(RATE * 0.004))
    total = len(samples)
    for i in range(min(fade, total)):
        samples[i] *= i / float(fade)
        samples[total - 1 - i] *= i / float(fade)
    return samples


def _write_wav(path, samples):
    """Записать готовые сэмплы в WAV (16 бит, моно)."""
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


# Версия набора звуков (§148). Меняешь синтез — меняешь версию: тогда
# старые WAV сами пересоберутся при следующем запуске окна.
SFX_VERSION = "148.1"
STAMP_NAME = "version.txt"


def _stamp_path():
    return os.path.join(SFX_DIR, STAMP_NAME)


def _version_ok():
    try:
        with open(_stamp_path(), "r", encoding="utf-8") as fh:
            return fh.read().strip() == SFX_VERSION
    except OSError:
        return False


def _write_version():
    try:
        os.makedirs(SFX_DIR, exist_ok=True)
        with open(_stamp_path(), "w", encoding="utf-8") as fh:
            fh.write(SFX_VERSION)
    except OSError as exc:
        print("\u26a0\ufe0f Версия звуков не записалась: %s" % exc)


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
            _write_wav(path, _render(key))
        except Exception as exc:                # noqa: BLE001
            print("⚠️ Звук %s не собрался: %s" % (key, exc))
            return ""
    _ready[key] = path
    return path


def build_all(force=False):
    """Собрать все звуки разом (вызывается один раз при старте окна).

    🔴 §148 (07.12.2026): у звуков появилась ВЕРСИЯ. Без этого старые WAV
    лежали бы в data/sfx и ученик слышал прежнее «пиликанье», хотя код
    уже новый: build() не пересобирает существующий файл.
    """
    if not force and not _version_ok():
        force = True
    out = {name: build(name, force=force) for name in TONES}
    if force:
        _write_version()
    return out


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
