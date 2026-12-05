# -*- coding: utf-8 -*-
# =========================================================
# TOOLS/CLEAN_STATS.PY — уборка повторов в базе ошибок
# =========================================================
#   python tools\clean_stats.py            # только показать, что будет
#   python tools\clean_stats.py --apply    # убрать (сначала сделает бэкап)
#
# Зачем: 04.12.2026 в живой базе profiles/stats_1.db оказалось 136 058
# записей, из них 134 893 — ОДНА И ТА ЖЕ правка, записанная в цикле.
# Из-за этого «Профиль → Статистика» строилась 33 секунды и окно висело.
#
# Правило уборки: в пределах ОДНОГО ДНЯ одна и та же ошибка
# (было, стало, заметка, тип, правило, источник, урок) остаётся ОДИН раз.
# Разные дни НЕ схлопываются: история повторов ученика должна остаться.
# =========================================================

import os
import shutil
import sqlite3
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

DB = os.path.join(ROOT, "profiles", "stats_1.db")
KEY = ("substr(date, 1, 10), wrong, correct, note, type, rule, source, lesson")

# Фразы из НАШИХ проверочных скриптов (logs/_probe_*.py, tests/). Их нет
# ни в одном уроке — это не ответы ученика. Убираются отдельно от повторов:
#   python tools\clean_stats.py --apply --drop-junk
JUNK_PHRASES = (
    "i like tea very much",
)




def counts(cur):
    total = cur.execute("SELECT COUNT(*) FROM mistakes").fetchone()[0]
    uniq = cur.execute("SELECT COUNT(*) FROM (SELECT DISTINCT %s FROM mistakes)"
                       % KEY).fetchone()[0]
    return total, uniq


def main():
    apply = "--apply" in sys.argv
    drop_junk = "--drop-junk" in sys.argv
    if not os.path.exists(DB):
        print("Нет базы: %s" % DB)
        return 1
    print("База: %s (%.1f МБ)" % (DB, os.path.getsize(DB) / 1024 / 1024))
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    total, uniq = counts(cur)
    print("Записей всего: %d, разных (день + пара + правило + урок): %d"
          % (total, uniq))
    print("Лишних повторов: %d" % (total - uniq))

    print("\nКрупнейшие группы повторов:")
    groups = cur.execute(
        "SELECT wrong, correct, rule, lesson, COUNT(*) c FROM mistakes "
        "GROUP BY %s HAVING c > 1 ORDER BY c DESC LIMIT 8" % KEY).fetchall()
    for wrong, correct, rule, lesson, c in groups:
        print("  %7d | %r -> %r | %s | %s"
              % (c, (wrong or "")[:40], (correct or "")[:40], rule, lesson))
    if not groups:
        print("  повторов нет")

    # --- мусор из наших проверочных скриптов ---------------------
    junk_sql = " OR ".join("LOWER(TRIM(wrong)) = ?" for _ in JUNK_PHRASES)
    junk_n = cur.execute(
        "SELECT COUNT(*) FROM mistakes WHERE " + junk_sql,
        [junk.lower() for junk in JUNK_PHRASES]).fetchone()[0]
    print("\nМусор из проверочных скриптов (не ответы ученика): %d записей"
          % junk_n)
    for junk in JUNK_PHRASES:
        print("   %r" % junk)
    print("   %s" % ("убираю" if drop_junk else "убрать: ключ --drop-junk"))

    repeats = total - uniq
    if not repeats and not (drop_junk and junk_n):
        print("\nНечего убирать.")
        conn.close()
        return 0

    if not apply:
        print("\nЭто только показ. Чтобы убрать:")
        print("   python tools\\clean_stats.py --apply%s"
              % (" --drop-junk" if not drop_junk else ""))
        conn.close()
        return 0

    backup = os.path.join(ROOT, "profiles", "stats_1.backup_%s.db"
                          % datetime.now().strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(DB, backup)
    print("\nБэкап: %s" % backup)

    removed_repeats = 0
    if repeats:
        cur.execute(
            "DELETE FROM mistakes WHERE id NOT IN ("
            " SELECT MAX(id) FROM mistakes GROUP BY %s)" % KEY)
        removed_repeats = cur.rowcount
        print("Убрано повторов: %d" % removed_repeats)

    removed_junk = 0
    if drop_junk and junk_n:
        cur.execute("DELETE FROM mistakes WHERE " + junk_sql,
                    [junk.lower() for junk in JUNK_PHRASES])
        removed_junk = cur.rowcount
        print("Убрано мусора из проверок: %d" % removed_junk)

    conn.commit()
    cur.execute("VACUUM")
    total2, uniq2 = counts(cur)
    conn.close()
    print("\nБыло %d -> стало %d записей" % (total, total2))
    print("Размер базы: %.1f МБ" % (os.path.getsize(DB) / 1024 / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
