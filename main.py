#!/usr/bin/env python3
"""Sofa Fluff Denial — a proud golden retriever, an exploded cushion, zero remorse.

Pure-stdlib programmatic cartoon: a tiny scanline rasterizer (ellipses,
polygons, rounded rects, thick strokes, a 5x7 bitmap font) draws the scene
at 2x and box-downsamples to a 1024x1024 PNG written with zlib+struct.
No PIL, no randomness — byte-for-byte deterministic.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersample factor for anti-aliased edges
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)

INK = (43, 32, 24)
WALL_TOP = (250, 222, 178)
WALL_BOT = (244, 196, 143)
FLOOR = (176, 118, 72)
FLOOR_D = (150, 96, 56)
RUG = (216, 84, 74)
RUG_D = (188, 62, 58)
CREAM = (255, 246, 226)
FLUFF = (255, 252, 244)
FLUFF_SH = (226, 222, 210)
TEAL = (31, 111, 120)
TEAL_L = (47, 140, 148)
TEAL_D = (20, 78, 88)
HOLE = (16, 44, 52)
GOLD = (232, 164, 62)
GOLD_L = (246, 192, 96)
GOLD_D = (196, 126, 40)
EAR = (172, 104, 38)
PINK = (244, 150, 140)
NOSE = (56, 36, 30)
WHITE = (255, 255, 255)


def _span(y, xa, xb, c):
    """Fill one supersampled scanline span [xa, xb] with colour c."""
    if y < 0 or y >= SH:
        return
    xa = max(0, xa)
    xb = min(SW - 1, xb)
    if xb < xa:
        return
    i = (y * SW + xa) * 3
    buf[i:i + (xb - xa + 1) * 3] = bytes(c) * (xb - xa + 1)


def rect(x0, y0, x1, y1, c):
    for y in range(int(y0 * SS), int(y1 * SS) + 1):
        _span(y, int(x0 * SS), int(x1 * SS), c)


def ellipse(cx, cy, rx, ry, c, rot=0.0):
    if rot == 0.0:
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            t = ((yy / SS - cy) / ry) ** 2
            if t >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t)
            _span(yy, int((cx - dx) * SS), int((cx + dx) * SS), c)
        return
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)
    ext = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2) + 2
    exty = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2) + 2
    for yy in range(int((cy - exty) * SS), int((cy + exty) * SS) + 1):
        dy = yy / SS - cy
        # solve quadratic for the row's x-extent in rotated space
        A = (ca / rx) ** 2 + (sa / ry) ** 2
        B = 2 * dy * ca * sa * (1 / rx ** 2 - 1 / ry ** 2)
        C = dy * dy * ((sa / rx) ** 2 + (ca / ry) ** 2) - 1
        disc = B * B - 4 * A * C
        if disc < 0:
            continue
        sq = math.sqrt(disc)
        _span(yy, int((cx + (-B - sq) / (2 * A)) * SS),
              int((cx + (-B + sq) / (2 * A)) * SS), c)


def oellipse(cx, cy, rx, ry, c, rot=0.0, ow=5):
    ellipse(cx, cy, rx + ow / 2, ry + ow / 2, INK, rot)
    ellipse(cx, cy, rx - ow / 2, ry - ow / 2, c, rot)


def circle(cx, cy, r, c):
    ellipse(cx, cy, r, r, c)


def poly(pts, c):
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
        y = yy / SS
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(yy, int(xs[i] * SS), int(xs[i + 1] * SS), c)


def line(x1, y1, x2, y2, c, w=6):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * SS / max(1.0, w)))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, c)


def opoly(pts, c, ow=6):
    poly(pts, c)
    n = len(pts)
    for i in range(n):
        line(pts[i][0], pts[i][1], pts[(i + 1) % n][0],
             pts[(i + 1) % n][1], INK, ow)


def rrect(x0, y0, x1, y1, r, c):
    for yy in range(int(y0 * SS), int(y1 * SS) + 1):
        y = yy / SS
        inset = 0.0
        if y < y0 + r:
            d = (y0 + r) - y
            inset = r - math.sqrt(max(0.0, r * r - d * d))
        elif y > y1 - r:
            d = y - (y1 - r)
            inset = r - math.sqrt(max(0.0, r * r - d * d))
        _span(yy, int((x0 + inset) * SS), int((x1 - inset) * SS), c)


def orrect(x0, y0, x1, y1, r, c, ow=6):
    rrect(x0 - ow / 2, y0 - ow / 2, x1 + ow / 2, y1 + ow / 2, r + ow / 2, INK)
    rrect(x0 + ow / 2, y0 + ow / 2, x1 - ow / 2, y1 - ow / 2,
          max(1, r - ow / 2), c)


def arc(cx, cy, rx, ry, a0, a1, c, w=6):
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 4))
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        circle(cx + rx * math.cos(a), cy + ry * math.sin(a), w / 2, c)


def cloud(cx, cy, r):
    """A puff of cushion fluff: overlapping lobes, one shared outline."""
    lobes = [(0, 0, 1.0), (-0.75, 0.18, 0.68), (0.78, 0.15, 0.72),
             (-0.35, -0.42, 0.62), (0.38, -0.4, 0.66), (0.05, 0.38, 0.7)]
    for dx, dy, s in lobes:
        circle(cx + dx * r, cy + dy * r, r * s + 3.5, INK)
    for dx, dy, s in lobes:
        circle(cx + dx * r, cy + dy * r, r * s - 1, FLUFF)
    ellipse(cx, cy + r * 0.42, r * 0.62, r * 0.3, FLUFF_SH)
    ellipse(cx - r * 0.3, cy - r * 0.35, r * 0.34, r * 0.2, WHITE)


# 5x7 bitmap font (only the glyphs the speech bubble needs)
FONT = {
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "?": ["01110", "10001", "00001", "00010", "00100", "00000", "00100"],
}


def text(cx, cy, s, scale, c=INK):
    w = len(s) * 6 * scale - scale
    x = cx - w / 2
    for ch in s:
        glyph = FONT[ch]
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == "1":
                    rect(x + col * scale, cy + row * scale,
                         x + (col + 1) * scale - 0.6,
                         cy + (row + 1) * scale - 0.6, c)
        x += 6 * scale


def background():
    for y in range(0, 770):
        t = y / 770
        c = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                  for i in range(3))
        rect(0, y, W, y + 1, c)
    rect(0, 770, W, H, FLOOR)
    for x in range(-200, W + 200, 170):          # floorboard seams
        line(x, 770, x - 90, H, FLOOR_D, 5)
    line(0, 770, W, 770, INK, 6)
    # crooked picture frame, knocked askew by the blast
    opoly([(96, 118), (316, 84), (342, 268), (122, 302)], (146, 96, 56), 7)
    poly([(122, 140), (296, 112), (316, 248), (142, 276)], CREAM)
    # a framed bone portrait, tilted by the blast
    line(168, 222, 272, 168, INK, 40)
    line(168, 222, 272, 168, GOLD_L, 28)
    for bx, by in [(156, 208), (176, 238), (264, 152), (284, 182)]:
        circle(bx, by, 21, INK)
        circle(bx, by, 15, GOLD_L)
    # rug
    oellipse(512, 892, 440, 118, RUG, ow=7)
    ellipse(512, 892, 372, 92, RUG_D)
    ellipse(512, 892, 300, 68, RUG)


def sofa():
    # back + cushions
    orrect(118, 306, 906, 648, 64, TEAL, ow=8)
    orrect(152, 342, 462, 566, 42, TEAL_L, ow=6)
    orrect(562, 342, 872, 566, 42, TEAL_L, ow=6)
    for bx, by in [(240, 420), (380, 420), (640, 420), (790, 420)]:
        circle(bx, by, 9, TEAL_D)                # cushion buttons
    # the crime scene: torn centre cushion, dark hollow, fabric flaps
    oellipse(512, 478, 158, 118, HOLE, ow=7)
    opoly([(392, 392), (470, 352), (448, 452), (378, 470)], TEAL_L, 6)
    opoly([(632, 392), (556, 350), (578, 454), (648, 468)], TEAL_L, 6)
    opoly([(430, 572), (512, 606), (596, 570), (560, 512), (464, 514)],
          TEAL, 6)
    # jagged tears in both side cushions, stuffing spilling out
    opoly([(196, 452), (252, 424), (262, 478), (318, 452), (330, 528),
           (268, 512), (252, 560), (206, 522)], HOLE, 6)
    opoly([(828, 452), (772, 424), (762, 478), (706, 452), (694, 528),
           (756, 512), (772, 560), (818, 522)], HOLE, 6)
    opoly([(150, 640), (214, 616), (226, 684), (164, 706)], HOLE, 6)
    # tears across the seat front, either side of the culprit
    opoly([(228, 700), (292, 676), (306, 736), (352, 712), (344, 772),
           (276, 752), (252, 782), (224, 748)], HOLE, 6)
    opoly([(796, 700), (732, 676), (718, 736), (672, 712), (680, 772),
           (748, 752), (772, 782), (800, 748)], HOLE, 6)
    # seat base + sunken middle
    orrect(150, 596, 874, 786, 44, TEAL, ow=8)
    ellipse(512, 664, 210, 62, TEAL_D)
    ellipse(512, 652, 196, 54, HOLE)
    # armrests
    orrect(66, 472, 236, 772, 58, TEAL_L, ow=8)
    orrect(788, 472, 958, 772, 58, TEAL_L, ow=8)
    ellipse(151, 512, 62, 30, TEAL)
    ellipse(873, 512, 62, 30, TEAL)
    rect(120, 786, 158, 826, INK)                # legs
    rect(866, 786, 904, 826, INK)


def dog():
    # tail thumping the floor, delighted with itself
    arc(716, 806, 164, 98, -42, 64, INK, 48)
    arc(716, 806, 164, 98, -42, 64, GOLD_D, 36)
    arc(716, 806, 164, 98, 34, 64, CREAM, 32)
    for a in (-58, -40, -22):                    # wag marks
        arc(716, 806, 214, 140, a, a + 9, INK, 7)
    # haunches + proud puffed chest
    oellipse(512, 806, 238, 148, GOLD, ow=8)
    oellipse(512, 646, 176, 216, GOLD, ow=8)
    ellipse(512, 676, 112, 158, CREAM)
    ellipse(512, 600, 84, 96, (255, 250, 238))
    # front legs planted like a statue of innocence
    orrect(386, 700, 472, 892, 34, GOLD_L, ow=7)
    orrect(552, 700, 638, 892, 34, GOLD_L, ow=7)
    oellipse(432, 902, 58, 34, GOLD_L, ow=7)     # paws
    oellipse(592, 902, 58, 34, GOLD_L, ow=7)
    oellipse(316, 888, 66, 36, GOLD, ow=7)       # hind paws splayed
    oellipse(708, 888, 66, 36, GOLD, ow=7)
    for px in (412, 432, 452, 572, 592, 612):
        line(px, 884, px, 906, GOLD_D, 6)        # toe lines
    # ears first, then the big innocent head
    oellipse(352, 404, 58, 138, EAR, rot=16, ow=7)
    oellipse(672, 404, 58, 138, EAR, rot=-16, ow=7)
    ellipse(360, 420, 30, 96, GOLD_D, rot=16)
    ellipse(664, 420, 30, 96, GOLD_D, rot=-16)
    oellipse(512, 386, 182, 160, GOLD, ow=8)
    ellipse(512, 300, 120, 62, GOLD_L)           # forehead light
    # muzzle, nose, and a smug little side-smile
    oellipse(512, 462, 100, 68, CREAM, ow=6)
    oellipse(512, 428, 40, 28, NOSE, ow=5)
    ellipse(498, 418, 13, 8, (140, 110, 100))
    line(512, 454, 512, 478, INK, 7)
    arc(512, 462, 62, 40, 18, 96, INK, 8)        # smile curls to one side
    arc(512, 462, 62, 40, 96, 150, INK, 6)
    oellipse(566, 502, 20, 30, PINK, rot=-24, ow=5)   # tongue tip escaping
    line(566, 484, 572, 516, (214, 110, 104), 5)
    # eyes sliding sideways — definitely not looking at the sofa
    for ex in (442, 582):
        oellipse(ex, 362, 36, 42, WHITE, ow=6)
        circle(ex + 17, 368, 17, INK)
        circle(ex + 23, 360, 6, WHITE)
    arc(442, 330, 46, 30, 200, 335, INK, 10)     # one brow raised high…
    line(546, 322, 620, 314, INK, 10)            # …the other flat & calm
    ellipse(392, 446, 34, 20, PINK)              # blush
    ellipse(632, 446, 34, 20, PINK)
    # the evidence: a chunk of cushion worn as a hat
    opoly([(428, 252), (596, 214), (630, 292), (462, 330)], TEAL_L, 7)
    poly([(452, 262), (584, 232), (604, 282), (474, 312)], TEAL)
    for sx in range(470, 590, 26):               # cushion stitching
        line(sx, 292 - (sx - 470) // 6, sx + 13, 288 - (sx - 470) // 6,
             CREAM, 5)
    cloud(618, 226, 34)
    cloud(446, 262, 26)


def fluff_storm():
    # bursting out of the sofa, drifting down, piled on the floor
    for cx, cy, r in [(286, 322, 48), (738, 330, 50), (196, 520, 62),
                      (838, 540, 66), (262, 500, 44), (762, 500, 44),
                      (140, 700, 58), (892, 712, 60), (214, 842, 62),
                      (812, 846, 64), (512, 964, 52), (118, 884, 52),
                      (916, 892, 54), (356, 952, 48), (676, 956, 50)]:
        cloud(cx, cy, r)
    # small drifting tufts with motion ticks
    for cx, cy, r in [(238, 210, 26), (548, 150, 24), (872, 300, 28),
                      (150, 392, 24), (770, 646, 26), (262, 648, 24)]:
        cloud(cx, cy, r)
    for x, y in [(196, 176), (596, 116), (906, 250), (112, 350)]:
        line(x, y, x - 26, y - 18, INK, 6)
        line(x + 14, y + 22, x - 16, y + 6, INK, 6)
    # fluff stuck to the culprit: ear, chest, paw, nose
    cloud(330, 512, 30)
    cloud(612, 690, 28)
    cloud(592, 892, 26)
    cloud(548, 414, 17)
    # guilty paw prints trailing away in spilled stuffing
    for px, py, s in [(742, 952, 1.0), (806, 978, 0.9), (676, 982, 0.85)]:
        ellipse(px, py, 20 * s, 15 * s, FLUFF_SH)
        for dx in (-18, -6, 6, 18):
            circle(px + dx * s, py - 20 * s, 7 * s, FLUFF_SH)


def boing():
    """A spring escapes the left cushion, drawn over the fluff."""
    pts = []
    for i in range(41):
        t = i / 40
        pts.append((282 - 96 * t + 30 * math.sin(t * math.pi * 7),
                    486 - 196 * t))
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], INK, 14)
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
             (178, 186, 196), 8)


def speech():
    opoly([(700, 196), (648, 268), (742, 212)], WHITE, 7)
    orrect(636, 48, 986, 208, 40, WHITE, ow=8)
    text(811, 72, "WHAT", 8)
    text(811, 140, "FLUFF?", 8)


def write_png(path):
    # box-downsample SSxSS -> 1024x1024
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                i = ((y * SS + dy) * SW + x * SS) * 3
                for dx in range(SS):
                    j = i + dx * 3
                    r += buf[j]
                    g += buf[j + 1]
                    b += buf[j + 2]
            o = (y * W + x) * 3
            n = SS * SS
            out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
    raw = b"".join(b"\x00" + bytes(out[y * W * 3:(y + 1) * W * 3])
                   for y in range(H))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    background()
    sofa()
    dog()
    fluff_storm()
    boing()
    speech()
    path = os.environ.get("ENTRY_OUT", "/output/entry.png")
    size = write_png(path)
    print(f"wrote {path}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
