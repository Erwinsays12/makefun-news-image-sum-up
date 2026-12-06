#!/usr/bin/env python3
"""The World Today — a one-page newspaper front page for Monday 7 December 2026.

Writes /output/entry.png (1024x1024, PNG) using only the Python standard
library.  Text is rendered from vector glyph outlines shipped beside this
file in font_data.json (extracted once from the freely licensed DejaVu
fonts); illustrations are flat vector scenes drawn by the rasterizer below.
No network, no clock, no randomness: the same run always writes the same
bytes (modulo PNG encoder settings, which are fixed).

Run:  python3 main.py
"""

import json
import math
import os
import struct
import sys
import zlib

W, H = 1024, 1024
OUT = "/output/entry.png"

# ---------------------------------------------------------------- PNG writer

def _png_chunk(ctype, data):
    chunk = ctype + data
    return struct.pack(">I", len(data)) + chunk + struct.pack(
        ">I", zlib.crc32(chunk) & 0xFFFFFFFF)


def save_png(path, rgb, w, h):
    """Write 24-bit RGB bytes (row-major, w*h*3) as a PNG with filter 0."""
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    data = b"\x89PNG\r\n\x1a\n"
    data += _png_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    data += _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    data += _png_chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


# ---------------------------------------------------------------- Canvas

def rgb_to_tuple(c):
    return ((c >> 16) & 255, (c >> 8) & 255, c & 255)


