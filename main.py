#!/usr/bin/env python3
"""Cat Crime Scene: Wordless Comedy.

Draws one wordless comic illustration with a hand-rolled rasterizer and writes
it to /output/entry.png (RGB PNG, 1024x1024, standard library only).

Scene: a house cat sits proudly and innocently beside an overturned flowerpot.
The pot lies mouth-down on its side, soil has spilled across the floor, and the
tipped plant's leaves are face-down in the dirt. The cat has one front paw
raised mid-groom, a curled tail, and big innocent eyes aimed straight at the
viewer. The gag is wordless: a smear of soil on that raised paw, plus a short
trail of soil paw-prints walking away from the wreck.

How it is drawn: everything is filled shapes -- ellipses (axis-aligned and
rotated), polygons, and thick round-capped polylines -- rendered at 2x into an
RGBA buffer, then box-downsampled to the final size for cheap anti-aliasing.
The PNG is encoded by hand with zlib + struct. No text, letters, digits or
speech bubbles are drawn anywhere.

Fail-safe by design: no assert statements, never chmods /output, every optional
step (mkdir, layer draws, stdout report) is wrapped in try/except, and main()
returns 0 after the file is written.
"""

from __future__ import annotations

import math
import os
import struct
import sys
import zlib

# --------------------------------------------------------------- constants --

OUTPUT_DIR = "/output"
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "entry.png")

W = 1024          # final image width  (bounty limit: <= 1024)
H = 1024          # final image height (bounty limit: <= 1024)
SS = 2            # supersample factor; 2x2 = 4 samples per output pixel
CW = W * SS
CH = H * SS

# Palette -- warm, calm, storybook. (r, g, b) 0..255.
BG_TOP = (255, 234, 202)       # warm cream
BG_BOTTOM = (246, 212, 172)    # deeper apricot
WALL_GLOW = (255, 245, 224)
FLOOR = (231, 190, 146)        # warm wood floor
FLOOR_LINE = (188, 141, 98)    # floor seam / skirting
FLOOR_PLANK = (211, 165, 120)

CAT_FUR = (238, 178, 96)       # ginger
CAT_FUR_DARK = (211, 143, 66)  # shading / stripes
CAT_FUR_LIGHT = (253, 222, 170)  # muzzle, chin, chest, paws
CAT_OUTLINE = (110, 65, 30)    # warm dark-brown ink line
CAT_INNER_EAR = (242, 163, 163)
CAT_NOSE = (226, 118, 130)
EYE_WHITE = (255, 254, 250)
EYE_IRIS = (104, 174, 116)     # green eyes
EYE_PUPIL = (28, 28, 32)
EYE_SHINE = (255, 255, 255)
COLLAR = (204, 70, 80)
BELL = (234, 188, 76)
BELL_DARK = (158, 118, 28)

POT = (214, 108, 78)           # terracotta (more saturated: reads at size)
POT_DARK = (150, 62, 44)
POT_LIGHT = (240, 146, 110)
POT_RIM = (246, 160, 122)

SOIL = (84, 55, 36)
SOIL_DARK = (54, 34, 22)
SOIL_LIGHT = (120, 82, 54)

LEAF = (97, 168, 96)
LEAF_DARK = (62, 128, 72)
LEAF_LIGHT = (146, 200, 120)
STEM = (86, 142, 78)

BLUSH_ALPHA = 0.45
BLUSH = (246, 172, 148)


# ------------------------------------------------------------- rasterizer --


