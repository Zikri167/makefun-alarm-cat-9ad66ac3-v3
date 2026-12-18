#!/usr/bin/env python3
"""World's Worst Alarm Clock: Wake the Cat.

Pure-stdlib deterministic flat-vector illustration. A red twin-bell alarm
clock screams with huge sound rings while a giant orange cat sleeps blissfully
beside it, ears relaxed. No text anywhere; the clock face uses
only dot markers and hands.
"""
import math
import os
import struct
import sys
import zlib

W = H = 1024
S = 2  # supersampling factor, box-downsampled for anti-aliasing

INK = (38, 32, 54)
WALL = (255, 226, 178)
FLOOR = (74, 116, 168)
RUG = (255, 244, 214)
RUG_IN = (255, 183, 197)
RED = (226, 44, 62)
CREAM = (255, 247, 222)
GOLD = (255, 196, 38)
ORANGE = (255, 146, 44)
ORANGE_DK = (208, 92, 26)
BELLY = (255, 226, 180)
PINK = (255, 150, 158)
NOSE = (255, 102, 132)
WHITE = (255, 255, 255)
RING = (255, 122, 40)


class Canvas:
    def __init__(self, bg):
        self.w = W * S
        self.h = H * S
        self.p = bytearray(bytes(bg) * (self.w * self.h))

    def rect(self, x0, y0, x1, y1, col):
        # Same pixel coverage as painting row by row; the clamp and the
        # row bytes are just hoisted out of the loop, and a full-width
        # rect is one contiguous slice assignment.
        xa = max(0, int(x0 * S))
        xb = min(self.w - 1, int(x1 * S) - 1)
        ya = max(0, int(y0 * S))
        yb = min(self.h, int(y1 * S))
        if xb < xa or yb <= ya:
            return
        row = bytes(col) * (xb - xa + 1)
        if xa == 0 and xb == self.w - 1:
            start = ya * self.w * 3
            self.p[start:start + len(row) * (yb - ya)] = row * (yb - ya)
            return
        p = self.p
        stride = self.w * 3
        for y in range(ya, yb):
            i = y * stride + xa * 3
            p[i:i + len(row)] = row

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        cr = math.cos(rot)
        sr = math.sin(rot)
        # Quadratic in dx for each row: A dx^2 + B dx + C <= 0.
        # The per-row formulas below are the original ones with the
        # row-independent factors hoisted (same float operations, so
        # the same span endpoints). Only the row range is tighter:
        # a rotated ellipse reaches dy = +/-sqrt((rx sin)^2+(ry cos)^2),
        # padded by a row each side so no tangent row is lost; rows
        # beyond that have a negative discriminant and paint nothing.
        A = (cr / rx) ** 2 + (sr / ry) ** 2
        kB = cr * sr / rx ** 2 - sr * cr / ry ** 2
        twoA = 2.0 * A
        ymax = math.sqrt((rx * sr) ** 2 + (ry * cr) ** 2)
        p = self.p
        w = self.w
        colb = bytes(col)
        ceil = math.ceil
        floor = math.floor
        sqrt = math.sqrt
        ya = max(0, int((cy - ymax) * S) - 1)
        yb = min(self.h, int((cy + ymax) * S) + 2)
        for yi in range(ya, yb):
            dy = yi / S - cy
            B = 2.0 * dy * kB
            Cc = (dy * sr / rx) ** 2 + (dy * cr / ry) ** 2 - 1.0
            disc = B * B - 4.0 * A * Cc
            if disc < 0:
                continue
            sq = sqrt(disc)
            x0 = ceil((cx + (-B - sq) / twoA) * S)
            x1 = floor((cx + (-B + sq) / twoA) * S)
            if x1 < 0 or x0 >= w:
                continue
            if x0 < 0:
                x0 = 0
            if x1 >= w:
                x1 = w - 1
            if x1 < x0:
                continue
            i = (yi * w + x0) * 3
            n = x1 - x0 + 1
            p[i:i + n * 3] = colb * n

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def poly(self, pts, col):
        # Edge deltas are row-independent; precomputing them keeps the
        # intersection arithmetic (and its rounding) unchanged.
        edges = []
        for i in range(len(pts)):
            xi, yi2 = pts[i]
            xj, yj = pts[i - 1]
            edges.append((xi, yi2, xj - xi, yj - yi2, yj))
        ys = [p[1] for p in pts]
        p = self.p
        w = self.w
        colb = bytes(col)
        ceil = math.ceil
        floor = math.floor
        ya = max(0, int(min(ys) * S))
        yb = min(self.h - 1, int(max(ys) * S))
        for yi in range(ya, yb + 1):
            yy = yi / S
            xs = []
            for xi, yi2, dx, dy, yj in edges:
                if (yi2 > yy) != (yj > yy):
                    xs.append(xi + (yy - yi2) * dx / dy)
            xs.sort()
            base = yi * w * 3
            for k in range(0, len(xs) - 1, 2):
                x0 = ceil(xs[k] * S)
                x1 = floor(xs[k + 1] * S)
                if x1 < 0 or x0 >= w:
                    continue
                if x0 < 0:
                    x0 = 0
                if x1 >= w:
                    x1 = w - 1
                if x1 < x0:
                    continue
                i = base + x0 * 3
                n = x1 - x0 + 1
                p[i:i + n * 3] = colb * n

    def line(self, x0, y0, x1, y1, w, col):
        d = math.hypot(x1 - x0, y1 - y0) or 1.0
        nx = -(y1 - y0) / d * w / 2.0
        ny = (x1 - x0) / d * w / 2.0
        self.poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                   (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], col)
        self.circle(x0, y0, w / 2.0, col)
        self.circle(x1, y1, w / 2.0, col)

    def arc(self, cx, cy, r, a0, a1, w, col, ry=None):
        ry = r if ry is None else ry
        n = max(24, int(abs(a1 - a0) * max(r, ry) / 3.0))
        circle = self.circle
        cos = math.cos
        sin = math.sin
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            circle(cx + r * cos(a), cy + ry * sin(a), w / 2.0, col)

    def curve(self, pts, w, col):
        n = 140
        circle = self.circle
        for i in range(n + 1):
            t = i / n
            if len(pts) == 3:
                x = (1 - t) ** 2 * pts[0][0] + 2 * (1 - t) * t * pts[1][0] + t * t * pts[2][0]
                y = (1 - t) ** 2 * pts[0][1] + 2 * (1 - t) * t * pts[1][1] + t * t * pts[2][1]
            else:
                x = ((1 - t) ** 3 * pts[0][0] + 3 * (1 - t) ** 2 * t * pts[1][0]
                     + 3 * (1 - t) * t * t * pts[2][0] + t ** 3 * pts[3][0])
                y = ((1 - t) ** 3 * pts[0][1] + 3 * (1 - t) ** 2 * t * pts[1][1]
                     + 3 * (1 - t) * t * t * pts[2][1] + t ** 3 * pts[3][1])
            circle(x, y, w / 2.0, col)

    def save(self, path):
        # 2x2 box downsample, computed a row at a time with big-int
        # lane arithmetic instead of a per-pixel loop. Each of the four
        # sub-pixels is spread into 16-bit lanes (its bytes land on the
        # even positions, zeros between), so adding the four expanded
        # rows as integers sums every channel independently with no
        # carry between lanes (max lane sum 4*255 fits easily). After
        # >> 2 the averaged value sits in each lane's low byte; bits
        # shifted in from the next lane land in the high byte, which
        # the [::2] slice discards. Same (a+b+c+d)>>2 per channel as
        # the naive loop, byte for byte.
        p = self.p
        stride = self.w * 3
        exp_len = W * 3 * 2
        rows = []
        for y in range(H):
            base = (y * 2) * stride
            r0 = p[base:base + stride]
            r1 = p[base + stride:base + 2 * stride]
            ea = bytearray(exp_len)
            eb = bytearray(exp_len)
            ec = bytearray(exp_len)
            ed = bytearray(exp_len)
            ea[0::6] = r0[0::6]
            ea[2::6] = r0[1::6]
            ea[4::6] = r0[2::6]
            eb[0::6] = r0[3::6]
            eb[2::6] = r0[4::6]
            eb[4::6] = r0[5::6]
            ec[0::6] = r1[0::6]
            ec[2::6] = r1[1::6]
            ec[4::6] = r1[2::6]
            ed[0::6] = r1[3::6]
            ed[2::6] = r1[4::6]
            ed[4::6] = r1[5::6]
            total = (int.from_bytes(ea, "little")
                     + int.from_bytes(eb, "little")
                     + int.from_bytes(ec, "little")
                     + int.from_bytes(ed, "little")) >> 2
            rows.append(b"\x00" + total.to_bytes(exp_len, "little")[::2])
        raw = b"".join(rows)

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data
                    + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(raw, 9))
               + chunk(b"IEND", b""))
        with open(path, "wb") as fh:
            fh.write(png)


