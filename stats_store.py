# -*- coding: utf-8 -*-
# =========================================================
# STATS_STORE.PY — ошибки ученика ТАБЛИЦЕЙ в SQLite (карта пробелов, §46)
# =========================================================
# Зачем: в JSON-профиле ошибки лежат списками, и каждый тип обрезается до
# MAX_ERRORS_PER_TYPE = 20 — старая история стирается. Карте пробелов нужна
# история БЕЗ лимита, поэтому рядом с JSON живёт маленькая база:
#     profiles/stats_<user_id>.db   (у legacy-профиля — stats_student.db)
#
# Решение ученика 26.10.2026: JSON остаётся ГЛАВНЫМ, SQLite — придатком.
# Пишем в оба места из ОДНОЙ точки — profile_store.record_analysis.
# Весь профиль в SQL НЕ переводим: на словаре profile построены десятки
# мест и тестов.
#
# Никакого Tk и никакой модели тут нет: чистый sqlite3 (встроен в Python).
# =========================================================

import os
import sqlite3
import time
import threading
from datetime import datetime

import user_manager

# Запасной файл: активного пользователя нет (тесты, legacy-профиль).
LEGACY_DB_NAME = "stats_student.db"

# Замок: писать может и главный поток (описание фото), и поток Аналитика.
_LOCK = threading.Lock()

# Кто уже перенёс старые записи из JSON (путь к базе → True).
# Без этого COUNT(*) считался бы на каждой реплике.
_migrated = set()

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS mistakes ("
    " id INTEGER PRIMARY KEY AUTOINCREMENT,"
    " date TEXT NOT NULL DEFAULT '',"
    " wrong TEXT NOT NULL DEFAULT '',"
    " correct TEXT NOT NULL DEFAULT '',"
    " note TEXT NOT NULL DEFAULT '',"
    " type TEXT NOT NULL DEFAULT 'grammar',"
    " rule TEXT NOT NULL DEFAULT 'other',"
    " source TEXT NOT NULL DEFAULT 'chat',"
    " lesson TEXT NOT NULL DEFAULT '')",
    "CREATE INDEX IF NOT EXISTS idx_mistakes_rule ON mistakes(rule)",
    "CREATE INDEX IF NOT EXISTS idx_mistakes_date ON mistakes(date)",
    # §55 шаг 2: «отработано». История ошибок (mistakes) НЕ удаляется —
    # закрытое правило просто перестаёт быть пробелом.
    "CREATE TABLE IF NOT EXISTS drill_state ("
    " rule TEXT PRIMARY KEY,"
    " streak INTEGER NOT NULL DEFAULT 0,"
    " mastered_at TEXT NOT NULL DEFAULT '',"
    " updated TEXT NOT NULL DEFAULT '')",
    # Правило 1.7 (docs/GRABLI.md, решение ученика 03.12.2026): БОЛЕВАЯ
    # ТОЧКА — не фраза, а конструкция («flown», «ever+seen»). Петля её
    # запоминает и потом проверяет ЛОВУШКОЙ: та же конструкция другими
    # словами. Закрывается не оригиналом, а верным применением на новом
    # материале (PAIN_WINS раз подряд).
    "CREATE TABLE IF NOT EXISTS pain_points ("
    " id INTEGER PRIMARY KEY AUTOINCREMENT,"
    " key TEXT NOT NULL DEFAULT '',"
    " rule TEXT NOT NULL DEFAULT '',"
    " want TEXT NOT NULL DEFAULT '',"
    " said TEXT NOT NULL DEFAULT '',"
    " lesson TEXT NOT NULL DEFAULT '',"
    " first TEXT NOT NULL DEFAULT '',"
    " last TEXT NOT NULL DEFAULT '',"
    " misses INTEGER NOT NULL DEFAULT 0,"
    " wins INTEGER NOT NULL DEFAULT 0,"
    " closed_at TEXT NOT NULL DEFAULT '')",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_pain_key"
    " ON pain_points(key) WHERE closed_at = ''",

)
COLUMNS = ("date", "wrong", "correct", "note", "type", "rule", "source", "lesson")


