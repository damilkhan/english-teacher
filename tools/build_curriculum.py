# -*- coding: utf-8 -*-
"""Сборка учебного плана: 13 локаций × 9 блоков × (3 урока + проверка).

Запускать из корня проекта:
    python tools\\build_curriculum.py

Файл knowledge_base/curriculum.json ПЕРЕЗАПИСЫВАЕТСЯ (он в git, история цела).
Координаты жетонов у КАЖДОЙ локации свои: они сняты с самой картинки — на
карте нарисованы 9 белых кружков с номерами, жетон встаёт точно в свой
кружок. Все картинки приведены к 1248×832.
"""
import io
import math
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "knowledge_base", "curriculum.json")

# Раскладка жетонов — СВОЯ у каждой локации (пиксели картинки 1248×832).
# Порядок в списке = номер блока: 1 — старт, дальше по пунктиру.
# Проверки: tests/test_map_points.py.
POINTS_XY = {
    "desert": [(231, 697), (210, 529), (640, 637), (930, 662), (1053, 541),
               (876, 396), (474, 292), (214, 257), (293, 109)],
    "forest": [(1071, 759), (816, 598), (849, 300), (694, 448), (595, 628),
               (228, 552), (445, 286), (207, 228), (264, 42)],
    "river": [(1178, 583), (966, 724), (718, 554), (490, 433), (778, 376),
              (570, 275), (914, 271), (729, 177), (857, 102)],
    "city": [(137, 780), (281, 670), (545, 493), (337, 326), (112, 202),
             (388, 135), (714, 295), (1017, 440), (1219, 284)],
}

# Локации без картинки рисовать не по чему (карта показывает заглушку
# «карта скоро»), но жетоны всё равно нужны — берём прежнюю раскладку.
POINTS_FALLBACK = [(252, 676), (235, 530), (637, 623), (910, 646), (1024, 542),
                   (860, 414), (482, 321), (237, 288), (311, 159)]


# =========================================================
# §109 (03.12.2026, решение ученика): НАЗВАНИЕ ФОТО-УРОКА — ТЕМА УРОКА,
# А НЕ СОДЕРЖАНИЕ КАРТИНКИ.
#
# Дословно: «не надо давать названия по содержанию фото! это является
# подсказкой, нужно писать на английском что это за урок, то есть какая
# это тема урока!».
#
# Было (§108): название = описание картинки («Photo: two men shake hands»).
# Это готовый ответ: ученику оставалось повторить его, а не рассказать, что
# он видит. Теперь название — ТЕМА блока по-английски («Photo: Saying Hi»).
# Ключ картинки (поле picture) остаётся в плане: привязка картинки к уроку —
# отдельное дело, и от названия она больше не зависит.

# =========================================================
# СЛОВАРНЫЙ ЗАПАС ПО УРОВНЯМ (решение ученика 04.12.2026).
#
# Это НАКОПЛЕННЫЙ запас к концу уровня, по ориентирам Cambridge:
#   A1 ~500, A2 ~1000-1500, B1 ~2000-2500, B2 ~3500-4000, C1 ~6000-8000.
# Предыдущий уровень вычитается: новая карта учит РАЗНИЦУ, а не всё заново.
# Делится на число локаций уровня — у каждой своя доля.
#
# Зачем в плане: кнопка «Слова» и уроки слов должны видеть ЦЕЛЬ, а не
# «сколько получится». Робот «Грабли» считает по этому числу, хватает ли
# в блоке новых слов.
LEVEL_WORDS = {
    "A0": 400,      # старт: числа, приветствия, предметы вокруг
    "A1": 1000,     # быт: семья, дом, работа, покупки
    "A2": 1800,     # поездки, здоровье, планы
    "B1": 2900,     # «порог»: можно жить в языке
    "B2": 4200,     # новости, работа, абстракции
    "C1": 6000,     # нюансы, стиль, идиомы
    "C2": 16000,    # близко к носителю
}

LEVEL_ORDER = ("A0", "A1", "A2", "B1", "B2", "C1", "C2")


def _picture_catalog():
    """{ключ: {level, topic}} из assets/pictures/pictures.json."""
    path = os.path.join(ROOT, "assets", "pictures", "pictures.json")
    try:
        with io.open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return {}
    return dict((data or {}).get("pictures") or {})


