# -*- coding: utf-8 -*-
"""МАТЕРИАЛ УРОКОВ ПУСТЫНИ (A0) — блоки 3–9 (06.12.2026).

🔴 НЕ ПЕРЕСОБИРАТЬ (13.12.2026): этот источник УСТАРЕЛ. В нём ещё
старые имена (Том/Анна) и НЕТ полей story/quiz/answers, а сборщик
build_lessons.py не умеет писать рассказ. Пересборка ЗАТРЁТ живые уроки в
data/lessons_a0.json. Материал правится скриптом по JSON (образец:
logs/_patch164.py). Уроки-рассказы: 1.1-1.6, 3.1-3.4.

Урок = topic, words, phrases (ru/en/rule/why), scene (реплики, двое
говорящих), ask (3 вопроса УЧЕНИКУ — не викторина по сцене, правило 1.10). Слова — из словаря блока
(data/words_a0.json), чтобы урок и урок слов учили одно и то же.
Пересобирать НЕЛЬЗЯ (см. предупреждение выше).
"""

LESSONS = {}

# =========================================================
# БЛОК 3 — «Знакомство: кто ты и откуда»
# =========================================================
LESSONS["3.1"] = {
    "topic": "Introducing Yourself",
    "words": ["my name is", "full name", "first name", "what is your name",
              "my", "your", "name", "nice", "glad", "student", "teacher",
              "meet", "and you"],
    "phrases": [
        ("Меня зовут Том.", "My name is Tom.", "word_order",
         "Имя ставим после name is, а не перед."),
        ("Как тебя зовут?", "What is your name?", "word_order",
         "Вопрос: What is + your name."),
        ("Приятно познакомиться.", "Nice to meet you.", "word_choice",
         "Nice to meet you — при первом знакомстве."),
        ("Я студент, а ты?", "I am a student. And you?", "word_choice",
         "And you? — вернуть вопрос собеседнику."),
    ],
    "scene": [
        ("Tom", "My name is Tom."),
        ("Anna", "My name is Anna. Nice to meet you."),
        ("Tom", "Nice to meet you too."),
        ("Anna", "What is your full name?"),
        ("Tom", "My full name is Tom Smith."),
    ],
    "ask": [
        "What is your name?",
        "Are you a student?",
        "What do you say when you meet someone?",
    ],
}

LESSONS["3.2"] = {
    "topic": "I'm from",
    "words": ["where are you from", "I am from", "country", "city", "Russia",
              "live", "I live in", "here", "there", "big", "small", "home",
              "old"],
    "phrases": [
        ("Откуда ты?", "Where are you from?", "word_order",
         "Where are you from — порядок слов вопроса."),
        ("Я из России.", "I am from Russia.", "preposition",
         "from — «из», страна без артикля."),
        ("Я живу в большом городе.", "I live in a big city.", "article",
         "city исчисляемое: a big city."),
        ("Мой город маленький и старый.", "My city is small and old.",
         "word_choice", "Прилагательные после is: is small and old."),
    ],
    "scene": [
        ("Tom", "Where are you from?"),
        ("Anna", "I am from Russia. And you?"),
        ("Tom", "I am from Russia too. I live in a big city."),
        ("Anna", "My city is small. My home is old."),
        ("Tom", "My country is big and beautiful."),
    ],
    "ask": [
        "Where are you from?",
        "Do you live in a big city?",
        "Is your city big or small?",
    ],
}

LESSONS["3.3"] = {
    "topic": "Nice to meet you",
    "words": ["nice to meet you", "meet", "friend", "greeting", "too", "very",
              "interesting", "funny", "beautiful", "welcome", "glad", "photo",
              "language"],
    "phrases": [
        ("Это мой друг.", "This is my friend.", "article",
         "This is + один человек: a friend."),
        ("Очень приятно.", "Very nice to meet you.", "word_choice",
         "Very усиливает nice."),
        ("Я тоже рад.", "I am glad too.", "word_order",
         "too стоит в конце предложения."),
        ("Английский язык очень интересный.", "The English language is very interesting.",
         "article", "Перед language нужен the."),
    ],
    "scene": [
        ("Tom", "Hi! This is my friend Anna."),
        ("Anna", "Hello! Nice to meet you."),
        ("Tom", "Nice to meet you too. Anna is a student."),
        ("Anna", "I learn the English language. It is very interesting."),
        ("Tom", "Welcome! Here is my photo."),
    ],
    "ask": [
        "Is English interesting for you?",
        "Can you tell me about your friend?",
        "What do you say to a new friend?",
    ],
}

