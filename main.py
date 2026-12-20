"""Caught Red-Handed: The Guilty Cat.

Deterministic, standard-library-only program. It rasterises one flat-vector
scene at 2x and box-downsamples it, then writes a 1024x1024 PNG with its own
encoder: a huge orange cat, ears flat and eyes sliding away from the red mug
its coffee-stained paw is still touching, over the caption I WAS NEVER HERE.
"""

import math
import os
import struct
import sys
import zlib

S = 2                      # supersample factor for anti-aliased edges
W = H = 1024               # final image size (gate: at most 1024x1024)
CW, CH = W * S, H * S      # canvas size

TEAL = (13, 77, 92)
TEAL_DARK = (9, 58, 71)
TABLE = (243, 222, 184)
TABLE_LINE = (222, 193, 148)
ORANGE = (242, 140, 40)
ORANGE_DARK = (199, 99, 22)
CREAM = (255, 241, 214)
PINK = (244, 143, 160)
RED = (215, 38, 61)
RED_DARK = (165, 24, 46)
COFFEE = (74, 40, 20)
COFFEE_LIGHT = (122, 72, 36)
WHITE = (255, 255, 255)
INK = (38, 30, 34)
SWEAT = (140, 216, 240)
NAVY = (18, 24, 48)


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        i = (y * CW + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, color):
        for yy in range(int(y * S), int((y + h) * S)):
            self._span(yy, int(x * S), int((x + w) * S) - 1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(yy, int(cx - dx), int(cx + dx), color)

    def polygon(self, points, color):
        pts = [(x * S, y * S) for x, y in points]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for a, b in zip(nodes[::2], nodes[1::2]):
                self._span(yy, int(a), int(b), color)

    def thick_line(self, x1, y1, x2, y2, width, color):
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                         width / 2, width / 2, color)

    def ring(self, cx, cy, rx, ry, width, color):
        self.ellipse(cx, cy, rx, ry, color)
        self.ellipse(cx, cy, rx - width, ry - width, TEAL)

    def downsample(self):
        out = bytearray(W * H * 3)
        src, stride = self.px, CW * 3
        for y in range(H):
            r0 = (2 * y) * stride
            r1 = r0 + stride
            o = y * W * 3
            for x in range(W):
                i = x * 6
                j = o + x * 3
                out[j] = (src[r0 + i] + src[r0 + i + 3] +
                          src[r1 + i] + src[r1 + i + 3]) >> 2
                out[j + 1] = (src[r0 + i + 1] + src[r0 + i + 4] +
                              src[r1 + i + 1] + src[r1 + i + 4]) >> 2
                out[j + 2] = (src[r0 + i + 2] + src[r0 + i + 5] +
                              src[r1 + i + 2] + src[r1 + i + 5]) >> 2
        return out


