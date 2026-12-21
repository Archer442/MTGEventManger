"""Animated UI components for Tkinter, with no external dependencies.

Tkinter does not smooth the edges of shapes: here corners, icons and rings are computed
with antialiasing in Python and passed to Tk as small images.
"""
import ctypes
import math
import os
import queue
import struct
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import zlib
from functools import lru_cache

import i18n


# =============================================================================
# THEME
# =============================================================================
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


# =============================================================================
# COLORS
# =============================================================================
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


# =============================================================================
# ANIMATIONS
# =============================================================================
def linear(t):
    return t


def ease_out_cubic(t):
    return 1 - (1 - t) ** 3


def ease_out_quint(t):
    return 1 - (1 - t) ** 5


def _windows_animations_enabled():
    """Respect the 'Animation effects' accessibility setting of Windows."""
    try:
        enabled = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
        return bool(enabled.value)
    except Exception:
        return True


class Animator:
    """A single ~60 fps loop for all the animations; it uses nothing when idle."""

    def __init__(self, root):
        self.root = root
        self.reduced = not _windows_animations_enabled()
        self._active = {}
        self._queued = False

    def start(self, key, duration, step, ease=ease_out_cubic, on_end=None, delay=0):
        """Animate step(0..1) for `duration` ms. A new animation with the same key replaces the old one."""
        if self.reduced:
            step(1.0)
            if on_end:
                on_end()
            return
        start = time.perf_counter() + delay / 1000
        self._active[key] = (start, max(0.001, duration / 1000), step, ease, on_end)
        if not self._queued:
            self._queued = True
            self.root.after(1, self._tick)

    def stop(self, key):
        self._active.pop(key, None)

    def _tick(self):
        self._queued = False
        tick_start = time.perf_counter()
        for key, anim in list(self._active.items()):
            if self._active.get(key) is not anim:
                continue
            start, duration, step, ease, on_end = anim
            t = (time.perf_counter() - start) / duration
            if t < 0:
                continue
            try:
                step(ease(min(1.0, t)))
            except tk.TclError:
                # The widget was closed while it was being animated
                if self._active.get(key) is anim:
                    del self._active[key]
                continue
            if t >= 1 and self._active.get(key) is anim:
                del self._active[key]
                if on_end:
                    on_end()
        if self._active and not self._queued:
            self._queued = True
            spent = (time.perf_counter() - tick_start) * 1000
            self.root.after(max(1, int(15 - spent)), self._tick)


def run_in_background(widget, work, on_done, daemon=True):
    """Run work() in a thread and deliver (result, error) in the UI thread."""
    outbox = queue.Queue()

    def body():
        try:
            outbox.put((work(), None))
        except Exception as e:
            outbox.put((None, e))

    def poll():
        try:
            result, error = outbox.get_nowait()
        except queue.Empty:
            widget.after(25, poll)
            return
        on_done(result, error)

    threading.Thread(target=body, daemon=daemon).start()
    widget.after(25, poll)


def bind_wheel(widget, scroll):
    """Call scroll(notches), positive downwards. On Linux the wheel arrives as mouse buttons 4 and 5."""
    widget.bind("<MouseWheel>", lambda e: scroll(-e.delta / 120))
    if widget.tk.call("tk", "windowingsystem") == "x11":
        widget.bind("<Button-4>", lambda _e: scroll(-1))
        widget.bind("<Button-5>", lambda _e: scroll(1))


# =============================================================================
# ANTIALIASED DRAWING
# =============================================================================
def _ppm_image(w, h, data):
    return tk.PhotoImage(data=b"P6 %d %d 255\n" % (w, h) + bytes(data), format="ppm")


@lru_cache(maxsize=256)
def _corner_coverage(r):
    """For each pixel of the top left corner: (outer coverage, coverage inside the border)."""
    cells = []
    thickness = max(1, px(1))
    for y in range(r):
        for x in range(r):
            d = math.hypot(r - x - 0.5, r - y - 0.5)
            cells.append((max(0.0, min(1.0, r - d + 0.5)), max(0.0, min(1.0, r - thickness - d + 0.5))))
    return cells