LESSONS["3.4"] = {
    "topic": "I'm not / Are you…?",
    "words": ["I am not", "are you", "yes", "no", "work", "I work", "learn",
              "English", "Russian", "speak", "a little", "well", "school"],
    "phrases": [
        ("Я не студент.", "I am not a student.", "word_order",
         "Отрицание: am + not (а не do not)."),
        ("Ты студент?", "Are you a student?", "word_order",
         "Вопрос с am/is/are — на первом месте глагол."),
        ("Я работаю в школе.", "I work in a school.", "article",
         "work в школе — in a school."),
        ("Я говорю по-английски немного.", "I speak English a little.",
         "word_choice", "a little — «немного», стоит после English."),
    ],
    "scene": [
        ("Tom", "Are you a student?"),
        ("Anna", "Yes, I am a student. Are you a student too?"),
        ("Tom", "No, I am not a student. I work in a school."),
        ("Anna", "Do you speak English?"),
        ("Tom", "Yes. I speak English a little. I learn every day."),
    ],
    "ask": [
        "Do you work in a school?",
        "Do you speak English well?",
        "Are you a student or a teacher?",
    ],
}

# =========================================================
# БЛОК 4 — «Числа, возраст, телефон»
# =========================================================
LESSONS["4.1"] = {
    "topic": "0–10",
    "words": ["zero", "one", "two", "three", "four", "five", "six", "seven",
              "eight", "nine", "ten", "number", "count", "first"],
    "phrases": [
        ("Считай от одного до десяти.", "Count from one to ten.", "word_choice",
         "Count from … to … — «считай от … до …»."),
        ("У меня пять книг.", "I have five books.", "plural",
         "После five — множественное число: books."),
        ("Это первое число.", "This is the first number.", "article",
         "Порядковое число требует the."),
        ("Ноль — это тоже число.", "Zero is a number too.", "article",
         "a number — одно из чисел."),
    ],
    "scene": [
        ("Tom", "Count from one to ten, please."),
        ("Anna", "One, two, three, four, five."),
        ("Tom", "Good! Now six, seven, eight, nine, ten."),
        ("Anna", "I have five books and six pens."),
        ("Tom", "Zero is a number too."),
    ],
    "ask": [
        "Can you count from one to ten?",
        "How many books do you have?",
        "Can you say zero, please?",
    ],
}

LESSONS["4.2"] = {
    "topic": "11–100",
    "words": ["eleven", "twelve", "thirteen", "twenty", "thirty", "forty",
              "fifty", "hundred", "many", "few", "more", "less", "how many"],
    "phrases": [
        ("Одиннадцать, двенадцать, тринадцать.", "Eleven, twelve, thirteen.",
         "spelling", "13 — thirteen, не «threeteen»."),
        ("У меня двадцать пять слов.", "I have twenty-five words.", "spelling",
         "Десятки и единицы — через дефис: twenty-five."),
        ("Сколько у тебя книг?", "How many books do you have?", "word_order",
         "How many + множественное число."),
        ("Мне нужно больше времени.", "I need more time.", "word_choice",
         "more — «больше», time неисчисляемое."),
    ],
    "scene": [
        ("Tom", "How many words do you know?"),
        ("Anna", "I know twenty words. Eleven and twelve are new."),
        ("Tom", "I know fifty words. Thirty are easy."),
        ("Anna", "One hundred is a big number."),
        ("Tom", "Yes. I need more time and more words."),
    ],
    "ask": [
        "Can you say eleven, twelve, thirteen?",
        "How many words do you know?",
        "Do you need more time?",
    ],
}

