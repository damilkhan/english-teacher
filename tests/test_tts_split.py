# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_TTS_SPLIT.PY — длинный кусок режется по предложениям (§104)
# =========================================================
#   python tests\test_tts_split.py
#
# Живой урок 1.5 (02.12.2026): «под конец его речь оборвалась». В логе
# рассказ шёл ОДНИМ куском: «TTS поток: не уложился в 15 с», «весь кусок
# 38.47 с». Срок потока был жёсткий (15 с) на любой текст.
#
# Что проверяем:
#   1) короткая фраза не режется (поведение прежнее);
#   2) длинный рассказ режется на куски не длиннее предела;
#   3) куски собираются обратно в тот же текст БЕЗ потерь;
#   4) срок потока растёт с длиной текста;
#   5) номер ЧАСТИ у всех кусков один (лицо робота не дёргается).
# =========================================================

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import tts                                             # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


def norm(text):
    return " ".join(str(text or "").split())


with open(os.path.join(ROOT, "data", "lessons_a0.json"), encoding="utf-8") as fh:
    STORY = list(json.load(fh)["lessons"]["1.5"]["story"])

print("=== [1] короткая фраза не режется ===")
check("одно предложение — один кусок",
      tts._split_long_chunk("Hi! How are you?") == ["Hi! How are you?"])
check("пустой текст — пустой список", tts._split_long_chunk("   ") == [])
segs = tts._build_segments(["Hi! How are you?"])
check("кусок для озвучки один", len(segs) == 1, segs)

print("=== [2] длинный рассказ режется ===")
text = "\n\n".join(STORY)
pieces = tts._split_long_chunk(text)
check("кусков больше одного", len(pieces) > 1, len(pieces))
check("ни один не длиннее предела (%d)"
      % tts.MAX_SEGMENT_CHARS,
      all(len(p) <= tts.MAX_SEGMENT_CHARS for p in pieces),
      [len(p) for p in pieces])

print("=== [3] НИ ОДНО СЛОВО не потерялось ===")
check("склейка даёт тот же текст", norm(" ".join(pieces)) == norm(text),
      (norm(" ".join(pieces))[:80], norm(text)[:80]))
for line in STORY:
    check("фраза на месте: %s" % line[:34],
          norm(line) in norm(" ".join(pieces)))

print("=== [4] срок потока растёт с длиной ===")
short = tts.stream_deadline("Hi!")
long = tts.stream_deadline(text)
check("короткий текст — не меньше базового срока",
      short >= tts.STREAM_DEADLINE, short)
check("длинный текст — заметно больше", long > short + 10,
      (short, long))
huge = tts.stream_deadline("word " * 200)
check("очень длинный — ещё больше", huge > long, (long, huge))

print("=== [5] части реплики и номера ===")
segs = tts._build_segments([text, "Now tell me this story back."])
indices = sorted(set(seg[0] for seg in segs))
check("номер части = 0 и 1", indices == [0, 1], indices)
first_part = [s for s in segs if s[0] == 0]
check("части одного текста — один номер", len(first_part) > 1, len(first_part))
check("язык у всех кусков английский",
      all(seg[1] == "en" for seg in segs), [s[1] for s in segs])

print()
if FAILED:
    print("\u274c ПРОВАЛОВ: %d" % len(FAILED))
    for name in FAILED:
        print("   - " + name)
    sys.exit(1)
print("\u2705 Все проверки зелёные")
