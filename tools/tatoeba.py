# -*- coding: utf-8 -*-
"""tools/tatoeba.py — фразы из Tatoeba (CC BY 2.0 FR), проверенные по уровню.

Зачем (решение ученика 06.12.2026): «давай возьмём материалы те, которые в
общественном достоянии». Свои фразы я писал сам, и они однообразные: Том и
Анна в каждом уроке. Tatoeba — живой корпус: миллионы предложений с
переводами EN↔RU, лицензия CC BY 2.0 FR (можно использовать с указанием
источника).

Что делает модуль:
  * ищет английские предложения по запросу, с русским переводом;
  * отбрасывает всё, что не годится уроку: длиннее потолка уровня, без
    перевода, с именами, со «сложными» временами (A0 не должен видеть
    present perfect);
  * возвращает готовые кандидаты: ru, en, tatoeba_id, license.

Проверка качества — не на глаз: см. tools/_probe_tatoeba.py (вывод в файл).
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import level_spec                                              # noqa: E402

API = "https://tatoeba.org/en/api_v0/search"
LICENSE = "CC BY 2.0 FR"

# Времена и конструкции, которых на A0 быть не должно: ученик их не проходил.
_TOO_HARD_A0 = re.compile(
    r"\b(have|has|had)\s+\w+ed\b|\b(have|has|had)\s+(been|gone|seen|done|"
    r"eaten|taken|made|written|spoken|bought|met|read)\b|\bwas\s+\w+ing\b|"
    r"\bwere\s+\w+ing\b|\bwill\s+have\b|\bwould\b|\bshould\b|\bmight\b|"
    r"\bought\b|\bmust\s+have\b|'ve\b|'d\b", re.I)


def _clean(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def fetch(query, level="A0", limit=40, timeout=25):
    """Кандидаты из Tatoeba по запросу: [{"ru","en","id","license"}, …]."""
    params = {"from": "eng", "to": "rus", "query": str(query or ""),
              "orphans": "no", "unapproved": "no", "sort": "relevance"}
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "Verbot/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as fh:
        data = json.loads(fh.read().decode("utf-8"))
    out = []
    for row in data.get("results") or ():
        if not isinstance(row, dict):
            continue
        en = _clean(row.get("text"))
        if not en or row.get("lang") != "eng":
            continue
        ru = ""
        for group in (row.get("translations") or ()):
            for tr in (group or ()):
                if str(tr.get("lang")) == "rus" and tr.get("text"):
                    ru = _clean(tr.get("text"))
                    break
            if ru:
                break
        if not ru:
            continue
        out.append({"ru": ru, "en": en, "id": row.get("id"),
                    "license": row.get("license") or LICENSE})
        if len(out) >= int(limit):
            break
    return out


# Имена в Tatoeba — половина предложений («Goodbye, mother.», «Hi, Ken.»).
# Решение ученика §130: имена НАДОЕДАЮТ, в уроке их быть не должно.
_NAMES = frozenset("""tom anna ann karen ken mary john jane jack ben bob alice
peter paul george bill kate katie lucy max sam sara sarah david mike nick
robert james jim joe lisa emma henry helen frank susan nancy boston london
paris moscow russia america england japan china brazil munich berlin""".split())


def _capital_words(text):
    """Слова с заглавной НЕ в начале предложения — имена и города."""
    words = re.findall(r"[A-Za-z']+", str(text or ""))
    return [w for w in words[1:] if w[:1].isupper()]


# !!! 06.12.2026: замер по словарю блока 3 Пустыни дал «Fuck your country.»
# и «Russians never laugh.». Корпус живой и БЕЗ ЦЕНЗУРЫ: без фильтра такой
# фразой можно обучить ученика так, что он её и запомнит.
# Национальности и «к кому обращаются»: для урока это шум.
_NATIONS = frozenset("""russian russians englishman french german chinese
japanese american americans british italian spanish arab african asian
european indian mexican""".split())
_VOCATIVE = frozenset("""mother father mom dad mum brother sister son
daughter friend friends guys sir madam teacher doctor mister miss mrs ken
tom anna ann bob sam""".split())

_BAD = frozenset("""fuck fucking fucked shit shitty bitch bastard damn ass
asshole cunt dick pussy whore slut crap hell sexy naked drunk kill murder
die dead gun drugs beer wine vodka stupid idiot dumb hate""".split())

def usable(item, level="A0"):
    """Пара годится уроку? -> (True/False, причина отказа)."""
    ru = str((item or {}).get("ru") or "")
    en = str((item or {}).get("en") or "")
    spec = level_spec.of(level)
    if not ru or not en:
        return False, "пусто"
    words = level_spec.phrase_words(en)
    if words > int(spec.get("max_phrase") or 6):
        return False, "длинно: %d слов" % words
    if level in ("A0", "A1") and _TOO_HARD_A0.search(en):
        return False, "сложная грамматика для %s" % level
    if chr(34) in en or chr(34) in ru:
        return False, "кусок диалога в кавычках"
    caps = _capital_words(en)
    if caps or any(w.lower() in _NAMES
                   for w in re.findall(r"[A-Za-z']+", en)):
        return False, "имя или город: %s" % ", ".join(caps or ["?"])
    words_en = re.findall(r"[A-Za-z']+", en)
    if len(words_en) < 2:
        return False, "обрывок, а не фраза: одно слово"
    # «Goodbye, mother.» — обращение к родному/другу: это реплика из чужого
    # разговора, а не фраза для ученика.
    tail = re.findall(r",\s*([A-Za-z']+)\s*[.!?]$", en)
    if tail and tail[0].lower() in _VOCATIVE:
        return False, "обращение в конце: %s" % tail[0]
    low_words = set(w.lower() for w in words_en)
    if low_words & _NATIONS:
        return False, "национальность: %s" % ", ".join(sorted(low_words & _NATIONS))
    dirty = low_words & _BAD
    if dirty:
        return False, "нецензурное или грубое: %s" % ", ".join(sorted(dirty))
    if len(str(ru)) < 3:
        return False, "перевод пустой"
    return True, ""

def candidates(query, level="A0", want=4, limit=60):
    """Годные пары по запросу (без повторов английской фразы)."""
    out, seen = [], set()
    for item in fetch(query, level=level, limit=limit):
        ok, _why = usable(item, level)
        key = item["en"].lower().strip(" .!?")
        if not ok or key in seen:
            continue
        seen.add(key)
        out.append(item)
        if len(out) >= int(want):
            break
    return out


if __name__ == "__main__":
    for query in sys.argv[1:] or ["my name is"]:
        print("== %s" % query)
        for item in candidates(query):
            print("   %s\n     %s   [#%s %s]"
                  % (item["en"], item["ru"], item["id"], item["license"]))