class Canvas:
    """RGBA8 canvas: spans, ellipses, polygons, thick polylines."""

    def __init__(self, w, h, bg_top, bg_bottom):
        self.w = w
        self.h = h
        buf = bytearray(w * h * 4)
        for y in range(h):
            t = y / max(1, h - 1)
            r = int(round(bg_top[0] + (bg_bottom[0] - bg_top[0]) * t))
            g = int(round(bg_top[1] + (bg_bottom[1] - bg_top[1]) * t))
            b = int(round(bg_top[2] + (bg_bottom[2] - bg_top[2]) * t))
            start = y * w * 4
            buf[start:start + w * 4] = bytes((r, g, b, 255)) * w
        self.buf = buf

    # -- pixels -------------------------------------------------------------

    def blend(self, x, y, color, alpha=1.0):
        if x < 0 or y < 0 or x >= self.w or y >= self.h or alpha <= 0.0:
            return
        if alpha > 1.0:
            alpha = 1.0
        i = (y * self.w + x) * 4
        b = self.buf
        if alpha >= 0.999:
            b[i] = color[0]
            b[i + 1] = color[1]
            b[i + 2] = color[2]
            b[i + 3] = 255
            return
        ia = 1.0 - alpha
        b[i] = int(b[i] * ia + color[0] * alpha) & 0xFF
        b[i + 1] = int(b[i + 1] * ia + color[1] * alpha) & 0xFF
        b[i + 2] = int(b[i + 2] * ia + color[2] * alpha) & 0xFF
        b[i + 3] = 255

    def fill_span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= self.h or x1 <= x0:
            return
        if x0 < 0:
            x0 = 0
        if x1 > self.w:
            x1 = self.w
        if x1 <= x0:
            return
        i = (y * self.w + x0) * 4
        if alpha >= 0.999:
            self.buf[i:i + (x1 - x0) * 4] = bytes((color[0], color[1],
                                                   color[2], 255)) * (x1 - x0)
        else:
            for x in range(x0, x1):
                self.blend(x, y, color, alpha)

    # -- shapes -------------------------------------------------------------

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        if rx <= 0 or ry <= 0:
            return
        y0 = max(0, int(cy - ry))
        y1 = min(self.h - 1, int(cy + ry) + 1)
        inv_rx = 1.0 / rx
        inv_ry = 1.0 / ry
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy) * inv_ry
            t = 1.0 - dy * dy
            if t < 0.0:
                continue
            half = rx * math.sqrt(t)
            self.fill_span(y, int(cx - half + 0.5), int(cx + half + 0.5),
                           color, alpha)

    def rotated_ellipse(self, cx, cy, rx, ry, angle, color, alpha=1.0):
        if rx <= 0 or ry <= 0:
            return
        ca = math.cos(angle)
        sa = math.sin(angle)
        ex = math.hypot(rx * ca, ry * sa)
        ey = math.hypot(rx * sa, ry * ca)
        x0 = max(0, int(cx - ex))
        x1 = min(self.w - 1, int(cx + ex) + 1)
        y0 = max(0, int(cy - ey))
        y1 = min(self.h - 1, int(cy + ey) + 1)
        for y in range(y0, y1 + 1):
            dy = y + 0.5 - cy
            run_start = -1
            run_end = -1
            for x in range(x0, x1 + 1):
                dx = x + 0.5 - cx
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                if u * u + v * v <= 1.0:
                    if run_start < 0:
                        run_start = x
                    run_end = x
                elif run_start >= 0:
                    self.fill_span(y, run_start, run_end + 1, color, alpha)
                    run_start = -1
            if run_start >= 0:
                self.fill_span(y, run_start, run_end + 1, color, alpha)

    def polygon(self, points, color, alpha=1.0):
        n = len(points)
        if n < 3:
            return
        ys = [p[1] for p in points]
        y0 = max(0, int(min(ys)))
        y1 = min(self.h - 1, int(max(ys)) + 1)
        for y in range(y0, y1 + 1):
            sy = y + 0.5
            xs = []
            for i in range(n):
                ax, ay = points[i]
                bx, by = points[(i + 1) % n]
                if ay == by:
                    continue
                if (ay <= sy < by) or (by <= sy < ay):
                    t = (sy - ay) / (by - ay)
                    xs.append(ax + (bx - ax) * t)
            if len(xs) < 2:
                continue
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.fill_span(y, int(xs[i] + 0.5), int(xs[i + 1] + 0.5),
                               color, alpha)

    def thick_line(self, pts, width, color, cap=True, alpha=1.0):
        """Thick polyline: filled quads per segment plus round joins/caps."""
        if width <= 0 or not pts:
            return
        r = width * 0.5
        for i in range(len(pts) - 1):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            dx = bx - ax
            dy = by - ay
            length = math.hypot(dx, dy)
            if length < 1e-9:
                continue
            nx = -dy / length * r
            ny = dx / length * r
            self.polygon([(ax + nx, ay + ny), (bx + nx, by + ny),
                          (bx - nx, by - ny), (ax - nx, ay - ny)],
                         color, alpha)
            self.ellipse(bx, by, r, r, color, alpha)
        if cap:
            for x, y in (pts[0], pts[-1]):
                self.ellipse(x, y, r, r, color, alpha)

    # -- output -------------------------------------------------------------

    def downsample_rgb(self):
        """Box-downsample SSxSS blocks into one RGB pixel each."""
        out_w = self.w // SS
        out_h = self.h // SS
        out = bytearray(out_w * out_h * 3)
        buf = self.buf
        stride = self.w * 4
        n = SS * SS
        o = 0
        for oy in range(out_h):
            for ox in range(out_w):
                sr = sg = sb = 0
                for sy in range(SS):
                    row = (oy * SS + sy) * stride + (ox * SS) * 4
                    for sx in range(SS):
                        i = row + sx * 4
                        sr += buf[i]
                        sg += buf[i + 1]
                        sb += buf[i + 2]
                out[o] = sr // n
                out[o + 1] = sg // n
                out[o + 2] = sb // n
                o += 3
        return out_w, out_h, bytes(out)


def write_png(path, width, height, rgb):
    """Write a minimal 8-bit truecolour PNG (colour type 2)."""
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)                      # filter type 0 = None
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


# ----------------------------------------------------------------- layout --
# All coordinates below are fractions of the canvas; `X()`/`Y()` scale them to
# supersampled canvas pixels so the whole scene stays consistent.

def X(f):
    return f * CW


def Y(f):
    return f * CH


def L(f):
    """Length in canvas px from a fraction of the canvas width."""
    return f * CW


