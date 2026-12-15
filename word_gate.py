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

import datetime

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

# =========================================================
# §168 (13.12.2026, решение ученика — вариант B): ВОРОТА ВНУТРИ БЛОКА
# =========================================================
# Ученик: «убрать старт слов при запуске и переместить как всплывающее
# задание в списке уроков в блоке, типа не пройдёшь на следующий урок, если
# не выучишь или не повторишь те или иные слова, но и их не должно быть
# слишком много». Вариант B: ворота перед каждым ТРЕТЬИМ уроком речи и перед
# петлёй, по 5 слов.
#
# 🔴 Главная честность: «выучил» в системе = слово подтверждено ДВАЖДЫ в
# разные дни (уровень >= CONFIRMED_LEVEL). За один заход это невозможно,
# поэтому ворота спрашивают ВСЕГДА заново, но появляются ТОЛЬКО если есть
# слова, которым уже пора на повтор (due <= сегодня). Нет таких — ворот нет:
# запирать ученика ради пустоты нельзя.
GATE_EVERY = 3          # ворота перед каждым 3-м уроком РЕЧИ в блоке
GATE_SIZE = 5           # сколько слов спрашиваем за ворота
GATE_PASS = 4           # сколько верных нужно (4 из 5 = 80 %)

# Виды уроков, которые считаются «уроками речи» при расстановке ворот.
# §158: уроки-основы и обычные уроки речи — оба speaking.
SPEECH_TYPES = ("speaking", "chat")
LOOP_TYPE = "loop"


def gate_lessons(lessons):
    """Id уроков блока, ПЕРЕД которыми стоят ворота слов (§168).

    lessons — уроки блока ПО ПОРЯДКУ (dict с id и type). Каждый 3-й урок
    речи (3-й, 6-й, 9-й) и урок-петля. Список не хардкодим: блоки бывают
    разные (8 или 9 уроков).
    """
    out = []
    speech = 0
    for row in (lessons or ()):
        if not isinstance(row, dict):
            continue
        lid = str(row.get("id") or "").strip()
        kind = str(row.get("type") or "").strip().lower()
        if not lid:
            continue
        if kind == LOOP_TYPE:
            out.append(lid)
            continue
        if kind in SPEECH_TYPES:
            speech += 1
            if speech % int(GATE_EVERY) == 0:
                out.append(lid)
    return out


def gate_needed(lesson_id, lessons=None):
    """Стоят ли ворота ПЕРЕД этим уроком (по списку уроков блока).

    lessons=None — ворота считаются невозможными (нет от чего считать).
    """
    lid = str(lesson_id or "").strip()
    return bool(lid) and lid in gate_lessons(lessons)


def _due_cards(profile, today=None):
    """Карточки, которым пора на повтор (due <= сегодня)."""
    try:
        import vocabulary
    except Exception:                       # noqa: BLE001
        return []
    cards = (profile or {}).get("vocabulary")
    if not isinstance(cards, list):
        return []
    try:
        return list(vocabulary.due_cards(cards, today=today, limit=0))
    except Exception:                       # noqa: BLE001
        return []


def gate_words(profile, point_id, level=None, today=None, count=None):
    """Слова для ворот: до `count` «созревших» слов, свои блоки — первыми.

    Порядок: сначала слова ЭТОГО блока (ученик проходит их сейчас), потом
    прошлых блоков этой же карты. Нет созревших — пусто (ворот не будет).
    """
    need = int(count or GATE_SIZE)
    due = _due_cards(profile, today=today)
    if not due:
        return []
    order = []
    try:
        order.append(str(point_id or ""))
        order += list(word_drill.earlier_points(str(point_id or ""), level))
    except Exception:                       # noqa: BLE001
        order = [str(point_id or "")]
    by_point = {}
    for card in due:
        by_point.setdefault(str(card.get("point") or ""), []).append(card)
    out = []
    for point in order:
        for card in by_point.get(point, ()):
            if len(out) >= need:
                break
            out.append(card)
    if len(out) < need:
        # Своих блоков не хватило — добираем любыми созревшими: слово,
        # которому пора на повтор, спрашивать полезно в любом блоке.
        have = {_key(c.get("en")) for c in out}
        for card in due:
            if len(out) >= need:
                break
            if _key(card.get("en")) in have:
                continue
            out.append(card)
    return out[:need]