def oellipse(c, cx, cy, rx, ry, col, ow=10, rot=0.0):
    c.ellipse(cx, cy, rx + ow, ry + ow, INK, rot)
    c.ellipse(cx, cy, rx, ry, col, rot)


def opoly(c, pts, col, ow=10):
    c.poly(pts, col)
    for i in range(len(pts)):
        a = pts[i]
        b = pts[(i + 1) % len(pts)]
        c.line(a[0], a[1], b[0], b[1], ow, INK)


def bubble(c, x, y, r):
    c.circle(x, y, r + 6, INK)
    c.circle(x, y, r, WHITE)
    c.circle(x - r * 0.35, y - r * 0.35, r * 0.26, (205, 238, 255))


def sweat_drop(c, cx, cy, size, lean):
    # A teardrop flung off the clock: pointed tip trailing back toward
    # the bell, round belly leading. `lean` tilts the whole drop.
    cr = math.cos(lean)
    sr = math.sin(lean)

    def place(dx, dy):
        return (cx + dx * cr - dy * sr, cy + dx * sr + dy * cr)

    tip = place(0, -size * 1.55)
    left = place(-size * 0.78, size * 0.28)
    right = place(size * 0.78, size * 0.28)
    opoly(c, [tip, right, left], (116, 198, 255), 7)
    belly = place(0, size * 0.30)
    c.ellipse(belly[0], belly[1], size * 0.80, size * 0.72,
              (116, 198, 255), rot=lean)
    c.arc(belly[0], belly[1], size * 0.80, 0.05 * math.pi,
          0.95 * math.pi, 7, INK, ry=size * 0.72)
    shine = place(-size * 0.30, size * 0.05)
    c.circle(shine[0], shine[1], size * 0.20, WHITE)