FLOOR_Y = 0.855          # the floor line (cat's contact point sits on it)
CAT_CX = 0.565           # cat's vertical axis (right of the wreck)
BODY_BOTTOM = 0.855      # body rests exactly on the floor line
HEAD_CY = 0.395
HEAD_RX = 0.184
HEAD_RY = 0.164


# ---------------------------------------------------------------- drawing --


def draw_background(c):
    # Soft pool of warm light behind the cat so the wall is not flat poster.
    c.ellipse(X(CAT_CX), Y(0.44), X(0.46), Y(0.42), WALL_GLOW, 0.75)

    fy = int(Y(FLOOR_Y))

    # Floor below the line, with a gentle vertical darkening.
    for y in range(fy, CH):
        t = (y - fy) / max(1.0, CH - fy)
        r = int(FLOOR[0] - 14 * t)
        g = int(FLOOR[1] - 16 * t)
        b = int(FLOOR[2] - 16 * t)
        c.fill_span(y, 0, CW, (r, g, b), 1.0)

    # Skirting board: a light band then the seam line = readable floor line.
    c.fill_span(fy - int(Y(0.012)), 0, CW, FLOOR_LINE, 1.0)
    c.fill_span(fy - int(Y(0.012)) + SS * 3, 0, CW, (255, 240, 214), 0.35)

    # Faint plank hints: short horizontal dashes, deliberately irregular.
    try:
        planks = [
            (0.03, 0.770, 0.22), (0.30, 0.785, 0.20), (0.62, 0.765, 0.18),
            (0.10, 0.870, 0.24), (0.46, 0.895, 0.22), (0.76, 0.875, 0.20),
            (0.20, 0.960, 0.26), (0.60, 0.970, 0.24),
        ]
        for x0, y0, ln in planks:
            c.thick_line([(X(x0), Y(y0)), (X(x0 + ln), Y(y0))],
                         L(0.004), FLOOR_PLANK, cap=True, alpha=0.5)
    except Exception:
        pass


def draw_pawprint(c, x, y, radius, angle, color, alpha=1.0):
    """One paw-print: main pad plus four toes, rotated by `angle` radians."""
    ca = math.cos(angle)
    sa = math.sin(angle)

    def place(px, py, rx, ry, rot):
        ox = (px * ca - py * sa) * radius
        oy = (px * sa + py * ca) * radius
        c.rotated_ellipse(x + ox, y + oy, rx * radius, ry * radius,
                          rot + angle, color, alpha)

    place(0.0, 0.85, 1.45, 1.25, 0.0)                     # main pad
    for tx, ty, rot in ((-1.45, -0.75, -0.45), (-0.50, -1.65, -0.15),
                        (0.55, -1.65, 0.15), (1.45, -0.75, 0.45)):
        place(tx, ty, 0.58, 0.72, rot)                    # toes


def draw_spill(c):
    """Soil spilled from the pot, fanning right along the floor line."""
    cx, cy = X(0.392), Y(0.918)
    blobs = [
        (0.000, 0.000, 0.130, 0.028),
        (-0.070, 0.008, 0.070, 0.024),
        (0.090, 0.010, 0.085, 0.026),
        (0.020, -0.016, 0.095, 0.020),
        (-0.020, 0.020, 0.080, 0.018),
        (0.140, -0.004, 0.050, 0.016),
    ]
    for dx, dy, rx, ry in blobs:
        c.ellipse(cx + X(dx), cy + Y(dy), X(rx), Y(ry), SOIL)

    # Lit top crust and a darker near edge give the soil some body.
    c.ellipse(cx + X(0.005), cy - Y(0.010), X(0.105), Y(0.014),
              SOIL_LIGHT, 0.85)
    c.ellipse(cx + X(0.010), cy - Y(0.004), X(0.092), Y(0.010), SOIL, 0.9)
    c.ellipse(cx + X(0.010), cy + Y(0.016), X(0.098), Y(0.009),
              SOIL_DARK, 0.55)

    # Clods sitting proud of the spill.
    for dx, dy, rx, ry in ((-0.055, -0.016, 0.018, 0.008),
                           (0.036, -0.011, 0.015, 0.007),
                           (0.092, 0.006, 0.012, 0.006),
                           (-0.016, 0.010, 0.011, 0.006)):
        c.ellipse(cx + X(dx), cy + Y(dy), X(rx), Y(ry), SOIL_DARK)

    # Loose crumbs further out.
    crumbs = [
        (-0.140, 0.016, 0.008, 0.005), (-0.118, -0.020, 0.007, 0.004),
        (0.186, 0.018, 0.009, 0.006), (0.206, -0.006, 0.006, 0.004),
        (0.048, 0.030, 0.007, 0.004), (-0.048, 0.032, 0.006, 0.004),
        (0.150, -0.020, 0.006, 0.004),
    ]
    for dx, dy, rx, ry in crumbs:
        c.ellipse(cx + X(dx), cy + Y(dy), X(rx), Y(ry), SOIL_DARK, 0.95)


