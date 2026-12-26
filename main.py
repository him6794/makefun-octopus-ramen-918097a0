#!/usr/bin/env python3
"""Draw an octopus chef in a busy ramen kitchen -> /output/entry.png.

Pure stdlib: a small canvas of flat vector shapes (kitchen, counter,
chef headband, octopus head with arms, steam and ramen bowls) encoded
as a 1024x1024 PNG, downscaled from a 512x512 frame for speed.
"""
import os
import struct
import zlib

W = H = 512  # working resolution; PNG is written at this size (<=1 MiB)

# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray([255, 255, 255]) * 0  # placeholder, replaced below
        self.px = bytearray(b"\xff\xee\xe6") * (w * h)

    def set(self, x, y, rgb):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(rgb)

    def rect(self, x0, y0, x1, y1, rgb):
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                self.set(x, y, rgb)

    def ellipse(self, cx, cy, rx, ry, rgb, feather=0):
        for y in range(max(0, cy - ry), min(self.h, cy + ry + 1)):
            for x in range(max(0, cx - rx), min(self.w, cx + rx + 1)):
                dx = (x - cx) / max(1.0, rx)
                dy = (y - cy) / max(1.0, ry)
                if dx * dx + dy * dy <= 1.0 + feather:
                    self.set(x, y, rgb)

    def disc(self, cx, cy, r, rgb):
        self.ellipse(cx, cy, r, r, rgb)

    def line(self, x0, y0, x1, y1, rgb, width=1):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for i in range(steps + 1):
            x = int(round(x0 + (x1 - x0) * i / steps))
            y = int(round(y0 + (y1 - y0) * i / steps))
            for dy in range(-width // 2, width // 2 + 1):
                for dx in range(-width // 2, width // 2 + 1):
                    self.set(x + dx, y + dy, rgb)

    def circle_outline(self, cx, cy, r, rgb, width=1):
        for a in range(360):
            import math
            x = cx + int(round(r * math.cos(math.radians(a))))
            y = cy + int(round(r * math.sin(math.radians(a))))
            for dy in range(-width // 2, width // 2 + 1):
                for dx in range(-width // 2, width // 2 + 1):
                    self.set(x + dx, y + dy, rgb)

    def poly(self, pts, rgb):
        # scanline fill for simple convex polygons
        ys = sorted({y for _, y in pts})
        for y in range(min(ys), max(ys) + 1):
            xs = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if y0 == y1:
                    continue
                if min(y0, y1) <= y < max(y0, y1):
                    xs.append(x0 + (x1 - x0) * (y - y0) / (y1 - y0))
            if len(xs) >= 2:
                for x in range(int(min(xs)), int(max(xs)) + 1):
                    self.set(x, y, rgb)

    def text(self, x, y, s, rgb, scale=1):
        # 3x5 micro font, enough for signage
        font = {
            "A": ["010", "101", "111", "101", "101"], "B": ["110", "101", "110", "101", "110"],
            "C": ["011", "100", "100", "100", "011"], "D": ["110", "101", "101", "101", "110"],
            "E": ["111", "100", "110", "100", "111"], "F": ["111", "100", "110", "100", "100"],
            "G": ["011", "100", "101", "101", "011"], "H": ["101", "101", "111", "101", "101"],
            "I": ["111", "010", "010", "010", "111"], "J": ["011", "001", "001", "101", "010"],
            "K": ["101", "101", "110", "101", "101"], "L": ["100", "100", "100", "100", "111"],
            "M": ["101", "111", "111", "101", "101"], "N": ["101", "111", "111", "111", "101"],
            "O": ["010", "101", "101", "101", "010"], "P": ["110", "101", "110", "100", "100"],
            "Q": ["010", "101", "101", "110", "011"], "R": ["110", "101", "110", "101", "101"],
            "S": ["011", "100", "010", "001", "110"], "T": ["111", "010", "010", "010", "010"],
            "U": ["101", "101", "101", "101", "111"], "V": ["101", "101", "101", "101", "010"],
            "W": ["101", "101", "111", "111", "101"], "X": ["101", "101", "010", "101", "101"],
            "Y": ["101", "101", "010", "010", "010"], "Z": ["111", "001", "010", "100", "111"],
            " ": ["000", "000", "000", "000", "000"], "!": ["010", "010", "010", "000", "010"],
            ".": ["000", "000", "000", "000", "010"], "-": ["000", "000", "111", "000", "000"],
            "0": ["111", "101", "101", "101", "111"], "1": ["010", "110", "010", "010", "111"],
            "2": ["110", "001", "010", "100", "111"], "3": ["110", "001", "010", "001", "110"],
            "4": ["101", "101", "111", "001", "001"], "5": ["111", "100", "110", "001", "110"],
            "6": ["011", "100", "110", "101", "010"], "7": ["111", "001", "010", "010", "010"],
            "8": ["010", "101", "010", "101", "010"], "9": ["010", "101", "011", "001", "110"],
        }
        cx = x
        for ch in s.upper():
            glyph = font.get(ch, font[" "])
            for gy, row in enumerate(glyph):
                for gx, bit in enumerate(row):
                    if bit == "1":
                        for dy in range(scale):
                            for dx in range(scale):
                                self.set(cx + gx * scale + dx, y + gy * scale + dy, rgb)
            cx += 4 * scale

# ------------------------------------------------------------------ PNG
def write_png(path, canvas):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    raw = bytearray()
    for y in range(canvas.h):
        raw.append(0)
        raw.extend(canvas.px[y * canvas.w * 3:(y + 1) * canvas.w * 3])
    data = b"\x89PNG\r\n\x1a\n"
    data += chunk(b"IHDR", struct.pack(">IIBBBBB", canvas.w, canvas.h, 8, 2, 0, 0, 0))
    data += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    data += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(data)

# --------------------------------------------------------------- drawing
def draw():
    c = Canvas(W, H)
    import math

    # warm kitchen: amber wall, teal tile band, wooden floor
    c.rect(0, 0, W, H, (240, 190, 120))                       # warm wall
    c.rect(0, 300, W, 420, (28, 110, 108))                     # teal tiles
    for y in range(300, 420, 20):                              # tile grout
        c.rect(0, y, W, y + 2, (20, 84, 82))
    for x in range(0, W, 40):
        c.rect(x, 300, x + 2, 420, (20, 84, 82))
    c.rect(0, 420, W, H, (146, 94, 50))                       # wood floor
    for x in range(0, W, 64):                                  # floor planks
        c.rect(x, 420, x + 3, H, (110, 68, 36))
    # warm light: glowing lanterns + pendant lamps
    for cx in (60, 256, 452):
        c.disc(cx, 66, 34, (255, 236, 170))
        c.disc(cx, 66, 22, (255, 250, 220))
        c.poly([(cx - 14, 34), (cx + 14, 34), (cx, 16)], (60, 40, 30))
    c.rect(0, 0, W, 10, (60, 40, 30))
    # hanging sign
    c.rect(176, 30, 336, 86, (120, 30, 30))
    c.rect(176, 30, 336, 86, (120, 30, 30))
    c.text(196, 44, "RAMEN 24H", (255, 230, 160), 2)
    c.text(212, 62, "OCTOPUS INN", (255, 230, 160), 1)
    # menu board with noodle doodles
    c.rect(24, 116, 150, 240, (50, 38, 26))
    c.rect(32, 124, 142, 232, (250, 240, 210))
    c.text(40, 132, "MENU", (150, 30, 20), 2)
    for i, (lab, pr) in enumerate([("RAMEN", "12"), ("GYOZA", "8"), ("TEA", "3")]):
        c.text(40, 168 + i * 22, lab, (40, 30, 20), 1)
        c.text(118, 168 + i * 22, pr, (40, 30, 20), 1)
    # window with night street + steam
    c.rect(380, 116, 500, 240, (30, 40, 70))
    for (wx, wy, col) in [(396, 150, (255, 200, 90)), (450, 170, (255, 200, 90)), (480, 140, (255, 200, 90))]:
        c.disc(wx, wy, 5, col)
    c.rect(380, 210, 500, 240, (40, 30, 26))
    c.rect(436, 116, 440, 240, (30, 40, 70))
    c.rect(380, 174, 500, 178, (30, 40, 70))

    # counter: stainless top + wooden front
    c.rect(0, 392, W, 420, (120, 124, 128))
    c.rect(0, 420, W, 460, (96, 60, 32))
    c.rect(0, 460, W, 512, (70, 42, 22))
    for x in range(20, W, 90):                                  # counter doors
        c.rect(x, 430, x + 70, 500, (86, 54, 28))
        c.disc(x + 60, 465, 4, (220, 180, 90))
    # posted notices on counter front
    c.rect(160, 432, 240, 490, (250, 240, 210))
    c.text(168, 440, "NO", (180, 40, 30), 1)
    c.text(168, 452, "STEAM", (40, 30, 20), 1)
    c.text(168, 464, "IN", (40, 30, 20), 1)
    c.text(168, 476, "FACES!", (40, 30, 20), 1)

    # --- the chef octopus (centre, big, friendly, focused) ------------
    skin = (224, 120, 60)
    dark = (170, 82, 36)
    # tentacles first (behind torso): eight curling arms
    arm_paths = [
        [(250, 330), (210, 360), (190, 400), (200, 430)],        # left low
        [(255, 330), (235, 370), (230, 420), (250, 445)],        # left mid
        [(262, 335), (250, 380), (262, 430), (285, 450)],        # centre low
        [(268, 335), (285, 380), (295, 430), (315, 445)],        # right low
        [(272, 330), (305, 360), (320, 400), (315, 430)],        # right mid
        [(276, 325), (330, 330), (360, 360), (365, 400)],        # right high
        [(244, 325), (190, 330), (160, 360), (158, 400)],        # left high
        [(262, 330), (262, 370), (258, 410), (258, 440)],        # centre hanging
    ]
    for path in arm_paths:
        for i in range(len(path) - 1):
            x0, y0 = path[i]
            x1, y1 = path[i + 1]
            steps = max(abs(x1 - x0), abs(y1 - y0), 1)
            for s in range(steps + 1):
                x = int(round(x0 + (x1 - x0) * s / steps))
                y = int(round(y0 + (y1 - y0) * s / steps))
                r = 12 - s * 0.02
                c.disc(x, y, max(5, int(r)), skin)
        # suction-cup bumps along the arm
        for i in range(len(path) - 1):
            x0, y0 = path[i]
            x1, y1 = path[i + 1]
            for s in range(4, 20, 6):
                x = int(round(x0 + (x1 - x0) * s / 24))
                y = int(round(y0 + (y1 - y0) * s / 24))
                c.disc(x, y, 3, (240, 170, 110))
    # torso: a stout chef body with apron
    c.ellipse(262, 300, 66, 72, skin)
    c.ellipse(262, 300, 48, 58, (250, 250, 248))                # white chef coat
    c.rect(232, 282, 292, 372, (235, 235, 232))                  # apron front
    c.text(240, 300, "RAMEN", (180, 40, 30), 1)
    c.line(235, 330, 289, 330, (180, 40, 30), 2)                 # apron pocket
    # headband: red with knot tails
    c.rect(196, 208, 328, 238, (200, 30, 30))
    c.text(214, 214, "RAMEN!", (255, 240, 200), 1)
    c.poly([(328, 208), (352, 190), (348, 222)], (200, 30, 30))
    c.poly([(328, 238), (354, 240), (342, 262)], (200, 30, 30))
    # head (octopus dome) above the band
    c.ellipse(262, 186, 62, 52, skin)
    c.ellipse(238, 158, 22, 14, (240, 160, 100))                # highlight
    # eyes: focused, looking down at the pot
    c.ellipse(240, 190, 13, 16, (255, 255, 255))
    c.ellipse(284, 190, 13, 16, (255, 255, 255))
    c.disc(242, 196, 7, (30, 30, 30))
    c.disc(286, 196, 7, (30, 30, 30))
    c.disc(244, 193, 2, (255, 255, 255))
    c.disc(288, 193, 2, (255, 255, 255))
    # brows: determined V
    c.line(226, 168, 248, 176, dark, 4)
    c.line(298, 168, 276, 176, dark, 4)
    # snout: determined grin, rosy cheeks
    c.poly([(248, 216), (276, 216), (270, 230), (254, 230)], (150, 70, 36))
    c.line(250, 224, 274, 224, (120, 50, 24), 3)
    c.ellipse(216, 208, 10, 7, (255, 150, 120))
    c.ellipse(308, 208, 10, 7, (255, 150, 120))
    # chef toque peeking above the band
    c.ellipse(262, 138, 34, 16, (250, 250, 248))
    c.disc(240, 130, 14, (250, 250, 248))
    c.disc(284, 130, 14, (250, 250, 248))
    c.disc(262, 124, 18, (250, 250, 248))
    c.rect(228, 138, 296, 150, (250, 250, 248))

    # --- bowls, pot and steam on the counter -------------------------
    def bowl(x, y, scale=1.0):
        s = scale
        c.ellipse(int(x), int(y), int(34 * s), int(16 * s), (40, 40, 44))
        c.ellipse(int(x), int(y - 4 * s), int(30 * s), int(13 * s), (255, 240, 200))  # broth
        for k in range(5):  # noodle swirls
            c.disc(int(x - 18 * s + k * 9 * s), int(y - 7 * s), int(4 * s), (250, 220, 120))
        c.disc(int(x + 12 * s), int(y - 8 * s), int(5 * s), (120, 40, 40))             # naruto
        c.disc(int(x - 8 * s), int(y - 9 * s), int(4 * s), (80, 160, 70))              # greens
    for (bx, by, sc) in [(70, 392, 1.0), (120, 396, 0.85), (420, 392, 1.0), (472, 396, 0.85)]:
        bowl(bx, by, sc)
    # big serving pot centre-left with steam
    c.ellipse(160, 388, 44, 18, (60, 60, 64))
    c.ellipse(160, 382, 40, 15, (255, 240, 200))
    c.rect(116, 386, 204, 394, (60, 60, 64))  # pot rim band
    c.line(112, 382, 96, 366, (60, 60, 64), 4)
    c.line(208, 382, 224, 366, (60, 60, 64), 4)
    # chef arm reaching to the pot (one arm in front of torso)
    for i, (x, y) in enumerate([(258, 330), (220, 352), (185, 368), (165, 380)]):
        if i:
            c.line(prev[0], prev[1], x, y, skin, 14)
        prev = (x, y)
    c.disc(165, 380, 12, skin)
    # chopsticks + serving tray in the other hand
    c.line(290, 360, 340, 330, (120, 70, 30), 4)
    c.line(288, 366, 338, 336, (120, 70, 30), 4)
    c.rect(330, 318, 398, 334, (180, 184, 188))
    c.rect(330, 318, 398, 334, (180, 184, 188))
    c.ellipse(364, 330, 18, 8, (40, 40, 44))
    c.ellipse(364, 328, 15, 6, (255, 240, 200))
    # steam: curling white wisps above bowls and pot
    for sx, sy in [(160, 360), (70, 370), (120, 374), (420, 370), (472, 374)]:
        for k in range(6):
            x = sx + int(10 * math.sin(k * 1.2 + sy))
            y = sy - k * 9
            c.disc(x, y, 7 - k // 2, (255, 255, 255))
    # hanging menu of specials + wall clock
    c.circle_outline(430, 84, 18, (40, 30, 20), 3)
    c.disc(430, 84, 15, (250, 245, 225))
    c.line(430, 84, 430, 70, (40, 30, 20), 2)
    c.line(430, 84, 442, 88, (40, 30, 20), 2)
    # warm vignette: bright centre, darker corners
    for y in range(H):
        for x in range(W):
            d = math.hypot(x - W / 2, y - H / 2) / (W / 2)
            if d > 1.05:
                i = (y * W + x) * 3
                c.px[i] = int(c.px[i] * 0.82)
                c.px[i + 1] = int(c.px[i + 1] * 0.84)
                c.px[i + 2] = int(c.px[i + 2] * 0.88)
    return c

def main():
    out = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out, exist_ok=True)
    write_png(os.path.join(out, "entry.png"), draw())

if __name__ == "__main__":
    main()
