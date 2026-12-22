"""Colors, fonts and sizes."""
import ctypes
import tkinter.font as tkfont
from functools import lru_cache


class Theme:
    BACKGROUND = "#0C0F16"
    CARD = "#141924"
    CONTROL = "#1D2433"
    CONTROL_HOVER = "#29334A"
    BORDER = "#212938"
    TRACK = "#232C3D"

    TEXT = "#EDF0F7"
    TEXT_2 = "#9CA7BC"
    TEXT_3 = "#76839C"
    INK = "#1A1305"

    GOLD = "#F0B95B"
    GEM = "#5CC8F5"
    PACK = "#B58CFF"
    PIP = "#FF9D5C"
    GREEN = "#4FD69C"
    RED = "#FF7A7A"
    # Run balance: orange for "halfway", bright golden yellow for the maximum
    ORANGE = "#FA9A4A"
    TROPHY = "#FFD84A"


_scale = 1.0
_families = {"text": "Segoe UI", "bold": "Segoe UI Semibold", "bold_style": "normal"}


def enable_dpi():
    """Stop Windows from enlarging and blurring the window. Call it before tk.Tk()."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def initialize(root):
    global _scale
    _scale = max(1.0, root.winfo_fpixels("1i") / 96)
    available = set(tkfont.families(root))
    if "Segoe UI" not in available:  # Linux: a single font, in bold where needed
        default = tkfont.nametofont("TkDefaultFont", root).actual("family")
        family = next((f for f in ("Inter", "Noto Sans", "Ubuntu", "Cantarell", "DejaVu Sans") if f in available),
                        default)
        _families.update(text=family, bold=family, bold_style="bold")
        return
    for role, candidates in {
        "text": ("Segoe UI Variable Text", "Segoe UI"),
        "bold": ("Segoe UI Variable Text Semibold", "Segoe UI Variable Text Semibol", "Segoe UI Semibold"),
    }.items():
        _families[role] = next((f for f in candidates if f in available), "Segoe UI")


def px(value):
    """Convert a logical size to real pixels according to the Windows zoom."""
    return int(round(value * _scale))


def font(size, bold=False):
    if bold:
        return _families["bold"], -px(size), _families["bold_style"]
    return _families["text"], -px(size)


@lru_cache(maxsize=32)
def _measuring_font(font_spec):
    return tkfont.Font(font=font_spec)


@lru_cache(maxsize=4096)
def fit_text(text, width, font_spec):
    """The text if it fits in `width` pixels, otherwise its beginning followed by "…"."""
    measure = _measuring_font(font_spec).measure
    if measure(text) <= width:
        return text
    fits, too_long = 0, len(text)
    while too_long - fits > 1:
        middle = (fits + too_long) // 2
        if measure(text[:middle].rstrip() + "…") <= width:
            fits = middle
        else:
            too_long = middle
    return text[:fits].rstrip() + "…"


@lru_cache(maxsize=4096)
def _rgb(color):
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def blend(a, b, t):
    """Fade from a to b. The steps are discrete so that cached images are reused."""
    t = round(max(0.0, min(1.0, t)) * 16) / 16
    if t == 0:
        return a
    if t == 1:
        return b
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(_rgb(a), _rgb(b)))