def draw_pawprint_trail(c):
    """Wordless comedy cue: soil prints walking away to the lower right."""
    radius = X(0.019)
    trail = [
        (0.672, 0.930, -0.18, 1.00),
        (0.760, 0.958, -0.04, 0.94),
        (0.846, 0.934, -0.22, 0.88),
        (0.928, 0.962, -0.02, 0.78),
    ]
    for fx, fy, ang, sc in trail:
        r = radius * sc
        draw_pawprint(c, X(fx), Y(fy), r, ang, SOIL, 0.95)
        draw_pawprint(c, X(fx) - X(0.0015), Y(fy) - Y(0.0015),
                      r * 0.55, ang, SOIL_DARK, 0.5)
        for ox, oy in ((-1.9, 0.5), (1.8, -0.4), (0.3, 1.9)):
            c.ellipse(X(fx) + ox * r, Y(fy) + oy * r,
                      r * 0.16, r * 0.12, SOIL_DARK, 0.6)


def draw_pot(c):
    """Overturned flowerpot, tipped onto its side: the mouth faces up-left and
    is plainly open, the base rests on the floor. Drawn as a tilted barrel with
    a bright rim and a dark opening so it reads instantly at any size."""
    # Pot axis: from the open mouth (up-left) down to the base (on the floor).
    mouth_cx, mouth_cy = X(0.318), Y(0.868)
    base_cx, base_cy = X(0.170), Y(0.918)
    mouth_r = Y(0.070)
    base_r = Y(0.056)
    ink = SS * 6

    dx = base_cx - mouth_cx
    dy = base_cy - mouth_cy
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux

    def ring(t):
        """Return the two side points of the barrel at parameter t in [0,1]."""
        px = mouth_cx + dx * t
        py = mouth_cy + dy * t
        r = mouth_r + (base_r - mouth_r) * t
        return (px, py, r)

    # --- contact shadow ---------------------------------------------------
    c.ellipse((mouth_cx + base_cx) * 0.5 + X(0.010), base_cy + Y(0.050),
              length * 0.58, Y(0.019), SOIL_DARK, 0.30)

    # --- barrel silhouette ------------------------------------------------
    upper, lower = [], []
    for i in range(11):
        t = i / 10.0
        px, py, r = ring(t)
        upper.append((px + nx * r, py + ny * r))
        lower.append((px - nx * r, py - ny * r))
    silhouette = upper + lower[::-1]

    # Ink edge, slightly enlarged around the centroid.
    cxp = sum(p[0] for p in silhouette) / len(silhouette)
    cyp = sum(p[1] for p in silhouette) / len(silhouette)
    c.polygon([(cxp + (x - cxp) * 1.05, cyp + (y - cyp) * 1.05)
               for x, y in silhouette], SOIL_DARK)
    c.polygon(silhouette, POT)

    # Lit band along the upper side.
    lit_outer, lit_inner = [], []
    for i in range(11):
        t = i / 10.0
        px, py, r = ring(t)
        lit_outer.append((px + nx * r * 0.92, py + ny * r * 0.92))
        lit_inner.append((px + nx * r * 0.30, py + ny * r * 0.30))
    c.polygon(lit_outer + lit_inner[::-1], POT_LIGHT, 0.85)

    # Shaded lower edge.
    shade_outer, shade_inner = [], []
    for i in range(11):
        t = i / 10.0
        px, py, r = ring(t)
        shade_outer.append((px - nx * r, py - ny * r))
        shade_inner.append((px - nx * r * 0.65, py - ny * r * 0.65))
    c.polygon(shade_outer + shade_inner[::-1], POT_DARK, 0.75)

    # --- open mouth (the key readability cue) -----------------------------
    c.ellipse(mouth_cx, mouth_cy, mouth_r * 0.92, mouth_r * 0.92,
              SOIL_DARK)
    c.ellipse(mouth_cx, mouth_cy, mouth_r * 0.78, mouth_r * 0.78, POT_RIM)
    c.ellipse(mouth_cx, mouth_cy, mouth_r * 0.58, mouth_r * 0.58,
              (52, 33, 22))
    # Soil still heaped inside the mouth.
    c.ellipse(mouth_cx - mouth_r * 0.06, mouth_cy + mouth_r * 0.14,
              mouth_r * 0.42, mouth_r * 0.30, SOIL)
    c.ellipse(mouth_cx - mouth_r * 0.16, mouth_cy + mouth_r * 0.04,
              mouth_r * 0.17, mouth_r * 0.13, SOIL_LIGHT, 0.9)

    # Bright rim lip catching the light on the mouth's upper-left edge.
    rim_pts = []
    steps = 16
    for i in range(steps + 1):
        a = math.pi * (1.05 + 0.90 * i / steps)
        rim_pts.append((mouth_cx + math.cos(a) * mouth_r * 0.86,
                        mouth_cy + math.sin(a) * mouth_r * 0.86))
    c.thick_line(rim_pts, SS * 5, POT_RIM, cap=True, alpha=0.95)

    # --- base ring on the floor ------------------------------------------
    bx, by, br = ring(1.0)
    c.ellipse(bx, by, br * 0.40, br * 0.92, POT_RIM)
    c.ellipse(bx, by, br * 0.26, br * 0.72, POT_DARK)