LESSONS["4.3"] = {
    "topic": "How old are you?",
    "words": ["how old are you", "years old", "year", "age", "young", "older",
              "younger", "birthday", "month", "wait", "minute", "hour"],
    "phrases": [
        ("Сколько тебе лет?", "How old are you?", "word_order",
         "How old are you — готовый вопрос, не переводим слова по одному."),
        ("Мне двадцать лет.", "I am twenty years old.", "plural",
         "После числа — years: twenty years old."),
        ("Он старше меня.", "He is older than me.", "comparison",
         "older — сравнительная степень, дальше than."),
        ("Подожди минуту.", "Wait a minute, please.", "article",
         "a minute — одна минута."),
    ],
    "scene": [
        ("Tom", "How old are you?"),
        ("Anna", "I am twenty years old. And you?"),
        ("Tom", "I am thirty. My brother is younger than me."),
        ("Anna", "My sister is older. She is forty."),
        ("Tom", "Wait a minute. Is she your sister?"),
    ],
    "ask": [
        "How old are you?",
        "Are you older than your brother?",
        "Can you wait a minute, please?",
    ],
}

# =========================================================
# БЛОК 5 — «Цвета и вещи»
# =========================================================
LESSONS["5.1"] = {
    "topic": "Basic colors",
    "words": ["color", "red", "blue", "green", "yellow", "black", "white",
              "grey", "brown", "dark", "light", "favorite"],
    "phrases": [
        ("Какой твой любимый цвет?", "What is your favorite color?",
         "word_order", "What is + your favorite color."),
        ("Мой любимый цвет — синий.", "My favorite color is blue.", "article",
         "Названия цветов без артикля."),
        ("Небо синее.", "The sky is blue.", "article",
         "Небо одно: the sky."),
        ("Это тёмно-зелёный.", "It is dark green.", "word_choice",
         "dark + цвет: тёмный оттенок."),
    ],
    "scene": [
        ("Tom", "What is your favorite color?"),
        ("Anna", "My favorite color is blue. The sky is blue."),
        ("Tom", "I like green and yellow."),
        ("Anna", "My bag is dark brown."),
        ("Tom", "My phone is black and white."),
    ],
    "ask": [
        "What is your favorite color?",
        "Is the sky blue today?",
        "What color is your bag?",
    ],
}

LESSONS["5.2"] = {
    "topic": "What color is it?",
    "words": ["what color is it", "what is this", "these", "thing", "pink",
              "orange", "purple", "pen", "pencil", "notebook", "paper", "box"],
    "phrases": [
        ("Какого это цвета?", "What color is it?", "word_order",
         "What color is it — готовый вопрос."),
        ("Что это?", "What is this?", "word_order",
         "this — «это» про одну вещь рядом."),
        ("Это розовая ручка.", "This is a pink pen.", "article",
         "Прилагательное перед существительным: a pink pen."),
        ("Эти вещи белые.", "These things are white.", "plural",
         "These + множественное число, дальше are."),
    ],
    "scene": [
        ("Tom", "What is this?"),
        ("Anna", "This is a pen. It is pink."),
        ("Tom", "What color is it?"),
        ("Anna", "It is pink. These things are white."),
        ("Tom", "This is a purple notebook."),
    ],
    "ask": [
        "What color is your pen?",
        "Do you have a pink pen?",
        "What color are your things?",
    ],
}

LESSONS["5.3"] = {
    "topic": "This is a pen",
    "words": ["this is", "cup", "table", "chair", "bottle", "water", "tea",
              "coffee", "window", "clock", "lamp", "wall"],
    "phrases": [
        ("Это чашка.", "This is a cup.", "article",
         "Один предмет: a cup."),
        ("Бутылка на столе.", "The bottle is on the table.", "preposition",
         "on — «на» поверхности."),
        ("Это вода, а не чай.", "This is water, not tea.",
         "word_order", "Отрицание: is not."),
        ("Часы на стене.", "The clock is on the wall.", "preposition",
         "На стене — on the wall."),
    ],
    "scene": [
        ("Tom", "This is a cup. The cup is on the table."),
        ("Anna", "This is a bottle. Water is in the bottle."),
        ("Tom", "Is this tea?"),
        ("Anna", "No, this is not tea. This is coffee."),
        ("Tom", "The clock is on the wall, and the lamp is on the table."),
    ],
    "ask": [
        "Is your cup on the table?",
        "Do you drink tea or water?",
        "Is there a clock on your wall?",
    ],
}

