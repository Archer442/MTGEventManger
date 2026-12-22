"""Table with smooth scrolling."""
import math
import time
import tkinter as tk
import tkinter.font as tkfont

from ui.animation import bind_wheel, ease_out_cubic, linear
from ui.controls import BaseCanvas
from ui.drawing import RoundedRect
from ui.theme import Theme, blend, fit_text, font, px
from ui.tooltip import Tooltip


class Table(BaseCanvas):
    """Table with pixel scrolling. It only draws the visible rows, so it handles thousands of runs.

    Each row is a dictionary: {"cells": [(text, color), ...]}.
    In the left-aligned columns of kind "text", a text wider than its column is cut with "…".
    The column of kind "score" uses bold.
    The column of kind "help" shows a small "?" next to the text, which calls on_help(index).
    The column of kind "check" shows a checkbox after the text, which calls on_check(index); its state is
    in the row, under "checked". check_hint(checked) returns the text that explains it on mouse over.
"""

    def __init__(self, parent, anim, columns, empty, on_change=None, on_double=None, on_delete=None, on_help=None,
                 on_check=None, check_hint=None):
        super().__init__(parent, anim, Theme.CARD, height=px(120), takefocus=1)
        self.columns = columns  # (title, weight, anchor, kind)
        self.rows = []
        self.selected = None
        self.on_change = on_change
        self.on_double = on_double
        self.on_delete = on_delete
        self.on_help = on_help
        self._help_col = next((i for i, c in enumerate(columns) if c[3] == "help"), None)
        self._hovered_help = None
        self.on_check = on_check
        self._check_hint = check_hint
        self._tooltip = Tooltip(self)
        self._check_col = next((i for i, c in enumerate(columns) if c[3] == "check"), None)
        self._hovered_check = None

        self.row_h = px(40)
        self.header = px(34)
        self._y = self._target_y = 0.0
        self._last_time = 0.0
        self._slots = []
        self._col_x = []
        self._max_widths = []  # room for the text of each column, None = never cut
        self._hover = None
        self._hover_y = 0.0
        self._hover_t = 0.0
        self._flash = (None, 0.0)
        self._cascade = 1.0
        self._bar_t = 0.0
        self._drag_offset = None
        self._mouse = None

        self._r_hover = RoundedRect(self, px(8), Theme.CARD, Theme.CARD)
        self._r_sel = RoundedRect(self, px(8), "#26304A", Theme.CARD)
        self._r_flash = RoundedRect(self, px(8), Theme.CARD, Theme.CARD)
        for r in (self._r_hover, self._r_sel, self._r_flash):
            r.show(False)
        self._cover = self.create_rectangle(0, 0, 0, 0, fill=Theme.CARD, outline="", tags="header")
        self._line = self.create_rectangle(0, 0, 0, 0, fill=Theme.BORDER, outline="", tags="header")
        self._titles = [
            self.create_text(0, 0, text=c[0], anchor=c[2], font=font(12), fill=Theme.TEXT_3, tags="header")
            for c in columns
        ]
        self._empty = self.create_text(0, 0, text=empty, font=font(13), fill=Theme.TEXT_2, justify="center")
        self._bar = RoundedRect(self, px(4), Theme.TRACK, Theme.CARD, tag=("bar",))

        self.bind("<Configure>", self._on_resize)
        bind_wheel(self, lambda notches: self._scroll(notches * self.row_h * 1.8))
        try:
            self.bind("<TouchpadScroll>", self._on_touchpad)  # Tk 9 only
        except tk.TclError:
            pass
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_click)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_button_release)
        self.bind("<Double-Button-1>", self._on_double_click)
        self.bind("<Up>", lambda _e: self._move_selection(-1))
        self.bind("<Down>", lambda _e: self._move_selection(1))
        self.bind("<Prior>", lambda _e: self._scroll(-self._view_h()))
        self.bind("<Next>", lambda _e: self._scroll(self._view_h()))
        self.bind("<Home>", lambda _e: self._scroll(-1e9))
        self.bind("<End>", lambda _e: self._scroll(1e9))
        self.bind("<Escape>", lambda _e: self.select(None))
        self.bind("<Return>", lambda _e: self._activate(self.on_double))
        self.bind("<Delete>", lambda _e: self._activate(self.on_delete))
        self.bind("<space>", lambda _e: self._toggle_check(self.selected))
        self.bind("<question>", lambda _e: self._open_help(self.selected))

    # ---------- data ----------
    def set_rows(self, rows, cascade=False, selected=None):
        self.rows = rows
        if self._help_col is not None:
            # The "?" goes right after the widest text of the column, the same for all rows
            measuring_font = tkfont.Font(font=font(13, True))
            self._help_offset = max(
                [measuring_font.measure(r["cells"][self._help_col][0]) for r in rows] + [px(40)])
        self._hover = None
        self._hover_t = 0.0
        for s in self._slots:
            s["idx"] = None
        self._y = self._target_y = 0.0 if cascade else self._clamp(self._target_y)
        self.anim.stop((str(self), "scroll"))
        if cascade:
            self._cascade = 0.0

            def step(t):
                self._cascade = t
                self._draw()

            self.animate("cascade", 620, step, ease=linear)
        self.select(selected)

    def highlight(self, index):
        """Bring a row into view and flash it once."""
        self._scroll_to_row(index)

        def step(t):
            self._flash = (index, 1 - t)
            self._draw()

        self.animate("flash", 1300, step, ease=linear)

    def select(self, index):
        self.selected = index
        self._draw()
        if self.on_change:
            self.on_change(index)

    def _activate(self, action):
        if action and self.selected is not None:
            action()

    # ---------- scrolling ----------
    def _view_h(self):
        return max(1, self.winfo_height() - self.header)

    def _max_y(self):
        return max(0, len(self.rows) * self.row_h - self._view_h())

    def _clamp(self, y):
        return max(0.0, min(float(self._max_y()), y))

    def _on_touchpad(self, e):
        dy = ((e.delta & 0xFFFF) ^ 0x8000) - 0x8000
        self._scroll(-dy)

    def _scroll(self, delta):
        self._scroll_to(self._target_y + delta)
        return "break"

    def set_empty_text(self, text):
        self.itemconfigure(self._empty, text=text)

    def _scroll_to(self, y, immediate=False):
        self._tooltip.hide()
        self._target_y = self._clamp(y)
        if immediate or self.anim.reduced:
            self._y = self._target_y
            self._draw()
            return
        if abs(self._target_y - self._y) < 0.5:
            return
        self._last_time = time.perf_counter()

        def step(_t):
            now = time.perf_counter()
            self._y += (self._target_y - self._y) * (1 - math.exp(-(now - self._last_time) * 14))
            self._last_time = now
            if abs(self._target_y - self._y) < 0.5:
                self._y = self._target_y
                self.anim.stop((str(self), "scroll"))
            # The highlight stays under the pointer even while the rows scroll
            if self._mouse and self._hover is not None:
                i = self._row_at(*self._mouse)
                if i is not None and i != self._hover:
                    self.anim.stop((str(self), "hover"))
                    self._hover, self._hover_y, self._hover_t = i, i * self.row_h, 1.0
            self._draw()

        self.animate("scroll", 60000, step)

    def _scroll_to_row(self, i):
        top = i * self.row_h
        if top < self._target_y:
            self._scroll_to(top)
        elif top + self.row_h > self._target_y + self._view_h():
            self._scroll_to(top + self.row_h - self._view_h())

    # ---------- mouse and keyboard ----------
    def _row_at(self, x, y):
        if y < self.header or x > self.winfo_width() - px(14):
            return None
        i = int((y - self.header + self._y) // self.row_h)
        return i if 0 <= i < len(self.rows) else None

    def _on_motion(self, e):
        self._mouse = (e.x, e.y)
        self._set_bar(e.x > self.winfo_width() - px(16))
        self._set_hover(self._row_at(e.x, e.y))
        self._set_hovered_help(self._help_at(e.x, e.y))
        self._set_hovered_check(self._check_at(e.x, e.y))

    def _on_leave(self, _e):
        self._mouse = None
        self._set_hover(None)
        self._set_hovered_help(None)
        self._set_hovered_check(None)

    # ---------- "?" button ----------
    def _help_center(self):
        """X position of the "?": right after the text of the column of kind "help"."""
        return self._col_x[self._help_col] + getattr(self, "_help_offset", px(40)) + px(16)

    def _help_at(self, x, y):
        """Row index if the pointer is on the balance text or on its "?"."""
        if self._help_col is None or self.on_help is None or not self._col_x:
            return None
        if not (self._col_x[self._help_col] - px(4) <= x <= self._help_center() + px(12)):
            return None
        return self._row_at(x, y)

    def _set_hovered_help(self, i):
        if i == self._hovered_help:
            return
        self._hovered_help = i
        self._update_cursor()
        for slot in self._slots:
            self._recolor_help(slot)

    def _recolor_help(self, slot):
        if "help" not in slot or slot["idx"] is None:
            return
        circle, sign = slot["help"]
        fade = slot["fade"] or 0.0
        on = slot["idx"] == self._hovered_help
        self.itemconfigure(
            circle, outline=blend(Theme.CARD, Theme.TEXT_2 if on else "#3F4A60", fade),
            fill=blend(Theme.CARD, Theme.CONTROL_HOVER, fade) if on else "")
        self.itemconfigure(sign, fill=blend(Theme.CARD, Theme.TEXT if on else Theme.TEXT_3, fade))

    def _open_help(self, i):
        if self.on_help is not None and i is not None and 0 <= i < len(self.rows):
            self.on_help(i)

    def _update_cursor(self):
        over_button = self._hovered_help is not None or self._hovered_check is not None
        self.configure(cursor="hand2" if over_button else "")

    # ---------- checkbox ----------
    def _check_center(self):
        return self._col_x[self._check_col] + px(18)

    def _check_at(self, x, y):
        """Row index if the pointer is on its checkbox."""
        if self._check_col is None or not self._col_x or abs(x - self._check_center()) > px(14):
            return None
        return self._row_at(x, y)

    def _set_hovered_check(self, i):
        if i == self._hovered_check:
            return
        self._hovered_check = i
        self._update_cursor()
        self._tooltip.hide()
        if i is not None and self._check_hint is not None:
            bottom = int(self.header + (i + 1) * self.row_h - self._y) - px(6)
            self._tooltip.schedule(self._check_hint(self.rows[i].get("checked")), self._check_center(), bottom)
        for slot in self._slots:
            self._recolor_check(slot)

    def _recolor_check(self, slot):
        if "check" not in slot or slot["idx"] is None:
            return
        box, tick = slot["check"]
        fade = slot["fade"] or 0.0
        checked = self.rows[slot["idx"]].get("checked")
        on = slot["idx"] == self._hovered_check
        border = Theme.GEM if checked else (Theme.TEXT_2 if on else "#3F4A60")
        self.itemconfigure(box, outline=blend(Theme.CARD, border, fade),
                           fill=blend(Theme.CARD, Theme.GEM, fade) if checked else "")
        self.itemconfigure(tick, fill=Theme.INK, state="normal" if checked and fade > 0.5 else "hidden")

    def _toggle_check(self, i):
        self._tooltip.hide()
        if self.on_check is not None and i is not None and 0 <= i < len(self.rows):
            self.on_check(i)
        return "break"

    def _set_bar(self, active):
        target = 1.0 if active or self._drag_offset is not None else 0.0
        if getattr(self, "_bar_target", 0.0) == target:
            return
        self._bar_target = target
        initial = self._bar_t

        def step(t):
            self._bar_t = initial + (target - initial) * t
            self._draw_bar()

        self.animate("bar", 160, step)

    def _set_hover(self, i):
        if i is None:
            self._set_bar(False)
        if i == self._hover:
            return
        visible = self._hover is not None
        self._hover = i
        t0 = self._hover_t
        t1 = 0.0 if i is None else 1.0
        y1 = self._hover_y if i is None else i * self.row_h
        y0 = self._hover_y if visible else y1

        def step(t):
            self._hover_t = t0 + (t1 - t0) * t
            self._hover_y = y0 + (y1 - y0) * t
            self._draw_highlights()

        self.animate("hover", 170, step)

    def _on_click(self, e):
        self.focus_set()
        if e.x > self.winfo_width() - px(16) and self._max_y() > 0:
            top, length = self._bar_geometry()
            self._drag_offset = e.y - top if top <= e.y <= top + length else length / 2
            self._on_drag(e)
            return
        i = self._row_at(e.x, e.y)
        if i is not None:
            if self._check_at(e.x, e.y) is not None:
                self._toggle_check(i)
                return
            self.select(i)
            if self._help_at(e.x, e.y) is not None:
                self._open_help(i)

    def _on_drag(self, e):
        if self._drag_offset is None:
            return
        _top, length = self._bar_geometry()
        travel = max(1, self._view_h() - px(8) - length)
        self._scroll_to((e.y - self._drag_offset - self.header - px(4)) / travel * self._max_y(), immediate=True)

    def _on_button_release(self, e):
        if self._drag_offset is not None:
            self._drag_offset = None
            self._set_bar(e.x > self.winfo_width() - px(16))

    def _on_double_click(self, e):
        if self._check_at(e.x, e.y) is not None:
            self._toggle_check(self._check_at(e.x, e.y))  # second of two quick clicks
        elif self._row_at(e.x, e.y) is not None:
            self._activate(self.on_double)

    def _move_selection(self, direction):
        if self.rows:
            i = 0 if self.selected is None else max(0, min(len(self.rows) - 1, self.selected + direction))
            self.select(i)
            self._scroll_to_row(i)
        return "break"

    # ---------- drawing ----------
    def _on_resize(self, e):
        m, total = px(14), sum(c[1] for c in self.columns)
        usable = e.width - 2 * m - px(16)
        self._col_x = []
        self._max_widths = []
        x = m
        for (_t, weight, side_anchor, kind), item in zip(self.columns, self._titles):
            col_width = usable * weight / total
            xc = int(x if side_anchor == "w" else x + col_width)
            self._col_x.append(xc)
            self._max_widths.append(int(col_width) - px(12) if (side_anchor, kind) == ("w", "text") else None)
            self.coords(item, xc, self.header // 2 - px(2))
            x += col_width
        self.coords(self._cover, 0, 0, e.width, self.header)
        self.coords(self._line, m, self.header - max(1, px(1)), e.width - m, self.header)
        self.coords(self._empty, e.width // 2, self.header + (e.height - self.header) // 2)

        needed = self._view_h() // self.row_h + 2
        while len(self._slots) < needed:
            self._slots.append(self._create_slot())
        for s in self._slots:
            s["idx"] = None
        self.tag_raise("header")
        self.tag_raise("bar")
        self._y = self._target_y = self._clamp(self._target_y)
        self._draw()

    def _create_slot(self):
        texts = [
            self.create_text(0, 0, anchor=c[2], font=font(13, c[3] in ("score", "help")), state="hidden")
            for c in self.columns
        ]
        slot = {"idx": None, "y": None, "fade": None, "texts": texts, "shown": False}
        if self._help_col is not None and self.on_help is not None:
            slot["help"] = (
                self.create_oval(0, 0, 0, 0, width=max(1, px(1)), fill="", state="hidden"),
                self.create_text(0, 0, text="?", font=font(11, True), state="hidden"),
            )
        if self._check_col is not None:
            slot["check"] = (
                self.create_rectangle(0, 0, 0, 0, width=max(1, px(1)), state="hidden"),
                self.create_line(0, 0, 0, 0, 0, 0, width=max(2, px(2)), state="hidden"),
            )
        return slot

    def _slot_items(self, slot):
        return slot["texts"] + list(slot.get("help", ())) + list(slot.get("check", ()))

    def _draw(self):
        if not self._col_x:
            return
        self.itemconfigure(self._empty, state="hidden" if self.rows else "normal")
        n = len(self._slots)
        first = int(self._y // self.row_h)
        visible_slots = set()
        for i in range(first, min(len(self.rows), first + n)):
            slot = self._slots[i % n]
            visible_slots.add(i % n)
            # Each row comes in shortly after the previous one
            t = 1.0
            if self._cascade < 1.0:
                t = ease_out_cubic(max(0.0, min(1.0, (self._cascade * 620 - (i - first) * 26) / 300)))
            self._draw_row(slot, i, int(self.header + i * self.row_h - self._y + (1 - t) * px(16)), round(t * 8) / 8)
        for k, slot in enumerate(self._slots):
            if k not in visible_slots and slot["shown"]:
                slot["shown"] = False
                slot["idx"] = None
                for item in self._slot_items(slot):
                    self.itemconfigure(item, state="hidden")
        self._draw_highlights()
        self._draw_bar()

    def _draw_row(self, slot, i, y, fade):
        row = self.rows[i]
        is_new = slot["idx"] != i
        if is_new or slot["y"] != y:
            yc = y + self.row_h // 2
            for x, item in zip(self._col_x, slot["texts"]):
                self.coords(item, x, yc)
            if "help" in slot:
                cx, r = self._help_center(), px(8)
                self.coords(slot["help"][0], cx - r, yc - r, cx + r, yc + r)
                self.coords(slot["help"][1], cx, yc)
            if "check" in slot:
                cx, r = self._check_center(), px(7)
                self.coords(slot["check"][0], cx - r, yc - r, cx + r, yc + r)
                self.coords(slot["check"][1], cx - px(4), yc, cx - px(1), yc + px(3), cx + px(4), yc - px(3))
            slot["y"] = y
        if is_new or slot["fade"] != fade:
            for (text, color), item, width in zip(row["cells"], slot["texts"], self._max_widths):
                if width is not None:
                    text = fit_text(text, width, font(13))
                self.itemconfigure(item, text=text, fill=blend(Theme.CARD, color, fade), state="normal")
            slot["fade"], slot["idx"], slot["shown"] = fade, i, True
            if "help" in slot:
                for item in slot["help"]:
                    self.itemconfigure(item, state="normal")
                self._recolor_help(slot)
            if "check" in slot:
                self.itemconfigure(slot["check"][0], state="normal")
                self._recolor_check(slot)

    def _draw_highlights(self):
        x, w = px(4), self.winfo_width() - px(20)
        hover_color = blend(Theme.CARD, "#1C2332", self._hover_t)
        self._r_hover.show(self._hover_t > 0.02)
        self._r_hover.recolor(hover_color)
        hover_y = self.header + self._hover_y - self._y
        self._r_hover.place_at(x, hover_y + 1, w, self.row_h - 2)

        sel = self.selected
        self._r_sel.show(sel is not None)
        if sel is not None:
            self._r_sel.place_at(x, self.header + sel * self.row_h - self._y + 1, w, self.row_h - 2)

        idx, strength = self._flash
        flash_on = idx is not None and strength > 0.02 and idx != sel
        flash_color = blend(Theme.CARD, "#4A3C22", strength)
        self._r_flash.show(flash_on)
        if flash_on:
            self._r_flash.recolor(flash_color)
            self._r_flash.place_at(x, self.header + idx * self.row_h - self._y + 1, w, self.row_h - 2)


    def _bar_geometry(self):
        track = self._view_h() - px(8)
        total = max(1, len(self.rows) * self.row_h)
        length = max(px(30), track * min(1.0, self._view_h() / total))
        fraction = self._y / self._max_y() if self._max_y() else 0
        return self.header + px(4) + (track - length) * fraction, length

    def _draw_bar(self):
        self._bar.show(self._max_y() > 0)
        top, length = self._bar_geometry()
        bar_width = px(4) + round(px(3) * self._bar_t)
        self._bar.recolor(blend("#303B50", Theme.TEXT_3, self._bar_t))
        self._bar.place_at(self.winfo_width() - px(5) - bar_width, top, bar_width, length)