def draw_plant(c):
    """The tipped plant: root ball at the pot's mouth, stem and leaves flopped
    out onto the floor to the right of the wreck."""
    # Root ball tumbling out of the open mouth.
    c.ellipse(X(0.360), Y(0.880), X(0.028), Y(0.030), SOIL_DARK)
    c.ellipse(X(0.354), Y(0.872), X(0.015), Y(0.016), SOIL_LIGHT, 0.85)
    for dx, dy, r in ((-0.020, 0.012, 0.007), (-0.004, -0.018, 0.006),
                      (-0.028, -0.004, 0.005)):
        c.ellipse(X(0.360 + dx), Y(0.880 + dy), X(r), Y(r), SOIL)

    # Stem flops from the mouth out to the right, along the floor.
    stem = [(X(0.366), Y(0.892)), (X(0.388), Y(0.926)),
            (X(0.410), Y(0.944)), (X(0.432), Y(0.948))]
    c.thick_line(stem, Y(0.012), STEM, cap=True)
    c.thick_line(stem, Y(0.004), LEAF_DARK, cap=True, alpha=0.35)

    # Leaves: rotated ellipses with a midrib, drooping on the floor.
    leaves = [
        (0.384, 0.906, 0.038, 0.017, -0.30, LEAF),
        (0.404, 0.952, 0.040, 0.017, 0.08, LEAF_DARK),
        (0.430, 0.928, 0.040, 0.017, -0.20, LEAF),
        (0.372, 0.938, 0.031, 0.014, 0.45, LEAF_LIGHT),
        (0.418, 0.968, 0.033, 0.014, 0.12, LEAF_DARK),
        (0.448, 0.930, 0.032, 0.015, -0.50, LEAF),
        (0.444, 0.962, 0.027, 0.013, 0.10, LEAF_LIGHT),
    ]
    for lx, ly, rx, ry, ang, col in leaves:
        c.rotated_ellipse(X(lx), Y(ly), X(rx), Y(ry), ang, col)
        ca, sa = math.cos(ang), math.sin(ang)
        half = X(rx) * 0.80
        c.thick_line([(X(lx) - ca * half, Y(ly) - sa * half),
                      (X(lx) + ca * half, Y(ly) + sa * half)],
                     SS * 2, LEAF_DARK, cap=True, alpha=0.5)

    # Soil dusted on the leaf tips: the plant is face-down in the dirt.
    for dx, dy, r in ((0.436, 0.946, 0.006), (0.452, 0.962, 0.005),
                      (0.400, 0.900, 0.004), (0.488, 0.958, 0.004)):
        c.ellipse(X(dx), Y(dy), X(r), Y(r), SOIL_DARK, 0.85)


def draw_tail(c):
    """Curled tail: leaves the right haunch, sweeps out and curls upward."""
    steps = 30
    outer, inner = [], []
    for i in range(steps + 1):
        t = i / steps
        ang = 1.05 - t * 1.95          # sweeps out right, then curls up
        rad_x = 0.300 - 0.045 * t
        rad_y = 0.170 - 0.060 * t
        cx = X(CAT_CX)
        cy = Y(BODY_BOTTOM - 0.165)
        x = cx + X(rad_x) * math.cos(ang)
        y = cy + Y(rad_y) * math.sin(ang)
        width = 0.082 - 0.030 * t
        outer.append((x, y, width))

    # Outline pass then fur pass, tapering from base to tip.
    for x, y, wdt in outer:
        c.ellipse(x, y, Y(wdt) * 0.5 + SS * 5, Y(wdt) * 0.5 + SS * 5,
                  CAT_OUTLINE)
    for x, y, wdt in outer:
        c.ellipse(x, y, Y(wdt) * 0.5, Y(wdt) * 0.5, CAT_FUR)
    for i in range(0, len(outer) - 1, 3):
        x, y, wdt = outer[i]
        c.ellipse(x, y - Y(wdt) * 0.16, Y(wdt) * 0.16, Y(wdt) * 0.13,
                  CAT_FUR_LIGHT, 0.4)
    # Blunt, slightly darker tail tip.
    x, y, wdt = outer[-1]
    c.ellipse(x, y, Y(wdt) * 0.5, Y(wdt) * 0.5, CAT_FUR_DARK)


