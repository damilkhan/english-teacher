# -*- coding: utf-8 -*-
"""ui.panels.block_panel — окно блока уроков (запуск занятия).

Открывается по клику на кружок карты. Показывает заголовок блока
(«Блок 1: Greetings & Hello») и список уроков. Каждый урок можно НАЧАТЬ
кнопкой «▶» — окно закрывается и возвращает id выбранного урока, а
приложение запускает занятие (см. ui/app.py → on_point_click).

Устроено как BootPanel: модальное CTkToplevel, transient + grab_set,
центрирование относительно родителя и classmethod ask() — так его удобно
глушить в тестах (BlockPanel.ask = staticmethod(lambda *a, **k: None)).

Типы уроков: speaking (говорение), chat (текст), listening (аудирование).
mixed в интерфейсе не используется.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import customtkinter as ctk

import loop_progress
import theme

# Тип урока → подпись для человека.
TYPE_LABELS = {
    "speaking": "говорение",
    "chat": "текст",
    "listening": "аудирование",
    "check": "проверка",
    "loop": "петля",
    "photo": "фото",
    "words": "слова: учу",
    "words_check": "слова: помню",
}

# Значок кнопки запуска (текстовый: ▶ рисуется шрифтом, эмодзи тут не нужны).
START_ICON = "▶"

# Кнопка «повторение слов»: окно закрывается и возвращает метку VOCAB_RESULT.
# id уроков выглядят как «1.1», «2.3», поэтому метку с ними не спутать.
VOCAB_TEXT = "📚  Повторить слова"
VOCAB_RESULT = "__vocab__"

# §80: урок-петля — «работа над ошибками» вместо экзамена. Напротив
# него рисуем бар усвоения с меткой порога.
LOOP_TYPE = "loop"

def loop_state() -> Dict[str, Any]:
    """Процент усвоения для бара (§80). Нет данных — пусто (бар не рисуем).

    Считается ПО ЗАПРОСУ: бар в окне блока показывает состояние на момент
    открытия, а не запомненное при старте приложения.
    """
    try:
        return loop_progress.progress() or {}
    except Exception as exc:
        print("⚠️ Процент петли не посчитался: %s" % exc)
        return {}


# Урок недоступен (предыдущий не пройден): кнопка серая и не нажимается.
LOCKED_TEXT = "закрыто"

# Состояние урока, при котором начинать нельзя (см. progress_map).
STATE_LOCKED = "locked"
# §168 (13.12.2026): урок открыт, но перед ним ВОРОТА СЛОВ: 5 слов на повтор.
STATE_WORDS = "words"
WORDS_TEXT = "📚 5 слов"

# Ширина колонки с номером урока («1.1») слева от названия.
NUMBER_WIDTH = 30

WIDTH = 480
# §80: у урока-петли справа стоит бар усвоения — окно блока с петлёй
# шире, иначе название урока сжимается в точку.
LOOP_WIDTH = 620
HEIGHT = 440


def block_title(point: Optional[Dict[str, Any]]) -> str:
    """Заголовок окна: «Блок 1: Greetings» (или что есть)."""
    point = point or {}
    number = point.get("number")
    title = str(point.get("block_title") or "").strip()
    head = "Блок %s" % number if number is not None else "Блок"
    return "%s: %s" % (head, title) if title else head


def lesson_number(lesson_id: Any) -> str:
    """Короткий номер урока: «city/1.1» → «1.1» (префикс блока не нужен)."""
    return str(lesson_id or "").rsplit("/", 1)[-1].strip()


def lesson_items(point: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Список уроков блока: [{"id","title","type","kind","depth"}, …].

    Вложенные `sublessons` идут с depth=1 (показываются с отступом).
    """
    items: List[Dict[str, Any]] = []

    def add(lesson: Dict[str, Any], depth: int) -> None:
        if not isinstance(lesson, dict):
            return
        ltype = str(lesson.get("type") or "")
        items.append({
            "id": str(lesson.get("id") or ""),
            "number": lesson_number(lesson.get("id")),
            "title": str(lesson.get("title") or ""),
            "type": ltype,
            "kind": TYPE_LABELS.get(ltype, ltype),
            "depth": depth,
        })
        for sub in lesson.get("sublessons") or []:
            add(sub, depth + 1)

    for lesson in (point or {}).get("lessons") or []:
        add(lesson, 0)
    return items


