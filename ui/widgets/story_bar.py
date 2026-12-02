# -*- coding: utf-8 -*-
"""ui.widgets.story_bar — «послушать рассказ ещё раз» (§103).

Живой урок 1.5 (02.12.2026): рассказ урока-аудирования звучит ровно один раз.
Если ученик не разобрал с первого раза — повторить нечем: рассказ в чате
одной репликой, а кнопка «прослушать повторно» у реплики переезжает на
следующий ответ учителя.

Решение ученика: повтор — только ПО ЖЕЛАНИЮ, отдельной кнопкой, и только
пока пересказ не зачтён. Поэтому:

  • полоса появляется САМА, когда рассказ прозвучал;
  • нажатие читает ТОЛЬКО строки рассказа (без просьбы «tell me back»);
  • после зачёта пересказа полоса прячется — слушать вместо пересказа
    учёбы не даёт.

Пока рассказ читается, кнопка выключена: иначе тройной клик обрывает речь
друг друга (tts.speak глушит предыдущую реплику).
"""

from __future__ import annotations

from typing import Callable, Optional

import customtkinter as ctk

import theme

REPLAY_TEXT = "\U0001F501  Послушать ещё раз"        # 🔁
BUSY_TEXT = "\u23F3  Говорю\u2026"                   # ⏳
HINT_FIRST = "\U0001F3A7  Рассказ прозвучал. Не всё разобрал?"
HINT_MANY = ("\U0001F3A7  Слушал %d раз. Попробуй пересказать своими "
             "словами — хотя бы два-три слова.")

MANY_AFTER = 3      # с какого повтора подсказка меняется


class StoryBar(ctk.CTkFrame):
    """Строка «🎧 Не всё разобрал?  [🔁 Послушать ещё раз]»."""

    def __init__(self, parent, palette,
                 on_replay: Optional[Callable[[], None]] = None,
                 before=None):
        super().__init__(parent, fg_color=palette["surface_alt"],
                         corner_radius=theme.R["block"])
        self.palette = palette
        self._on_replay = on_replay
        self._before = before
        self._visible = False
        self._busy = False
        self._plays = 0

        # Кнопка справа и создаётся ПЕРВОЙ: тогда текст не выдавливает её.
        self.btn = ctk.CTkButton(
            self, text=REPLAY_TEXT, command=self._click, width=180, height=28,
            fg_color=palette["btn"], hover_color=palette["btn_hover"],
            text_color=palette["text"], cursor="hand2",
            corner_radius=theme.R["button"], border_width=1,
            border_color=palette["border"], font=theme.FONT_SMALL)
        self.btn.pack(side="right", padx=(0, 6), pady=5)

        # height=0: высоту задаёт сам текст (как в hint_bar)
        self.label = ctk.CTkLabel(self, text=HINT_FIRST, anchor="w",
                                  font=theme.FONT_UI, height=0,
                                  text_color=palette["text"],
                                  fg_color="transparent")
        self.label.pack(side="left", fill="both", expand=True,
                        padx=(10, 6), pady=5)

    # ---------- API ----------
    def show(self, plays: int = 0) -> None:
        """Показать полосу; plays — сколько раз рассказ уже повторяли."""
        self._plays = max(0, int(plays or 0))
        text = HINT_FIRST if self._plays < MANY_AFTER else HINT_MANY % self._plays
        try:
            self.label.configure(text=text)
        except Exception:                                   # noqa: BLE001
            pass
        self._show()

    def hide(self) -> None:
        self._hide()

    def set_busy(self, busy: bool) -> None:
        """Пока рассказ читается — кнопка выключена."""
        self._busy = bool(busy)
        try:
            self.btn.configure(state="disabled" if self._busy else "normal",
                               text=BUSY_TEXT if self._busy else REPLAY_TEXT)
        except Exception:                                   # noqa: BLE001
            pass

    @property
    def visible(self) -> bool:
        return self._visible

    @property
    def plays(self) -> int:
        return self._plays

    # ---------- видимость ----------
    def _show(self) -> None:
        if self._visible:
            return
        kwargs = dict(side="bottom", fill="x", padx=6, pady=(0, 6))
        if self._before is not None:
            kwargs["before"] = self._before
        try:
            self.pack(**kwargs)
            self._visible = True
        except Exception:                                   # noqa: BLE001
            pass

    def _hide(self) -> None:
        if not self._visible:
            return
        try:
            self.pack_forget()
        except Exception:                                   # noqa: BLE001
            pass
        self._visible = False

    # ---------- клик ----------
    def _click(self) -> None:
        if self._busy or self._on_replay is None:
            return
        try:
            self._on_replay()
        except Exception as exc:                            # noqa: BLE001
            print("⚠️ Повтор рассказа не удался: %s" % exc)

    # ---------- оформление ----------
    def apply_theme(self, palette) -> None:
        self.palette = palette
        try:
            self.configure(fg_color=palette["surface_alt"])
            self.btn.configure(fg_color=palette["btn"],
                               hover_color=palette["btn_hover"],
                               text_color=palette["text"],
                               border_color=palette["border"])
            self.label.configure(text_color=palette["text"])
        except Exception:                                   # noqa: BLE001
            pass
