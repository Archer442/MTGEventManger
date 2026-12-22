"""Basic controls: panels, buttons, switches, text fields and resource tiles."""
import tkinter as tk
import tkinter.font as tkfont

import i18n
from ui.animation import ease_out_quint
from ui.drawing import RoundedRect
from ui.icons import icon
from ui.theme import Theme, blend, font, px


class BaseCanvas(tk.Canvas):
    """Borderless canvas connected to the shared animator."""

    def __init__(self, parent, anim, background, **kw):
        super().__init__(parent, bg=background, highlightthickness=0, bd=0, **kw)
        self.anim = anim
        self.background = background

    def animate(self, name, duration, step, **kw):
        self.anim.start((str(self), name), duration, step, **kw)


class Card(BaseCanvas):
    """Rounded panel that can contain other widgets."""

    def __init__(self, parent, anim, background=Theme.BACKGROUND, **kw):
        super().__init__(parent, anim, background, **kw)
        self._panel = RoundedRect(self, px(14), Theme.CARD, background, Theme.BORDER)
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, e):
        self._panel.place_at(0, 0, e.width, e.height)
        self.layout(e.width, e.height)

    def layout(self, w, h):
        """Override to place the drawn content."""


class Button(BaseCanvas):
    STYLES = {
        "primary": (Theme.GOLD, "#FFD38A", Theme.INK),
        "neutral": (Theme.CONTROL, Theme.CONTROL_HOVER, Theme.TEXT),
        "danger": ("#3B212B", "#5A2C37", Theme.RED),
    }

    def __init__(self, parent, anim, text, command, style="neutral", background=Theme.BACKGROUND, height=36, size=13, margin=16):
        self._font = tkfont.Font(font=font(size, True))
        self._margin = px(margin)
        super().__init__(
            parent, anim, background, height=px(height),
            width=self._font.measure(text) + 2 * self._margin, cursor="hand2", takefocus=1
        )
        self.command = command
        self._base, self._lit, self._ink = self.STYLES[style]
        self._hover = self._pressed = 0.0
        self._opacity = 1.0
        self._focused = False
        self._enabled = True
        self._rect = RoundedRect(self, px(9), self._base, background)
        self._text = self.create_text(0, 0, text=text, font=self._font, fill=self._ink)
        self.bind("<Configure>", lambda _e: self._layout())
        self.bind("<Enter>", lambda _e: self._animate_to("_hover", 1.0, 140))
        self.bind("<Leave>", lambda _e: self._animate_to("_hover", 0.0, 220))
        self.bind("<ButtonPress-1>", lambda _e: self._animate_to("_pressed", 1.0, 60))
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self.bind("<space>", self._on_key)
        self.bind("<Return>", self._on_key)

    def _layout(self):
        w, h = self.winfo_width(), self.winfo_height()
        self._rect.place_at(0, 0, w, h)
        self.coords(self._text, w // 2, h // 2 + (1 if self._pressed > 0.5 else 0))

    def _animate_to(self, field, target, duration):
        initial = getattr(self, field)

        def step(t):
            setattr(self, field, initial + (target - initial) * t)
            self._recolor()

        self.animate(field, duration, step)

    def _recolor(self):
        fill = blend(blend(self._base, self._lit, self._hover), "#000000", self._pressed * 0.19)
        visible = self._opacity * (1.0 if self._enabled else 0.5)
        fill = blend(self.background, fill, visible)
        self._rect.recolor(fill, border=Theme.TEXT if self._focused else None)
        self.itemconfigure(self._text, fill=blend(fill, self._ink, visible))
        self._layout()

    def _set_focus(self, focus):
        self._focused = focus
        self._recolor()

    def _on_release(self, e):
        self._animate_to("_pressed", 0.0, 180)
        if 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self._run()

    def _on_key(self, _e):
        self._run()
        return "break"

    def _run(self):
        if self._enabled:
            self.command()

    def set_options(self, text=None, enabled=None):
        if text is not None:
            self.itemconfigure(self._text, text=text)
        if enabled is not None:
            self._enabled = enabled
            self.configure(cursor="hand2" if enabled else "arrow")
            self._recolor()

    def fade_in(self):
        self._opacity = 0.0
        self._recolor()
        self._animate_to("_opacity", 1.0, 200)


class IconButton(BaseCanvas):
    """Round icon-only button, in the style of the dropdown menus (e.g. open folder)."""

    def __init__(self, parent, anim, icon_kind, command, background=Theme.BACKGROUND, side=36):
        self._side = px(side)
        super().__init__(parent, anim, background, width=self._side, height=self._side, cursor="hand2", takefocus=1)
        self.command = command
        self._hover = 0.0
        self._rect = RoundedRect(self, self._side // 2, Theme.CONTROL, background, Theme.BORDER)
        self._rect.place_at(0, 0, self._side, self._side)
        icon_side = px(20)
        self._images = (icon(icon_kind, icon_side, Theme.CONTROL),
                          icon(icon_kind + "_hover", icon_side, Theme.CONTROL))
        self._icon = self.create_image(self._side // 2, self._side // 2, image=self._images[0])
        self.bind("<Enter>", lambda _e: self._animate_to(1.0, 140))
        self.bind("<Leave>", lambda _e: self._animate_to(0.0, 220))
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<space>", lambda _e: self.command())
        self.bind("<Return>", lambda _e: self.command())
        self.bind("<FocusIn>", lambda _e: self._recolor())
        self.bind("<FocusOut>", lambda _e: self._recolor())

    def _animate_to(self, target, duration):
        initial = self._hover

        def step(t):
            self._hover = initial + (target - initial) * t
            self._recolor()

        self.animate("hover", duration, step)

    def _recolor(self):
        border = blend(Theme.BORDER, Theme.TEXT_3, self._hover)
        if self.focus_get() is self:
            border = Theme.TEXT_3
        self._rect.recolor(border=border)
        self.itemconfigure(self._icon, image=self._images[1 if self._hover > 0.5 else 0])

    def _on_release(self, e):
        if 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
            self.command()


class SegmentedControl(BaseCanvas):
    """Exclusive choice with a sliding thumb. `options` is a list of (value, text)."""

    def __init__(self, parent, anim, options, value, command=None, background=Theme.BACKGROUND,
                 width=110, height=36, size=13, colors=None, digits=False):
        self.options = options
        self._step_x = px(width)
        self._m = px(3)
        super().__init__(
            parent, anim, background, width=self._step_x * len(options) + 2 * self._m,
            height=px(height), cursor="hand2", takefocus=1
        )
        self.value = value
        self.command = command
        self.disabled = set()
        self._colors = colors or {}
        self._hover = None
        h = px(height)
        self._height = h - 2 * self._m
        self._backing = RoundedRect(self, px(10), Theme.CONTROL, background)
        self._backing.place_at(0, 0, self._step_x * len(options) + 2 * self._m, h)
        self._thumb = RoundedRect(self, px(8), "#35415C", Theme.CONTROL)
        self._x = self._m + max(0, self._index(value)) * self._step_x
        self._texts = [
            self.create_text(self._m + (i + 0.5) * self._step_x, h // 2, text=t, font=font(size, True))
            for i, (_v, t) in enumerate(options)
        ]
        self._draw()
        self.bind("<Button-1>", lambda e: self._choose_index(self._index_at(e.x)))
        self.bind("<Motion>", lambda e: self._set_hover(self._index_at(e.x)))
        self.bind("<Leave>", lambda _e: self._set_hover(None))
        self.bind("<Left>", lambda _e: self._shift(-1))
        self.bind("<Right>", lambda _e: self._shift(1))
        self.bind("<FocusIn>", lambda _e: self._backing.recolor(border=Theme.TEXT_3))
        self.bind("<FocusOut>", lambda _e: self._backing.recolor(border=None))
        if digits:
            self.bind("<Key>", self._on_digit)

    def _index(self, value):
        return next((i for i, (v, _t) in enumerate(self.options) if v == value), -1)

    def _index_at(self, x):
        return max(0, min(len(self.options) - 1, (x - self._m) // self._step_x))

    def _set_hover(self, i):
        if i != self._hover:
            self._hover = i
            self._draw()

    def _on_digit(self, e):
        if e.char and e.char in "0123456789":
            i = self._index(int(e.char))
            if i >= 0:
                self._choose_index(i)

    def _shift(self, direction):
        i = self._index(self.value) + direction
        while 0 <= i < len(self.options):
            if self.options[i][0] not in self.disabled:
                self._choose_index(i)
                break
            i += direction
        return "break"

    def _choose_index(self, i):
        value = self.options[i][0]
        if value in self.disabled or value == self.value:
            return
        self.set_value(value)
        if self.command:
            self.command(value)

    def set_value(self, value, disabled=None):
        if disabled is not None:
            self.disabled = set(disabled)
        first_choice = self.value is None
        self.value = value
        i = self._index(value)
        if i < 0:
            self._draw()
            return
        target = self._m + i * self._step_x
        initial = target if first_choice else self._x

        def step(t):
            self._x = initial + (target - initial) * t
            self._draw()

        self.animate("thumb", 260, step, ease=ease_out_quint)

    def _draw(self):
        self._thumb.show(self.value is not None)
        self._thumb.place_at(self._x, self._m, self._step_x, self._height)
        for i, ((value, _t), item) in enumerate(zip(self.options, self._texts)):
            closeness = 0.0 if self.value is None else max(
                0.0, 1 - abs(self._m + i * self._step_x - self._x) / self._step_x)
            idle_color = Theme.TEXT if i == self._hover else Theme.TEXT_2
            if value in self.disabled:
                idle_color = "#3F4A60"
            self.itemconfigure(item, fill=blend(idle_color, self._colors.get(value, Theme.TEXT), closeness))


class Switch(BaseCanvas):
    def __init__(self, parent, anim, text, on, command, background=Theme.CARD):
        self._font = tkfont.Font(font=font(12))
        self._width, self._height = px(34), px(20)
        super().__init__(
            parent, anim, background, height=px(32), cursor="hand2", takefocus=1,
            width=self._width + px(10) + self._font.measure(text)
        )
        self.on = on
        self.command = command
        self._t = 1.0 if on else 0.0
        self._y = (px(32) - self._height) // 2
        self._track = RoundedRect(self, self._height // 2, Theme.TRACK, background)
        self._knob = RoundedRect(self, self._height, Theme.TEXT, Theme.TRACK)
        self._text = self.create_text(self._width + px(10), px(16), text=text, anchor="w", font=self._font)
        self._draw()
        self.bind("<Button-1>", self._toggle)
        self.bind("<space>", self._toggle)
        self.bind("<FocusIn>", lambda _e: self._track.recolor(border=Theme.TEXT))
        self.bind("<FocusOut>", lambda _e: self._track.recolor(border=None))

    def _toggle(self, _e):
        self.set_on(not self.on)
        self.command(self.on)

    def set_on(self, on):
        """Move the switch without calling the command."""
        self.on = on
        initial, target = self._t, 1.0 if self.on else 0.0

        def step(t):
            self._t = initial + (target - initial) * t
            self._draw()

        self.animate("status", 240, step)

    def _draw(self):
        color = blend(Theme.TRACK, "#2FA876", self._t)
        self._track.recolor(color)
        self._track.place_at(0, self._y, self._width, self._height)
        m = px(3)
        d = self._height - 2 * m
        self._knob.recolor(blend(Theme.TEXT_2, "#FFFFFF", self._t), color)
        self._knob.place_at(m + (self._width - 2 * m - d) * self._t, self._y + m, d, d)
        self.itemconfigure(self._text, fill=blend(Theme.TEXT_3, Theme.TEXT, self._t))


class TextField(BaseCanvas):
    """Rounded text box with a border that lights up when active."""

    def __init__(self, parent, anim, variable, width=100, background=Theme.CARD, align="center", bold=True):
        super().__init__(parent, anim, background, width=px(width), height=px(36))
        self._rect = RoundedRect(self, px(9), Theme.CONTROL, background, Theme.BORDER)
        self._rect.place_at(0, 0, px(width), px(36))
        self.entry = tk.Entry(
            self, textvariable=variable, font=font(14, bold), justify=align, relief="flat", bd=0,
            highlightthickness=0, bg=Theme.CONTROL, fg=Theme.TEXT, insertbackground=Theme.GOLD,
            selectbackground="#4A5878", selectforeground=Theme.TEXT
        )
        self.create_window(px(width) // 2, px(18), window=self.entry, width=px(width - 16), height=px(24))
        self._t = 0.0
        self.entry.bind("<FocusIn>", lambda _e: self._animate_focus(1.0))
        self.entry.bind("<FocusOut>", lambda _e: self._animate_focus(0.0))

    def _animate_focus(self, target):
        initial = self._t

        def step(t):
            self._t = initial + (target - initial) * t
            self._rect.recolor(border=blend(Theme.BORDER, Theme.GOLD, self._t))

        self.animate("focus", 160, step)

    def select(self):
        self.entry.focus_set()
        self.entry.select_range(0, tk.END)


def format_number(number):
    """Thousands separator of the active language: 45.000 in Italian, 45,000 in English."""
    text = f"{int(round(number)):,}"
    return text if i18n.language() == "en" else text.replace(",", ".")


class StatTile(Card):
    """Resource with an icon and a number that rolls to the new value."""

    def __init__(self, parent, anim, icon_kind, title, color):
        super().__init__(parent, anim, height=px(72), width=px(120))
        side = px(36)
        self._icon_ref = icon(icon_kind, side, Theme.CARD)
        self._icon = self.create_image(0, 0, image=self._icon_ref, anchor="w")
        self._number = self.create_text(0, 0, text="0", anchor="w", font=font(21, True), fill=color)
        self._title = self.create_text(0, 0, text=title, anchor="w", font=font(12), fill=Theme.TEXT_2)
        self._value = 0

    def layout(self, _w, h):
        self.coords(self._icon, px(13), h // 2)
        self.coords(self._number, px(60), h // 2 - px(9))
        self.coords(self._title, px(60), h // 2 + px(14))

    def set_value(self, value):
        initial = self._value

        def step(t):
            self._value = initial + (value - initial) * t
            self.itemconfigure(self._number, text=format_number(self._value))

        self.animate("number", 650, step, ease=ease_out_quint)