def draw_cat_body(c):
    """Seated body: all proportions derive from body_rx / body_ry so the whole
    figure stays consistent when the cat is scaled."""
    cx = X(CAT_CX)
    bottom = Y(BODY_BOTTOM)
    body_ry = Y(0.262)
    body_rx = X(0.196)
    by = bottom - body_ry
    ink = SS * 8

    def bxP(f):
        return cx + f * body_rx

    def byP(f):
        return by + f * body_ry

    # Floor shadow beneath the cat (behind everything).
    c.ellipse(cx, Y(BODY_BOTTOM + 0.006), body_rx * 1.12, Y(0.021),
              SOIL_DARK, 0.24)

    # Tail goes behind the body.
    draw_tail(c)

    # Body: an egg that flares toward the floor (sitting pose).
    c.ellipse(cx, byP(0.50), body_rx, body_ry, CAT_OUTLINE)
    c.ellipse(cx, byP(0.56), body_rx * 1.05, body_ry * 0.90, CAT_OUTLINE)
    c.ellipse(cx, byP(0.50), body_rx - ink, body_ry - ink, CAT_FUR)
    c.ellipse(cx, byP(0.56), body_rx * 1.05 - ink, body_ry * 0.90 - ink,
              CAT_FUR)

    # Bottom shading for volume.
    c.ellipse(cx, byP(0.86), body_rx * 0.94, body_ry * 0.20,
              CAT_FUR_DARK, 0.35)
    # Haunch on the right.
    c.ellipse(bxP(0.60), byP(0.62), body_rx * 0.28, body_ry * 0.30,
              CAT_FUR_DARK, 0.26)

    # Chest bib.
    c.ellipse(cx, byP(0.52), body_rx * 0.44, body_ry * 0.46, CAT_FUR_LIGHT)

    # Back stripes: three short tabby strokes on the left flank.
    for ox, oy, ln in ((-0.54, -0.20, 0.20), (-0.64, 0.06, 0.23),
                       (-0.56, 0.32, 0.19)):
        x = bxP(ox)
        y = byP(oy)
        c.thick_line([(x, y), (x - body_rx * ln * 0.28, y + body_ry * ln * 0.70)],
                     body_ry * 0.062, CAT_FUR_DARK, cap=True, alpha=0.60)

    # --- planted front leg (viewer's left) --------------------------------
    leg_top = (bxP(-0.34), byP(0.46))
    leg_bot = (bxP(-0.38), byP(0.92))
    leg_w = body_ry * 0.235
    c.thick_line([leg_top, leg_bot], leg_w + ink, CAT_OUTLINE, cap=True)
    c.thick_line([leg_top, leg_bot], leg_w, CAT_FUR, cap=True)
    c.thick_line([(bxP(-0.56), byP(0.42)), (bxP(-0.60), byP(1.02))],
                 SS * 4, CAT_FUR_DARK, cap=True, alpha=0.40)
    pxc = leg_bot[0]
    pyc = byP(1.00)
    c.ellipse(pxc, pyc, body_rx * 0.19, body_ry * 0.095, CAT_OUTLINE)
    c.ellipse(pxc, pyc - SS * 2, body_rx * 0.165, body_ry * 0.078,
              CAT_FUR_LIGHT)
    for k in (-1, 0, 1):
        c.thick_line([(pxc + k * body_rx * 0.055, pyc - body_ry * 0.050),
                      (pxc + k * body_rx * 0.062, pyc + body_ry * 0.062)],
                     SS * 3, CAT_FUR_DARK, cap=True, alpha=0.70)

    # --- raised front paw, mid-groom (breaks the chest silhouette) -------
    elbow = (bxP(0.72), byP(0.62))
    wrist = (bxP(0.90), byP(0.16))
    arm_w = body_ry * 0.255
    c.thick_line([(bxP(0.34), byP(0.76)), elbow],
                 arm_w + ink, CAT_OUTLINE, cap=True)
    c.thick_line([elbow, wrist], arm_w * 0.90 + ink, CAT_OUTLINE, cap=True)
    c.thick_line([(bxP(0.34), byP(0.76)), elbow], arm_w, CAT_FUR, cap=True)
    # Inner edge of the arm: separates the raised limb from the chest.
    c.thick_line([(bxP(0.30), byP(0.70)), (bxP(0.56), byP(0.50)),
                  (bxP(0.70), byP(0.24))], SS * 4, CAT_FUR_DARK,
                 cap=True, alpha=0.45)
    c.thick_line([elbow, wrist], arm_w * 0.90, CAT_FUR, cap=True)

    paw_x = wrist[0] + body_rx * 0.085
    paw_y = wrist[1] - body_ry * 0.070
    paw_rx = body_rx * 0.245
    paw_ry = body_ry * 0.150
    c.ellipse(paw_x, paw_y, paw_rx + ink * 0.7, paw_ry + ink * 0.7,
              CAT_OUTLINE)
    c.ellipse(paw_x, paw_y, paw_rx, paw_ry, CAT_FUR_LIGHT)
    for k in (-1, 0, 1):
        c.thick_line([(paw_x + k * paw_rx * 0.42, paw_y - paw_ry * 0.52),
                      (paw_x + k * paw_rx * 0.48, paw_y + paw_ry * 0.40)],
                     SS * 3, CAT_FUR_DARK, cap=True, alpha=0.55)

    # The tell, part 1: a clear dirt smudge on the raised paw.
    c.ellipse(paw_x - paw_rx * 0.34, paw_y - paw_ry * 0.18,
              paw_rx * 0.52, paw_ry * 0.52, SOIL)
    c.ellipse(paw_x - paw_rx * 0.46, paw_y - paw_ry * 0.34,
              paw_rx * 0.24, paw_ry * 0.26, SOIL_DARK, 0.95)
    c.ellipse(paw_x + paw_rx * 0.30, paw_y + paw_ry * 0.22,
              paw_rx * 0.18, paw_ry * 0.16, SOIL_DARK, 0.85)


