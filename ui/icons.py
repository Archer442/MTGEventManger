"""Icons: PNG files from the icons folder, or drawn if a file is missing."""
import math
import os
import struct
import zlib
from functools import lru_cache

import paths
from ui.drawing import _circle, _pairs, _ppm_image, _rasterize
from ui.theme import _rgb


ICONS_DIR = os.path.join(paths.APP_DIR, "icons")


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
