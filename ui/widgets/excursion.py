# -*- coding: utf-8 -*-
"""ui.widgets.excursion — ЭКСКУРС-ГИД по окну (§201).

Решение ученика 05.12.2026: «при первом запуске ЭКСКУРС». Новый ученик не
знает, где что: где писать, где говорить, где карта, где слова, где
настройки. Экскурс — десять коротких шагов (список — в `excursion.py`).

Как выглядит: маленькая панель-подсказка ПОВЕРХ окна (place + lift, как
облачко робота §180): заголовок, текст, счётчик «3 / 10», кнопки «Далее» и
«Пропустить». А то, о чём панель говорит, подсвечено РАМКОЙ (border_width и
border_color на время шага; потом возвращаем как было).

Почему рамкой, а не «дыркой» в оверлее: оверлей перехватывает клики, и
ученик не может нажать то, что ему показывают. Рамка не мешает.

Кнопки — обычные CTkButton с command (не bind на подписи: у CTkLabel.bind
обработчик садится на _canvas, §грабли).
"""

import customtkinter as ctk

import excursion as excursion_mod
import theme

HIGHLIGHT_WIDTH = 3
PANEL_TOP_GAP = 14          # зазор над панелью: там стоит робот и текст
PANEL_WIDTH = 380
PANEL_WRAP = 340
NEXT_LABEL = "Далее"
LAST_LABEL = "Готово"
SKIP_LABEL = "Пропустить"


# ---------------------------------------------------------
# Цвет уголков панели (§201, 19.12.2026)
# ---------------------------------------------------------
# 🔴 Замечание ученика: «в рамках подсказок в гиде радиус сделал, а фон
# оставил — и получились затемнённые уголки». У скруглённой панели четыре
# уголка ВНЕ скругления закрашиваются фоном окна (#0E1017), а под панелью
# лежит карточка чата (#1A1E2A) — вот и тёмные квадратики. Теперь уголок
# берёт цвет того, что под ним (background_corner_colors у CTkFrame).

CORNER_SAMPLE = 3           # на сколько пикселей внутрь от угла смотрим


def _as_color(raw):
    """Цвет строкой «#rrggbb» (пару «светлый/тёмный» берём по теме окна)."""
    if isinstance(raw, (list, tuple)):
        if not raw:
            return None
        if len(raw) == 1:
            return str(raw[0])
        try:
            dark = str(ctk.get_appearance_mode()) != "Light"
        except Exception:                              # noqa: BLE001
            dark = True
        return str(raw[1] if dark else raw[0])
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def widget_color(widget):
    """Цвет фона виджета: CTk — fg_color, tk — bg. «transparent» → None."""
    if widget is None:
        return None
    try:
        raw = widget.cget("fg_color")
    except Exception:                                  # noqa: BLE001
        raw = None
    if raw is not None and raw != "transparent":
        color = _as_color(raw)
        if color:
            return color
    try:
        raw = widget.cget("bg")
    except Exception:                                  # noqa: BLE001
        raw = None
    if isinstance(raw, str) and raw.startswith("#"):
        return raw
    return None