class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.clip = None
        r, g, b = rgb_to_tuple(bg)
        self.buf = bytearray([r, g, b]) * (w * h)

    def set_clip(self, x0, y0, x1, y1):
        self.clip = (max(0, int(x0)), max(0, int(y0)),
                     min(self.w, int(x1)), min(self.h, int(y1)))

    def clear_clip(self):
        self.clip = None

    def px(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            r, g, b = rgb_to_tuple(c)
            i = (y * self.w + x) * 3
            self.buf[i] = r
            self.buf[i + 1] = g
            self.buf[i + 2] = b

    def blend_px(self, x, y, c, a):
        """Alpha-blend colour c over pixel (x, y); a in 0..1."""
        if a <= 0.0:
            return
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            r, g, b = rgb_to_tuple(c)
            self.buf[i] = int(r * a + self.buf[i] * (1 - a))
            self.buf[i + 1] = int(g * a + self.buf[i + 1] * (1 - a))
            self.buf[i + 2] = int(b * a + self.buf[i + 2] * (1 - a))

    def rect(self, x0, y0, x1, y1, c):
        x0 = max(0, int(x0))
        y0 = max(0, int(y0))
        x1 = min(self.w, int(x1))
        y1 = min(self.h, int(y1))
        if self.clip is not None:
            cx0, cy0, cx1, cy1 = self.clip
            x0, y0 = max(x0, cx0), max(y0, cy0)
            x1, y1 = min(x1, cx1), min(y1, cy1)
        if x1 <= x0 or y1 <= y0:
            return
        r, g, b = rgb_to_tuple(c)
        for y in range(y0, y1):
            i = (y * self.w + x0) * 3
            for x in range(x0, x1):
                self.buf[i] = r
                self.buf[i + 1] = g
                self.buf[i + 2] = b
                i += 3

    def hline(self, x0, x1, y, c, t=1):
        self.rect(x0, y, x1, y + t, c)

    def vline(self, x, y0, y1, c, t=1):
        self.rect(x, y0, x + t, y1, c)

    def disc(self, cx, cy, r, c):
        r = int(r)
        if r <= 0:
            return
        for y in range(cy - r, cy + r + 1):
            dy = y - cy
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            self.hline(cx - dx, cx + dx + 1, y, c)

    def ellipse(self, cx, cy, rx, ry, c):
        rx, ry = int(rx), int(ry)
        if rx <= 0 or ry <= 0:
            return
        for y in range(cy - ry, cy + ry + 1):
            dy = (y - cy) / ry
            dx = int(rx * math.sqrt(max(0.0, 1.0 - dy * dy)))
            self.hline(cx - dx, cx + dx + 1, y, c)

    def line(self, x0, y0, x1, y1, c, t=1):
        """Bresenham line with a square brush of thickness t."""
        x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        half = t // 2
        while True:
            self.rect(x0 - half, y0 - half, x0 - half + t, y0 - half + t, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def polyline(self, pts, c, t=1, closed=False):
        n = len(pts)
        if n < 2:
            return
        for i in range(n - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], c, t)
        if closed:
            self.line(pts[-1][0], pts[-1][1], pts[0][0], pts[0][1], c, t)

    def fill_polys(self, polys, c):
        """Scanline fill of several polygons together (even-odd rule), so a
        glyph's inner contour cuts a hole instead of filling it."""
        polys = [p for p in polys if len(p) >= 3]
        if not polys:
            return
        ys = [p[1] for poly in polys for p in poly]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(self.h - 1, int(math.ceil(max(ys))))
        if self.clip is not None:
            y0 = max(y0, self.clip[1])
            y1 = min(y1, self.clip[3] - 1)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for pts in polys:
                n = len(pts)
                for i in range(n):
                    x0, yy0 = pts[i]
                    x1, yy1 = pts[(i + 1) % n]
                    if (yy0 <= yc < yy1) or (yy1 <= yc < yy0):
                        if yy1 != yy0:
                            xs.append(x0 + (yc - yy0) * (x1 - x0) / (yy1 - yy0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                xa = max(0, int(math.ceil(xs[i])))
                xb = min(self.w, int(math.floor(xs[i + 1])))
                if self.clip is not None:
                    xa = max(xa, self.clip[0])
                    xb = min(xb, self.clip[2])
                if xb > xa:
                    self.hline(xa, xb, y, c)

    def fill_poly(self, pts, c):
        """Scanline fill of a polygon (even-odd rule), float coordinates."""
        self.fill_polys([pts], c)

    def circle_outline(self, cx, cy, r, c, t=1):
        steps = max(24, int(2 * math.pi * r / 3))
        pts = [(cx + r * math.cos(2 * math.pi * i / steps),
                cy + r * math.sin(2 * math.pi * i / steps))
               for i in range(steps)]
        self.polyline(pts, c, t, closed=True)


# ---------------------------------------------------------------- Fonts

class FontFace:
    def __init__(self, data):
        self.upm = data["upm"]
        self.glyphs = data["glyphs"]

    def glyph(self, ch):
        return self.glyphs.get(ch)

    def advance(self, ch, size):
        g = self.glyph(ch)
        if g is None:
            return size * 0.5
        return g["adv"] * size / self.upm

    def text_width(self, s, size):
        return sum(self.advance(ch, size) for ch in s)

    SS = 2  # supersampling factor for anti-aliased text

    def draw_glyph(self, cv, ch, x, baseline, size, color):
        """Draw one glyph; x is the left edge of its advance box, baseline is
        the text baseline in pixels. Returns the advance in pixels."""
        g = self.glyph(ch)
        if g is None:
            return size * 0.5
        if not g["contours"]:
            return g["adv"] * size / self.upm
        s = size / self.upm
        pts = [p for contour in g["contours"] for p in contour]
        minx = min(p[0] for p in pts)
        maxx = max(p[0] for p in pts)
        miny = min(p[1] for p in pts)
        maxy = max(p[1] for p in pts)
        qx = round(x * self.SS) / self.SS
        dw = int(math.ceil((maxx - minx) * s)) + 4
        dh = int(math.ceil((maxy - miny) * s)) + 4
        x0 = int(math.floor(qx + minx * s)) - 2
        y0 = int(math.floor(baseline - maxy * s)) - 2
        tmp = Canvas(dw * self.SS, dh * self.SS, 0x000000)
        polys = [[(((px * s + qx - x0) * self.SS),
                   ((baseline - py * s - y0) * self.SS))
                  for (px, py) in contour]
                 for contour in g["contours"]]
        tmp.fill_polys(polys, 0xFFFFFF)
        for dy in range(dh):
            for dx in range(dw):
                cov = 0
                for sy in range(self.SS):
                    row = (dy * self.SS + sy) * tmp.w * 3 + dx * self.SS * 3
                    for sx in range(self.SS):
                        cov += tmp.buf[row + sx * 3]
                a = cov / (255.0 * self.SS * self.SS)
                if a > 0:
                    cv.blend_px(x0 + dx, y0 + dy, color, a)
        return g["adv"] * s


class FontSet:
    def __init__(self, path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.faces = {name: FontFace(fd) for name, fd in data["faces"].items()}

    def face(self, name):
        return self.faces[name]

    def wrap(self, face_name, text, size, max_w):
        """Greedy word wrap; returns a list of lines."""
        face = self.face(face_name)
        words = text.split(" ")
        lines, cur = [], ""
        for word in words:
            trial = (cur + " " + word).strip()
            if face.text_width(trial, size) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        return lines

    def draw(self, cv, face_name, text, x, y, size, color, align="left",
             max_w=None, line_h=None):
        """Draw possibly multi-line text; y is the top. Returns bottom y."""
        face = self.face(face_name)
        if max_w is not None:
            lines = self.wrap(face_name, text, size, max_w)
        else:
            lines = text.split("\n")
        lh = line_h if line_h is not None else int(size * 1.25)
        for li, line in enumerate(lines):
            w = face.text_width(line, size)
            if align == "center":
                lx = x + (max_w - w) / 2 if max_w is not None else x - w / 2
            elif align == "right":
                lx = x - w
            else:
                lx = x
            baseline = y + li * lh + size
            cx = lx
            for ch in line:
                cx += face.draw_glyph(cv, ch, cx, baseline, size, color)
        return y + len(lines) * lh

# ---------------------------------------------------------------- Palette

PAPER = 0xF7F1E3
INK = 0x1B1B1B
RED = 0xA31621
MUTED = 0x5A5248
RULE = 0x1B1B1B
CARD_BG = 0xFCF9F0
TINT = 0xEFE6D0

SKY_DUSK_TOP = 0x2E3A55
SKY_DUSK_MID = 0xC96A3B
SKY_DUSK_LOW = 0xE8A85C
SUN = 0xF2C14E
SILH = 0x241F1C
SMOKE = 0x8A8378

SEA_DEEP = 0x1F6F8B
SEA = 0x3D9DB8
SAND = 0xE3C98F
SKY_DAY = 0xBFE0EA
SKY_PALE = 0xDCEEF3

NAVY = 0x101C33
EARTH_BLUE = 0x2E6FB0
EARTH_GREEN = 0x3E7A4E
STAR = 0xFFFFFF

FLAG_RED = 0xB22234
FLAG_BLUE = 0x3C3B6E
OCHRE = 0xC98A2B
SAVANNA = 0xD9A441
DRUM = 0x7A4A21


# ---------------------------------------------------------------- Illustrations

def scene_gaza(cv, x, y, w, h):
    """Dusk skyline over Gaza City: banded sky, low sun, dark rooftops,
    a dome and a minaret, one smoke plume."""
    cv.rect(x, y, x + w, y + h, SKY_DUSK_TOP)
    cv.rect(x, y + int(h * 0.30), x + w, y + int(h * 0.62), SKY_DUSK_MID)
    cv.rect(x, y + int(h * 0.62), x + w, y + h, SKY_DUSK_LOW)
    cv.disc(x + int(w * 0.72), y + int(h * 0.42), int(h * 0.16), SUN)
    # smoke plume
    sx = x + int(w * 0.30)
    for i, r in enumerate((5, 7, 9, 11, 13)):
        cv.disc(sx + i * 2, y + int(h * 0.42) - i * 7, r, SMOKE)
    base = y + h
    # rooftops, left to right
    cv.rect(x, base - int(h * 0.34), x + int(w * 0.20), base, SILH)
    cv.rect(x + int(w * 0.20), base - int(h * 0.22), x + int(w * 0.38), base, SILH)
    # dome
    dx = x + int(w * 0.47)
    cv.rect(dx - int(w * 0.06), base - int(h * 0.26), dx + int(w * 0.06), base, SILH)
    cv.ellipse(dx, base - int(h * 0.26), int(w * 0.06), int(h * 0.10), SILH)
    cv.line(dx, base - int(h * 0.40), dx, base - int(h * 0.26), SILH, 3)
    # minaret
    mx = x + int(w * 0.62)
    cv.rect(mx - 5, base - int(h * 0.62), mx + 5, base, SILH)
    cv.ellipse(mx, base - int(h * 0.62), 9, 6, SILH)
    cv.line(mx, base - int(h * 0.72), mx, base - int(h * 0.62), SILH, 2)
    cv.rect(x + int(w * 0.68), base - int(h * 0.30), x + int(w * 0.86), base, SILH)
    cv.rect(x + int(w * 0.86), base - int(h * 0.20), x + w, base, SILH)
    # lit windows
    for wx in (int(w * 0.05), int(w * 0.13), int(w * 0.26), int(w * 0.33),
               int(w * 0.72), int(w * 0.80)):
        cv.rect(x + wx, base - int(h * 0.16), x + wx + 5, base - int(h * 0.10), SUN)


def scene_bondi(cv, x, y, w, h):
    """Bondi Beach at dusk: pale sky, sun, sea bands, sand, tiny figures."""
    cv.rect(x, y, x + w, y + int(h * 0.42), SKY_PALE)
    cv.disc(x + int(w * 0.80), y + int(h * 0.22), int(h * 0.13), SUN)
    cv.rect(x, y + int(h * 0.42), x + w, y + int(h * 0.68), SEA)
    cv.rect(x, y + int(h * 0.55), x + w, y + int(h * 0.68), SEA_DEEP)
    for wy in (0.46, 0.52, 0.60):
        yy = y + int(h * wy)
        for k in range(4):
            xx = x + int(w * (0.08 + 0.24 * k)) + (6 if k % 2 else 0)
            cv.line(xx, yy, xx + 26, yy, 0xFFFFFF, 2)
    cv.rect(x, y + int(h * 0.68), x + w, y + h, SAND)
    # three small figures on the sand
    for fx in (0.25, 0.45, 0.62):
        px = x + int(w * fx)
        py = y + int(h * 0.80)
        cv.disc(px, py, 4, INK)
        cv.line(px, py + 4, px, py + 16, INK, 3)
        cv.line(px, py + 16, px - 6, py + 26, INK, 2)
        cv.line(px, py + 16, px + 6, py + 26, INK, 2)
    # remembrance candles
    for cx in (0.82, 0.88, 0.94):
        px = x + int(w * cx)
        cv.disc(px, y + int(h * 0.88), 3, SUN)
        cv.disc(px, y + int(h * 0.92), 2, RED)


def scene_mh370(cv, x, y, w, h):
    """Ocean search: sky, sea, airliner silhouette, search vessel, arcs."""
    cv.rect(x, y, x + w, y + int(h * 0.45), SKY_DAY)
    cv.disc(x + int(w * 0.85), y + int(h * 0.20), int(h * 0.12), SUN)
    cv.rect(x, y + int(h * 0.45), x + w, y + h, SEA_DEEP)
    cv.rect(x, y + int(h * 0.45), x + w, y + int(h * 0.55), SEA)
    # airliner silhouette
    px, py = x + int(w * 0.42), y + int(h * 0.22)
    cv.fill_poly([(px - 46, py), (px + 46, py - 4), (px + 58, py),
                  (px + 46, py + 4), (px - 46, py + 6)], SILH)
    cv.fill_poly([(px + 8, py - 2), (px + 26, py - 22), (px + 32, py - 2)],
                 SILH)
    cv.fill_poly([(px - 30, py + 4), (px - 44, py + 18), (px - 36, py + 4)],
                 SILH)
    # search vessel
    vx, vy = x + int(w * 0.62), y + int(h * 0.72)
    cv.rect(vx, vy, vx + 64, vy + 12, 0x1B2A3A)
    cv.rect(vx + 14, vy - 12, vx + 30, vy, 0x1B2A3A)
    cv.line(vx + 22, vy - 26, vx + 22, vy - 12, 0x1B2A3A, 3)
    # radar arcs
    for r in (8, 13, 18):
        cv.circle_outline(vx + 22, vy - 26, r, 0xFFFFFF, 2)
    # search grid dashes on the water
    for k in range(5):
        xx = x + int(w * (0.08 + 0.07 * k))
        cv.line(xx, y + int(h * 0.80), xx + 14, y + int(h * 0.80), 0xFFFFFF, 2)


def scene_mi6(cv, x, y, w, h):
    """London skyline: clock tower and parliament blocks under a grey sky."""
    cv.rect(x, y, x + w, y + h, 0xC7CCD4)
    cv.rect(x, y + int(h * 0.62), x + w, y + h, 0x8E99A8)
    # river band
    cv.rect(x, y + int(h * 0.78), x + w, y + h, SEA_DEEP)
    base = y + int(h * 0.78)
    tx = x + int(w * 0.16)
    cv.rect(tx, base - int(h * 0.85), tx + 34, base, SILH)
    cv.fill_poly([(tx - 4, base - int(h * 0.85)), (tx + 17, base - h),
                  (tx + 38, base - int(h * 0.85))], SILH)
    cv.disc(tx + 17, base - int(h * 0.62), 11, PAPER)
    cv.line(tx + 17, base - int(h * 0.62) - 7, tx + 17,
            base - int(h * 0.62) + 2, INK, 2)
    cv.line(tx + 17, base - int(h * 0.62), tx + 24,
            base - int(h * 0.62) - 2, INK, 2)
    cv.rect(x + int(w * 0.34), base - int(h * 0.45), x + int(w * 0.62), base, SILH)
    cv.rect(x + int(w * 0.66), base - int(h * 0.55), x + int(w * 0.88), base, SILH)
    cv.rect(x + int(w * 0.90), base - int(h * 0.35), x + w, base, SILH)
    # windows
    for wx in (0.38, 0.44, 0.50, 0.56, 0.70, 0.76, 0.82):
        cv.rect(x + int(w * wx), base - int(h * 0.30),
                x + int(w * wx) + 5, base - int(h * 0.22), SUN)


def scene_space(cv, x, y, w, h):
    """Earth arc below, a satellite above, stars."""
    cv.rect(x, y, x + w, y + h, NAVY)
    for sx, sy, sr in ((0.12, 0.18, 2), (0.28, 0.10, 1), (0.45, 0.22, 2),
                       (0.60, 0.12, 1), (0.78, 0.20, 2), (0.90, 0.08, 1),
                       (0.35, 0.32, 1), (0.68, 0.30, 1), (0.05, 0.38, 1)):
        cv.disc(x + int(w * sx), y + int(h * sy), sr, STAR)
    # Earth arc rising from the bottom
    cv.ellipse(x + int(w * 0.50), y + h + int(h * 0.55), int(w * 0.62),
               int(h * 0.85), EARTH_BLUE)
    cv.ellipse(x + int(w * 0.38), y + h + int(h * 0.42), int(w * 0.16),
               int(h * 0.22), EARTH_GREEN)
    cv.ellipse(x + int(w * 0.62), y + h + int(h * 0.50), int(w * 0.12),
               int(h * 0.16), EARTH_GREEN)
    # satellite
    sx, sy = x + int(w * 0.58), y + int(h * 0.30)
    cv.rect(sx - 26, sy - 4, sx - 8, sy + 4, 0xC8CCD4)
    cv.rect(sx + 8, sy - 4, sx + 26, sy + 4, 0xC8CCD4)
    cv.rect(sx - 8, sy - 9, sx + 8, sy + 9, 0xE8EAEE)
    cv.line(sx, sy - 9, sx + 14, sy - 20, 0xE8EAEE, 2)
    cv.disc(sx + 15, sy - 21, 3, 0xE8EAEE)
    cv.line(sx - 40, sy + 14, sx + 40, sy + 26, SUN, 2)


def scene_flag(cv, x, y, w, h):
    """A flag at half-mast: pole, stars-and-stripes, dark base."""
    cv.rect(x, y, x + w, y + h, 0xD8D2C4)
    pole_x = x + int(w * 0.18)
    cv.line(pole_x, y + int(h * 0.10), pole_x, y + int(h * 0.92), INK, 4)
    cv.disc(pole_x, y + int(h * 0.10), 5, INK)
    fx, fy = pole_x + 4, y + int(h * 0.28)
    fw, fh = int(w * 0.62), int(h * 0.42)
    for i in range(7):
        col = FLAG_RED if i % 2 == 0 else 0xFFFFFF
        cv.rect(fx, fy + i * fh // 7, fx + fw, fy + (i + 1) * fh // 7, col)
    cv.rect(fx, fy, fx + int(fw * 0.42), fy + fh * 4 // 7, FLAG_BLUE)
    for r in range(4):
        for cix in range(5):
            cv.disc(fx + 8 + cix * 12, fy + 6 + r * 7, 1, 0xFFFFFF)
    cv.rect(x, y + int(h * 0.92), x + w, y + h, SILH)
    cv.rect(x + int(w * 0.60), y + int(h * 0.78), x + int(w * 0.66),
            y + int(h * 0.92), SILH)


def scene_gambia(cv, x, y, w, h):
    """Savanna voting day: sun, baobab, ballot drum, coloured marbles."""
    cv.rect(x, y, x + w, y + int(h * 0.55), 0xF2D492)
    cv.disc(x + int(w * 0.82), y + int(h * 0.20), int(h * 0.14), SUN)
    cv.rect(x, y + int(h * 0.55), x + w, y + h, SAVANNA)
    cv.rect(x, y + int(h * 0.68), x + w, y + h, 0xB97F2E)
    # baobab
    tx = x + int(w * 0.14)
    cv.rect(tx - 5, y + int(h * 0.30), tx + 5, y + int(h * 0.78), 0x6B4423)
    cv.ellipse(tx, y + int(h * 0.26), int(w * 0.14), int(h * 0.10), 0x4E7A35)
    cv.ellipse(tx - int(w * 0.08), y + int(h * 0.32), int(w * 0.08),
               int(h * 0.06), 0x4E7A35)
    cv.ellipse(tx + int(w * 0.08), y + int(h * 0.32), int(w * 0.08),
               int(h * 0.06), 0x4E7A35)
    # ballot drum
    dx, dy = x + int(w * 0.58), y + int(h * 0.58)
    cv.rect(dx, dy, dx + 56, dy + 40, DRUM)
    cv.ellipse(dx + 28, dy, 28, 8, 0x9A5F2E)
    cv.ellipse(dx + 28, dy + 40, 28, 8, 0x5E3A17)
    cv.rect(dx + 20, dy - 8, dx + 36, dy, INK)
    # marbles
    for i, (mx, col) in enumerate(((0.44, RED), (0.50, EARTH_BLUE),
                                   (0.80, 0x2E7A4E), (0.88, 0xE8EAEE))):
        cv.disc(x + int(w * mx), y + int(h * (0.86 + 0.04 * (i % 2))), 7, col)

# ---------------------------------------------------------------- Stories

LEAD = {
    "kicker": "MIDDLE EAST  —  GAZA",
    "headline": "Israel says it killed Hamas military chief in Gaza strike",
    "body": ("Israel says an overnight strike in Gaza City killed Nafez Sabih, "
             "the head of Hamas's armed wing. Reports differed through the day "
             "on whether his death had been confirmed."),
    "source": "Source: BBC — 7 Dec 2026. All stories as reported 6–7 Dec 2026.",
}

CARDS = [
    {
        "kicker": "AUSTRALIA",
        "headline": "Bondi gathers to remember its dead",
        "body": ("Crowds gathered at Bondi Beach a year after a shooting "
                 "there killed 16. Police arrested a man before a Hanukkah "
                 "event."),
        "source": "BBC — 7 Dec 2026",
        "scene": scene_bondi,
    },
    {
        "kicker": "AVIATION",
        "headline": "Search for MH370 resumes, families say",
        "body": ("The search for flight MH370 has resumed, families of the "
                 "missing say. The plane vanished in 2014 with 239 aboard."),
        "source": "BBC — 6 Dec 2026",
        "scene": scene_mh370,
    },
    {
        "kicker": "BRITAIN",
        "headline": "Russia has lost 600,000 troops, MI6 chief says",
        "body": ("MI6 chief Blaise Metreweli told the Doha Forum Russia has "
                 "lost over 600,000 troops in Ukraine. She warned of AI "
                 "risks."),
        "source": "Doha Forum — 6 Dec 2026",
        "scene": scene_mi6,
    },
    {
        "kicker": "SPACE",
        "headline": "China's space weapon test alarms US admiral",
        "body": ("China has reportedly tested a satellite weapon able to "
                 "target missiles from Earth. A US admiral called the test "
                 "'brazen'."),
        "source": "Wire reports — 6 Dec 2026",
        "scene": scene_space,
    },
    {
        "kicker": "UNITED STATES",
        "headline": "Fort Hood gunman executed by firing squad",
        "body": ("The US military executed Nidal Hasan, who killed 13 at "
                 "Fort Hood in 2009. A Reuters journalist witnessed the "
                 "execution."),
        "source": "Reuters — 6 Dec 2026",
        "scene": scene_flag,
    },
    {
        "kicker": "AFRICA",
        "headline": "Gambia votes as Barrow seeks third term",
        "body": ("Voting has ended in Gambia's election, with Adama Barrow "
                 "seeking a third term. Gambians vote with marbles."),
        "source": "Reports — 6 Dec 2026",
        "scene": scene_gambia,
    },
]

BRIEFS = [
    "Gunmen kill at least 72 in Nigeria — NBC",
    "Eight dead in Pakistan mine attack",
    "Five tankers burn in Hormuz strait",
    "Trump renames forest for John Wayne",
    "Schumer will not run again in 2028",
    "Canada win CONCACAF women's title",
    "Sri Lanka arrests 120 in scam raids",
    "Duterte trial resumes at the ICC",
]

BACKGROUND = ("85 years ago today Japan attacked Pearl Harbor (7 Dec 1941). "
              "Alaska marks Pearl Harbor Remembrance Day.")

SERIF = "serif_bold"
SERIF_BODY = "serif"
SANS = "sans_bold"


# ---------------------------------------------------------------- Layout

def draw_masthead(cv, fonts):
    fonts.draw(cv, SERIF, "THE WORLD TODAY", 0, 10, 64, INK,
               align="center", max_w=W)
    y = 88
    fonts.draw(cv, SANS, "MONDAY 7 DECEMBER 2026", 28, y, 14, INK)
    fonts.draw(cv, SANS, "THE DAY'S WORLD NEWS — IN ONE PAGE", 0, y, 14,
               INK, align="center", max_w=W)
    fonts.draw(cv, SANS, "No. 1  •  FREE", 0, y, 14, INK, align="right",
               max_w=W - 28)
    cv.hline(28, W - 28, 110, RULE, 3)
    cv.hline(28, W - 28, 115, RULE, 1)


def draw_lead(cv, fonts):
    y = 128
    fonts.draw(cv, SANS, LEAD["kicker"], 28, y, 14, RED)
    fonts.draw(cv, SERIF, LEAD["headline"], 28, y + 20, 40, INK,
               max_w=W - 56, line_h=46)
    body_x, body_w = 28, 596
    by = 256
    fonts.draw(cv, SERIF_BODY, LEAD["body"], body_x, by, 17, INK,
               max_w=body_w, line_h=23)
    fonts.draw(cv, SANS, LEAD["source"], body_x, by + 82, 12, MUTED)
    cv.set_clip(648, 256, 996, 404)
    scene_gaza(cv, 648, 256, 348, 148)
    cv.clear_clip()
    cv.hline(648, 996, 404, RULE, 1)
    cv.vline(648, 256, 404, RULE, 1)
    cv.vline(996, 256, 404, RULE, 1)
    cv.hline(648, 996, 256, RULE, 1)
    cv.hline(28, W - 28, 424, RULE, 1)


def draw_card(cv, fonts, card, x, y, w):
    cv.set_clip(x, y, x + w, y + 92)
    card["scene"](cv, x, y, w, 92)
    cv.clear_clip()
    cv.hline(x, x + w, y + 92, RULE, 1)
    fonts.draw(cv, SANS, card["kicker"], x, y + 100, 12, RED)
    fonts.draw(cv, SERIF, card["headline"], x, y + 118, 20, INK,
               max_w=w, line_h=24)
    fonts.draw(cv, SERIF_BODY, card["body"], x, y + 168, 14, INK,
               max_w=w, line_h=18)
    fonts.draw(cv, SANS, card["source"], x, y + 224, 11, MUTED)


def draw_bottom(cv, fonts):
    y = 930
    cv.hline(28, W - 28, y, RULE, 1)
    fonts.draw(cv, SANS, "ALSO TODAY", 28, y + 8, 13, RED)
    col_w = 330
    for i, brief in enumerate(BRIEFS):
        col = i % 2
        row = i // 2
        bx = 28 + col * (col_w + 8)
        by = y + 26 + row * 15
        fonts.draw(cv, SANS, "•  " + brief, bx, by, 12, INK)
    # background box, right column
    bx0, bx1 = 716, 996
    cv.rect(bx0, y + 8, bx1, 1016, TINT)
    cv.hline(bx0, bx1, y + 8, RULE, 1)
    cv.vline(bx0, y + 8, 1016, RULE, 1)
    cv.vline(bx1, y + 8, 1016, RULE, 1)
    cv.hline(bx0, bx1, 1016, RULE, 1)
    fonts.draw(cv, SANS, "BACKGROUND", bx0 + 10, y + 14, 12, RED)
    fonts.draw(cv, SERIF_BODY, BACKGROUND, bx0 + 10, y + 32, 12, INK,
               max_w=bx1 - bx0 - 20, line_h=15)


def build():
    here = os.path.dirname(os.path.abspath(__file__))
    fonts = FontSet(os.path.join(here, "font_data.json"))
    cv = Canvas(W, H, PAPER)
    draw_masthead(cv, fonts)
    draw_lead(cv, fonts)
    xs = (28, 356, 684)
    for row in range(2):
        for col in range(3):
            draw_card(cv, fonts, CARDS[row * 3 + col], xs[col],
                      438 + row * 240, 312)
    draw_bottom(cv, fonts)
    return cv


def main():
    cv = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    n = save_png(OUT, cv.buf, W, H)
    print("wrote %s (%d bytes, %dx%d)" % (OUT, n, W, H))
    if n > 1048576:
        print("WARNING: over the 1 MiB gate", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