def _pictures_up_to(level, catalog):
    """Картинки ДЛЯ ЭТОГО уровня: свои; нет своих — ближайший нижний.

    Уровень локации главнее: ученику A2 нечего делать с фото A0, поэтому
    «все картинки не выше» не годится — берём картинки СВОЕГО уровня, а
    нижние только если своих нет вовсе (у B1/B2/C1 каталога пока нет).
    """
    want = str(level or "").upper()
    rank = LEVEL_ORDER.index(want) if want in LEVEL_ORDER else 0
    by_rank = {}
    for key, card in catalog.items():
        card_level = str(card.get("level") or "").upper()
        if card_level in LEVEL_ORDER:
            by_rank.setdefault(LEVEL_ORDER.index(card_level), []).append(key)
    # свой уровень, иначе ближайший НИЖЕ (A2 → A1 → A0)
    for step in range(rank, -1, -1):
        if by_rank.get(step):
            return sorted(by_rank[step])
    return []


def _picture_for_block(level, block_title, catalog, used):
    """Ключ картинки для блока: сначала по ТЕМЕ, потом по кругу.

    used — счётчик показов: повторяем картинки равномерно, а не «первую по
    алфавиту» (на A0 картинок 5 на 9 блоков — повторов не избежать, но они
    должны быть разнесены).
    """
    keys = _pictures_up_to(level, catalog)
    if not keys:
        return ""
    topic = str(block_title or "").strip().lower()
    if topic:
        exact = [k for k in keys
                 if str((catalog.get(k) or {}).get("topic") or "").lower() == topic]
        near = [k for k in keys
                if topic in str((catalog.get(k) or {}).get("topic") or "").lower()
                or str((catalog.get(k) or {}).get("topic") or "").lower() in topic]
        for group in (exact, near):
            if group:
                fresh = [k for k in group if used.get(k, 0) == min(
                    used.get(x, 0) for x in group)]
                pick = fresh[0]
                used[pick] = used.get(pick, 0) + 1
                return pick
    pick = min(keys, key=lambda k: (used.get(k, 0), k))
    used[pick] = used.get(pick, 0) + 1
    return pick


def point(number, title, lessons, prefix="", layout=None, check=True,
          level="A0", pictures=None, used=None):
    """Блок: заголовок + список (название, тип) для трёх уроков.

    Четвёртый урок — ПРОВЕРОЧНОЕ занятие — добавляется автоматически.
    layout — координаты жетонов ЭТОЙ локации (номер блока = индекс + 1).
    """
    layout = layout if layout else POINTS_FALLBACK
    out = {
        # id блока тоже уникален во всём плане (в каждой локации свои 9 блоков)
        "id": "%spoint_%d" % (prefix, number),
        "number": number,
        "point": list(layout[number - 1]),
        "block_title": title,
        "lessons": [],
    }
    # §111 (03.12.2026, решение ученика): ПЕТЛЯ «Работа над ошибками» —
    # в КАЖДОМ блоке и ПОСЛЕДНИМ уроком: это ворота на следующий блок.
    # Экзаменов (тип "check") больше НЕТ: проверка, объявленная в списке
    # уроков («Проверка: …» у Пустыни), просто выкидывается — её место в
    # конце блока займёт петля.
    row = [(name, ltype) for name, ltype in lessons if ltype != "check"]
    for i, (name, ltype) in enumerate(row, start=1):
        out["lessons"].append({
            # id УНИКАЛЕН ВО ВСЕМ ПЛАНЕ (иначе повтор «1.1» в разных
            # локациях съедался как дубликат), code — то, что видит ученик
            "id": "%s%d.%d" % (prefix, number, i),
            "code": "%d.%d" % (number, i),
            "title": name, "type": ltype})
    # 🔴 04.12.2026 (решение ученика): УРОКИ СЛОВ, ДВА ЭТАПА.
    #   • «Слова: учу» — слово ВИДНО, ученик говорит фразу с ним. Обучение:
    #     баллов и порога нет. Стоит ПОСЛЕ уроков блока.
    #   • «Слова: помню» — слово СКРЫТО, вспоминает сам. Работает как петля:
    #     порог и прогресс-бар. Стоит ПЕРЕД петлёй — она ворота блока.
    # Нарастающая трудность: частично скрытое, потом полностью скрытое.
    learn_no = len(out["lessons"]) + 1
    out["lessons"].append({"id": "%s%d.%d" % (prefix, number, learn_no),
                           "code": "%d.%d" % (number, learn_no),
                           "title": "Words: Learn", "type": "words"})
    # §107 (решение ученика 02.12.2026): ФОТО — ОТДЕЛЬНЫЙ УРОК в каждом
    # блоке (у Пустыни это 1.6). Раньше задание «опиши фото» приезжало
    # хвостом к последнему уроку блока и мешало: и урок не заканчивался
    # толком, и фото путалось с итогом. Теперь у него свой номер: ученик
    # видит его в списке уроков и проходит отдельно.
    next_no = len(out["lessons"]) + 1
    key = _picture_for_block(level, title, pictures or {}, used if used is not None else {})
    photo = {"id": "%s%d.%d" % (prefix, number, next_no),
             "code": "%d.%d" % (number, next_no),
             # §109: название — ТЕМА урока по-английски, а не описание
             # картинки: описание было подсказкой.
             "title": "Photo: " + title,
             "type": "photo"}
    if key:
        photo["picture"] = key
    out["lessons"].append(photo)
    # Этап 2 «помню» — сразу перед петлёй (решение 04.12.2026).
    check_no = len(out["lessons"]) + 1
    out["lessons"].append({"id": "%s%d.%d" % (prefix, number, check_no),
                           "code": "%d.%d" % (number, check_no),
                           "title": "Words: Recall", "type": "words_check"})
    # §111: ПЕТЛЯ — последний урок блока.
    loop_no = len(out["lessons"]) + 1
    out["lessons"].append({"id": "%s%d.%d" % (prefix, number, loop_no),
                           "code": "%d.%d" % (number, loop_no),
                           "title": "Работа над ошибками",
                           "type": "loop"})
    return out