@lru_cache(maxsize=3000)
def _corner_images(r, fill, border, background):
    """The four corner images: top left, top right, bottom left, bottom right."""
    f, b, s = _rgb(fill), _rgb(border or fill), _rgb(background)
    pixel = []
    for outer, inner in _corner_coverage(r):
        pixel.append(bytes(
            int(s[i] + ((b[i] + (f[i] - b[i]) * inner) - s[i]) * outer + 0.5) for i in range(3)
        ))
    rows = [pixel[y * r:(y + 1) * r] for y in range(r)]
    mirrored = [row[::-1] for row in rows]
    return tuple(
        _ppm_image(r, r, b"".join(b"".join(row) for row in block))
        for block in (rows, mirrored, rows[::-1], mirrored[::-1])
    )


class RoundedRect:
    """Rounded rectangle on a canvas: moving, resizing or recoloring it is very cheap."""

    def __init__(self, canvas, radius, color, background, border=None, tag=()):
        self.canvas = canvas
        self.radius = radius
        self.color, self.background, self.border = color, background, border
        self._r = None
        self._style = None
        self._visible = True
        self.body = [canvas.create_rectangle(0, 0, 0, 0, outline="", fill=color, tags=tag) for _ in range(3)]
        self.edges = [canvas.create_rectangle(0, 0, 0, 0, outline="", tags=tag) for _ in range(4)]
        self.corners = [canvas.create_image(0, 0, anchor="nw", tags=tag) for _ in range(4)]
        self.all_items = self.body + self.edges + self.corners

    def place_at(self, x, y, w, h):
        x, y, w, h = int(x), int(y), max(2, int(w)), max(2, int(h))
        r = max(1, min(self.radius, w // 2, h // 2))
        x2, y2, s = x + w, y + h, max(1, px(1))
        c = self.canvas.coords
        c(self.body[0], x + r, y, x2 - r, y2)
        c(self.body[1], x, y + r, x + r, y2 - r)
        c(self.body[2], x2 - r, y + r, x2, y2 - r)
        c(self.edges[0], x + r, y, x2 - r, y + s)
        c(self.edges[1], x + r, y2 - s, x2 - r, y2)
        c(self.edges[2], x, y + r, x + s, y2 - r)
        c(self.edges[3], x2 - s, y + r, x2, y2 - r)
        for item, (ax, ay) in zip(self.corners, ((x, y), (x2 - r, y), (x, y2 - r), (x2 - r, y2 - r))):
            c(item, ax, ay)
        if r != self._r:
            self._r = r
            self._apply()

    def recolor(self, color=None, background=None, border=False):
        self.color = color or self.color
        self.background = background or self.background
        if border is not False:
            self.border = border
        self._apply()

    def _apply(self):
        style = (self._r, self.color, self.border, self.background)
        if self._r is None or style == self._style:
            return
        self._style = style
        cfg = self.canvas.itemconfigure
        for item in self.body:
            cfg(item, fill=self.color)
        for item in self.edges:
            cfg(item, fill=self.border or self.color)
        self._images = _corner_images(*style)  # reference: without it, Tk deletes the images
        for item, img in zip(self.corners, self._images):
            cfg(item, image=img)

    def show(self, visible):
        if visible != self._visible:
            self._visible = visible
            for item in self.all_items:
                self.canvas.itemconfigure(item, state="normal" if visible else "hidden")


def _rasterize(w, h, background, shapes):
    """Fill polygons [(points, color)] with scanline antialiasing."""
    sub = 4
    pixel = [list(_rgb(background)) for _ in range(w * h)]
    for points, color in shapes:
        col = _rgb(color)
        edges = list(zip(points, points[1:] + points[:1]))
        y_min = max(0, int(min(p[1] for p in points)))
        y_max = min(h, int(max(p[1] for p in points)) + 1)
        for row in range(y_min, y_max):
            coverage = [0.0] * w
            for k in range(sub):
                y = row + (k + 0.5) / sub
                crossings = sorted(
                    x1 + (y - y1) * (x2 - x1) / (y2 - y1)
                    for (x1, y1), (x2, y2) in edges if (y1 <= y) != (y2 <= y)
                )
                for a, b in zip(crossings[::2], crossings[1::2]):
                    a, b = max(0.0, a), min(float(w), b)
                    for x in range(int(a), min(w, int(b) + 1)):
                        coverage[x] += max(0.0, min(b, x + 1) - max(a, x)) / sub
            for x, c in enumerate(coverage):
                if c > 0:
                    p = pixel[row * w + x]
                    for i in range(3):
                        p[i] += (col[i] - p[i]) * min(1.0, c)
    return _ppm_image(w, h, bytes(int(v + 0.5) for p in pixel for v in p))


def _circle(cx, cy, r, n=40):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _pairs(*values):
    return list(zip(values[::2], values[1::2]))


def _icon_shapes(kind):
    """MTG Arena style icons on a 26x26 grid."""
    if kind == "gold":
        return [
            (_circle(13, 13, 12), "#A8620F"),
            (_circle(13, 13, 11), "#FFC94D"),
            (_circle(13, 13, 8.6), "#C27A14"),
            (_circle(13, 13, 7.8), "#F7B733"),
            (_pairs(13, 6.5, 15, 11, 19.5, 13, 15, 15, 13, 19.5, 11, 15, 6.5, 13, 11, 11), "#7A3E0A"),
            (_pairs(13, 9.5, 14, 12, 16.5, 13, 14, 14, 13, 16.5, 12, 14, 9.5, 13, 12, 12), "#FFE9AE"),
        ]
    if kind == "gems":
        return [
            (_pairs(13, 1, 22, 7, 22, 18, 13, 25, 4, 18, 4, 7), "#0A6FB0"),
            (_pairs(13, 1, 4, 7, 9, 10, 13, 6), "#C4ECFF"),
            (_pairs(13, 1, 22, 7, 17, 10, 13, 6), "#5CC8F5"),
            (_pairs(4, 7, 9, 10, 9, 16, 4, 18), "#8AD9FA"),
            (_pairs(22, 7, 17, 10, 17, 16, 22, 18), "#0B659F"),
            (_pairs(4, 18, 9, 16, 13, 19, 17, 16, 22, 18, 13, 25), "#07517F"),
            (_pairs(13, 6, 17, 10, 17, 16, 13, 19, 9, 16, 9, 10), "#3DB8F0"),
        ]
    if kind == "entries":
        return [
            (_pairs(1, 6, 25, 6, 25, 11, 23, 13, 25, 15, 25, 20, 1, 20, 1, 15, 3, 13, 1, 11), "#4FD69C"),
            (_pairs(2.4, 7.4, 23.6, 7.4, 23.6, 10.5, 21.2, 13, 23.6, 15.5, 23.6, 18.6,
                     2.4, 18.6, 2.4, 15.5, 4.8, 13, 2.4, 10.5), "#0F4B39"),
            (_pairs(13, 8.5, 17, 11, 17, 15, 13, 17.5, 9, 15, 9, 11), "#5CC8F5"),
        ]
    if kind == "packs":
        return [
            (_pairs(5, 1.5, 21, 1.5, 21, 24.5, 5, 24.5), "#8A5BE0"),
            (_pairs(6.2, 6, 19.8, 6, 19.8, 20, 6.2, 20), "#5B2FA8"),
            (_pairs(5, 1.5, 21, 1.5, 21, 5.5, 5, 5.5), "#F0B95B"),
            (_pairs(5, 20.5, 21, 20.5, 21, 24.5, 5, 24.5), "#F0B95B"),
            (_pairs(13, 8.5, 17.5, 13, 13, 17.5, 8.5, 13), "#FFE0A0"),
        ]
    if kind in ("wc_rare", "wc_mythic"):
        # Wildcard: a card with the border in the rarity color and the rarity gem in the middle
        light, dark, gem = (
            ("#F2C75C", "#8A6414", "#FFE7A3") if kind == "wc_rare" else ("#FF8A4C", "#9A3412", "#FFD0B0"))
        card = _pairs(7, 1.5, 19, 1.5, 21.5, 4, 21.5, 22, 19, 24.5, 7, 24.5, 4.5, 22, 4.5, 4)
        inner = _pairs(7.8, 3.6, 18.2, 3.6, 19.6, 5, 19.6, 21, 18.2, 22.4, 7.8, 22.4, 6.4, 21, 6.4, 5)
        return [
            (card, light),
            (inner, "#1A1F2E"),
            (_pairs(13, 6.5, 18, 13, 13, 19.5, 8, 13), dark),
            (_pairs(13, 7.8, 16.8, 13, 13, 18.2, 9.2, 13), light),
            (_pairs(13, 9.6, 15.2, 13, 13, 13, 10.8, 13), gem),
        ]
    if kind in ("folder", "folder_hover"):
        color = "#C3CAD9" if kind == "folder" else "#FFFFFF"
        return [
            (_pairs(3, 6, 10, 6, 12, 8.5, 23, 8.5, 23, 21, 3, 21), color),
            (_pairs(4.6, 11.5, 21.4, 11.5, 21.4, 19.4, 4.6, 19.4), "#2A3347" if kind == "folder" else "#3A4560"),
        ]
    star = []
    for i in range(10):
        a, r = -math.pi / 2 + i * math.pi / 5, 7 if i % 2 == 0 else 3
        star.append((13 + r * math.cos(a), 13 + r * math.sin(a)))
    return [(_circle(13, 13, 12), "#FF9D5C"), (_circle(13, 13, 10.6), "#C9541A"), (star, "#FFF0A8")]


# With PyInstaller the added files are in sys._MEIPASS
ICONS_DIR = os.path.join(
    getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "icons"
)


def _read_png(path):
    """Decode a non-interlaced 8-bit RGB/RGBA PNG: (w, h, rows of RGBA pixels)."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, compressed, w, h, channels = 8, b"", 0, 0, 0
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        block = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            w, h, bit, color, _, _, interlaced = struct.unpack(">IIBBBBB", block)
            if bit != 8 or color not in (2, 6) or interlaced or w * h > 1_000_000:
                raise ValueError("unsupported PNG format")
            channels = 4 if color == 6 else 3
        elif kind == b"IDAT":
            compressed += block
    raw = zlib.decompress(compressed)
    step = w * channels
    above, rows = bytearray(step), []
    for y in range(h):
        start = y * (step + 1)
        row_filter, row = raw[start], bytearray(raw[start + 1:start + 1 + step])
        if row_filter:
            for i in range(step):
                a = row[i - channels] if i >= channels else 0
                b = above[i]
                if row_filter == 1:
                    predicted = a
                elif row_filter == 2:
                    predicted = b
                elif row_filter == 3:
                    predicted = (a + b) // 2
                else:
                    c = above[i - channels] if i >= channels else 0
                    pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                    predicted = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                row[i] = (row[i] + predicted) & 255
        above = row
        rows.append([
            (row[i], row[i + 1], row[i + 2], row[i + 3] if channels == 4 else 255) for i in range(0, step, channels)
        ])
    return w, h, rows


def _weights(source, target):
    """For each target pixel: the source pixels it covers and how much they weigh."""
    k = source / target
    weights = []
    for i in range(target):
        a, b = i * k, (i + 1) * k
        weights.append([(j, min(b, j + 1) - max(a, j)) for j in range(int(a), min(source, math.ceil(b)))])
    return weights


def _icon_from_file(kind, side, background):
    """Load icons/<kind>.png, fit it to the box and blend it with the background."""
    w, h, rows = _read_png(os.path.join(ICONS_DIR, kind + ".png"))
    k = side / max(w, h)
    nw, nh = max(1, round(w * k)), max(1, round(h * k))
    px_x, px_y = _weights(w, nw), _weights(h, nh)
    s = _rgb(background)
    data = bytearray(bytes(s) * (side * side))
    ox, oy = (side - nw) // 2, (side - nh) // 2
    for y, vy in enumerate(px_y):
        for x, vx in enumerate(px_x):
            red = green = blue = alpha = area = 0.0
            for j, pj in vy:
                row = rows[j]
                for i, pi in vx:
                    r, g, b, a = row[i]
                    weight = pi * pj
                    area += weight
                    weight *= a / 255
                    alpha += weight
                    red += r * weight
                    green += g * weight
                    blue += b * weight
            rest = 1 - alpha / area
            pos = 3 * ((y + oy) * side + x + ox)
            for c, v in enumerate((red, green, blue)):
                data[pos + c] = max(0, min(255, int(v / area + s[c] * rest + 0.5)))
    return _ppm_image(side, side, data)


@lru_cache(maxsize=64)
def icon(kind, side, background):
    """Use the PNG in the icons folder; if it is missing or unreadable, the drawn icon."""
    try:
        return _icon_from_file(kind, side, background)
    except (OSError, ValueError, IndexError, struct.error, zlib.error):
        pass
    k = side / 26
    return _rasterize(side, side, background, [
        ([(x * k, y * k) for x, y in points], color) for points, color in _icon_shapes(kind)
    ])


def _band(x1, y1, x2, y2, near, far):
    """Strip along the segment (x1,y1)-(x2,y2), between the distances `near` and `far` from the center line."""
    length = math.hypot(x2 - x1, y2 - y1)
    nx, ny = -(y2 - y1) / length, (x2 - x1) / length
    return [(x1 + nx * near, y1 + ny * near), (x2 + nx * near, y2 + ny * near),
            (x2 + nx * far, y2 + ny * far), (x1 + nx * far, y1 + ny * far)]


@lru_cache(maxsize=16)
def flag(code, w, h):
    """Antialiased flag: 'it' is the tricolor, otherwise the Union Jack (official proportions on height 30)."""
    if code == "it":
        third = round(w / 3)
        return _rasterize(w, h, "#F4F5F0", [
            (_pairs(0, 0, third, 0, third, h, 0, h), "#009246"),
            (_pairs(w - third, 0, w, 0, w, h, w - third, h), "#CE2B37"),
        ])

    def crisp(width, total):
        """When small, the cross must be pixel-aligned: whole width with the same parity as the side."""
        if h >= 60:
            return width
        n = max(2, round(width))
        if (total - n) % 2:
            n += 1 if n < width or n == 2 else -1
        return n

    u = h / 30  # unit of the official construction (flag 30 high)
    cx, cy = w / 2, h / 2
    red, white = "#C8102E", "#FFFFFF"
    shapes = [(_pairs(0, 0, w, 0, w, h, 0, h), "#012169")]
    # White diagonals (6 wide)
    shapes += [(_band(0, 0, w, h, -3 * u, 3 * u), white), (_band(0, h, w, 0, -3 * u, 3 * u), white)]
    # Red diagonals (2 wide), offset like a pinwheel: in each quarter they lie on the given side
    for (ax, ay), (lx, ly) in (((0, 0), (0, cy)), ((w, 0), (cx, 0)), ((w, h), (w, cy)), ((0, h), (cx, h))):
        nx, ny = -(ay - cy), (ax - cx)
        direction = 1 if (lx - cx) * nx + (ly - cy) * ny > 0 else -1
        shapes.append((_band(cx, cy, ax, ay, 0, direction * 2 * u), red))
    # St George's cross (red, 6 wide) with a white border (10 wide)
    border = 2 * u if h >= 60 else max(1, round(2 * u))
    red_v, red_h = crisp(6 * u, w), crisp(6 * u, h)
    for extra, color in ((border, white), (0, red)):
        mv, mh = red_v / 2 + extra, red_h / 2 + extra
        shapes.append((_pairs(cx - mv, 0, cx + mv, 0, cx + mv, h, cx - mv, h), color))
        shapes.append((_pairs(0, cy - mh, w, cy - mh, w, cy + mh, 0, cy + mh), color))
    return _rasterize(w, h, "#012169", shapes)


class Ring:
    """Circular gauge with rounded ends."""

    def __init__(self, canvas, diameter, thickness, background):
        self.canvas = canvas
        self.d = diameter
        self.half = thickness / 2
        self.rc = diameter / 2 - self.half - 0.5
        self._points = []
        base = bytearray()
        s, p = _rgb(background), _rgb(Theme.TRACK)
        for y in range(diameter):
            for x in range(diameter):
                dx, dy = x + 0.5 - diameter / 2, y + 0.5 - diameter / 2
                cop = max(0.0, min(1.0, self.half - abs(math.hypot(dx, dy) - self.rc) + 0.5))
                base.extend(int(s[i] + (p[i] - s[i]) * cop + 0.5) for i in range(3))
                if cop > 0:
                    self._points.append((3 * (y * diameter + x), cop, math.atan2(dx, -dy) % (2 * math.pi), dx, dy))
        self._base = bytes(base)
        self._header = b"P6 %d %d 255\n" % (diameter, diameter)
        self._img = tk.PhotoImage(data=self._header + self._base, format="ppm")
        self.item = canvas.create_image(0, 0, image=self._img, anchor="nw")

    def draw(self, fraction, color):
        data = bytearray(self._base)
        if fraction > 0:
            end = min(1.0, fraction) * 2 * math.pi
            col = _rgb(color)
            solid = bytes(col)
            fx, fy = self.rc * math.sin(end), -self.rc * math.cos(end)
            limit = self.half + 0.5
            for pos, cop, ang, dx, dy in self._points:
                if ang > end:
                    dist = min(math.hypot(dx, dy + self.rc), math.hypot(dx - fx, dy - fy))
                    if dist >= limit:
                        continue
                    cop = min(cop, limit - dist)
                if cop >= 0.99:
                    data[pos:pos + 3] = solid
                else:
                    for i in range(3):
                        v = data[pos + i]
                        data[pos + i] = int(v + (col[i] - v) * cop)
        self._img.configure(data=self._header + bytes(data), format="ppm")


# =============================================================================
# CONTROLS
# =============================================================================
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
        self.on = not self.on
        initial, target = self._t, 1.0 if self.on else 0.0

        def step(t):
            self._t = initial + (target - initial) * t
            self._draw()

        self.animate("status", 240, step)
        self.command(self.on)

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


# =============================================================================
# TABLE
# =============================================================================
class Table(BaseCanvas):
    """Table with pixel scrolling. It only draws the visible rows, so it handles thousands of runs.

    Each row is a dictionary: {"cells": [(text, color), ...]}.
    The column of kind "score" uses bold.
    The column of kind "help" shows a small "?" next to the text, which calls on_help(index).
"""

    def __init__(self, parent, anim, columns, empty, on_change=None, on_double=None, on_delete=None, on_help=None):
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

        self.row_h = px(40)
        self.header = px(34)
        self._y = self._target_y = 0.0
        self._last_time = 0.0
        self._slots = []
        self._col_x = []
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

    def _scroll_to(self, y, immediate=False):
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

    def _on_leave(self, _e):
        self._mouse = None
        self._set_hover(None)
        self._set_hovered_help(None)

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
        self.configure(cursor="hand2" if i is not None else "")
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
        if self._row_at(e.x, e.y) is not None:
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
        x = m
        for (_t, weight, side_anchor, _kind), item in zip(self.columns, self._titles):
            col_width = usable * weight / total
            xc = int(x if side_anchor == "w" else x + col_width)
            self._col_x.append(xc)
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
        return slot

    def _slot_items(self, slot):
        return slot["texts"] + list(slot.get("help", ()))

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
            slot["y"] = y
        if is_new or slot["fade"] != fade:
            for (text, color), item in zip(row["cells"], slot["texts"]):
                self.itemconfigure(item, text=text, fill=blend(Theme.CARD, color, fade), state="normal")
            slot["fade"], slot["idx"], slot["shown"] = fade, i, True
            if "help" in slot:
                for item in slot["help"]:
                    self.itemconfigure(item, state="normal")
                self._recolor_help(slot)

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


# =============================================================================
# NOTICES AND WINDOWS
# =============================================================================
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

    def show(self, text, color=Theme.GREEN):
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
        self._timer = self.after(3000, lambda: self._move(px(60), 260))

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


class Dropdown(BaseCanvas):
    """Custom dropdown menu with rounded corners and a popup that matches Theme."""

    _popup_align_right = False  # True = the popup is aligned to the right side of the button

    def __init__(self, parent, anim, options, value, command=None, background=Theme.BACKGROUND,
                 width=180, height=36, size=13):
        self._width = self._popup_width = px(width)
        self._height = px(height)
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
            px(14), self._height // 2, text=self._label_for(value),
            anchor="w", font=font(size, True), fill=Theme.TEXT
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
        self.itemconfigure(self._text, text=self._label_for(self.value))

    def _draw_item(self, canvas, value, text, y, selected):
        canvas.create_text(px(8), y, text=text, anchor="w", font=font(13, selected),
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