def lesson_rows(point: Optional[Dict[str, Any]]) -> List[tuple]:
    """Совместимость: строки [(id, title, подпись типа)] (см. lesson_items)."""
    return [(it["id"], it["title"], it["kind"]) for it in lesson_items(point)]


def _mix_color(one: str, two: str, k: float) -> str:
    """Смешать два цвета #RRGGBB: k=0 → one, k=1 → two (§98)."""
    def parts(value):
        text = str(value or "").lstrip("#")
        if len(text) != 6:
            return (0, 0, 0)
        try:
            return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            return (0, 0, 0)

    k = max(0.0, min(1.0, float(k)))
    first, second = parts(one), parts(two)
    mixed = [int(round(a + (b - a) * k)) for a, b in zip(first, second)]
    return "#%02X%02X%02X" % tuple(mixed)


class BlockPanel(ctk.CTkToplevel):
    """Модальное окно блока: заголовок + список уроков с кнопками запуска."""

    def __init__(self, parent, palette, point=None, location_title="",
                 exams=None, states=None, flash=""):
        super().__init__(parent)
        self.palette = palette
        # §98: id урока, который надо «вспыхнуть» при открытии (ученик
        # только что его прошёл, а окно открылось само).
        self._flash_id = str(flash or "")
        self.point = point or {}
        # §111: плашек баллов больше нет — экзаменов в плане нет.
        # Аргумент exams оставлен, чтобы не ломать вызовы из окна.
        self.exams = {}
        # состояния уроков {id урока: completed/unlocked/locked} — из карты
        self.states = dict(states or {})
        self.result = None            # id выбранного урока (или None)
        self._closed = False
        # §80: процент усвоения для урока-петли (считаем ОДИН раз на окно)
        has_loop = any(it.get("type") == LOOP_TYPE
                       for it in lesson_items(self.point))
        self.loop_state = loop_state() if has_loop else {}

        self.title(block_title(self.point))
        self.configure(fg_color=palette["window"])
        self.resizable(False, False)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._center(parent, LOOP_WIDTH if has_loop else WIDTH, HEIGHT)

        p = palette
        card = ctk.CTkFrame(self, fg_color=p["surface"], corner_radius=theme.R["card"])
        card.pack(fill="both", expand=True, padx=16, pady=16)
        self.card = card

        head = block_title(self.point)
        items = lesson_items(self.point)
        subtitle = " · ".join(x for x in (
            str(location_title or "").strip(),
            "%d %s" % (len(items), _lessons_word(len(items)))) if x)

        ctk.CTkLabel(card, text=head, anchor="w",
                     font=(theme.FONT_PANEL_TITLE[0], 17, "bold"),
                     text_color=p["text_strong"]).pack(anchor="w", padx=16, pady=(14, 0))
        ctk.CTkLabel(card, text=subtitle, anchor="w",
                     font=theme.FONT_SMALL,
                     text_color=p["muted"]).pack(anchor="w", padx=16, pady=(2, 10))

        # --- уроки блока (можно начать любой) ---
        box = ctk.CTkFrame(card, fg_color=p["surface_alt"],
                           corner_radius=theme.R["block"])
        box.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        if items:
            # 05.12.2026: строке нужен ПРЕДЫДУЩИЙ урок — на закрытой кнопке
            # теперь написано, какого урока не хватает («сначала 1.8»):
            # ученик видел «закрыто» и не понимал, что делать.
            for index, item in enumerate(items):
                self._lesson_row(box, item, p,
                                 prev=items[index - 1] if index else None)
        else:
            ctk.CTkLabel(box, text="Содержание появится позже.",
                         font=theme.FONT_UI, text_color=p["muted"]).pack(pady=22)

        # 05.12.2026: подписи «Выбери урок — занятие начнётся в чате»
        # больше НЕТ. При девяти уроках и баре петли она не влезала в
        # окно фиксированной высоты и обрезалась по краю (жалоба ученика:
        # «что за разорванный текст в самом низу»). Кнопки «▶ Начать» и
        # так говорят сами за себя.

        # --- нижний ряд: повторение слов + закрыть ---
        # Повторение не привязано к конкретному уроку, поэтому кнопка ОДНА
        # на весь блок. Её смысл — открыть окно «Повторение» в любой момент
        # (проверить, как оно выглядит), даже если сегодня уже повторяли:
        # тогда окно само скажет «повторять нечего».
        bottom = ctk.CTkFrame(card, fg_color="transparent")
        bottom.pack(fill="x", padx=16, pady=(0, 16))

        ctk.CTkButton(bottom, text="Закрыть", command=self._close,
                      width=110, height=38,
                      fg_color=p["btn"], hover_color=p["btn_hover"],
                      text_color=p["text"], cursor="hand2",
                      font=theme.FONT_UI, corner_radius=theme.R["button"],
                      border_width=1, border_color=p["border"]
                      ).pack(side="right")

        ctk.CTkButton(bottom, text=VOCAB_TEXT, command=self._pick_vocab,
                      height=38, fg_color=p["btn"], hover_color=p["btn_hover"],
                      text_color=p["text"], cursor="hand2",
                      font=theme.FONT_UI, corner_radius=theme.R["button"],
                      border_width=1, border_color=p["border"]
                      ).pack(side="left", fill="x", expand=True, padx=(0, 8))

        # Закрыли окно — таймеры не должны срабатывать (05.12.2026):
        # Tk ругался «invalid command name …» в консоли после закрытия.
        self._grab_job = self.after(80, self._grab)
        # 05.12.2026: высота окна — ПО СОДЕРЖИМОМУ, а не 440 px на глаз.
        # При девяти уроках и баре петли низ окна обрезал подпись.
        self._fit_job = self.after(30, self._fit_height)
        self.bind("<Escape>", lambda _e: self._close())

    # -----------------------------------------------------
    def _lesson_row(self, parent, item: Dict[str, Any], p, prev=None) -> None:
        """Строка одного урока: номер · название · тип · балл · кнопка «Начать».

        Закрытый урок (предыдущий не пройден) начать НЕЛЬЗЯ: кнопка серая,
        без нажатия, и на ней написано, ЧЕГО не хватает: «сначала 1.8».
        Раньше было просто «закрыто» — ученик (05.12.2026) смотрел на
        закрытую петлю и не понимал, как до неё дойти.
        """
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=3)

        locked = self.states.get(item["id"]) == STATE_LOCKED
        # §168: перед уроком ворота слов — кнопка не «Начать», а «5 слов».
        words = self.states.get(item["id"]) == STATE_WORDS and not locked
        blocked_by = str((prev or {}).get("number") or "").strip()
        if locked and blocked_by:
            locked_text = "сначала %s" % blocked_by
        else:
            locked_text = LOCKED_TEXT
        if locked:
            btn_text = locked_text
        elif words:
            btn_text = WORDS_TEXT            # §168: сначала 5 слов
        else:
            btn_text = "%s  Начать" % START_ICON
        start_btn = ctk.CTkButton(
            row, text=btn_text,
            width=104, height=28,
            fg_color=p["btn"] if locked else p["accent"],
            hover_color=p["btn_hover"] if locked else p["accent_hover"],
            text_color=p["muted"] if locked else "#FFFFFF",
            cursor="arrow" if locked else "hand2",
            border_width=1 if locked else 0, border_color=p["border"],
            corner_radius=theme.R["button"], font=theme.FONT_SMALL,
            state="disabled" if locked else "normal",
            command=lambda lid=item["id"]: self._pick(lid))
        start_btn.pack(side="right", padx=(8, 0))

        if item.get("type") == LOOP_TYPE:
            # 05.12.2026: пока урок-петля ЗАКРЫТ, бар серый и говорит,
            # после какого урока откроется. Зелёный бар у закрытой петли
            # читался как «сдано» (жалоба ученика).
            self._loop_bar(row, p, locked=locked, blocked_by=blocked_by)

        badge = self.exams.get(item["id"]) or ""   # §111: всегда пусто
        if badge:
            ctk.CTkLabel(row, text=badge, anchor="e", width=64,
                         font=theme.FONT_SMALL,
                         text_color=(p.get("map_done") or p["cyan"])
                         if "\u2713" in badge else p["warn"]
                         ).pack(side="right", padx=(8, 0))

        if item.get("kind"):
            ctk.CTkLabel(row, text=item["kind"], anchor="e",
                         font=theme.FONT_SMALL,
                         text_color=p["cyan"]).pack(side="right", padx=(8, 0))

        indent = 4 + 14 * int(item.get("depth") or 0)
        number_lbl = ctk.CTkLabel(row, text=item.get("number") or "",
                                  width=NUMBER_WIDTH, anchor="w",
                                  font=theme.FONT_SMALL,
                                  text_color=p["muted"])
        number_lbl.pack(side="left", padx=(indent, 0))

        title_lbl = ctk.CTkLabel(row, text=item.get("title") or "", anchor="w",
                                 font=theme.FONT_UI, text_color=p["text"])
        title_lbl.pack(side="left", padx=(2, 0))

        if self._flash_id and item["id"] == self._flash_id:
            self._flash_row(row, p)

    # -----------------------------------------------------
    def _flash_row(self, row, p) -> None:
        """Вспышка пройденной строки урока (§98).

        Запрос ученика 30.11.2026: урок кончился — список уроков открывается
        сам, и пройденная строка «загорается». Цвет плавно уходит от
        зелёного «пройдено» к обычному фону: состояние не меняется, это
        только рисунок. Окно закроют — анимация тихо остановится.
        """
        done = p.get("map_done") or "#2E9E63"
        base = p.get("surface") or p.get("window") or "#1A1E2A"
        steps = 16
        frame = 70                      # мс на кадр, всего ~1,1 с

        def step(index=0):
            if self._closed:
                return
            k = min(1.0, index / float(steps))
            try:
                row.configure(fg_color=_mix_color(done, base, k))
            except Exception:           # окно закрыли — не падаем
                return
            if index < steps:
                self.after(frame, lambda: step(index + 1))

        step()

    # -----------------------------------------------------
    def _loop_bar(self, parent, p, locked=False, blocked_by="") -> None:
        """Бар усвоения напротив урока-петли: процент + метка порога (§80).

        Цвет — спектр красный → зелёный (loop_progress.color): 0 % красный,
        половина порога жёлтый, порог и выше зелёный. Метка — белая
        риска на месте порога (80 %): видно, сколько осталось.

        §111: порог бывает ВЫШЕ 80 — если прошлая петля не добрала процент,
        он переносится сюда (80 → 100). Подпись показывает разложение
        «100 (80+20)», иначе цифра выглядела бы ошибкой.

        05.12.2026 (жалоба ученика): подпись была «89 % · 80» — это читалось
        как «петля сдана на 89 %», а урок при этом закрыт («сначала 1.8»).
        Число тут — УСВОЕНИЕ ПРАВИЛ (из базы ошибок), а не оценка петли.
        Теперь словами: «усвоено 89 % · порог 80 %».

        Пока урок-петля ЗАКРЫТ (locked), бар СЕРЫЙ и подписан
        «откроется после 1.8»: зелёный бар у закрытого урока — та же
        ошибка чтения, только другим цветом.
        """
        state = self.loop_state or {}
        # §111: если есть перенос, подпись длиннее — место под неё шире.
        extra = int(state.get("carry") or 0) if state else 0
        width = 158 + (46 if extra else 0)
        box = ctk.CTkFrame(parent, fg_color="transparent", width=width,
                           height=28)
        box.pack(side="right", padx=(8, 0))
        box.pack_propagate(False)
        if not state:
            ctk.CTkLabel(box, text="нет данных", font=theme.FONT_SMALL,
                         text_color=p["muted"]).pack(pady=6)
            return
        percent = max(0, min(100, int(state.get("percent") or 0)))
        edge = int(state.get("pass_percent") or loop_progress.PASS_PERCENT)
        if locked:
            color = p["muted"]           # петля ещё закрыта — не «сдано»
        else:
            color = loop_progress.to_hex(loop_progress.color(percent, edge))
        bar = ctk.CTkProgressBar(box, width=width - 2, height=8, corner_radius=4,
                                 progress_color=color,
                                 fg_color=p["surface"])
        bar.set(percent / 100.0)
        bar.pack(side="bottom")
        mark = ctk.CTkFrame(box, width=2, height=10, fg_color=p["text"])
        mark.place(relx=edge / 100.0, y=15)
        if locked:
            text = ("откроется после %s" % blocked_by) if blocked_by \
                else "закрыто"
        elif extra:
            text = ("усвоено %d %% · порог %d (%d+%d)"
                    % (percent, edge, int(loop_progress.PASS_PERCENT), extra))
        else:
            text = "усвоено %d %% · порог %d %%" % (percent, edge)
        ctk.CTkLabel(box, text=text, font=theme.FONT_SMALL,
                     text_color=p["muted"]).pack(side="top")

    # -----------------------------------------------------
    def _pick(self, lesson_id: str) -> None:
        """Выбран урок: запомнить и закрыть окно."""
        self.result = str(lesson_id or "") or None
        self._close()

    def _pick_vocab(self) -> None:
        """«Повторить слова»: окно закроется и вернёт метку VOCAB_RESULT."""
        self.result = VOCAB_RESULT
        self._close()

    def _fit_height(self) -> None:
        """Подогнать высоту окна под содержимое (05.12.2026).

        Раньше высота была жёстко HEIGHT=440: у блока с петлёй (девять
        строк + бар) низ окна срезался, и ученик видел «разорванный
        текст» в самом низу. Теперь окно просит высоту у виджетов, но не
        ниже HEIGHT (иначе окно схлопнется) и не выше экрана.
        """
        if self._closed:
            return
        try:
            self.update_idletasks()
            width = int(self.winfo_width() or WIDTH)
            need = int(self.winfo_reqheight() or HEIGHT)
            limit = int(self.winfo_screenheight() or 900) - 80
            height = max(HEIGHT, min(need, limit))
            if height <= 0 or width <= 0:
                return
            self.geometry("%dx%d+%d+%d"
                          % (width, height, self.winfo_x(), self.winfo_y()))
        except Exception as exc:                 # noqa: BLE001
            print("⚠️ Высота окна блока не подогналась: %s" % exc)

    def _center(self, parent, w, h):
        try:
            parent.update_idletasks()
            x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
            y = parent.winfo_rooty() + max(0, (parent.winfo_height() - h) // 3)
        except Exception:
            x = y = 140
        self.geometry("%dx%d+%d+%d" % (w, h, max(0, x), max(0, y)))

    def _grab(self):
        try:
            self.grab_set()
            self.lift()
        except Exception:
            pass

    def _close(self):
        if self._closed:
            return
        self._closed = True
        for job in (getattr(self, "_fit_job", None),
                    getattr(self, "_grab_job", None)):
            if job:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()

    # -----------------------------------------------------
    @classmethod
    def ask(cls, parent, palette, point=None, location_title="",
            exams=None, states=None, flash=""):
        """Показать окно и дождаться закрытия.

        Возвращает id выбранного урока, VOCAB_RESULT (нажали «Повторить
        слова») или None (окно закрыли).
        """
        panel = cls(parent, palette, point=point, location_title=location_title,
                    exams=exams, states=states, flash=flash)
        try:
            parent.wait_window(panel)
        except Exception:
            pass
        return panel.result


def _lessons_word(n: int) -> str:
    """1 урок / 2 урока / 5 уроков."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return "урок"
    if 2 <= n % 10 <= 4 and not (12 <= n % 100 <= 14):
        return "урока"
    return "уроков"