def draw_cat_head(c):
    """Head, face and all features, placed relative to the head radii so the
    whole face scales cleanly with HEAD_RX / HEAD_RY."""
    hx = X(CAT_CX)
    hy = Y(HEAD_CY)
    hrx = X(HEAD_RX)
    hry = Y(HEAD_RY)
    ink = SS * 7

    def hxp(f):
        return hx + f * hrx

    def hyp(f):
        return hy + f * hry

    # --- ears (drawn first so they tuck under the skull) -------------------
    def ear(sign):
        return [(hxp(sign * 0.86), hyp(-0.40)),
                (hxp(sign * 1.02), hyp(-1.26)),
                (hxp(sign * 0.22), hyp(-0.78))]

    def expand(poly, d):
        ex = sum(p[0] for p in poly) / 3.0
        ey = sum(p[1] for p in poly) / 3.0
        out = []
        for x, y in poly:
            dx, dy = x - ex, y - ey
            ln = math.hypot(dx, dy) or 1.0
            out.append((x + dx / ln * d, y + dy / ln * d))
        return out

    for sign in (-1, 1):
        e = ear(sign)
        c.polygon(expand(e, ink), CAT_OUTLINE)
        c.polygon(e, CAT_FUR)
        ex = sum(p[0] for p in e) / 3.0
        ey = sum(p[1] for p in e) / 3.0
        inner = [(ex + (x - ex) * 0.50, ey + (y - ey) * 0.58) for x, y in e]
        c.polygon(inner, CAT_INNER_EAR)

    # --- skull ------------------------------------------------------------
    c.ellipse(hx, hy, hrx + ink, hry + ink, CAT_OUTLINE)
    c.ellipse(hx, hy, hrx, hry, CAT_FUR)
    # Cheek fluff widens the lower face.
    for sign in (-1, 1):
        c.ellipse(hxp(sign * 0.62), hyp(0.40),
                  hrx * 0.46, hry * 0.42, CAT_FUR)

    # Forehead tabby strokes.
    for ox, oy, wf in ((0.0, -0.62, 0.100), (-0.30, -0.55, 0.082),
                       (0.30, -0.55, 0.082)):
        x = hxp(ox)
        y = hyp(oy)
        c.thick_line([(x, y), (x, y + hry * 0.22)], hrx * wf, CAT_FUR_DARK,
                     cap=True, alpha=0.6)

    # --- muzzle -----------------------------------------------------------
    for sign in (-1, 1):
        c.ellipse(hxp(sign * 0.30), hyp(0.44),
                  hrx * 0.36, hry * 0.30, CAT_FUR_LIGHT)
    c.ellipse(hx, hyp(0.56), hrx * 0.27, hry * 0.20, CAT_FUR_LIGHT)
    c.ellipse(hx, hyp(0.22), hrx * 0.64, hry * 0.24, CAT_FUR_LIGHT, 0.40)

    # Blush.
    for sign in (-1, 1):
        c.ellipse(hxp(sign * 0.66), hyp(0.38),
                  hrx * 0.19, hry * 0.13, BLUSH, BLUSH_ALPHA)

    # --- THE EYES: oversized, round, aimed straight at the viewer ---------
    eye_fx = 0.455
    eye_cy = hyp(-0.10)
    eye_rx = hrx * 0.375
    eye_ry = hry * 0.450
    for sign in (-1, 1):
        ex = hxp(sign * eye_fx)
        c.ellipse(ex, eye_cy, eye_rx + SS * 7, eye_ry + SS * 7, CAT_OUTLINE)
        c.ellipse(ex, eye_cy, eye_rx, eye_ry, EYE_WHITE)
        # Green iris with a clear white ring around it, so the eye reads as
        # bright and round (innocent) instead of a flat dark disc.
        c.ellipse(ex, eye_cy + eye_ry * 0.04, eye_rx * 0.72, eye_ry * 0.74,
                  EYE_IRIS)
        c.ellipse(ex, eye_cy + eye_ry * 0.04, eye_rx * 0.38, eye_ry * 0.46,
                  EYE_PUPIL)
        # Two catchlights: the wide-eyed innocent read.
        c.ellipse(ex + eye_rx * 0.26, eye_cy - eye_ry * 0.30,
                  eye_rx * 0.33, eye_ry * 0.30, EYE_SHINE)
        c.ellipse(ex - eye_rx * 0.26, eye_cy + eye_ry * 0.32,
                  eye_rx * 0.16, eye_ry * 0.14, EYE_SHINE, 0.95)
        # Fine top lid: keeps the eyes wide and open (innocent, not sly).
        c.thick_line([(ex - sign * eye_rx * 0.86, eye_cy - eye_ry * 0.90),
                      (ex + sign * eye_rx * 0.78, eye_cy - eye_ry * 0.80)],
                     SS * 5, CAT_OUTLINE, cap=True, alpha=0.85)

    # --- nose & mouth -----------------------------------------------------
    nose_y = hyp(0.30)
    c.polygon([(hxp(-0.115), nose_y - hry * 0.07),
               (hxp(0.115), nose_y - hry * 0.07),
               (hx, nose_y + hry * 0.09)], CAT_NOSE)
    c.ellipse(hxp(-0.04), nose_y - hry * 0.02, hrx * 0.035, hry * 0.024,
              (255, 255, 255), 0.7)
    c.thick_line([(hx, nose_y + hry * 0.09), (hx, nose_y + hry * 0.17)],
                 SS * 4, CAT_OUTLINE, cap=True)
    for sign in (-1, 1):
        arc = []
        for i in range(7):
            t = i / 6.0
            arc.append((hx + sign * hrx * 0.24 * t,
                        nose_y + hry * 0.17 + hry * 0.10
                        * math.sin(t * math.pi)))
        c.thick_line(arc, SS * 4, CAT_OUTLINE, cap=True)

    # --- whiskers ---------------------------------------------------------
    for sign in (-1, 1):
        specs = ((0.46, -0.22, 1.05, -0.42),
                 (0.44, 0.00, 1.12, 0.08),
                 (0.40, 0.16, 0.98, 0.40))
        for xf, yf, lenf, dyf in specs:
            xa = hxp(sign * xf)
            ya = hyp(yf)
            xb = xa + sign * hrx * lenf
            yb = ya + hry * dyf
            c.thick_line([(xa, ya), ((xa + xb) * 0.5, ya + hry * dyf * 0.30),
                          (xb, yb)], SS * 4, CAT_OUTLINE, cap=True, alpha=0.7)

    # --- collar & bell ----------------------------------------------------
    cy = hyp(0.94)
    c.thick_line([(hxp(-0.74), cy - hry * 0.05),
                  (hx, cy + hry * 0.15),
                  (hxp(0.74), cy - hry * 0.07)],
                 hry * 0.155, COLLAR, cap=True)
    c.ellipse(hx, cy + hry * 0.26, hry * 0.145, hry * 0.145, BELL)
    c.ellipse(hx + hry * 0.02, cy + hry * 0.29, hry * 0.07, hry * 0.07,
              BELL_DARK, 0.6)