LESSONS["5.4"] = {
    "topic": "My things",
    "words": ["book", "bag", "key", "computer", "glasses", "carry", "open",
              "close", "take", "give", "pocket", "favorite", "picture"],
    "phrases": [
        ("В моей сумке книга.", "My bag has a book.",
         "word_order", "has — «имеет» для he/she/it."),
        ("Дай мне ручку, пожалуйста.", "Give me the pen, please.", "article",
         "Конкретная ручка: the pen."),
        ("Ключ в кармане.", "The key is in my pocket.", "preposition",
         "В кармане — in my pocket."),
        ("Открой сумку, пожалуйста.", "Open your bag, please.", "word_order",
         "Open без to: глагол-команда."),
    ],
    "scene": [
        ("Tom", "My bag has a book, a key and my glasses."),
        ("Anna", "Is your computer in the bag too?"),
        ("Tom", "Yes. I carry my computer every day."),
        ("Anna", "Give me the book, please."),
        ("Tom", "Here it is. The key is in my pocket."),
    ],
    "ask": [
        "What is in your bag?",
        "Is the key in your pocket?",
        "Can you open your bag, please?",
    ],
}

# =========================================================
# БЛОК 6 — «Где это? in / on / under»
# =========================================================
LESSONS["6.1"] = {
    "topic": "in / on / under",
    "words": ["in", "on", "under", "next to", "between", "behind",
              "in front of", "near", "inside", "outside", "above", "below"],
    "phrases": [
        ("Ручка в сумке.", "The pen is in the bag.", "preposition",
         "Внутри — in."),
        ("Книга на столе.", "The book is on the table.", "preposition",
         "На поверхности — on."),
        ("Сумка под столом.", "The bag is under the table.", "preposition",
         "Под — under."),
        ("Стул рядом с ней.", "The chair is next to it.",
         "preposition", "next to — «рядом с», два слова."),
    ],
    "scene": [
        ("Tom", "Where is the pen?"),
        ("Anna", "The pen is in the bag."),
        ("Tom", "And the book? Is it on the table?"),
        ("Anna", "No, the book is under the table."),
        ("Tom", "The chair is next to the table, and the box is behind it."),
    ],
    "ask": [
        "Where is your pen?",
        "Where is your book?",
        "Is your chair next to the table?",
    ],
}

LESSONS["6.2"] = {
    "topic": "Where is…?",
    "words": ["where is", "where are", "room", "kitchen", "bedroom",
              "bathroom", "flat", "find", "look for", "I lost",
              "I can not see", "somewhere", "everywhere"],
    "phrases": [
        ("Где моя сумка?", "Where is my bag?", "word_order",
         "Where is + кто/что (один предмет)."),
        ("Где мои ключи?", "Where are my keys?", "plural",
         "Ключи — множественное число: are не is."),
        ("Я не вижу телефон.", "I can not see my phone.", "word_order",
         "can not + глагол без to."),
        ("Я потерял ключ.", "I lost my key.", "past_simple",
         "lost — прошедшее время от lose."),
    ],
    "scene": [
        ("Tom", "Where is my phone?"),
        ("Anna", "I do not know. Look in the kitchen."),
        ("Tom", "I can not see it. I lost my phone."),
        ("Anna", "Where are your keys?"),
        ("Tom", "My keys are in the bedroom. My phone is somewhere here."),
    ],
    "ask": [
        "Where are your keys?",
        "Can you see your phone?",
        "Did you lose your key?",
    ],
}

LESSONS["6.3"] = {
    "topic": "Here / there",
    "words": ["here", "there", "over there", "nearby", "far", "place",
              "look", "see", "put", "floor", "corner", "shelf", "drawer"],
    "phrases": [
        ("Положи это здесь.", "Put it here, please.", "word_order",
         "it — «это», перед here."),
        ("Мой дом недалеко.", "My home is nearby.", "word_choice",
         "nearby — «рядом», одно слово, в конце."),
        ("Магазин далеко.", "The shop is far.", "article",
         "Магазин конкретный: the shop."),
        ("Посмотри туда.", "Look over there, please.", "word_choice",
         "over there — «вон там», дальше, чем there."),
    ],
    "scene": [
        ("Tom", "Put the book here, please."),
        ("Anna", "Here? On the floor?"),
        ("Tom", "No, on the shelf. Look over there."),
        ("Anna", "I see it. The shelf is in the corner."),
        ("Tom", "The shop is far, but my home is nearby."),
    ],
    "ask": [
        "Is your home nearby?",
        "Is your shop far or near?",
        "Can you put your book here?",
    ],
}