# 5x7 bitmap letters for the caption, '#' = ink.
FONT = {
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "N": ["#...#", "##..#", "##..#", "#.#.#", "#..##", "#..##", "#...#"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    " ": ["....."] * 7,
}


def draw_caption(c, text):
    scale = 9
    width = len(text) * 6 * scale - scale
    x0 = (W - width) // 2
    y0 = 948
    for n, ch in enumerate(text):
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, cell in enumerate(row):
                if cell == "#":
                    c.rect(x0 + (n * 6 + gx) * scale, y0 + gy * scale,
                           scale, scale, WHITE)


def scene():
    c = Canvas()
    # Wall and table.
    c.rect(0, 0, W, H, TEAL)
    c.rect(0, 700, W, 324, TABLE)
    c.rect(0, 700, W, 10, TABLE_LINE)
    for x in range(60, W, 170):
        c.rect(x, 712, 5, 200, TABLE_LINE)

    # Tail curling out left, striped, tip up like a question mark.
    c.thick_line(150, 830, 70, 700, 64, ORANGE)
    c.thick_line(70, 700, 86, 560, 60, ORANGE)
    c.thick_line(86, 560, 150, 500, 54, ORANGE)
    for x, y in [(96, 748), (72, 648), (92, 560)]:
        c.ellipse(x, y, 34, 16, ORANGE_DARK)

    # Body: one huge seated mass filling the left two thirds.
    c.ellipse(370, 690, 300, 270, ORANGE)
    c.ellipse(370, 730, 180, 200, CREAM)          # belly
    c.ellipse(215, 905, 120, 52, ORANGE)          # haunch / foot left
    c.ellipse(215, 918, 96, 36, CREAM)
    for dx in (-46, 0, 46):                       # toe beans lines
        c.thick_line(215 + dx, 896, 215 + dx, 922, 7, ORANGE_DARK)

    # Extended arm to the mug, drawn before the head so the shoulder tucks in.
    c.thick_line(560, 700, 716, 712, 92, ORANGE)
    c.thick_line(640, 710, 716, 712, 92, ORANGE_DARK)
    c.thick_line(640, 704, 710, 708, 74, ORANGE)

    # Flattened ears, pressed sideways in guilt.
    c.polygon([(168, 268), (44, 330), (150, 402)], ORANGE)
    c.polygon([(172, 300), (92, 332), (158, 378)], PINK)
    c.polygon([(572, 268), (696, 330), (590, 402)], ORANGE)
    c.polygon([(568, 300), (648, 332), (582, 378)], PINK)

    # Head.
    c.ellipse(370, 400, 258, 238, ORANGE)
    c.ellipse(370, 512, 150, 104, CREAM)          # muzzle
    for dx, dy, rx in [(-92, 232, 16), (0, 220, 18), (92, 232, 16)]:
        c.ellipse(370 + dx, dy, rx, 34, ORANGE_DARK)   # forehead stripes
    for sx in (-1, 1):                            # cheek stripes
        for dy in (452, 500):
            c.thick_line(370 + sx * 238, dy, 370 + sx * 176, dy + 14,
                         15, ORANGE_DARK)

    # Raised, slanted guilty brows.
    c.thick_line(196, 300, 306, 268, 20, ORANGE_DARK)
    c.thick_line(544, 300, 434, 268, 20, ORANGE_DARK)

    # Huge eyes, pupils slid hard away from the mug (to the left and up).
    for cx in (262, 478):
        c.ellipse(cx, 390, 76, 90, WHITE)
        c.ellipse(cx - 40, 362, 29, 40, INK)
        c.ellipse(cx - 50, 346, 10, 14, WHITE)
    # Nose and a tiny, tight, lying mouth.
    c.polygon([(338, 486), (402, 486), (370, 522)], PINK)
    c.thick_line(370, 522, 370, 544, 8, INK)
    for (x1, y1), (x2, y2) in [((318, 552), (344, 564)), ((344, 564), (370, 552)),
                               ((370, 552), (396, 564)), ((396, 564), (422, 550))]:
        c.thick_line(x1, y1, x2, y2, 8, INK)
    # Whiskers, drooping.
    for sx in (-1, 1):
        for dy, droop in [(492, 26), (524, 40), (556, 54)]:
            c.thick_line(370 + sx * 108, dy, 370 + sx * 268, dy + droop,
                         7, CREAM)
    # Cold sweat drops flying off the head.
    for x, y, r in [(96, 210, 22), (660, 196, 26), (716, 300, 18)]:
        c.polygon([(x, y - r * 2), (x - r, y + r), (x + r, y + r)], SWEAT)
        c.ellipse(x, y + r // 2, r, r, SWEAT)

    # Innocent paw pressed to its own chest: "who, me?"
    c.ellipse(300, 706, 66, 88, ORANGE)
    c.ellipse(300, 744, 44, 40, CREAM)
    for dx in (-28, 0, 28):
        c.thick_line(300 + dx, 700, 300 + dx, 730, 7, ORANGE_DARK)

    # Coffee puddle first, so the mug and paw sit in it.
    c.ellipse(806, 856, 216, 62, COFFEE)
    c.ellipse(726, 830, 120, 40, COFFEE)
    c.ellipse(806, 846, 150, 38, COFFEE_LIGHT)
    for x, y, r in [(612, 884, 20), (962, 800, 16), (986, 884, 24),
                    (668, 806, 13), (918, 916, 15)]:
        c.ellipse(x, y, r, r * 2 // 3, COFFEE)

    # The freshly knocked-over mug: a red cylinder on its side, open mouth
    # to the right, handle flung up, coffee pouring from the mouth.
    c.ring(764, 662, 58, 36, 17, RED)
    c.ellipse(764, 662, 41, 19, TEAL)
    c.polygon([(706, 696), (902, 684), (902, 836), (706, 824)], RED)
    c.polygon([(706, 776), (902, 764), (902, 836), (706, 824)], RED_DARK)
    c.ellipse(706, 760, 30, 64, RED_DARK)         # base of the mug
    c.ellipse(706, 760, 18, 48, RED)
    c.ellipse(902, 760, 38, 76, RED_DARK)         # open mouth rim
    c.ellipse(902, 760, 26, 60, COFFEE)           # coffee inside the mouth
    c.ellipse(896, 724, 12, 26, COFFEE_LIGHT)
    c.thick_line(920, 806, 936, 862, 18, COFFEE)  # pour into the puddle
    c.ellipse(938, 872, 16, 14, COFFEE)
    # The guilty paw, still pressing on top of the mug, stained with coffee.
    c.ellipse(748, 700, 64, 46, ORANGE)
    c.ellipse(724, 722, 42, 24, COFFEE)
    c.ellipse(714, 714, 28, 16, ORANGE)
    for dx in (-36, 0, 36):
        c.thick_line(748 + dx, 664, 748 + dx, 694, 8, ORANGE_DARK)

    for x, y, r in [(856, 612, 13), (916, 648, 10), (806, 576, 9)]:
        c.ellipse(x, y, r, r, COFFEE)

    # Caption strip.
    c.rect(0, 928, W, 96, NAVY)
    draw_caption(c, "I WAS NEVER HERE.")
    return c.downsample()


def write_png(path, pixels):
    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    folder = os.path.dirname(out)
    if folder:
        os.makedirs(folder, exist_ok=True)
    size = write_png(out, scene())
    # Gate guard: a whole PNG, at most 1 MiB and 1024 by 1024 pixels.
    if not 0 < size <= 1048576:
        raise SystemExit(f"entry.png is {size} bytes, over the 1 MiB gate")
    print(f"wrote {out} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
