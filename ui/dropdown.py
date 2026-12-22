"""Dropdown menus."""
import time
import tkinter as tk
import tkinter.font as tkfont

import i18n
from ui.animation import bind_wheel
from ui.controls import BaseCanvas
from ui.drawing import RoundedRect, flag
from ui.theme import Theme, blend, fit_text, font, px


class Dropdown(BaseCanvas):
    """Custom dropdown menu with rounded corners and a popup that matches Theme."""

    _popup_align_right = False  # True = the popup is aligned to the right side of the button

    def __init__(self, parent, anim, options, value, command=None, background=Theme.BACKGROUND,
                 width=180, height=36, size=13):
        self._width = self._popup_width = px(width)
        self._height = px(height)
        self._font = font(size, True)
        super().__init__(
            parent, anim, background, width=self._width, height=self._height,
            cursor="hand2", takefocus=1
        )
        self.options = list(options)
        self.value = value
        self.command = command
        self._hover = 0.0
        self._is_open = False
        self._popup = None
        self._closed_at = 0.0

        self._rect = RoundedRect(self, px(10), Theme.CONTROL, background, Theme.BORDER)
        self._rect.place_at(0, 0, self._width, self._height)
        self._text = self.create_text(
            px(14), self._height // 2, text=self._fitted_label(value),
            anchor="w", font=self._font, fill=Theme.TEXT
        )
        cx, cy = self._width - px(16), self._height // 2
        self._arrow = self.create_polygon(
            cx - px(4), cy - px(2), cx + px(4), cy - px(2), cx, cy + px(3),
            fill=Theme.TEXT_2, outline=""
        )

        self.bind("<Enter>", lambda _e: self._animate_to("_hover", 1.0, 140))
        self.bind("<Leave>", lambda _e: self._animate_to("_hover", 0.0, 220))
        self.bind("<Button-1>", self._toggle_popup)
        self.bind("<space>", self._toggle_popup)
        self.bind("<Return>", self._toggle_popup)
        self.bind("<FocusIn>", lambda _e: self._recolor())
        self.bind("<FocusOut>", lambda _e: self._recolor())

    def _label_for(self, value):
        return next((t for v, t in self.options if v == value), self.options[0][1] if self.options else "")

    def _fitted_label(self, value):
        """Label cut before the arrow if it is too long."""
        return fit_text(self._label_for(value), self._width - px(14) - px(28), self._font)

    def _animate_to(self, field, target, duration):
        initial = getattr(self, field)

        def step(t):
            setattr(self, field, initial + (target - initial) * t)
            self._recolor()

        self.animate(field, duration, step)

    def _recolor(self):
        t = 1.0 if self._is_open else self._hover
        fill = blend(Theme.CONTROL, Theme.CONTROL_HOVER, t)
        border = Theme.GOLD if self._is_open else (Theme.TEXT_3 if self.focus_get() is self else Theme.BORDER)
        self._rect.recolor(fill, border=border)
        self.itemconfigure(self._arrow, fill=Theme.GOLD if self._is_open else Theme.TEXT_2)

    def set_items(self, options, value=None):
        self.options = list(options)
        if value is not None:
            self.value = value
        elif not any(v == self.value for v, _t in self.options) and self.options:
            self.value = self.options[0][0]
        self._show_value()

    def _show_value(self):
        self.itemconfigure(self._text, text=self._fitted_label(self.value))

    def _draw_item(self, canvas, value, text, y, selected):
        item_font = font(13, selected)
        text = fit_text(text, self._popup_width - 2 * px(6) - 2 * px(8), item_font)
        canvas.create_text(px(8), y, text=text, anchor="w", font=item_font,
                         fill=Theme.GOLD if selected else Theme.TEXT)

    def _toggle_popup(self, _e=None):
        if self._is_open:
            self._close_popup()
        elif time.perf_counter() - self._closed_at > 0.25:
            # The click on the button already closes the popup (it loses focus): do not reopen it right away
            self._open_popup()
        return "break"

    def _open_popup(self):
        if self._is_open or not self.options:
            return
        self._is_open = True
        self._recolor()

        row_h = px(34)
        pad = px(6)
        w = self._popup_width
        x = self.winfo_rootx() + (self._width - w if self._popup_align_right else 0)
        y = self.winfo_rooty() + self._height + px(4)
        # If the items do not fit below the button, the menu shows the ones that do and scrolls
        space = self.winfo_screenheight() - y - px(50) - 2 * pad
        visible_count = max(3, min(len(self.options), space // row_h))
        visible_count = min(visible_count, len(self.options))
        maximum = len(self.options) - visible_count
        h = visible_count * row_h + 2 * pad

        pop = tk.Toplevel(self)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.configure(bg=Theme.BACKGROUND)
        self._popup = pop

        pop.geometry(f"{w}x{h}+{x}+{y}")

        backdrop = tk.Canvas(pop, bg=Theme.BACKGROUND, width=w, height=h, highlightthickness=0, bd=0)
        backdrop.pack(fill=tk.BOTH, expand=True)
        RoundedRect(backdrop, px(10), Theme.CARD, Theme.BACKGROUND, Theme.BORDER).place_at(0, 0, w, h)
        canvas = tk.Canvas(backdrop, bg=Theme.CARD, highlightthickness=0, bd=0,
                         scrollregion=(0, 0, w - 2 * pad, len(self.options) * row_h), yscrollincrement=row_h)
        canvas.place(x=pad, y=pad, width=w - 2 * pad, height=visible_count * row_h)

        current = max(0, next((i for i, (v, _t) in enumerate(self.options) if v == self.value), 0))
        state = {"active": current, "first": 0}
        backgrounds = []
        for i, (val, text) in enumerate(self.options):
            backgrounds.append(RoundedRect(canvas, px(7), Theme.CARD, Theme.CARD))
            backgrounds[i].place_at(0, i * row_h, w - 2 * pad, row_h)
            self._draw_item(canvas, val, text, i * row_h + row_h // 2, val == self.value)

        def activate(i):
            state["active"] = i
            for k, item_bg in enumerate(backgrounds):
                selected = self.options[k][0] == self.value
                item_bg.recolor("#26304A" if selected else Theme.CONTROL)
                item_bg.show(selected or k == i)

        def scroll_to_item(first):
            state["first"] = max(0, min(maximum, first))
            canvas.yview_moveto(state["first"] / len(self.options))

        def move(direction):
            i = max(0, min(len(self.options) - 1, state["active"] + direction))
            activate(i)
            scroll_to_item(min(i, max(state["first"], i - visible_count + 1)))

        def item_at(e):
            return max(0, min(len(self.options) - 1, state["first"] + e.y // row_h))

        def choose(i):
            self.value = self.options[i][0]
            self._show_value()
            self._close_popup()
            if self.command:
                self.command(self.value)

        activate(current)
        scroll_to_item(current - visible_count // 2)
        bind_wheel(canvas, lambda notches: scroll_to_item(state["first"] + (1 if notches > 0 else -1)))
        pop.bind("<Up>", lambda _e: move(-1))
        pop.bind("<Down>", lambda _e: move(1))
        pop.bind("<Return>", lambda _e: choose(state["active"]))
        canvas.bind("<Motion>", lambda e: activate(item_at(e)))
        canvas.bind("<Button-1>", lambda e: choose(item_at(e)))
        pop.bind("<Escape>", lambda _e: self._close_popup())
        pop.bind("<FocusOut>", lambda _e: self._close_popup())

        pop.deiconify()
        pop.lift()
        pop.focus_force()

    def _close_popup(self):
        if not self._is_open:
            return
        self._is_open = False
        self._closed_at = time.perf_counter()
        self._recolor()
        if self._popup is not None:
            try:
                self._popup.destroy()
            except tk.TclError:
                pass
            self._popup = None


class TitleDropdown(Dropdown):
    """Page title that opens a menu: only the text and an arrow, without the button behind."""

    def __init__(self, parent, anim, options, value, command=None, size=22):
        measuring_font = tkfont.Font(font=font(size, True))
        widest = max(measuring_font.measure(text) for _v, text in options)
        # As wide as the longest title: the controls next to it do not move when the choice changes
        super().__init__(parent, anim, options, value, command, width=0, size=size)
        self._width = widest + px(26)
        self._popup_width = max(px(200), self._width)
        self.configure(width=self._width)
        self._rect.show(False)
        self._show_value()

    def _fitted_label(self, value):
        return self._label_for(value)

    def _show_value(self):
        super()._show_value()
        self.coords(self._text, 0, self._height // 2)
        cx, cy = self.bbox(self._text)[2] + px(14), self._height // 2 + px(2)
        self.coords(self._arrow, cx - px(6), cy - px(3), cx + px(6), cy - px(3), cx, cy + px(4))

    def _recolor(self):
        t = 1.0 if self._is_open or self.focus_get() is self else self._hover
        self.itemconfigure(self._arrow, fill=blend(Theme.TEXT_2, Theme.GOLD, t))


class LanguagePicker(Dropdown):
    """Compact button with a flag and a dropdown menu to change language."""

    _popup_align_right = True

    def __init__(self, parent, anim, current_language, command, background=Theme.BACKGROUND):
        super().__init__(parent, anim, i18n.LANGUAGES, current_language, command, background, width=56)
        self._popup_width = px(124)
        self.delete(self._text)
        self._show_value()

    def _show_value(self):
        # The image stays in memory thanks to the cache of flag()
        self.delete("flag")
        self.create_image(px(11), (self._height - px(14)) // 2, image=flag(self.value, px(22), px(14)),
                          anchor="nw", tags="flag")

    def _draw_item(self, canvas, value, text, y, selected):
        canvas.create_image(px(8), y, image=flag(value, px(20), px(12)), anchor="w")
        canvas.create_text(px(36), y, text=text, anchor="w", font=font(13, selected),
                         fill=Theme.GOLD if selected else Theme.TEXT)