# =========================================================
# БЛОК 7 — «Семья»
# =========================================================
LESSONS["7.1"] = {
    "topic": "Family & People",
    "words": ["family", "mother", "father", "parents", "brother", "sister",
              "grandmother", "grandfather", "husband", "wife", "photo",
              "family photo", "together"],
    "phrases": [
        ("Это моя мама.", "This is my mother.", "word_choice",
         "Мама по-английски mother, не «mama» в нейтральной речи."),
        ("Это мои родители.", "These are my parents.", "plural",
         "Родители — двое: These are."),
        ("Мы живём вместе.", "We live together.", "word_order",
         "together стоит в конце."),
        ("У меня большая семья.", "I have a big family.", "article",
         "a big family — одна из семей."),
    ],
    "scene": [
        ("Tom", "This is my family photo."),
        ("Anna", "Is this your mother?"),
        ("Tom", "Yes, this is my mother and this is my father."),
        ("Anna", "These are your parents. And who is this?"),
        ("Tom", "My sister. We live together."),
    ],
    "ask": [
        "Do you have a big family?",
        "Do you live with your parents?",
        "Can you tell me about your family?",
    ],
}

LESSONS["7.2"] = {
    "topic": "He / She is",
    "words": ["he", "she", "they", "his", "her", "their", "our", "tall",
              "not tall", "person", "man", "woman", "boy", "girl"],
    "phrases": [
        ("Он мой брат.", "He is my brother.", "word_order",
         "he — «он», перед is."),
        ("Она высокая.", "She is tall.", "word_choice",
         "tall про людей и деревья, а не «high»."),
        ("Его имя короткое.", "His name is short.", "word_choice",
         "his — «его» (чей)."),
        ("Они мои друзья.", "They are my friends.", "plural",
         "Они — множественное: they are."),
    ],
    "scene": [
        ("Tom", "This is my brother. He is tall."),
        ("Anna", "And this woman? Is she your sister?"),
        ("Tom", "No, she is my mother. Her name is Anna."),
        ("Anna", "Who are these people?"),
        ("Tom", "They are my friends. Their names are Tom and Anna."),
    ],
    "ask": [
        "Do you have a brother?",
        "Is your brother tall?",
        "Do you have many friends?",
    ],
}

LESSONS["7.3"] = {
    "topic": "Who is this?",
    "words": ["who is this", "child", "children", "adult", "looks like",
              "relative", "aunt", "uncle", "cousin", "friends", "people",
              "person"],
    "phrases": [
        ("Кто это?", "Who is this?", "word_order",
         "Who is this — про человека рядом."),
        ("Он похож на отца.", "He looks like his father.", "word_choice",
         "looks like — «похож на», без as."),
        ("Это моя тётя.", "This is my aunt.", "article",
         "aunt — тётя, с a."),
        ("Это дети.", "These are children.", "plural",
         "child → children, не childs."),
    ],
    "scene": [
        ("Tom", "Who is this?"),
        ("Anna", "This is my aunt. She is my mother's sister."),
        ("Tom", "And this boy? He looks like you."),
        ("Anna", "He is my cousin. These are children from my family."),
        ("Tom", "Your family is big. My relatives live far."),
    ],
    "ask": [
        "Do you look like your father?",
        "Do you have an aunt?",
        "Are there children in your family?",
    ],
}

LESSONS["7.4"] = {
    "topic": "I have a brother",
    "words": ["I have", "son", "daughter", "lives", "works", "studies",
              "helps", "take care of", "love", "old", "young", "friend"],
    "phrases": [
        ("У меня есть брат.", "I have a brother.", "word_choice",
         "Возраст и родство — через have: I have a brother."),
        ("У неё есть сын.", "She has a son.", "verb_form",
         "she has, не «she have»."),
        ("Моя сестра учится.", "My sister studies.", "verb_form",
         "he/she/it → studies (окончание -s)."),
        ("Я забочусь о семье.", "I take care of my family.", "preposition",
         "take care OF, не «about»."),
    ],
    "scene": [
        ("Tom", "I have a brother and a sister."),
        ("Anna", "Does your brother work?"),
        ("Tom", "Yes, he works in a school. My sister studies."),
        ("Anna", "My daughter is young. I take care of her."),
        ("Tom", "My family helps me every day."),
    ],
    "ask": [
        "Do you have a sister?",
        "Does your sister study?",
        "Do you take care of your family?",
    ],
}