def paw(c, cx, cy, rx, ry, rot=0.0):
    oellipse(c, cx, cy, rx, ry, ORANGE, 10, rot)
    cr = math.cos(rot)
    sr = math.sin(rot)
    for t in (-0.42, 0.0, 0.42):
        # toe lines near the front edge of the paw
        x0 = cx + t * rx * cr + ry * 0.18 * sr
        y0 = cy + t * rx * sr - ry * 0.18 * cr
        x1 = cx + t * rx * cr + ry * 0.72 * sr
        y1 = cy + t * rx * sr - ry * 0.72 * cr
        c.line(x0, y0, x1, y1, 7, ORANGE_DK)


def draw():
    c = Canvas(WALL)
    # ---- room: clean two-tone backdrop, morning window, rug ----
    c.rect(0, 0, 1024, 772, WALL)
    c.rect(0, 772, 1024, 1024, FLOOR)
    c.line(0, 772, 1024, 772, 10, INK)
    # plain warm wall keeps the two expressions the whole story
    # rug
    oellipse(c, 512, 892, 448, 104, RUG, 8)
    c.ellipse(512, 892, 372, 78, RUG_IN)

    # ---- sound rings bursting from the clock (behind everything) ----
    for r, wdt in ((258, 24), (338, 24), (418, 24)):
        c.arc(292, 540, r, -0.98, 0.98, wdt, RING)
        c.arc(292, 540, r, math.pi - 0.98, math.pi + 0.98, wdt, RING)

    # ---- alarm clock, left, screaming ----
    # legs: one planted, one kicked up mid-shake
    c.line(196, 742, 142, 858, 22, INK)
    c.circle(138, 864, 24, INK)
    c.line(392, 742, 448, 820, 22, INK)
    c.circle(456, 826, 24, INK)
    # bells
    c.line(232, 372, 188, 318, 18, INK)
    c.line(356, 372, 400, 318, 18, INK)
    oellipse(c, 172, 292, 102, 66, GOLD, 11, rot=-0.62)
    oellipse(c, 416, 292, 102, 66, GOLD, 11, rot=0.62)
    # bell shine + hammer knob between bells
    c.ellipse(140, 268, 42, 20, (255, 228, 130), rot=-0.62)
    c.ellipse(448, 268, 42, 20, (255, 228, 130), rot=0.62)
    c.circle(294, 252, 28, GOLD)
    c.arc(294, 252, 28, 0, 6.29, 9, INK)
    # body + face
    oellipse(c, 294, 552, 212, 212, RED, 12)
    oellipse(c, 294, 552, 166, 166, CREAM, 9)
    # dot markers only, no numerals
    for k in range(12):
        a = k * math.pi / 6.0
        c.circle(294 + 140 * math.cos(a), 552 + 140 * math.sin(a),
                 10 if k % 3 == 0 else 7, INK)
    # hands: straight up and to the right, centre pin
    c.line(294, 552, 294, 448, 14, INK)
    c.line(294, 552, 384, 600, 14, INK)
    # squeezed-shut screaming eyes (angled chevrons) + strained brows
    for s in (-1, 1):
        ex = 294 + s * 78
        c.line(ex - s * 34, 486, ex + s * 30, 522, 15, INK)
        c.line(ex - s * 34, 558, ex + s * 30, 522, 15, INK)
    # wide open screaming mouth with tongue
    oellipse(c, 294, 642, 62, 58, (122, 24, 46), 9)
    c.ellipse(294, 668, 38, 28, (255, 122, 152))
    c.circle(294, 552, 16, RED)
    c.arc(294, 552, 16, 0, 6.29, 7, INK)
    # the bells are shaking themselves apart: short vibration ticks
    # hugging each bell, and sweat drops flying off from the effort
    for (x0, y0, x1, y1) in ((84, 238, 54, 218), (108, 196, 88, 162),
                             (504, 238, 534, 218), (480, 196, 500, 162)):
        c.line(x0, y0, x1, y1, 9, INK)
    sweat_drop(c, 150, 128, 27, -0.45)
    sweat_drop(c, 438, 122, 24, 0.50)
    sweat_drop(c, 58, 408, 23, -1.05)

    # ---- giant sleeping cat, right, utterly unbothered ----
    # tail curling up the cat's right side, base hidden behind the body
    c.curve([(918, 836), (982, 790), (978, 648), (946, 566)], 66, INK)
    c.curve([(918, 836), (982, 790), (978, 648), (946, 566)], 48, ORANGE)
    for (x, y) in ((972, 724), (966, 646), (952, 588)):
        c.line(x - 18, y, x + 16, y - 8, 13, ORANGE_DK)
    # slumped loaf body: wider and flatter than it is tall, sagging
    # down into the rug with the belly puddled low
    oellipse(c, 740, 706, 252, 154, ORANGE, 12, rot=0.03)
    c.ellipse(744, 766, 150, 82, BELLY, rot=0.03)
    # hind paws splayed outward at the base, totally limp
    paw(c, 588, 846, 90, 47, rot=-0.14)
    paw(c, 884, 846, 90, 47, rot=0.14)
    # The whole head nods sideways and sinks into the body, fast
    # asleep. Every feature is placed in head-local coordinates and
    # rotated by the same nod so the face tilts as one piece.
    hx, hy = 752, 492
    nod = 0.15
    cn = math.cos(nod)
    sn = math.sin(nod)

    def hp(dx, dy):
        return (hx + dx * cn - dy * sn, hy + dx * sn + dy * cn)

    # the ear nearer the noise stays up behind the head
    opoly(c, [hp(-82, -84), hp(-142, -208), hp(-188, -52)], ORANGE, 10)
    opoly(c, [hp(-102, -94), hp(-136, -166), hp(-162, -78)], PINK, 5)
    # head resting low over the body, tipped in its sleep
    oellipse(c, hx, hy, 174, 154, ORANGE, 11, rot=nod)
    for dx in (-62, 0, 62):
        a = hp(dx, -136)
        b = hp(dx * 0.82, -80)
        c.line(a[0], a[1], b[0], b[1], 14, ORANGE_DK)
    # the far ear has given up entirely: folded flat, hanging limp
    # down over the side of the head, tip pointing at the floor
    opoly(c, [hp(92, -124), hp(188, -72), hp(200, 28), hp(148, -30)],
          ORANGE, 10)
    opoly(c, [hp(122, -98), hp(176, -64), hp(184, 6), hp(150, -36)],
          PINK, 5)
    # blissfully closed eyes, following the tilt of the head
    for dx in (-66, 66):
        e = hp(dx, 0)
        c.arc(e[0], e[1], 36, 0.12 * math.pi + nod,
              0.88 * math.pi + nod, 12, INK, ry=26)
    # muzzle, nose, tiny contented mouth
    m = hp(0, 74)
    c.ellipse(m[0], m[1], 82, 56, BELLY, rot=nod)
    opoly(c, [hp(-22, 46), hp(22, 46), hp(0, 74)], NOSE, 6)
    for dx in (-24, 24):
        e = hp(dx, 74)
        c.arc(e[0], e[1], 24, nod, math.pi + nod, 9, INK, ry=19)
    for dx in (-116, 116):
        e = hp(dx, 62)
        c.ellipse(e[0], e[1], 34, 20, PINK, rot=nod)
    for s in (-1, 1):
        a = hp(s * 104, 44)
        b = hp(s * 188, 26)
        c.line(a[0], a[1], b[0], b[1], 7, INK)
        a = hp(s * 104, 74)
        b = hp(s * 184, 90)
        c.line(a[0], a[1], b[0], b[1], 7, INK)
    # sleep bubbles rising above the head, clear of ears and face
    bubble(c, 796, 252, 21)
    bubble(c, 862, 186, 33)
    bubble(c, 942, 108, 45)
    return c


def main():
    if len(sys.argv) > 1:
        path = sys.argv[1]
    elif os.path.isdir("/output"):
        path = "/output/entry.png"
    else:
        path = "./entry.png"
    draw().save(path)


if __name__ == "__main__":
    main()
