# -*- coding: utf-8 -*-
"""ui.panels.settings_panel — правая панель настроек.

Редизайн: секции с подписями-капсом, переключатели акцентом, кнопки
«Сохранить» (акцент) и «Закрыть» (стеклянная), тонкая рамка карточки.
"""

import customtkinter as ctk

import theme


class SettingsPanel(ctk.CTkFrame):
    def __init__(self, parent, palette, mode="lesson", theme_name="dark",
                 on_save=None, on_close=None, models=None, model=None,
                 voices=None, voice=None, cloud=None, cloud_status="",
                 on_cloud_check=None, sfx_on=True,
                 on_model_change=None, on_voice_change=None):
        super().__init__(parent, fg_color=palette["surface"],
                         corner_radius=theme.R["card"],
                         border_width=1, border_color=palette["border"])
        self.palette = palette

        self.title_label = ctk.CTkLabel(self, text="НАСТРОЙКИ",
                                        font=theme.FONT_PANEL_TITLE,
                                        text_color=palette["text_strong"])
        self.title_label.pack(anchor="w", padx=20, pady=(20, 4))

        # 🔴 05.12.2026 (живая проверка): секций стало больше — «ЗВУКИ» и
        # «ОБЛАКО». Панель запрашивала 1270 px, а в окне ей дают 728: поля
        # облака и кнопки «Сохранить»/«Закрыть» уезжали за нижний край, и
        # закрыть настройки было НЕЧЕМ. Теперь середина ПРОКРУЧИВАЕТСЯ, а
        # кнопки живут вне прокрутки — упакованы раньше неё.
        self.body = ctk.CTkScrollableFrame(
            self, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=palette["border"],
            scrollbar_button_hover_color=palette["muted"])


        # ---------- режим ----------
        # 🔴 05.12.2026 (просьба ученика): переключателей «Урок / Свободное
        # общение» здесь БОЛЬШЕ НЕТ — режим меняется словами «урок» /
        # «перерыв» в чате (см. подсказку ниже). Панель только ХРАНИТ
        # текущий режим: «Сохранить» по-прежнему отправляет его в приложение.
        self.mode = mode

        # ---------- тема ----------
        self.theme_frame = self._section("ОФОРМЛЕНИЕ")
        self.theme_var = ctk.StringVar(value=theme_name)
        self.theme_dark = self._radio(self.theme_frame, "🌙  Тёмная", self.theme_var, "dark")
        self.theme_light = self._radio(self.theme_frame, "🌞  Светлая", self.theme_var, "light")

        # ---------- модель ----------
        # Выбор хранится в settings.json, а применяется перезапуском сервера.
        self.model_frame = self._section("МОДЕЛЬ (при смене сервер перезапустится)")
        self._model_labels = {m["label"]: m["id"] for m in (models or [])}
        values = list(self._model_labels) or ["—"]
        current = next((lb for lb, mid in self._model_labels.items() if mid == model),
                       values[0])
        self.model_var = ctk.StringVar(value=current)
        # 🔴 §151 (07.12.2026, жалоба ученика: «выбор не сохраняется, при
        # новом запуске настройки сбрасываются»). Выбранное в списке
        # значение раньше уходило в приложение ТОЛЬКО по кнопке
        # «Сохранить»: выбрал модель и закрыл панель — выбор пропал.
        # Теперь выбор применяется СРАЗУ при выборе в списке.
        self.on_model_change = on_model_change
        self.on_voice_change = on_voice_change
        self.model_menu = ctk.CTkOptionMenu(
            self.model_frame, values=values, variable=self.model_var,
            command=(lambda _v: on_model_change(self.get_model()))
            if on_model_change else None,
            font=theme.FONT_UI, height=36, corner_radius=theme.R["button"],
            fg_color=palette["btn"], button_color=palette["accent"],
            button_hover_color=palette["accent_hover"], text_color=palette["text"],
            dropdown_fg_color=palette["surface_alt"], dropdown_text_color=palette["text"])
        self.model_menu.pack(fill="x", padx=16, pady=(6, 14))

        # ---------- голос ----------
        # Голос применяется СРАЗУ по «Сохранить» — перезапуск не нужен,
        # поэтому в подписи секции нет оговорки про перезапуск (26.10.2026).
        self.voice_frame = self._section("ГОЛОС (английский)")
        self._voice_labels = {lb: vid for vid, lb in (voices or [])}
        v_values = list(self._voice_labels) or ["—"]
        v_current = next((lb for lb, vid in self._voice_labels.items()
                          if vid == voice), v_values[0])
        self.voice_var = ctk.StringVar(value=v_current)
        self.voice_menu = ctk.CTkOptionMenu(
            self.voice_frame, values=v_values, variable=self.voice_var,
            command=(lambda _v: on_voice_change(self.get_voice()))
            if on_voice_change else None,
            font=theme.FONT_UI, height=36, corner_radius=theme.R["button"],
            fg_color=palette["btn"], button_color=palette["accent"],
            button_hover_color=palette["accent_hover"], text_color=palette["text"],
            dropdown_fg_color=palette["surface_alt"], dropdown_text_color=palette["text"])
        self.voice_menu.pack(fill="x", padx=16, pady=(6, 14))

        # ---------- ЗВУКИ (05.12.2026) ----------
        # Просьба ученика: звук на кнопки, отдельный на верный ответ и на
        # промах, отдельный на конец урока. Здесь только выключатель.
        self.sfx_frame = self._section("ЗВУКИ")
        self.sfx_var = ctk.BooleanVar(value=bool(sfx_on))
        self.sfx_chk = ctk.CTkCheckBox(
            self.sfx_frame, text="Звуки кнопок и ответов",
            variable=self.sfx_var, onvalue=True, offvalue=False,
            font=theme.FONT_UI, text_color=palette["text"],
            fg_color=palette["accent"], hover_color=palette["accent_hover"],
            border_color=palette["muted"], cursor="hand2")
        self.sfx_chk.pack(anchor="w", padx=16, pady=(4, 12))

        # ---------- ОБЛАЧНЫЙ РАЗГОВОР (05.12.2026) ----------
        # Решение ученика: слабая локальная модель не тянет беседу. Ключ
        # вводится ЗДЕСЬ, в файлы лезть не нужно. Уроки остаются локальными.
        cloud = dict(cloud or {})
        self.cloud_frame = self._section("СВОБОДНОЕ ОБЩЕНИЕ — ОБЛАКО")
        self.cloud_enabled_var = ctk.BooleanVar(
            value=bool(cloud.get("cloud_enabled", True)))
        self.cloud_enabled_chk = ctk.CTkCheckBox(
            self.cloud_frame, text="Подключить облако для беседы",
            variable=self.cloud_enabled_var, onvalue=True, offvalue=False,
            font=theme.FONT_UI, text_color=palette["text"],
            fg_color=palette["accent"], hover_color=palette["accent_hover"],
            border_color=palette["muted"], cursor="hand2")
        self.cloud_enabled_chk.pack(anchor="w", padx=16, pady=(4, 8))

        self.cloud_url_entry = self._entry(
            self.cloud_frame, "Адрес API", cloud.get("cloud_base_url"))
        self.cloud_model_entry = self._entry(
            self.cloud_frame, "Модель", cloud.get("cloud_model"))
        self.cloud_key_entry = self._entry(
            self.cloud_frame, "Ключ API", cloud.get("cloud_api_key"), show="*")
        self.cloud_price_in_entry = self._entry(
            self.cloud_frame, "Цена входа, $/1М токенов",
            cloud.get("cloud_price_in"))
        self.cloud_price_out_entry = self._entry(
            self.cloud_frame, "Цена выхода, $/1М токенов",
            cloud.get("cloud_price_out"))

        self.cloud_status_lbl = ctk.CTkLabel(
            self.cloud_frame, text=cloud_status or "☁️ Расход пока пуст.",
            font=theme.FONT_SMALL, text_color=palette["muted"],
            justify="left", wraplength=260)
        self.cloud_status_lbl.pack(anchor="w", padx=16, pady=(6, 4))
        self.cloud_check_btn = ctk.CTkButton(
            self.cloud_frame, text="Проверить баланс",
            command=(lambda: on_cloud_check(self)) if on_cloud_check else None,
            height=32, cursor="hand2", corner_radius=theme.R["button"],
            fg_color=palette["btn"], hover_color=palette["btn_hover"],
            text_color=palette["text"], border_width=1,
            border_color=palette["border"], font=theme.FONT_SMALL)
        self.cloud_check_btn.pack(fill="x", padx=16, pady=(0, 12))

        # ---------- подсказка про голосовые команды ----------
        self.hint = ctk.CTkLabel(
            self.body,
            text="Скажи или напиши «урок» либо «перерыв» —\nрежим переключится сам.",
            font=theme.FONT_SMALL,
            text_color=palette["muted"],
            justify="left",
        )
        self.hint.pack(anchor="w", padx=20, pady=(14, 0))

        # ---------- кнопки ----------
        self.save_btn = ctk.CTkButton(
            self, text="Сохранить", command=on_save,
            fg_color=palette["accent"], hover_color=palette["accent_hover"],
            width=200, height=42, cursor="hand2", text_color="#FFFFFF",
            corner_radius=theme.R["button"], font=theme.FONT_UI)
        self.save_btn.pack(side="bottom", pady=(0, 16), padx=20, fill="x")

        self.close_btn = ctk.CTkButton(
            self, text="Закрыть", command=on_close,
            fg_color=palette["btn"], hover_color=palette["btn_hover"],
            width=200, height=42, cursor="hand2", text_color=palette["text"],
            corner_radius=theme.R["button"], border_width=1,
            border_color=palette["border"], font=theme.FONT_UI)
        self.close_btn.pack(side="bottom", pady=(0, 10), padx=20, fill="x")

        # прокрутка — последней: кнопки снизу уже заняли своё место
        self.body.pack(side="top", fill="both", expand=True, pady=(0, 6))

    # ---------- строительные блоки ----------
    def _section(self, caption):
        frame = ctk.CTkFrame(self.body, fg_color=self.palette["surface_alt"],
                             corner_radius=theme.R["block"])
        frame.pack(fill="x", padx=20, pady=(14, 0))
        cap = ctk.CTkLabel(frame, text=caption, font=theme.FONT_SECTION,
                           text_color=self.palette["muted"])
        cap.pack(anchor="w", padx=16, pady=(12, 2))
        frame.caption = cap          # запомним, чтобы перекрашивать
        return frame

    def _radio(self, parent, text, variable, value):
        radio = ctk.CTkRadioButton(
            parent, text=text, variable=variable, value=value,
            cursor="hand2",
            text_color=self.palette["text"],
            fg_color=self.palette["accent"],
            hover_color=self.palette["accent_hover"],
            border_color=self.palette["muted"],
            font=theme.FONT_UI,
        )
        radio.pack(pady=5, padx=16, anchor="w")
        return radio

    def _entry(self, parent, caption, value, show=None):
        """Подпись + поле ввода в секции (для облачных настроек)."""
        wrap = ctk.CTkFrame(parent, fg_color="transparent")
        wrap.pack(fill="x", padx=16, pady=(2, 6))
        ctk.CTkLabel(wrap, text=caption, font=theme.FONT_SMALL,
                     text_color=self.palette["muted"],
                     anchor="w").pack(fill="x")
        entry = ctk.CTkEntry(
            wrap, height=30, font=theme.FONT_SMALL,
            corner_radius=theme.R["button"],
            fg_color=self.palette["btn"], border_color=self.palette["border"],
            text_color=self.palette["text"], show=show or "")
        entry.insert(0, "" if value is None else str(value))
        entry.pack(fill="x")
        return entry

    @staticmethod
    def _entry_value(entry):
        try:
            return str(entry.get()).strip()
        except Exception:
            return ""

    def get_cloud(self):
        """Настройки облака из полей окна (числа — как есть строкой)."""
        out = {"cloud_enabled": bool(self.cloud_enabled_var.get()),
               "cloud_base_url": self._entry_value(self.cloud_url_entry),
               "cloud_model": self._entry_value(self.cloud_model_entry),
               "cloud_api_key": self._entry_value(self.cloud_key_entry)}
        for key, entry in (("cloud_price_in", self.cloud_price_in_entry),
                           ("cloud_price_out", self.cloud_price_out_entry)):
            raw = self._entry_value(entry).replace(",", ".")
            try:
                out[key] = float(raw) if raw else 0.0
            except ValueError:
                out[key] = 0.0
        return out

    def get_sfx(self):
        """Включены ли звуки (галочка в секции «ЗВУКИ»)."""
        try:
            return bool(self.sfx_var.get())
        except Exception:
            return True

    def set_cloud_status(self, text):
        try:
            self.cloud_status_lbl.configure(text=str(text))
        except Exception:
            pass

    # ---------- API ----------
    def get_mode(self):
        """Текущий режим (хранится здесь, переключателей в панели нет)."""
        return self.mode

    def get_theme(self):
        return self.theme_var.get()

    def get_model(self):
        """id выбранной модели (или None, если список пуст)."""
        return self._model_labels.get(self.model_var.get())

    def get_voice(self):
        """id выбранного английского голоса (или None, если список пуст)."""
        return self._voice_labels.get(self.voice_var.get())

    def set_values(self, mode=None, theme_name=None):
        if mode is not None:
            self.mode = mode
        if theme_name is not None:
            self.theme_var.set(theme_name)

    # ---------- оформление ----------
    def apply_theme(self, palette):
        self.palette = palette
        self.configure(fg_color=palette["surface"], border_color=palette["border"])
        self.title_label.configure(text_color=palette["text_strong"])
        self.hint.configure(text_color=palette["muted"])
        try:
            self.body.configure(fg_color="transparent",
                                scrollbar_button_color=palette["border"],
                                scrollbar_button_hover_color=palette["muted"])
        except Exception:
            pass

        for block in (self.theme_frame, self.model_frame,
                      self.voice_frame, self.sfx_frame, self.cloud_frame):
            block.configure(fg_color=palette["surface_alt"])
            block.caption.configure(text_color=palette["muted"])
        for radio in (self.theme_dark, self.theme_light):
            radio.configure(text_color=palette["text"], fg_color=palette["accent"],
                            hover_color=palette["accent_hover"],
                            border_color=palette["muted"])
        self.model_menu.configure(fg_color=palette["btn"], button_color=palette["accent"],
                                  button_hover_color=palette["accent_hover"],
                                  text_color=palette["text"],
                                  dropdown_fg_color=palette["surface_alt"],
                                  dropdown_text_color=palette["text"])
        self.voice_menu.configure(fg_color=palette["btn"],
                                  button_color=palette["accent"],
                                  button_hover_color=palette["accent_hover"],
                                  text_color=palette["text"],
                                  dropdown_fg_color=palette["surface_alt"],
                                  dropdown_text_color=palette["text"])

        # облачные поля и кнопка проверки баланса
        self.sfx_chk.configure(text_color=palette["text"],
                               fg_color=palette["accent"],
                               hover_color=palette["accent_hover"],
                               border_color=palette["muted"])
        self.cloud_enabled_chk.configure(text_color=palette["text"],
                                         fg_color=palette["accent"],
                                         hover_color=palette["accent_hover"],
                                         border_color=palette["muted"])
        self.cloud_status_lbl.configure(text_color=palette["muted"])
        self.cloud_check_btn.configure(fg_color=palette["btn"],
                                       hover_color=palette["btn_hover"],
                                       text_color=palette["text"],
                                       border_color=palette["border"])
        for entry in (self.cloud_url_entry, self.cloud_model_entry,
                      self.cloud_key_entry, self.cloud_price_in_entry,
                      self.cloud_price_out_entry):
            entry.configure(fg_color=palette["btn"],
                            border_color=palette["border"],
                            text_color=palette["text"])

        self.save_btn.configure(fg_color=palette["accent"],
                                hover_color=palette["accent_hover"])
        self.close_btn.configure(fg_color=palette["btn"],
                                 hover_color=palette["btn_hover"],
                                 text_color=palette["text"],
                                 border_color=palette["border"])