def db_path(user_id=None):
    """profiles/stats_<id>.db. Без активного ученика — запасной файл."""
    if user_id is None:
        try:
            user_id = user_manager.get_last_user_id()
        except Exception:
            user_id = None
    if user_id is None:
        return os.path.join(user_manager.PROFILES_DIR, LEGACY_DB_NAME)
    try:
        user_id = int(user_id)
    except (TypeError, ValueError):
        return os.path.join(user_manager.PROFILES_DIR, LEGACY_DB_NAME)
    return os.path.join(user_manager.PROFILES_DIR, "stats_%d.db" % user_id)


def _connect(user_id=None):
    """Соединение с готовой схемой (файл и папка создаются сами)."""
    path = db_path(user_id)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    except Exception:
        pass
    conn = sqlite3.connect(path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    for sql in _SCHEMA:
        conn.execute(sql)
    conn.commit()
    return conn


def _row(item, now):
    """Одна запись из словаря любого вида (Аналитик, фото, JSON-профиль)."""
    return (str(item.get("date") or now)[:40],
            str(item.get("wrong") or "")[:80],
            str(item.get("correct") or "")[:80],
            str(item.get("note") or "")[:80],
            str(item.get("type") or "grammar")[:16],
            str(item.get("rule") or "other")[:24],
            str(item.get("source") or "chat")[:16],
            str(item.get("lesson") or "")[:40])


# 05.12.2026: ЗАЩИТА ОТ «КАРУСЕЛИ».
# 04.12 в живой базе оказалось 134 893 ОДИНАКОВЫХ записи: одна и та же правка
# писалась в цикле ~37 раз в секунду. Ученик этого не видел, а «Статистика»
# на экране после этого висела 33 с. Правило: одна и та же ошибка (было → стало,
# правило, урок, заметка) не пишется чаще одного раза в 20 секунд.
_RECENT = {}             # ключ → время последней записи
_RECENT_WARNED = set()   # о чём уже предупредили в лог
RECENT_SECONDS = 20


def _recent_key(item, user_id):
    """Ключ «та же самая ошибка» для защиты от повторов."""
    return (str(user_id),
            str(item.get("wrong") or "").strip().lower(),
            str(item.get("correct") or "").strip().lower(),
            str(item.get("rule") or ""),
            str(item.get("lesson") or ""),
            str(item.get("note") or ""))


def _skip_repeats(rows, user_id):
    """Убрать повторы той же ошибки, если она уже писалась только что."""
    now = time.monotonic()
    out = []
    for item in rows:
        key = _recent_key(item, user_id)
        last = _RECENT.get(key)
        if last is not None and (now - last) < RECENT_SECONDS:
            if key not in _RECENT_WARNED:
                _RECENT_WARNED.add(key)
                print("🛡️ Статистика: та же правка писалась %.0f с назад — "
                      "пропускаю повторы (%r → %r)"
                      % (now - last, key[1][:40], key[2][:40]))
            continue
        _RECENT[key] = now
        out.append(item)
    return out


def add_mistakes(items, user_id=None):
    """Дописать ошибки в базу. Возвращает число записанных строк."""
    rows = [it for it in (items or [])
            if isinstance(it, dict) and (it.get("wrong") or it.get("correct"))]
    rows = _skip_repeats(rows, user_id)
    if not rows:
        return 0
    now = datetime.now().isoformat()
    with _LOCK:
        try:
            conn = _connect(user_id)
        except Exception as exc:
            print("Статистика: база недоступна (%s)" % exc)
            return 0
        try:
            conn.executemany(
                "INSERT INTO mistakes (%s) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
                % ", ".join(COLUMNS),
                [_row(it, now) for it in rows])
            conn.commit()
        except Exception as exc:
            print("Статистика: запись не удалась (%s)" % exc)
            return 0
        finally:
            conn.close()
    return len(rows)


def rows(user_id=None, newest_first=True):
    """Все ошибки из базы (свежие первыми). Ошибка чтения → пустой список."""
    order = "date DESC, id DESC" if newest_first else "date ASC, id ASC"
    with _LOCK:
        try:
            conn = _connect(user_id)
        except Exception as exc:
            print("Статистика: база недоступна (%s)" % exc)
            return []
        try:
            cur = conn.execute("SELECT %s FROM mistakes ORDER BY %s"
                               % (", ".join(COLUMNS), order))
            out = [dict(row) for row in cur.fetchall()]
        except Exception as exc:
            print("Статистика: чтение не удалось (%s)" % exc)
            out = []
        finally:
            conn.close()
    return out


def count(user_id=None):
    """Сколько всего ошибок в базе."""
    with _LOCK:
        try:
            conn = _connect(user_id)
        except Exception:
            return 0
        try:
            return int(conn.execute("SELECT COUNT(*) FROM mistakes").fetchone()[0])
        except Exception:
            return 0
        finally:
            conn.close()


def clear(user_id=None):
    """Очистить базу (тесты и «начать статистику заново»)."""
    with _LOCK:
        try:
            conn = _connect(user_id)
        except Exception:
            return False
        try:
            conn.execute("DELETE FROM mistakes")
            conn.commit()
            return True
        except Exception:
            return False
        finally:
            conn.close()


def ensure_migrated(profile, user_id=None):
    """Первый запуск: перенести ошибки из JSON-профиля в таблицу (§46).

    Только если база ПУСТАЯ — иначе получились бы дубли при каждом занятии.
    Правила у старых записей нет, поэтому берём ДОГАДКУ gaps.guess_rule
    (импорт локальный: gaps сам импортирует stats_store).
    """
    path = db_path(user_id)
    if path in _migrated:
        return 0
    _migrated.add(path)
    if count(user_id):
        return 0
    mistakes = (profile or {}).get("mistakes") or {}
    items = []
    for etype, cards in mistakes.items():
        if not isinstance(cards, list):
            continue
        for card in cards:
            if not isinstance(card, dict):
                continue
            if not (card.get("wrong") or card.get("correct")):
                continue
            items.append({
                "date": card.get("date") or "",
                "wrong": card.get("wrong") or "",
                "correct": card.get("correct") or "",
                "note": card.get("note") or "",
                "type": etype,
                "source": "chat",
            })
    if not items:
        return 0
    try:
        import gaps
        for item in items:
            item["rule"] = gaps.guess_rule(item["wrong"], item["correct"])
    except Exception as exc:
        print("Статистика: правила старых записей не угаданы (%s)" % exc)
        for item in items:
            item["rule"] = "other"
    return add_mistakes(items, user_id)


def forget_migrated():
    """Забыть, кто уже переносился (нужно тестам и смене ученика)."""
    _migrated.clear()


# =========================================================
# «Отработано» (§55, шаг 2)
# =========================================================
# Правило библиотеки (например a2.lay_lie) закрывается, когда ученик сделал
# подряд DRILL_MASTER_STREAK верных фраз без единой ошибки. Новая ошибка по
# этому правилу снимает отметку: правило снова пробел.
DRILL_MASTER_STREAK = 3


def drill_state(user_id=None):
    """{rule: {"streak", "mastered_at"}} — что уже отработано."""
    out = {}
    with _LOCK:
        try:
            conn = _connect(user_id)
        except Exception as exc:
            print("Статистика: база недоступна (%s)" % exc)
            return out
        try:
            for row in conn.execute("SELECT rule, streak, mastered_at FROM drill_state"):
                out[str(row["rule"])] = {"streak": int(row["streak"] or 0),
                                         "mastered_at": str(row["mastered_at"] or "")}
        except Exception as exc:
            print("Статистика: состояние дрилла не прочитано (%s)" % exc)
        finally:
            conn.close()
    return out


def mastered_rules(user_id=None):
    """Множество правил, которые больше НЕ считаются пробелом."""
    return {rule for rule, item in drill_state(user_id).items()
            if item.get("mastered_at") and not rule.startswith(PAIR_PREFIX)}

# §85 (16.11.2026): отметка ФРАЗЫ, а не правила. Ученик: «если я повторил
# правильно — оно больше не должно появляться». Раньше отметка ставилась
# только по правилу библиотеки, а у пары без правила её не было вовсе:
# одна и та же фраза шла первой на каждом запуске (6 раз подряд).
PAIR_PREFIX = "pair|"


def _flat_words(value):
    return " ".join(str(value or "").lower().split())


def pair_key(wrong, correct):
    """Ключ пары «было -> стало» для drill_state (регистр и пробелы не важны)."""
    second = _flat_words(correct)
    if not second:
        return ""
    return PAIR_PREFIX + _flat_words(wrong) + "|" + second


def pair_mastered(wrong, correct, user_id=None):
    """Фраза сказана ВЕРНО — в разминку больше не берём (§85)."""
    key = pair_key(wrong, correct)
    if not key:
        return {}
    now = datetime.now().isoformat()
    with _LOCK:
        try:
            conn = _connect(user_id)
        except Exception as exc:
            print("Статистика: база недоступна (%s)" % exc)
            return {}
        try:
            conn.execute(
                "INSERT OR REPLACE INTO drill_state (rule, streak, mastered_at,"
                " updated) VALUES (?, ?, ?, ?)", (key, 1, now, now))
            conn.commit()
            return {"rule": key, "streak": 1, "mastered_at": now}
        except Exception as exc:
            print("Статистика: отметка фразы не записалась (%s)" % exc)
            return {}
        finally:
            conn.close()


def pairs_done(user_id=None):
    """Пары, которые ученик уже сказал верно: их в разминку не берём."""
    return {rule for rule, item in drill_state(user_id).items()
            if item.get("mastered_at") and rule.startswith(PAIR_PREFIX)}


def drill_ok(rule, step=1, need=DRILL_MASTER_STREAK, user_id=None):
    """Верные фразы подряд: +step к серии, серия >= need → «отработано»."""
    name = str(rule or "").strip()
    if not name:
        return {}
    now = datetime.now().isoformat()
    with _LOCK:
        try:
            conn = _connect(user_id)
        except Exception as exc:
            print("Статистика: база недоступна (%s)" % exc)
            return {}
        try:
            row = conn.execute(
                "SELECT streak, mastered_at FROM drill_state WHERE rule = ?",
                (name,)).fetchone()
            streak = int((row["streak"] if row else 0) or 0) + max(1, int(step or 1))
            mastered = str((row["mastered_at"] if row else "") or "")
            if streak >= int(need or DRILL_MASTER_STREAK) and not mastered:
                mastered = now
            conn.execute(
                "INSERT OR REPLACE INTO drill_state (rule, streak, mastered_at,"
                " updated) VALUES (?, ?, ?, ?)",
                (name, streak, mastered, now))
            conn.commit()
            return {"rule": name, "streak": streak, "mastered_at": mastered}
        except Exception as exc:
            print("Статистика: отметка дрилла не записалась (%s)" % exc)
            return {}
        finally:
            conn.close()


def drill_fail(rule, user_id=None):
    """Ошибка по правилу: серия обнулилась, отметка «отработано» снята."""
    name = str(rule or "").strip()
    if not name:
        return {}
    now = datetime.now().isoformat()
    with _LOCK:
        try:
            conn = _connect(user_id)
        except Exception as exc:
            print("Статистика: база недоступна (%s)" % exc)
            return {}
        try:
            conn.execute(
                "INSERT OR REPLACE INTO drill_state (rule, streak, mastered_at,"
                " updated) VALUES (?, 0, '', ?)", (name, now))
            conn.commit()
            return {"rule": name, "streak": 0, "mastered_at": ""}
        except Exception as exc:
            print("Статистика: сброс отметки не удался (%s)" % exc)
            return {}
        finally:
            conn.close()



# =========================================================
# Правило 1.7: БОЛЕВЫЕ ТОЧКИ (конструкция, а не фраза)
# =========================================================
# Живой урок 1.7: ученик сказал «have you ever fly» вместо «have you ever
# flown». Запоминать надо не фразу «flown», а конструкцию — иначе он выучит
# одну фразу и сломается на следующей. Петля возвращается к точке ЛОВУШКОЙ:
# та же конструкция другими словами, из пройденного материала своего уровня.
PAIN_WINS = 2          # сколько верных применений на НОВЫХ словах закрывают точку


def pain_key(keys):
    """Ключ конструкции: слова в нижнем регистре, по алфавиту через +."""
    words = [str(k).strip().lower() for k in (keys or ()) if str(k).strip()]
    return "+".join(sorted(set(words)))


def pain_miss(keys, rule="", want="", said="", lesson="", user_id=None):
    """Записать промах по конструкции. Вернуть ключ точки ("" — не записали)."""
    key = pain_key(keys)
    if not key:
        return ""
    now = datetime.now().isoformat()
    with _LOCK:
        try:
            conn = _connect(user_id)
        except Exception as exc:
            print("Статистика: база недоступна (%s)" % exc)
            return ""
        try:
            cur = conn.execute(
                "SELECT id FROM pain_points WHERE key = ? AND closed_at = ''",
                (key,))
            row = cur.fetchone()
            if row:
                conn.execute(
                    "UPDATE pain_points SET misses = misses + 1, last = ?,"
                    " said = ?, wins = 0 WHERE id = ?",
                    (now, str(said or ""), int(row["id"])))
            else:
                conn.execute(
                    "INSERT INTO pain_points"
                    " (key, rule, want, said, lesson, first, last, misses, wins)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0)",
                    (key, str(rule or ""), str(want or ""), str(said or ""),
                     str(lesson or ""), now, now))
            conn.commit()
        except Exception as exc:
            print("Статистика: болевая точка не записалась (%s)" % exc)
            return ""
        finally:
            conn.close()
    return key


def pain_win(keys, phrase_en="", user_id=None):
    """Верное применение конструкции. PAIN_WINS подряд — точка закрыта.

    phrase_en — что ученик сказал СЕЙЧАС. Если это ровно ТА ЖЕ фраза, на
    которой он споткнулся (want точки), точка НЕ растёт: правило 1.7 —
    выучить одну фразу не значит понять конструкцию. Нужны другие слова.
    """
    key = pain_key(keys)
    if not key:
        return False
    now = datetime.now().isoformat()
    with _LOCK:
        try:
            conn = _connect(user_id)
        except Exception as exc:
            return False
        try:
            cur = conn.execute(
                "SELECT id, wins, want FROM pain_points WHERE key = ? AND closed_at = ''",
                (key,))
            row = cur.fetchone()
            want = str(row["want"] or "") if row else ""
            if row and phrase_en and _flat_words(phrase_en) == _flat_words(want):
                return False
            if not row:
                return False
            wins = int(row["wins"] or 0) + 1
            if wins >= PAIN_WINS:
                conn.execute(
                    "UPDATE pain_points SET wins = ?, closed_at = ?, last = ?"
                    " WHERE id = ?", (wins, now, now, int(row["id"])))
            else:
                conn.execute(
                    "UPDATE pain_points SET wins = ?, last = ? WHERE id = ?",
                    (wins, now, int(row["id"])))
            conn.commit()
            return wins >= PAIN_WINS
        except Exception as exc:
            print("Статистика: победа над точкой не записалась (%s)" % exc)
            return False
        finally:
            conn.close()


def pain_points(only_open=True, user_id=None):
    """[{"key", "rule", "want", "misses", "wins"}] — болевые точки ученика."""
    out = []
    with _LOCK:
        try:
            conn = _connect(user_id)
        except Exception:
            return out
        try:
            sql = ("SELECT key, rule, want, misses, wins, closed_at"
                   " FROM pain_points"
                   + (" WHERE closed_at = ''" if only_open else "")
                   + " ORDER BY misses DESC, last DESC")
            for row in conn.execute(sql):
                out.append({"key": str(row["key"]), "rule": str(row["rule"]),
                            "want": str(row["want"]),
                            "misses": int(row["misses"] or 0),
                            "wins": int(row["wins"] or 0),
                            "closed": bool(str(row["closed_at"] or ""))})
        except Exception as exc:
            print("Статистика: болевые точки не прочитались (%s)" % exc)
        finally:
            conn.close()
    return out