class ExcursionGuide:
    """Панель-подсказка и подсветка: ведёт ученика по шагам экскурса."""

    def __init__(self, window, palette, targets=None, on_step=None,
                 on_finish=None, steps=None):
        self.window = window
        self.palette = palette
        self.targets = dict(targets or {})
        self.on_step = on_step
        self.on_finish = on_finish
        self.steps = list(steps or excursion_mod.steps())
        self.index = 0
        self._lit = []              # [(виджет, был border_width, был border_color)]
        self.frame = None
        self._build()
        if self.steps:
            self.show(0)
        else:
            self.finish()

    # ---------- сборка панели ----------
    def _build(self):
        p = self.palette
        self.frame = ctk.CTkFrame(self.window, fg_color=p["surface"],
                                  corner_radius=theme.R["card"],
                                  border_width=2, border_color=p["accent"],
                                  width=PANEL_WIDTH)
        self.title_lbl = ctk.CTkLabel(
            self.frame, text="", anchor="w", justify="left",
            wraplength=PANEL_WRAP,
            font=(theme.FONT_PANEL_TITLE[0], 15, "bold"),
            text_color=p["text_strong"])
        self.title_lbl.pack(anchor="w", padx=16, pady=(12, 2))
        self.body_lbl = ctk.CTkLabel(
            self.frame, text="", anchor="w", justify="left",
            wraplength=PANEL_WRAP, font=theme.FONT_UI, text_color=p["text"])
        self.body_lbl.pack(anchor="w", padx=16, pady=(0, 10))
        row = ctk.CTkFrame(self.frame, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 12))
        self.counter_lbl = ctk.CTkLabel(row, text="", font=theme.FONT_SMALL,
                                        text_color=p["muted"])
        self.counter_lbl.pack(side="left")
        self.next_btn = ctk.CTkButton(
            row, text=NEXT_LABEL, command=self.next, width=96, height=30,
            cursor="hand2", corner_radius=theme.R["button"],
            fg_color=p["accent"], hover_color=p["accent_hover"],
            text_color=p["text"], font=theme.FONT_SMALL)
        self.next_btn.pack(side="right")
        self.skip_btn = ctk.CTkButton(
            row, text=SKIP_LABEL, command=self.skip, width=110, height=30,
            cursor="hand2", corner_radius=theme.R["button"],
            fg_color=p["btn"], hover_color=p["btn_hover"],
            text_color=p["text"], font=theme.FONT_SMALL,
            border_width=1, border_color=p["border"])
        self.skip_btn.pack(side="right", padx=(0, 8))

    # ---------- шаг ----------
    def show(self, index):
        """Показать шаг по номеру (0 — первый): текст, счётчик, подсветка."""
        if not self.steps or self.frame is None:
            return
        self.index = max(0, min(int(index), len(self.steps) - 1))
        step = self.steps[self.index]
        self.title_lbl.configure(text=str(step.get("title") or ""))
        self.body_lbl.configure(text=str(step.get("text") or ""))
        self.counter_lbl.configure(
            text="%d / %d" % (self.index + 1, len(self.steps)))
        last = self.index >= len(self.steps) - 1
        self.next_btn.configure(text=(LAST_LABEL if last else NEXT_LABEL))
        anchor = str(step.get("anchor") or "")
        widget = None
        if self.on_step is not None:
            try:
                widget = self.on_step(anchor)
            except Exception as exc:                      # noqa: BLE001
                print("⚠️ Экскурс: шаг %r не показан: %s" % (anchor, exc))
        if widget is None:
            widget = self.targets.get(anchor)
        self.light(widget)
        self.place()

    def next(self):
        """Кнопка «Далее» (на последнем шаге — «Готово»)."""
        if self.index >= len(self.steps) - 1:
            self.finish()
            return
        self.show(self.index + 1)

    def skip(self):
        """Кнопка «Пропустить»: экскурс закрыт целиком (второй раз не придёт)."""
        self.finish()

    def finish(self):
        """Закрыть панель, снять подсветку, сказать хозяину окна."""
        self.unlight()
        frame, self.frame = self.frame, None
        if frame is not None:
            try:
                frame.place_forget()
            except Exception:
                pass
            try:
                frame.destroy()
            except Exception:
                pass
        callback, self.on_finish = self.on_finish, None
        if callback is not None:
            try:
                callback()
            except Exception as exc:                      # noqa: BLE001
                print("⚠️ Экскурс: после закрытия: %s" % exc)

    def active(self):
        """Панель ещё на экране?"""
        return self.frame is not None

    # ---------- место на экране ----------
    def place(self):
        """Панель — РЯДОМ с тем, о чём говорит, и не поверх него.

        🔴 §201 (снимок экрана 19.12): панель в правом нижнем углу накрывала
        кнопку «Настройки» ровно на том шаге, который про неё и говорит.
        Теперь место считается по якорю:
          * якорь маленький — панель НАД ним (не влезла — ПОД ним);
          * якорь большой (чат, карта, слова) — в его правом верхнем углу;
          * якоря нет — прежний угол окна.
        """
        if self.frame is None:
            return
        try:
            # 🔴 place() ДОПОЛНЯЕТ прежние опции: если раньше стояли relx/rely
            # и anchor, они остаются и складываются с новыми x/y — панель
            # уезжала за окно (замер 19.12: x=1204 при окне 1160). Поэтому
            # каждый раз передаём ВСЁ: relx=0, rely=0, anchor="nw".
            corner = dict(x=-18, y=-18, relx=1.0, rely=1.0, anchor="se")
            self.frame.place(**corner)
            self.frame.lift()
            widget = self._lit[0][0] if self._lit else None
            if widget is None:
                return
            self.frame.update_idletasks()
            pw = int(self.frame.winfo_reqwidth() or PANEL_WIDTH)
            ph = int(self.frame.winfo_reqheight() or 120)
            ww = int(self.window.winfo_width() or 0)
            wh = int(self.window.winfo_height() or 0)
            if ww < 200 or wh < 200:
                return                       # окно ещё не разложилось
            wx = int(self.window.winfo_rootx() or 0)
            wy = int(self.window.winfo_rooty() or 0)
            ax = int(widget.winfo_rootx()) - wx
            ay = int(widget.winfo_rooty()) - wy
            aw = int(widget.winfo_width())
            ah = int(widget.winfo_height())
            if ah <= 0 or aw <= 0:
                return                       # якорь не показан
            if ah > wh * 0.45:
                # большой блок (чат, карта, слова): панель внутри него,
                # в правом верхнем углу
                x = ax + aw - pw - 12
                y = ay + 12
            else:
                x = ax + (aw - pw) // 2
                # 🔴 снимок экрана 19.12: панель НАД полосой ввода накрывала
                # робота (он справа в той же строке). Поэтому поднимаем её
                # выше робота: отступ PANEL_TOP_GAP.
                y = ay - ph - PANEL_TOP_GAP
                if y < 8:                    # сверху нет места — встаём снизу
                    y = ay + ah + 12
            x = max(8, min(x, ww - pw - 8))
            y = max(8, min(y, wh - ph - 8))
            # 🔴 19.12.2026: уголки скруглённой панели — цветом того, что
            # под ней (иначе они красились фоном окна и темнели).
            corners = self._corner_colors(x, y, pw, ph)
            if corners:
                try:
                    self.frame.configure(background_corner_colors=corners)
                except Exception as exc:               # noqa: BLE001
                    print("⚠️ Экскурс: уголки панели не подкрасились: %s" % exc)
            self.frame.place(x=x, y=y, relx=0, rely=0, anchor="nw")
            self.frame.lift()
        except Exception as exc:                          # noqa: BLE001
            print("⚠️ Экскурс: панель не встала: %s" % exc)

    # ---------- цвет уголков (19.12.2026) ----------
    def _behind_widget(self, x, y):
        """Самый глубокий виджет ПОД точкой (x, y) окна — без нашей панели.

        Через winfo_containing не годится: точка занята самой панелью, а
        прятать её (place_forget) — панель мигала бы на каждом шаге.
        """
        found = None
        try:
            wx = int(self.window.winfo_rootx() or 0)
            wy = int(self.window.winfo_rooty() or 0)
        except Exception:                              # noqa: BLE001
            return None
        queue = [self.window]
        while queue:
            widget = queue.pop(0)
            if widget is self.frame:
                continue                 # панель и всё, что в ней, — мимо
            try:
                if not widget.winfo_ismapped():
                    continue
                rx = int(widget.winfo_rootx()) - wx
                ry = int(widget.winfo_rooty()) - wy
                ww = int(widget.winfo_width())
                wh = int(widget.winfo_height())
            except Exception:                          # noqa: BLE001
                continue
            if not (rx <= x < rx + ww and ry <= y < ry + wh):
                continue
            found = widget
            try:
                queue.extend(widget.winfo_children())
            except Exception:                          # noqa: BLE001
                pass
        return found

    def _corner_color(self, x, y):
        """Цвет того, что лежит под точкой (x, y) окна."""
        widget = self._behind_widget(x, y)
        while widget is not None and widget is not self.window:
            color = widget_color(widget)
            if color:
                return color
            widget = getattr(widget, "master", None)
        return None

    def _corner_colors(self, x, y, pw, ph):
        """Цвета четырёх уголков панели (порядок CTk: ЛВ, ПВ, ПН, ЛН)."""
        points = ((x + CORNER_SAMPLE, y + CORNER_SAMPLE),
                  (x + pw - CORNER_SAMPLE, y + CORNER_SAMPLE),
                  (x + pw - CORNER_SAMPLE, y + ph - CORNER_SAMPLE),
                  (x + CORNER_SAMPLE, y + ph - CORNER_SAMPLE))
        colors = [self._corner_color(px, py) for px, py in points]
        if not any(colors):
            return None
        fallback = str(self.palette.get("surface") or "#1A1E2A")
        return tuple(color or fallback for color in colors)

    # ---------- подсветка ----------
    def light(self, widget):
        """Обвести виджет рамкой-акцентом. Не вышло — просто без рамки."""
        self.unlight()
        if widget is None:
            return False
        try:
            old_w = widget.cget("border_width")
            old_c = widget.cget("border_color")
        except Exception:
            return False
        try:
            widget.configure(border_width=HIGHLIGHT_WIDTH,
                             border_color=self.palette["accent"])
        except Exception:
            return False
        self._lit.append((widget, old_w, old_c))
        return True

    def unlight(self):
        """Снять подсветку: вернуть виджетам их рамки."""
        for widget, old_w, old_c in self._lit:
            try:
                widget.configure(border_width=old_w, border_color=old_c)
            except Exception:
                pass
        self._lit = []

    @property
    def lit(self):
        """Сколько виджетов подсвечено сейчас (для теста)."""
        return len(self._lit)