def gate_record(profile, lesson_id):
    """Сохранённый результат ворот: {"date","correct","total","passed"} или None."""
    rows = (profile or {}).get("word_gates")
    if not isinstance(rows, dict):
        return None
    row = rows.get(str(lesson_id or "").strip())
    return dict(row) if isinstance(row, dict) else None


def gate_passed(profile, lesson_id, today=None, keep_days=0):
    """Ворота этого урока сданы? (дата записи — не старше keep_days дней)

    keep_days=0 — дата не важна. Иначе ворота считаются сданными только если
    запись свежая: слова забываются, и «сдал месяц назад» ничего не значит.
    """
    row = gate_record(profile, lesson_id)
    if not row or not row.get("passed"):
        return False
    if not keep_days:
        return True
    try:
        day = datetime.date.fromisoformat(str(row.get("date") or "")[:10])
    except ValueError:
        return False
    base = today or datetime.date.today()
    if isinstance(base, str):
        try:
            base = datetime.date.fromisoformat(base[:10])
        except ValueError:
            base = datetime.date.today()
    return (base - day).days <= int(keep_days)


def gate_state(profile, lessons, lesson_id, point_id="", level=None,
               today=None):
    """Всё про ворота одного урока — для карты и для окна блока.

    Возвращает {"needed","passed","words","total","need","done"}:
      needed — перед уроком ЕСТЬ ворота и есть что спрашивать;
      passed — ворота уже сданы (или их нет);
      words  — 5 карточек на повтор;
      need   — сколько верных нужно (4).
    """
    lid = str(lesson_id or "").strip()
    # §177: режим разработки — ворота слов НЕ мешают смотреть уроки.
    if isinstance(profile, dict) and profile.get("dev"):
        return {"lesson": lid, "needed": False, "passed": True, "words": [],
                "total": 0, "need": int(GATE_PASS)}
    needed = gate_needed(lid, lessons)
    words = gate_words(profile, point_id, level, today=today) if needed else []
    needed = needed and bool(words)
    return {
        "lesson": lid,
        "needed": needed,
        "passed": (not needed) or gate_passed(profile, lid),
        "words": words,
        "total": len(words),
        "need": int(GATE_PASS),
    }


def save_gate(lesson_id, correct, total, user_id=None, today=None):
    """Записать результат ворот в профиль. True — ворота сданы.

    Пишем ОТДЕЛЬНЫМ полем (word_gates), а не через save(): прохождение ворот
    не должно трогать счётчик занятий и дату урока.
    """
    import profile_store
    lid = str(lesson_id or "").strip()
    try:
        correct = max(0, int(correct or 0))
        total = max(0, int(total or 0))
    except (TypeError, ValueError):
        correct, total = 0, 0
    passed = total > 0 and correct >= min(int(GATE_PASS), total)
    profile = profile_store.load(user_id)
    rows = profile.get("word_gates")
    if not isinstance(rows, dict):
        rows = {}
    day = today
    if isinstance(day, datetime.date):
        day = day.isoformat()
    rows[lid] = {"date": str(day or datetime.date.today().isoformat()),
                 "correct": correct, "total": total, "passed": bool(passed)}
    profile["word_gates"] = rows
    profile_store._write(profile, profile_store.progress_path(user_id))
    print("🎯 Ворота слов %s: %d из %d — %s"
          % (lid, correct, total, "сдано" if passed else "не сдано"))
    return passed


def gate_note(state, code=""):
    """Строка для ученика: что за ворота и что делать."""
    if not state or not state.get("needed") or state.get("passed"):
        return ""
    return ("🔒 Перед уроком%s — слова: %d из %d, нужно %d."
            % (" %s" % code if code else "", 0, state.get("total", 0),
               state.get("need", GATE_PASS)))