def location(loc_id, title, level, points):
    # «Пустыня» — историческая локация: её уроки остаются с простыми id
    # (1.1, 1.2 …), чтобы НЕ потерять уже пройденное в профиле ученика.
    # Все остальные локации получают префикс: "forest/1.1".
    prefix = "" if loc_id == "desert" else loc_id + "/"
    catalog = _picture_catalog()
    used = {}
    return {
        "id": loc_id,
        "title": title,
        "level": level,
        # картинка локации: assets/map/<id>.png, все приведены к 1248×832
        "image": "assets/map/%s.png" % loc_id,
        "size": [1248, 832],
        # Строка points = (заголовок, уроки[, ставить_проверку]). Третий
        # элемент нужен там, где проверка стоит не в каждом блоке (Пустыня,
        # решение 24.11.2026: проверка после каждого ВТОРОГО блока).
        "points": [point(n, row[0], row[1], prefix, POINTS_XY.get(loc_id),
                         row[2] if len(row) > 2 else True,
                         level=level, pictures=catalog, used=used)
                   for n, row in enumerate(points, start=1)],
    }


def build():
    locations = []

    # ---------- A0 (24.11.2026: переработано по docs/A0_PROGRAM.md) ----------
    # Решение ученика 24.11.2026: программа A0 должна доводить до A1, а не
    # быть оглавлением. Что изменилось против прежней сетки:
    #   + блок 2 «The Alphabet & Spelling» (спеллинг имени — база A0);
    #   + блок 6 «Where Is It?» (in/on/under, Where is…?);
    #   • числа: два блока слиты в один (было 22% курса);
    #   • цвета и предметы слиты в один блок;
    #   + в каждом блоке урок АУДИРОВАНИЯ (listening) — цель проекта
    #     listening & speaking, а listening не было НИ ОДНОГО урока;
    #   • все уроки ГЛАГОЛОМ: тип "chat" (печать) с A0 убран;
    #   • проверка — после каждого ВТОРОГО блока (+ итоговая в блоке 9).
    # Карта не меняется: на картинке 9 кружков, блоков остаётся 9.
    locations.append(location("desert", "Пустыня", "A0", [
        ("Saying Hi", [("Hello / Hi", "speaking"),
                       ("Good morning / Good evening", "speaking"),
                       ("How are you?", "speaking"),
                       ("Goodbye", "speaking"),
                       ("Listening: At the door", "listening")], False),
        ("The Alphabet & Spelling", [("A, B, C…", "speaking"),
                                     ("How do you spell it?", "speaking"),
                                     ("My name in English", "speaking"),
                                     ("Email and address", "listening"),
                                     ("Проверка: Saying Hi + Alphabet", "check")]),
        ("Introducing Yourself", [("My name is…", "speaking"),
                                  ("I'm from…", "speaking"),
                                  ("Nice to meet you", "speaking"),
                                  ("I'm not… / Are you…?", "speaking"),
                                  ("Listening: Two new friends", "listening")], False),
        ("Numbers, Age & Phone", [("0–10", "speaking"),
                                  ("11–100", "speaking"),
                                  ("How old are you?", "speaking"),
                                  ("Phone numbers", "listening"),
                                  ("Проверка: Alphabet + Numbers", "check")]),
        ("Colors & Objects", [("Basic colors", "speaking"),
                              ("What color is it?", "speaking"),
                              ("This is a pen", "speaking"),
                              ("My things", "speaking"),
                              ("Listening: In my bag", "listening")], False),
        ("Where Is It?", [("in / on / under", "speaking"),
                          ("Where is…?", "speaking"),
                          ("Here / there", "speaking"),
                          ("Listening: Where is my phone?", "listening"),
                          ("Проверка: Objects + Where?", "check")]),
        ("Family & People", [("This is my mother", "speaking"),
                             ("He / She is…", "speaking"),
                             ("Who is this?", "speaking"),
                             ("I have a brother", "speaking"),
                             ("Listening: My family photo", "listening")], False),
        ("Days & Time", [("Days of the week", "speaking"),
                         ("What's the time?", "speaking"),
                         ("On Monday, at 7", "speaking"),
                         ("Listening: My week", "listening"),
                         ("Проверка: Family + Days", "check")]),
        ("Likes & My Day", [("I like tea", "speaking"),
                            ("I don't like…", "speaking"),
                            ("Do you like…?", "speaking"),
                            ("My day: I get up at 7", "speaking"),
                            ("Listening: My day", "listening"),
                            ("Итоговая проверка: Пустыня", "check")]),
    ]))

    # ---------- A1 ----------
    locations.append(location("forest", "Лесная тропа", "A1", [
        ("Daily Routine", [("My morning", "speaking"),
                           ("What time do you…?", "speaking"),
                           ("My usual day", "chat")]),
        ("Food & Drinks", [("I eat…", "speaking"),
                           ("At breakfast", "speaking"),
                           ("What do you like to eat?", "chat")]),
        ("At the Store", [("How much is it?", "speaking"),
                         ("I'd like…", "speaking"),
                         ("Shopping list", "chat")]),
        ("Clothes", [("What are you wearing?", "speaking"),
                     ("This shirt is blue", "speaking"),
                     ("My favorite clothes", "chat")]),
        ("House & Rooms", [("There is / There are", "speaking"),
                           ("Where is the kitchen?", "speaking"),
                           ("Describe your home", "chat")]),
        ("Weather & Seasons", [("It's sunny today", "speaking"),
                               ("Seasons and months", "speaking"),
                               ("Weather in my city", "chat")]),
        ("Hobbies & Free Time", [("I like playing…", "speaking"),
                                 ("Free time questions", "speaking"),
                                 ("My hobby", "chat")]),
        ("Transport", [("By bus or by car?", "speaking"),
                       ("How do you get to school?", "speaking"),
                       ("Getting around town", "chat")]),
        ("My Weekend (Past Simple)", [("What did you do?", "speaking"),
                                      ("Yesterday I went…", "speaking"),
                                      ("My last weekend", "chat")]),
    ]))

    locations.append(location("river", "Речная долина", "A1", [
        ("Directions & Places", [("Where is the bank?", "speaking"),
                                 ("Turn left / go straight", "speaking"),
                                 ("My town", "chat")]),
        ("Health & Doctor", [("I have a headache", "speaking"),
                             ("At the doctor", "speaking"),
                             ("Healthy habits", "chat")]),
        ("Phone Calls", [("Hello, it's Damil", "speaking"),
                         ("Can I speak to…?", "speaking"),
                         ("Texting a friend", "chat")]),
        ("Invitations & Plans", [("Are you free on Friday?", "speaking"),
                                 ("Let's meet at…", "speaking"),
                                 ("Weekend plans", "chat")]),
        ("Feelings & Opinions", [("I feel happy", "speaking"),
                                 ("I think that…", "speaking"),
                                 ("How do you feel today?", "chat")]),
        ("Describing People", [("She is tall and kind", "speaking"),
                               ("What does he look like?", "speaking"),
                               ("My best friend", "chat")]),
        ("School & Studies", [("My favorite subject", "speaking"),
                              ("In the classroom", "speaking"),
                              ("My school day", "chat")]),
        ("Vacation & Trips", [("Last summer I…", "speaking"),
                              ("Where did you go?", "speaking"),
                              ("My best trip", "chat")]),
        ("Future Plans", [("I'm going to…", "speaking"),
                          ("What will you do?", "speaking"),
                          ("Next year", "chat")]),
    ]))

    # ---------- A2 ----------
    locations.append(location("city", "Городские улицы", "A2", [
        ("Making Arrangements", [("Shall we meet at six?", "speaking"),
                                 ("Sorry, I can't — I'm busy", "speaking"),
                                 ("Agreeing on a time", "chat")]),
        ("At the Restaurant", [("Can I have the menu?", "speaking"),
                               ("I'd like a coffee, please", "speaking"),
                               ("Ordering food", "chat")]),
        ("Shopping & Money", [("It's too expensive", "speaking"),
                              ("Can I pay by card?", "speaking"),
                              ("A good buy", "chat")]),
        ("Comparing Things", [("Bigger than / the biggest", "speaking"),
                              ("Better or worse?", "speaking"),
                              ("Two phones: which one?", "chat")]),
        ("Experiences (Present Perfect)", [("Have you ever been…?", "speaking"),
                                           ("I have never tried…", "speaking"),
                                           ("My life experiences", "chat")]),
        ("Rules & Obligations", [("You must / You have to", "speaking"),
                                 ("At school we can't…", "speaking"),
                                 ("House rules", "chat")]),
        ("Technology", [("My phone is broken", "speaking"),
                        ("How do I use this app?", "speaking"),
                        ("Phones and me", "chat")]),
        ("Work & Jobs", [("What do you do?", "speaking"),
                         ("My dream job", "speaking"),
                         ("Jobs in my family", "chat")]),
        ("Telling a Story (Past Continuous)", [("I was walking when…", "speaking"),
                                               ("What happened next?", "speaking"),
                                               ("A funny story", "chat")]),
    ]))

    locations.append(location("mountain", "Горный перевал", "A2", [
        ("Travel & Booking", [("I'd like to book a room", "speaking"),
                              ("At the airport", "speaking"),
                              ("Planning a trip", "chat")]),
        ("Problems & Complaints", [("Excuse me, there is a problem", "speaking"),
                                   ("Could you help me?", "speaking"),
                                   ("A bad hotel", "chat")]),
        ("Advice & Suggestions", [("You should…", "speaking"),
                                  ("Why don't you…?", "speaking"),
                                  ("Asking for advice", "chat")]),
        ("Possibility", [("It might rain", "speaking"),
                         ("Maybe / perhaps", "speaking"),
                         ("What could happen?", "chat")]),
        ("Preferences", [("I'd rather…", "speaking"),
                         ("I prefer tea to coffee", "speaking"),
                         ("What do you prefer?", "chat")]),
        ("Describing Places", [("It's a quiet town", "speaking"),
                               ("What is it like?", "speaking"),
                               ("My favorite place", "chat")]),
        ("Sport & Fitness", [("I play football", "speaking"),
                             ("How often do you…?", "speaking"),
                             ("Sport in my life", "chat")]),
        ("Media & Entertainment", [("What's on TV?", "speaking"),
                                   ("I watched a great movie", "speaking"),
                                   ("Movies and music", "chat")]),
        ("First Conditional", [("If it rains, I will…", "speaking"),
                               ("What will happen if…?", "speaking"),
                               ("If I have time…", "chat")]),
    ]))

    # ---------- B1 ----------
    locations.append(location("coast", "Морской берег", "B1", [
        ("Ambitions & Dreams", [("I've always wanted to…", "speaking"),
                                ("My goals for this year", "speaking"),
                                ("Dreams and plans", "chat")]),
        ("Relationships", [("We've known each other for…", "speaking"),
                           ("Friendship matters", "speaking"),
                           ("People in my life", "chat")]),
        ("Environment", [("We should recycle", "speaking"),
                         ("Problems in my city", "speaking"),
                         ("Being eco-friendly", "chat")]),
        ("News & Current Events", [("Did you hear about…?", "speaking"),
                                   ("In my opinion, the news…", "speaking"),
                                   ("A story I read", "chat")]),
        ("Past Habits (used to)", [("I used to play…", "speaking"),
                                   ("How things have changed", "speaking"),
                                   ("When I was a child", "chat")]),
        ("Present Perfect Continuous", [("I've been learning English for…", "speaking"),
                                        ("How long have you been…?", "speaking"),
                                        ("What have you been doing?", "chat")]),
        ("Reported Speech", [("She said that…", "speaking"),
                             ("He told me to…", "speaking"),
                             ("What did they say?", "chat")]),
        ("Agreeing & Disagreeing", [("I completely agree", "speaking"),
                                    ("I'm afraid I disagree", "speaking"),
                                    ("A friendly argument", "chat")]),
        ("Giving Opinion", [("From my point of view…", "speaking"),
                            ("The pros and cons", "speaking"),
                            ("Should students wear uniforms?", "chat")]),
    ]))

    locations.append(location("bazaar", "Ночной рынок", "B1", [
        ("Negotiating", [("Could you lower the price?", "speaking"),
                         ("That's my final offer", "speaking"),
                         ("Bargaining politely", "chat")]),
        ("Food Culture", [("Traditional dishes", "speaking"),
                          ("How is it cooked?", "speaking"),
                          ("Food from my country", "chat")]),
        ("Festivals & Traditions", [("We celebrate…", "speaking"),
                                    ("A festival I love", "speaking"),
                                    ("Traditions in my family", "chat")]),
        ("Fashion & Style", [("It suits you", "speaking"),
                             ("What's in fashion now?", "speaking"),
                             ("My style", "chat")]),
        ("Money & Budget", [("I save money for…", "speaking"),
                            ("Spending or saving?", "speaking"),
                            ("My monthly budget", "chat")]),
        ("City vs Countryside", [("Living in the city", "speaking"),
                                 ("Advantages and drawbacks", "speaking"),
                                 ("Where would you live?", "chat")]),
        ("Anecdotes", [("You won't believe this…", "speaking"),
                       ("A funny thing happened", "speaking"),
                       ("Tell me a story", "chat")]),
        ("Speculation (Modals)", [("It must be…", "speaking"),
                                  ("It can't be true", "speaking"),
                                  ("What do you think happened?", "chat")]),
        ("Making Decisions", [("I've decided to…", "speaking"),
                              ("It's a difficult choice", "speaking"),
                              ("A decision I made", "chat")]),
    ]))

    locations.append(location("aurora", "Северное сияние", "B1", [
        ("Nature & Wildlife", [("Animals in my region", "speaking"),
                               ("Protecting nature", "speaking"),
                               ("The wild world", "chat")]),
        ("Science & Discovery", [("A discovery I find amazing", "speaking"),
                                 ("How does it work?", "speaking"),
                                 ("Science in everyday life", "chat")]),
        ("Learning & Memory", [("How I learn best", "speaking"),
                               ("Tricks to remember words", "speaking"),
                               ("My learning habits", "chat")]),
        ("Cultural Differences", [("In my culture…", "speaking"),
                                  ("What surprised me abroad", "speaking"),
                                  ("Culture and manners", "chat")]),
        ("Phrasal Verbs", [("Get up, give up, look after", "speaking"),
                           ("Using phrasal verbs in speech", "speaking"),
                           ("Phrasal verbs in a story", "chat")]),
        ("Everyday Idioms", [("It's a piece of cake", "speaking"),
                             ("Break the ice", "speaking"),
                             ("Idioms I like", "chat")]),
        ("Detailed Storytelling", [("Setting the scene", "speaking"),
                                   ("Adding details and feelings", "speaking"),
                                   ("A story with a twist", "chat")]),
        ("Debating", [("I'd like to argue that…", "speaking"),
                      ("Counter-arguments", "speaking"),
                      ("Two sides of one question", "chat")]),
        ("Fluency Review", [("Speaking about anything", "speaking"),
                            ("Keeping the talk going", "speaking"),
                            ("Free conversation", "chat")]),
    ]))

    # ---------- B2 ----------
    locations.append(location("ruins", "Заброшенные руины", "B2", [
        ("Second Conditional", [("If I had more time…", "speaking"),
                                ("What would you do?", "speaking"),
                                ("Imaginary situations", "chat")]),
        ("Third Conditional", [("If I had known…", "speaking"),
                               ("Looking back with regret", "speaking"),
                               ("What might have been", "chat")]),
        ("Wishes & Regrets", [("I wish I could…", "speaking"),
                              ("I should have…", "speaking"),
                              ("Regrets and lessons", "chat")]),
        ("Hypothetical Situations", [("Suppose you were…", "speaking"),
                                     ("What if…?", "speaking"),
                                     ("A difficult choice", "chat")]),
        ("Past Perfect", [("By the time I arrived…", "speaking"),
                          ("Sequencing past events", "speaking"),
                          ("A complicated day", "chat")]),
        ("Passive Voice", [("It was built in…", "speaking"),
                           ("The story was told by…", "speaking"),
                           ("News in the passive", "chat")]),
        ("Reported Speech (advanced)", [("She claimed that…", "speaking"),
                                        ("He denied doing it", "speaking"),
                                        ("Retelling a conversation", "chat")]),
        ("Relative Clauses", [("The man who…", "speaking"),
                              ("Defining and non-defining", "speaking"),
                              ("Describing precisely", "chat")]),
        ("Complex Narrative", [("Building tension", "speaking"),
                               ("Ending with impact", "speaking"),
                               ("Tell a complete story", "chat")]),
    ]))

    locations.append(location("volcano", "Вулкан", "B2", [
        ("Arguments & Persuasion", [("Convincing someone", "speaking"),
                                    ("Handling objections", "speaking"),
                                    ("Persuasive speaking", "chat")]),
        ("Register", [("Formal or informal?", "speaking"),
                      ("Choosing the right tone", "speaking"),
                      ("An email and a message", "chat")]),
        ("Work & Career", [("Career paths", "speaking"),
                           ("A job interview", "speaking"),
                           ("My professional plans", "chat")]),
        ("Business Communication", [("Meetings and deadlines", "speaking"),
                                    ("Negotiating a deal", "speaking"),
                                    ("A business call", "chat")]),
        ("Risk & Decisions", [("Weighing risks", "speaking"),
                              ("Taking a chance", "speaking"),
                              ("A risky decision", "chat")]),
        ("Media & Bias", [("How news shapes opinion", "speaking"),
                          ("Fake news and trust", "speaking"),
                          ("Analysing an article", "chat")]),
        ("Academic Discussion", [("Presenting an argument", "speaking"),
                                 ("Referring to sources", "speaking"),
                                 ("A short academic talk", "chat")]),
        ("Presentations", [("Structuring a talk", "speaking"),
                           ("Handling questions", "speaking"),
                           ("My mini presentation", "chat")]),
        ("Debating Complex Topics", [("A structured debate", "speaking"),
                                     ("Rebuttals and evidence", "speaking"),
                                     ("A controversial question", "chat")]),
    ]))

    locations.append(location("ice", "Ледяные пещеры", "B2", [
        ("Nuanced Emotions", [("Expressing how you really feel", "speaking"),
                              ("Empathy and support", "speaking"),
                              ("A difficult conversation", "chat")]),
        ("Abstract Ideas", [("Freedom, success, happiness", "speaking"),
                            ("Defining an idea", "speaking"),
                            ("What success means to me", "chat")]),
        ("Ethics & Dilemmas", [("What is the right thing?", "speaking"),
                               ("A moral dilemma", "speaking"),
                               ("Right and wrong", "chat")]),
        ("Emphasis (Cleft Sentences)", [("What I really need is…", "speaking"),
                                        ("It was him who…", "speaking"),
                                        ("Emphasising a point", "chat")]),
        ("Inversion", [("Never have I…", "speaking"),
                       ("Rarely does she…", "speaking"),
                       ("Dramatic emphasis", "chat")]),
        ("Advanced Modals", [("It might have been…", "speaking"),
                             ("He must have forgotten", "speaking"),
                             ("Deducing the past", "chat")]),
        ("Cohesion & Linking", [("Connecting ideas smoothly", "speaking"),
                                ("However, moreover, therefore", "speaking"),
                                ("A coherent answer", "chat")]),
        ("Precision in Vocabulary", [("Choosing the exact word", "speaking"),
                                     ("Avoiding repetition", "speaking"),
                                     ("Rich descriptions", "chat")]),
        ("Fluency Under Pressure", [("Thinking on your feet", "speaking"),
                                    ("Speaking without preparation", "speaking"),
                                    ("A spontaneous answer", "chat")]),
    ]))

    # ---------- C1 ----------
    locations.append(location("sky", "Небесные острова", "C1", [
        ("Idiomatic Fluency", [("Idioms in natural speech", "speaking"),
                               ("Using idioms sparingly and well", "speaking"),
                               ("A story full of idioms", "chat")]),
        ("Nuance & Register", [("Shades of meaning", "speaking"),
                               ("Speaking appropriately", "speaking"),
                               ("Formal and colloquial versions", "chat")]),
        ("Discourse Markers", [("Structuring a long answer", "speaking"),
                               ("Signposting and linking", "speaking"),
                               ("A well-organized opinion", "chat")]),
        ("Mixed Conditionals", [("If I had taken that job…", "speaking"),
                               ("Complex hypotheticals", "speaking"),
                               ("Looking back and forward", "chat")]),
        ("Advanced Phrasal Verbs", [("Put up with, come across", "speaking"),
                                    ("Natural phrasal usage", "speaking"),
                                    ("Phrasal verbs in context", "chat")]),
        ("Collocations & Chunks", [("Words that go together", "speaking"),
                                   ("Speaking in chunks", "speaking"),
                                   ("Fluent formulations", "chat")]),
        ("Professional Speaking", [("Interviews and meetings", "speaking"),
                                   ("Presenting with confidence", "speaking"),
                                   ("A professional discussion", "chat")]),
        ("Implicit Meaning", [("Reading between the lines", "speaking"),
                              ("Sarcasm, irony, hints", "speaking"),
                              ("What did they really mean?", "chat")]),
        ("Long Turns", [("Speaking for two minutes", "speaking"),
                        ("Developing an argument", "speaking"),
                        ("A monologue on any topic", "chat")]),
    ]))

    locations.append(location("space", "Космическая станция", "C1", [
        ("Speculating About the Future", [("Where we are heading", "speaking"),
                                          ("Technology in 2050", "speaking"),
                                          ("My vision of the future", "chat")]),
        ("Philosophical Debate", [("What makes us human?", "speaking"),
                                  ("Arguing a philosophical point", "speaking"),
                                  ("A deep question", "chat")]),
        ("Persuasive Rhetoric", [("Building a persuasive case", "speaking"),
                                 ("Rhetorical devices", "speaking"),
                                 ("A speech", "chat")]),
        ("Storytelling Masterclass", [("Voice, pace, detail", "speaking"),
                                      ("A story that holds attention", "speaking"),
                                      ("Your best story", "chat")]),
        ("Humour & Cultural Nuance", [("Jokes that travel", "speaking"),
                                      ("Understanding humour", "speaking"),
                                      ("A funny misunderstanding", "chat")]),
        ("High-level Negotiation", [("Finding common ground", "speaking"),
                                    ("Handling disagreement", "speaking"),
                                    ("A difficult negotiation", "chat")]),
        ("Public Speaking", [("Managing nerves and delivery", "speaking"),
                             ("Engaging an audience", "speaking"),
                             ("A short public talk", "chat")]),
        ("Precision & Hedging", [("Softeners and qualifiers", "speaking"),
                                 ("Saying exactly what you mean", "speaking"),
                                 ("Careful but clear", "chat")]),
        ("Exam Simulation", [("Picture description", "speaking"),
                             ("Discussion questions", "speaking"),
                             ("A long turn on a topic", "chat")]),
    ]))

    _add_word_targets(locations)
    return {"version": 2, "locations": locations}