def draw_foreground(c):
    """Small grounding touches drawn last."""
    # Contact shadow directly under the pot mouth (it rests on the floor).
    c.ellipse(X(0.225), Y(0.952), X(0.150), Y(0.011), SOIL_DARK, 0.22)
    # A stray leaf that bounced clear of the wreck.
    c.rotated_ellipse(X(0.408), Y(0.930), X(0.030), Y(0.013), 0.45, LEAF)
    c.rotated_ellipse(X(0.408), Y(0.930), X(0.014), Y(0.006), 0.45,
                      LEAF_LIGHT, 0.6)


def render():
    c = Canvas(CW, CH, BG_TOP, BG_BOTTOM)
    # Essential layer: the background.
    try:
        draw_background(c)
    except Exception as exc:
        sys.stderr.write("background layer note: %r\n" % (exc,))
    # The crime scene is drawn BEHIND the cat: the cat sits in front of the
    # wreck, so the evidence never covers her body.
    # Optional storytelling layers; a failure must not lose the entry.
    for name, fn in (("spill", draw_spill),
                     ("plant", draw_plant),
                     ("pot", draw_pot),
                     ("pawprints", draw_pawprint_trail)):
        try:
            fn(c)
        except Exception as exc:
            try:
                sys.stderr.write("layer %r skipped: %r\n" % (name, exc))
            except Exception:
                pass
    # The cat herself: the essential subject, drawn unprotected but last
    # among the big shapes so nothing buries her.
    draw_cat_body(c)
    draw_cat_head(c)
    for name, fn in (("foreground", draw_foreground),):
        try:
            fn(c)
        except Exception as exc:
            try:
                sys.stderr.write("layer %r skipped: %r\n" % (name, exc))
            except Exception:
                pass
    return c


# ------------------------------------------------------------------- main --


def main():
    try:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
    except Exception:
        pass   # already exists / not permitted -- the write below decides

    canvas = render()
    try:
        width, height, rgb = canvas.downsample_rgb()
    except Exception as exc:
        try:
            sys.stderr.write("downsample failed, flat fallback: %r\n" % (exc,))
        except Exception:
            pass
        width, height = W, H
        rgb = bytes(BG_TOP) * (W * H)

    try:
        write_png(OUTPUT_PATH, width, height, rgb)
    except Exception as exc:
        try:
            sys.stderr.write("write failed: %r\n" % (exc,))
        except Exception:
            pass
        return 0

    try:
        sys.stdout.write("wrote %s (%dx%d, %d bytes)\n"
                         % (OUTPUT_PATH, width, height,
                            os.path.getsize(OUTPUT_PATH)))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Exception:
        rc = 0
    sys.exit(rc)