# =========================================================
# БЛОК 8 — «Дни недели и время»
# =========================================================
LESSONS["8.1"] = {
    "topic": "Days & Time",
    "words": ["day", "week", "month", "Monday", "Tuesday", "Wednesday",
              "Thursday", "Friday", "Saturday", "Sunday", "working day",
              "day off"],
    "phrases": [
        ("Сегодня понедельник.", "Today is Monday.", "word_choice",
         "Дни недели всегда с большой буквы."),
        ("В субботу я отдыхаю.", "On Saturday I rest.", "preposition",
         "С днём недели — on, не in."),
        ("Воскресенье — мой выходной.", "Sunday is my day off.",
         "word_choice", "day off — «выходной»."),
        ("Неделя длинная.", "The week is long.", "article",
         "Конкретная неделя: the week."),
    ],
    "scene": [
        ("Tom", "What day is it today?"),
        ("Anna", "Today is Monday. It is a working day."),
        ("Tom", "On Saturday I rest. Saturday is my day off."),
        ("Anna", "My week is long: Monday, Tuesday, Wednesday, Thursday, Friday."),
        ("Tom", "Sunday is a good day. I am free."),
    ],
    "ask": [
        "What day is it today?",
        "Do you rest on Saturday?",
        "Is Sunday your day off?",
    ],
}

LESSONS["8.2"] = {
    "topic": "What's the time?",
    "words": ["what time is it", "o'clock", "half past", "quarter past",
              "in the morning", "in the afternoon", "in the evening",
              "at night", "on time", "I am late", "early", "late"],
    "phrases": [
        ("Который час?", "What time is it?", "word_order",
         "What time is it — готовый вопрос."),
        ("Сейчас семь часов.", "It is seven o'clock.", "word_choice",
         "It is + время: без «now» в начале."),
        ("Утром я пью кофе.", "In the morning I drink coffee.",
         "preposition", "Часть дня — in the morning."),
        ("Я опоздал.", "I am late.", "word_choice",
         "Опоздал — I am late, не «I late»."),
    ],
    "scene": [
        ("Tom", "What time is it?"),
        ("Anna", "It is seven o'clock. It is early."),
        ("Tom", "In the morning I drink coffee. At night I sleep."),
        ("Anna", "It is half past eight. I am late!"),
        ("Tom", "Come on time tomorrow, please."),
    ],
    "ask": [
        "What time is it now?",
        "What do you drink in the morning?",
        "Are you late today?",
    ],
}

LESSONS["8.3"] = {
    "topic": "On Monday, at 7",
    "words": ["timetable", "lesson", "break", "start", "end", "before",
              "after", "then", "at first", "usually", "every day", "busy",
              "free", "plan", "meeting"],
    "phrases": [
        ("Урок начинается в семь.", "The lesson starts at seven.",
         "verb_form", "starts — окончание -s для he/she/it."),
        ("После урока я иду домой.", "After the lesson I go home.",
         "preposition", "After + существительное без of."),
        ("Обычно я занят.", "I am usually busy.", "word_order",
         "usually стоит после am."),
        ("Каждый день я читаю.", "I read every day.", "word_choice",
         "every day — «каждый день», два слова."),
    ],
    "scene": [
        ("Tom", "My lesson starts at seven. I am usually on time."),
        ("Anna", "What do you do after the lesson?"),
        ("Tom", "After the lesson I have a break, then I go home."),
        ("Anna", "Are you busy on Monday?"),
        ("Tom", "Yes. Every day I have a plan and a meeting."),
    ],
    "ask": [
        "When does your lesson start?",
        "Do you go home after the lesson?",
        "Do you read every day?",
    ],
}