def _add_word_targets(locations):
    """Прописать в каждую локацию, СКОЛЬКО новых слов она должна дать.

    target_words — сколько новых слов вводит ЭТА локация (доля уровня),
    target_total — накопленный запас к её концу (то, что ученик знает).
    per_block    — минимум новых слов на блок: по нему робот «Грабли»
                   проверяет, не пустой ли блок.

    Решение ученика 04.12.2026: слова копятся, а не сбрасываются — к концу
    карты запас должен соответствовать следующему уровню.
    """
    by_level = {}
    for loc in locations:
        by_level.setdefault(str(loc.get("level") or ""), []).append(loc)
    order = [lvl for lvl in LEVEL_ORDER if lvl in by_level]
    prev = 0
    for lvl in order:
        total = int(LEVEL_WORDS.get(lvl) or 0)
        fresh = max(0, total - prev)
        group = by_level[lvl]
        share = int(round(float(fresh) / max(1, len(group))))
        for loc in group:
            blocks = max(1, len(loc.get("points") or []))
            loc["target_words"] = share
            loc["target_total"] = total
            loc["per_block"] = int(math.ceil(float(share) / blocks))
        prev = total


def main():
    data = build()
    with io.open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    total_points = sum(len(l["points"]) for l in data["locations"])
    total_lessons = sum(len(p["lessons"]) for l in data["locations"]
                        for p in l["points"])
    checks = sum(1 for l in data["locations"] for p in l["points"]
                 for les in p["lessons"] if les["type"] == "check")
    print("записано: %s" % OUT)
    print("локаций: %d | блоков: %d | уроков: %d (из них проверок: %d)"
          % (len(data["locations"]), total_points, total_lessons, checks))
    for loc in data["locations"]:
        n = sum(len(p["lessons"]) for p in loc["points"])
        print("  %-4s %-20s точек %d, уроков %d"
              % (loc["level"], loc["title"], len(loc["points"]), n))


if __name__ == "__main__":
    main()
