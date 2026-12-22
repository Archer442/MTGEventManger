"""Short explanation shown when the pointer rests on a control."""
import tkinter as tk

from ui.drawing import RoundedRect
from ui.theme import Theme, font, px


class Tooltip:
    """Text next to a widget. It appears after a short pause and never takes the focus."""

    DELAY = 350

    def __init__(self, widget):
        self._widget = widget
        self._timer = None
        self._window = None
        widget.bind("<Destroy>", lambda e: self.hide() if e.widget is widget else None, add="+")

    def schedule(self, text, x, y):
        """Show the text centered below the point (x, y) of the widget, after the pause."""
        self.hide()
        self._timer = self._widget.after(self.DELAY, lambda: self._show(text, x, y))

    def hide(self):
        if self._timer is not None:
            self._widget.after_cancel(self._timer)
            self._timer = None
        if self._window is not None:
            self._window.destroy()
            self._window = None

    def _show(self, text, x, y):
        self._timer = None
        window = self._window = tk.Toplevel(self._widget)
        window.withdraw()
        window.overrideredirect(True)
        canvas = tk.Canvas(window, bg=Theme.CARD, highlightthickness=0, bd=0)
        canvas.pack()
        background = RoundedRect(canvas, px(6), "#2A3550", Theme.CARD, "#3B4867")
        item = canvas.create_text(px(12), px(8), text=text, anchor="nw", font=font(12), fill=Theme.TEXT)
        x0, y0, x1, y1 = canvas.bbox(item)
        w, h = x1 - x0 + px(24), y1 - y0 + px(16)
        canvas.configure(width=w, height=h)
        background.place_at(0, 0, w, h)
        # Whole text inside the window of the app
        root = self._widget.winfo_toplevel()
        left, right = root.winfo_rootx() + px(6), root.winfo_rootx() + root.winfo_width() - w - px(6)
        window.geometry(f"{w}x{h}+{max(left, min(right, self._widget.winfo_rootx() + x - w // 2))}+{self._widget.winfo_rooty() + y}")
        window.attributes("-topmost", True)
        window.deiconify()


def add_tooltip(widget, text):
    """Explain a whole widget, for example a button with only a symbol.
    text can be a function, for the explanations that change."""
    tooltip = Tooltip(widget)
    widget.bind("<Enter>", lambda _e: tooltip.schedule(
        text() if callable(text) else text, widget.winfo_width() // 2, widget.winfo_height() + px(6)), add="+")
    for event in ("<Leave>", "<ButtonPress>"):
        widget.bind(event, lambda _e: tooltip.hide(), add="+")
