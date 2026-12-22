"""Notices and secondary windows."""
import ctypes
import tkinter as tk

from ui.animation import ease_out_quint
from ui.controls import BaseCanvas
from ui.drawing import RoundedRect
from ui.theme import Theme, _rgb, font, px


class Toast(BaseCanvas):
    """Message that rises from the bottom of the panel and disappears by itself."""

    def __init__(self, parent, anim):
        super().__init__(parent, anim, Theme.CARD, height=px(42))
        self._rect = RoundedRect(self, px(12), "#2A3550", Theme.CARD, "#3B4867")
        self._dot = RoundedRect(self, px(4), Theme.GREEN, "#2A3550")
        self._text = self.create_text(px(34), px(21), anchor="w", font=font(13, True), fill=Theme.TEXT)
        self._timer = None
        self._pos = px(60)
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, e):
        if e.widget is self and self._timer:
            self.after_cancel(self._timer)
            self._timer = None

    def show(self, text, color=Theme.GREEN, duration=3000):
        self.itemconfigure(self._text, text=text)
        x1, _y1, x2, _y2 = self.bbox(self._text)
        w = x2 - x1 + px(54)
        self.configure(width=w)
        self._rect.place_at(0, 0, w, px(42))
        self._dot.recolor(color)
        self._dot.place_at(px(16), px(17), px(8), px(8))
        tk.Misc.tkraise(self)
        self._move(-px(16), 340)
        if self._timer:
            self.after_cancel(self._timer)
        self._timer = self.after(duration, lambda: self._move(px(60), 260))

    def _move(self, target, duration):
        initial = self._pos

        def step(t):
            self._pos = initial + (target - initial) * t
            if self._pos >= px(50):
                self.place_forget()
            else:
                self.place(relx=0.5, rely=1.0, y=int(self._pos), anchor="s")

        self.animate("position", duration, step, ease=ease_out_quint)


def color_title_bar(window, color):
    """Color the Windows 10/11 title bar."""
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        r, g, b = _rgb(color)
        for attribute, value in ((20, 1), (35, (b << 16) | (g << 8) | r)):
            v = ctypes.c_int(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass


class Window(tk.Toplevel):
    """Secondary window centered on the main one, fading in when opened and out when closed."""

    def __init__(self, parent, anim, title, modal=True, background=Theme.BACKGROUND):
        super().__init__(parent, bg=background)
        self.withdraw()
        self.title(title)
        self.anim = anim
        self.parent_window = parent
        self.modal = modal
        self.closing = False
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.close())

        root_win = parent.winfo_toplevel()
        if hasattr(root_win, "_app_icon"):
            self.iconphoto(False, root_win._app_icon)
        if hasattr(root_win, "_ico_path"):
            try:
                self.iconbitmap(root_win._ico_path)
            except Exception:
                pass

    def open(self, focus=None, dimensions=None):
        self.update_idletasks()
        p = self.parent_window
        w, h = dimensions or (self.winfo_reqwidth(), self.winfo_reqheight())
        x = max(0, p.winfo_rootx() + (p.winfo_width() - w) // 2)
        y = max(0, p.winfo_rooty() + (p.winfo_height() - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y + px(14)}")
        self.transient(p)
        self.attributes("-alpha", 0.0)
        color_title_bar(self, self["bg"])
        self.deiconify()
        # While the window is hidden Windows may not have created the frame yet:
        # the coloring is repeated once it is visible, otherwise the bar sometimes stays white.
        color_title_bar(self, self["bg"])
        self.after_idle(lambda: self.winfo_exists() and color_title_bar(self, self["bg"]))
        if self.modal:
            self.wait_visibility()
            self.grab_set()
        (focus or self).focus_set()

        def step(t):
            self.attributes("-alpha", t)
            self.geometry(f"+{x}+{y + round(px(14) * (1 - t))}")

        self.anim.start((str(self), "window"), 220, step)

    def close(self):
        if self.closing:
            return
        self.closing = True
        if self.modal:
            self.grab_release()
            if isinstance(self.parent_window, Window) and self.parent_window.modal and self.parent_window.winfo_exists():
                self.parent_window.grab_set()
        self.anim.start(
            (str(self), "window"), 130,
            lambda t: self.attributes("-alpha", 1 - t), on_end=self.destroy
        )
