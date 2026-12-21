"""Antialiased drawing: Tkinter does not smooth the edges of shapes, so corners, flags and rings are
computed in Python and passed to Tk as small images.
"""
import math
import tkinter as tk
from functools import lru_cache

from ui.theme import Theme, _rgb, px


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
