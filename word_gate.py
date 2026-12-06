# -*- coding: utf-8 -*-
# =========================================================
# WORD_GATE.PY — ВОРОТА ПО СЛОВАМ: на следующую карту только с запасом
# =========================================================
# Решение ученика 05.12.2026: «ученику нужно в каждом занятии пополнять
# знания новых слов; если к концу карты он не усвоит нужное количество —
# на следующую карту не пройдёт».
#
# Что было до 06.12.2026: ворота были ТОЛЬКО по урокам. Ученик закрывал
# 9 уроков блока, и карта открывалась — даже если из 45 слов он не помнил
# ни одного. Урок «помню» при этом можно было сдать, увидев 20 слов из 45.
#
# Что здесь: ворота считают ПОДТВЕРЖДЁННЫЕ слова карты из словаря повторов
# (profile["vocabulary"]). Слово «подтверждено», если его уровень в
# интервальной лестнице (0/1/3/7/21) дошёл до CONFIRMED_LEVEL: то есть
# ученик ответил верно несколько раз в разные дни.
#
# 🔴 Важно: если у блока НЕТ словаря (материал ещё не написан), блок в
# воротах НЕ участвует — иначе мы запрём ученика из-за своей же дырки.
# =========================================================

import word_drill

# Уровень карточки, с которого слово считаем усвоенным.
# 0 — новое, 1 — ответили верно один раз, 2 — верно второй раз (через день),
# 3 — через 3 дня… Порог 2 = «вспомнил минимум дважды, с перерывом».
CONFIRMED_LEVEL = 2

# Проходной балл ворот: 80 % слов карты (та же цифра, что у петли).
PASS_PERCENT = 80
# Решение ученика 06.12.2026 (вариант 2): недобор переносится в следующую
# карту, как в петле (§111) — там порог выше. Но есть и жёсткий пол: если
# усвоено МЕНЬШЕ FLOOR_PERCENT, карта закрыта (слова явно не учили).
# Между полом и порогом карта открывается «с долгом»: следующий порог выше.
FLOOR_PERCENT = 40
# Перенос не может быть больше: порог и так не выше 100 %.
MAX_CARRY = 20


def _key(text):
    return str(text or "").strip().lower()


def confirmed_words(profile):
    """Слова, которые ученик ДОКАЗАЛ: список en с уровнем >= CONFIRMED_LEVEL."""
    cards = (profile or {}).get("vocabulary")
    if not isinstance(cards, list):
        return set()
    out = set()
    for card in cards:
        if not isinstance(card, dict):
            continue
        try:
            level = int(card.get("level") or 0)
        except (TypeError, ValueError):
            level = 0
        if level >= CONFIRMED_LEVEL:
            en = _key(card.get("en"))
            if en:
                out.add(en)
    return out


def block_report(profile, point_id, level=None):
    """Сколько слов блока подтверждено.

    Возвращает словарь:
      total     — сколько разных слов в словаре этого блока
      confirmed — сколько из них подтверждено
      percent   — доля подтверждённых
      need      — сколько нужно для прохода
      passed    — ворота блока пройдены
      has_words — у блока есть словарь (False — блок в воротах не участвует)
    """
    words = []
    try:
        words = [str(c.get("en") or "").strip()
                 for c in word_drill.block_words(str(point_id or ""), level)]
    except Exception:                              # noqa: BLE001 — словарь битый
        words = []
    words = [w for w in words if w]
    total = len(words)
    if not total:
        return {"point": str(point_id or ""), "total": 0, "confirmed": 0,
                "percent": 100, "need": 0, "passed": True, "has_words": False}
    have = confirmed_words(profile)
    confirmed = sum(1 for w in words if _key(w) in have)
    need = int(round(total * PASS_PERCENT / 100.0))
    percent = int(round(100.0 * confirmed / total))
    return {"point": str(point_id or ""), "total": total, "confirmed": confirmed,
            "percent": percent, "need": need, "passed": confirmed >= need,
            "has_words": True}


def location_gate(profile, locations, target_id):
    """Ворота ОДНОЙ карты с переносом недобора из прошлых карт.

    locations — карты по порядку: [{"id", "points", "level", "completed"}]
    (completed — все уроки карты пройдены). Проходим цепочкой: недобор
    ПРОЙДЕННОЙ карты поднимает порог следующей (как в петле), но не выше
    100 %. Перенос не хранится в профиле: он каждый раз выводится из данных,
    поэтому его нельзя «потерять» или задвоить при перерисовке карты.

    Возвращает {"percent","required","carry_in","floor","passed","carry_out",
               "blocked_by_words"} или None, если карты нет в плане.
    """
    carry = 0
    result = None
    for loc in locations or ():
        percent = int(location_report(profile, loc.get("points"),
                                      loc.get("level")).get("percent", 0))
        required = max(1, min(100, PASS_PERCENT + int(carry)))
        # Долг поднимает не только цель, но и МИНИМУМ: карта с долгом
        # открывается не с 40 %, а с 40 % + перенос. Иначе перенос был бы
        # только надписью и ни на что не влиял.
        floor = max(1, min(100, FLOOR_PERCENT + int(carry)))
        passed = percent >= required
        soft = percent >= floor
        if str(loc.get("id")) == str(target_id):
            result = {"location": str(target_id), "percent": percent,
                      "required": required, "carry_in": int(carry),
                      "floor": floor, "passed": passed,
                      "soft": soft, "blocked_by_words": not soft,
                      "carry_out": 0 if passed else min(MAX_CARRY,
                                                       required - percent)}
            break
        if not loc.get("completed"):
            carry = 0            # карту ещё проходят — переносить нечего
            continue
        carry = 0 if passed else min(MAX_CARRY, required - percent)
    return result

def location_report(profile, point_ids, level=None):
    """Сводка ворот по карте: суммарно по блокам, у которых есть словарь."""
    total = 0
    confirmed = 0
    need = 0
    blocks = []
    for point_id in point_ids or ():
        row = block_report(profile, point_id, level)
        if not row["has_words"]:
            continue
        blocks.append(row)
        total += row["total"]
        confirmed += row["confirmed"]
        need += row["need"]
    if not total:
        return {"total": 0, "confirmed": 0, "percent": 100, "need": 0,
                "passed": True, "blocks": [], "short": []}
    percent = int(round(100.0 * confirmed / total))
    short = [r for r in blocks if not r["passed"]]
    return {"total": total, "confirmed": confirmed, "percent": percent,
            "need": need, "passed": confirmed >= need, "blocks": blocks,
            "short": short}


def verdict_text(report, title=""):
    """Короткая строка для ученика: «усвоено 31 из 45 — нужно 36»."""
    if not report or not report.get("total"):
        return ""
    head = "%d из %d" % (report.get("confirmed", 0), report.get("total", 0))
    if report.get("passed"):
        return "🔓 Слова карты%s усвоены: %s (%d %%) — ворота открыты." \
               % (" «%s»" % title if title else "", head, report.get("percent", 0))
    return ("🔒 Слова карты%s усвоены не полностью: %s, нужно %d (80 %%). "
            "Повтори слова блока — тогда откроется следующая карта."
            % (" «%s»" % title if title else "", head, report.get("need", 0)))