# =========================================================
# БЛОК 9 — «Что я люблю / мой день»
# =========================================================
LESSONS["9.1"] = {
    "topic": "Likes & My Day",
    "words": ["like", "want", "eat", "drink", "tea", "coffee", "bread",
              "milk", "apple", "meat", "fish", "tasty", "delicious"],
    "phrases": [
        ("Я люблю чай.", "I like tea.", "article",
         "like + слово без артикля: tea вообще."),
        ("Я хочу воды.", "I want water.", "word_choice",
         "want + существительное без to."),
        ("Это очень вкусно.", "It is delicious.", "word_choice",
         "delicious — «очень вкусно», без very."),
        ("Я ем яблоко.", "I eat an apple.", "article",
         "apple начинается с гласной: an apple."),
    ],
    "scene": [
        ("Tom", "I like tea. I drink tea in the morning."),
        ("Anna", "I like coffee and milk."),
        ("Tom", "Do you like fish?"),
        ("Anna", "Yes, fish is delicious. I eat fish on Friday."),
        ("Tom", "I want bread and an apple."),
    ],
    "ask": [
        "Do you like tea?",
        "What do you want now?",
        "Do you eat apples?",
    ],
}

LESSONS["9.2"] = {
    "topic": "I don't like",
    "words": ["do not like", "do not eat", "do not drink", "never",
              "hungry", "tired", "happy", "fun", "shop", "park", "buy",
              "walk"],
    "phrases": [
        ("Я не люблю кофе.", "I do not like coffee.", "aux_verb",
         "Отрицание с like: do not + like."),
        ("Я никогда не пью кофе.", "I never drink coffee.", "word_order",
         "never перед глаголом, без do not."),
        ("Я устал, но счастлив.", "I am tired but happy.", "word_choice",
         "but — «но», между двумя прилагательными."),
        ("Я не хочу есть.", "I am not hungry.", "word_choice",
         "«Не хочу есть» = I am not hungry."),
    ],
    "scene": [
        ("Tom", "I do not like coffee. I never drink it."),
        ("Anna", "I do not like meat. I eat fish."),
        ("Tom", "Are you hungry?"),
        ("Anna", "No, I am not hungry. I am tired but happy."),
        ("Tom", "Let us walk in the park. It is fun."),
    ],
    "ask": [
        "Do you like coffee?",
        "Are you hungry now?",
        "Are you tired today?",
    ],
}

LESSONS["9.3"] = {
    "topic": "Do you like…?",
    "words": ["do you like", "does he like", "yes I do", "no I do not",
              "music", "film", "sport", "football", "sing", "dance", "play",
              "listen", "cook"],
    "phrases": [
        ("Тебе нравится музыка?", "Do you like music?", "aux_verb",
         "Вопрос с like: Do you + like."),
        ("Ему нравится футбол?", "Does he like football?", "aux_verb",
         "he/she/it → Does, а like без -s."),
        ("Да, нравится.", "Yes, I do.", "aux_verb",
         "Короткий ответ повторяет do, а не like."),
        ("Я слушаю музыку каждый день.", "I listen to music every day.",
         "preposition", "listen TO music — с предлогом to."),
    ],
    "scene": [
        ("Tom", "Do you like music?"),
        ("Anna", "Yes, I do. I listen to music in the evening."),
        ("Tom", "Does your brother like football?"),
        ("Anna", "No, he does not. He likes films."),
        ("Tom", "I like sport. I play football and I dance."),
    ],
    "ask": [
        "Do you like music?",
        "When do you listen to music?",
        "Does your friend like football?",
    ],
}

LESSONS["9.4"] = {
    "topic": "My day",
    "words": ["get up", "take a shower", "brush my teeth", "have breakfast",
              "have lunch", "have dinner", "go to bed", "wake up", "rest",
              "watch TV", "read a book", "always", "sometimes", "often",
              "usually"],
    "phrases": [
        ("Я встаю в семь.", "I get up at seven.", "preposition",
         "Со временем — at: at seven."),
        ("Я всегда завтракаю дома.", "I always have breakfast at home.",
         "word_order", "always стоит перед глаголом."),
        ("Иногда я смотрю телевизор.", "Sometimes I watch TV.",
         "word_order", "sometimes может стоять в начале."),
        ("Я ложусь спать в одиннадцать.", "I go to bed at eleven.",
         "preposition", "go to bed — без артикля."),
    ],
    "scene": [
        ("Tom", "I get up at seven. I take a shower and brush my teeth."),
        ("Anna", "I always have breakfast at home."),
        ("Tom", "I have lunch at work. Sometimes I watch TV after dinner."),
        ("Anna", "I read a book in the evening. I go to bed at eleven."),
        ("Tom", "My day is long. I rest on Sunday."),
    ],
    "ask": [
        "What time do you get up?",
        "Where do you have breakfast?",
        "What do you do in the evening?",
    ],
}