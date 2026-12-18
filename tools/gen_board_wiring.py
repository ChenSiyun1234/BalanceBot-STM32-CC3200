"""Run from the repository root with python tools/gen_board_wiring.py."""

from pathlib import Path
from xml.sax.saxutils import escape

import pymupdf
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "STM32/images/wiring_boards"
DRAFT = ROOT / "tools/diagram_drafts"
W, H = 860, 1090
MM = 4.5
P = 2.54 * MM
INK, MUTED, PAPER = "#172c43", "#42566b", "#f9fbfd"
SILK, GOLD, TIN, DARK = "#f0f6f6", "#efb341", "#c8d1d3", "#202631"
BLUE, TEAL, VIOLET = "#217bd9", "#009aa5", "#9255d8"
AMBER, GREEN, RED, BLACK, OLED = "#ea8721", "#199764", "#df414a", "#354354", "#537ba2"
svg = []
add = svg.append
pins = {}
routes = {}
labels = []
fonts = [pymupdf.Font("helv"), pymupdf.Font("hebo")]


def rect(x, y, w, h, fill, r=0, edge="none", sw=0, alpha=1):
    add(
        f'<rect x="{x:.3f}" y="{y:.3f}" width="{w:.3f}" height="{h:.3f}" rx="{r}" '
        f'fill="{fill}" stroke="{edge}" stroke-width="{sw}" opacity="{alpha}"/>'
    )


def dot(x, y, r, fill, edge="none", sw=0):
    add(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{r}" fill="{fill}" stroke="{edge}" stroke-width="{sw}"/>')


def path(d, color, width=1, fill="none", alpha=1):
    add(
        f'<path d="{d}" stroke="{color}" stroke-width="{width}" fill="{fill}" '
        f'stroke-linejoin="round" stroke-linecap="round" opacity="{alpha}"/>'
    )


def line(x, y, u, v, color, width=1):
    path(f"M{x} {y} L{u} {v}", color, width)


def rotate(x, y, angle):
    add(f'<g transform="rotate({angle} {x} {y})">')


def end():
    add("</g>")


def text(x, y, value, size=6, color=SILK, bold=False, angle=0):
    width = fonts[bold].text_length(value, size)
    if size >= 15:
        assert size * 0.718 >= 11
        labels.append((x - width / 2, y - size * 0.45, x + width / 2, y + size * 0.52, value))
    if angle:
        rotate(x, y, angle)
    add(
        f'<text x="{x - width / 2:.3f}" y="{y + 0.35 * size:.3f}" font-family="Helvetica,Arial,sans-serif" '
        f'font-size="{size}" font-weight="{"bold" if bold else "normal"}" fill="{color}">{escape(value)}</text>'
    )
    if angle:
        end()


def shadow(x, y, w, h, r):
    for offset, spread, alpha in [(5, 5, 0.024), (4, 3, 0.045), (3, 1.5, 0.08), (2, 0, 0.14)]:
        rect(
            x - spread,
            y + offset - spread,
            w + 2 * spread,
            h + 2 * spread,
            "#193044",
            r + spread,
            alpha=alpha,
        )


def pcb(x, y, w, h, color, r=2):
    shadow(x, y, w, h, r)
    rect(x, y + 2, w, h, "#162e43", r)
    rect(x, y, w, h, color, r)
    line(x + r, y + 0.7, x + w - r, y + 0.7, "#7192a4", 0.9)


def hole(x, y, r):
    dot(x, y, r + 2, TIN, SILK, 0.9)
    dot(x, y, r, PAPER, "#525b63", 1.4)


def pad(x, y, r=3.4):
    dot(x, y + 0.6, r + 0.5, "#263f51")
    dot(x, y, r, TIN)
    dot(x, y, r * 0.59, "#657481")
    dot(x - 0.8, y - 0.9, r * 0.35, "#f9ffff")


def chip(x, y, w, h, n, angle=0, quad=False):
    rotate(x, y, angle)
    for a in [0, 90] if quad else [0]:
        rotate(x, y, a)
        for i in range(n):
            px = x + (i - (n - 1) / 2) * w / n
            rect(px - w / n * 0.3, y - h / 2 - 3, w / n * 0.6, h + 6, TIN, 0.25)
        end()
    rect(x - w / 2, y - h / 2 + 1, w, h, "#10141b", 1)
    rect(x - w / 2, y - h / 2, w, h, "#272c35", 1, "#111d29", 0.6)
    line(x - w / 2 + 1, y - h / 2 + 1, x + w / 2 - 1, y - h / 2 + 1, "#535862", 0.65)
    dot(x - w * 0.34, y - h * 0.32, min(w, h) * 0.067, "#121b25")
    end()


def smd(x, y, w=8, h=4, color="#c9a57a", angle=0):
    rotate(x, y, angle)
    rect(x - w / 2, y - h / 2, w, h, TIN, 0.6)
    rect(x - w * 0.29, y - h / 2, w * 0.58, h, color, 0.35)
    end()


def row(prefix, names, cx, cy, vertical=False):
    names = names.split()
    for i, name in enumerate(names):
        offset = (i - (len(names) - 1) / 2) * P
        pin = (cx, cy + offset) if vertical else (cx + offset, cy)
        pins[prefix + "." + name] = pin
        yield name, *pin


def blue_pill():
    x, y = 430, 292
    pcb(x - 26.5 * MM, y - 11.25 * MM, 53 * MM, 22.5 * MM, "#10588e")
    top = "G1 G2 3.3T R B11 B10 B1 B0 A7 A6 A5 A4 A3 A2 A1 A0 C15 C14 C13 VB"
    bottom = "B12 B13 B14 B15 A8 A9 A10 A11 A12 A15 B3 B4 B5 B6 B7 B8 B9 5V G 3.3"
    for side, names in [(-1, top), (1, bottom)]:
        for name, u, v in row("MCU", names, x, y + side * 3 * P):
            for dx in (-1.4, 1.4):
                path(f"M{u + dx} {v} v{-side * 6} L{422 + (u - 422) * 0.23} {y + side * 6}", "#2374a6", 0.65)
            pad(u, v, 3.9)
            text(u, v + side * 10, {"G1": "G", "G2": "G", "3.3T": "3.3"}.get(name, name), 5.75)
    rect(305, 275, 29, 35, "#465364", 2)
    rect(304, 274, 28, 34, "#bbc5cd", 2)
    rect(305, 276, 4, 30, "#eaf2f6", 1)
    for v in (281, 297):
        rect(317, v, 8, 5, "#586875", 1)
    for i in range(5):
        rect(331, 284 + i * 4, 6, 2, TIN)
    rect(341, 265, 42, 26, "none", 1, SILK, 1)
    for v in (272, 284):
        rect(343, v - 5.7, 36, 11.4, DARK, 1)
        rect(369, v - 2, 4, 4, GOLD)
        rect(342, v - 5.6, 24, 11, "#11934a", 1)
        rect(342, v - 5.6, 21, 2, "#60d88a", 0.8)
        rect(345, v - 3, 7, 5, "#07532d", 1)
        rect(347, v - 2, 2, 3, TIN)
    text(387, 276, "BOOT", 5.2, angle=-90)
    rect(347, 302, 32, 8, TIN)
    rect(352, 296, 22, 20, DARK, 2)
    rect(354, 297, 18, 17, TIN, 1)
    rect(357, 300, 12, 11, "#fffcf4", 1.5, "#898b82", 1)
    text(385, 306, "RESET", 5.5, angle=-90)
    chip(422, 292, 31.5, 31.5, 12, -45, True)
    text(422, 289, "STM32", 4.8, "#929ba4", True, -45)
    text(425, 293, "F103C8T6", 4.05, "#929ba4", angle=-45)
    rect(452, 266, 23, 53, "#778797", 11)
    rect(451, 265, 22, 52, "#e5e7e7", 11)
    rect(453, 267, 17, 47, "#c3c7c6", 8, "#90999b", 0.8)
    line(456, 275, 456, 306, "#f5f4ea", 1.4)
    text(463, 291, "8.000", 5, "#81878a", angle=-90)
    smd(487, 292, 44, 13, DARK, 90)
    rect(480, 274, 14, 35, "#333942", 2)
    dot(484, 278, 1.4, "#111729")
    for v in (276, 290, 304):
        smd(502, v, 9, 4, "#cfd88c" if v != 290 else DARK)
    text(505, 267, "PWR", 5)
    text(504, 316, "PC13", 5)
    for name, u, v in row("SWD", "G DCLK DIO 3.3", 530, y, True):
        rect(u, v - 1.6, 39, 3.2, GOLD)
        rect(539, v - 5.5, 11, 11, "#19252e", 1)
        pad(u, v)
        text(517, v, name, 4.55)


def imu():
    pcb(159.75, 65, 21 * MM, 16 * MM, "#185799")
    for x in (169, 245):
        hole(x, 75, 5.7)
    for i in range(8):
        line(167 + i * P, 130, 196 + i * 3, 99, "#2d75af", 0.85)
    chip(206, 93, 19, 19, 6, quad=True)
    for x in (179, 188, 225, 234):
        for y in (89, 99, 109):
            smd(x, y, 7, 3.5, DARK if y == 99 else "#d9af73")
    smd(206, 75, 11, 5, "#e0e8ad")
    text(206, 111, "MPU-6050", 5.6, bold=True)
    for name, x, y in row("IMU", "VCC GND SCL SDA XDA XCL AD0 INT", 207, 130):
        text(x, y - 9, name, 4.4)
        pad(x, y)


def sonar():
    pcb(324.75, 59, 45 * MM, 20 * MM, "#145a9c")
    for x in (331, 521):
        for y in (65, 143):
            hole(x, y, 2.4)
    for x in (368, 484):
        dot(x + 1, 107, 37, "#15344c")
        for r, color in [
            (36, "#939fa9"),
            (34.8, "#eff3f3"),
            (32, "#b9c3cb"),
            (29.3, "#535e69"),
            (27.8, "#1a2530"),
        ]:
            dot(x, 103, r, color)
        for angle in (0, 90):
            rotate(x, 103, angle)
            for i in range(-11, 12):
                t = i * 2.4
                dy = (27**2 - t * t) ** 0.5
                line(x + t, 103 - dy, x + t, 103 + dy, "#606973", 0.65)
            end()
        path(f"M{x - 32} 100 C{x - 30} 82 {x - 17} 71 {x + 2} 70", "#ffffff", 1.5)
    text(426, 73, "HC-SR04", 8.3, bold=True)
    rect(419, 82, 14, 34, "#e0e5e7", 7)
    rect(421, 84, 10, 30, "#a4b2bd", 5)
    line(423, 88, 423, 108, SILK, 0.9)
    for name, x, y in row("US", "VCC Trig Echo GND", 426, 142):
        pad(x, y)
        text(x, y - 10, name, 4.55)


def bluetooth():
    pcb(652, 65, 37 * MM, 16 * MM, "#185489", 3)
    for name, x, y in row("BT", "STATE RXD TXD GND VCC EN", 660, 101, True):
        pad(x, y)
        text(x + 14, y, name, 5.2)
    add('<g transform="translate(52 0)">')
    pcb(637, 71, 127, 60, "#13745d")
    for i in range(13):
        for y in (72, 126):
            rect(641 + i * 6.5, y, 3.7, 4, GOLD, 0.5)
    for i in range(8):
        rect(637, 78 + i * 6, 4, 3, GOLD)
    chip(669, 101, 30, 30, 10, quad=True)
    rect(693, 81, 12, 21, TIN, 2)
    rect(694, 82, 10, 19, "#e6e6db", 2)
    chip(708, 115, 19, 11, 5)
    for i in range(4):
        smd(648, 84 + 10 * i, 6, 3)
        smd(713, 82 + 6 * i, 8, 3)
    rect(726, 73, 36, 56, "#225748")
    path("M722 83 H731 V119 H738 V82 H745 V119 H752 V82 H759 V123", "#e3bd61", 2.9)
    smd(632, 118, 10, 4, "#ed5350", 90)
    rect(628, 75, 8, 10, TIN, 1)
    dot(632, 80, 3, DARK)
    end()


def oled():
    cx = 430 + 5 * P
    pcb(cx - 60.75, 377, 27 * MM, 27 * MM, "#195b99")
    for x in (cx - 51, cx + 51):
        for y in (386, 489):
            hole(x, y, 5.2)
    for name, x, y in row("OLED", "GND VCC SCL SDA", cx, 385):
        pad(x, y)
        text(x, y + 8, name, 4.65)
    rect(cx - 58, 397, 116, 83, "#192733", 1, "#d7e7ec", 1.3)
    rect(cx - 54, 403, 108, 62, "#0b1623", 2)
    path(f"M{cx - 54} 403 h54 l-47 62 h-7 Z", "none", 0, "#132130")
    rect(cx - 19, 474, 38, 25, "#ab651f")
    for i in range(13):
        rect(cx - 17 + i * 2.8, 475, 1.2, 23, "#eeb64f")
    rect(cx - 13, 475, 26, 22, "#252930")
    rect(cx + 57, 414, 13, 19, "#159c95", 1)


def socket(prefix, names, cx, y):
    rect(cx - 41, y - 24, 82, 31, "#acb8c3", 2)
    rect(cx - 40, y - 24, 80, 27, "#eff1ec", 2)
    rect(cx - 36, y - 18, 72, 20, "#929da5", 1)
    rect(cx - 34, y - 15, 68, 20, "#faf9f3", 1)
    for name, x, v in row(prefix, names, cx, y):
        rect(x - 3.5, v - 8, 7, 11, "#b3bcc0", 1)
        rect(x - 2.7, v - 7, 5.4, 7, "#65737d", 0.8)
    for dx in (-31, 25):
        rect(cx + dx, y - 22, 6, 9, "#bac3c6", 0.5)
    rect(cx - 17, y - 21, 34, 8, TIN, 1)
    rect(cx - 15, y - 21, 30, 6, "#ffffff", 1)


def driver():
    pcb(281.5, 579, 66 * MM, 56 * MM, "#242931", 15)
    for x in (299.5, 560.5):
        for y in (594.75, 815.25):
            hole(x, y, 7)
    for group, names, mid in [
        ("DRIVER", "PWMA AIN2 AIN1 STBY BIN1 BIN2 PWMB", 430 - 5 * P),
        ("", "3V3 5V GND", 430 + P),
        ("ADC", "ADC", 430 + 3 * P),
        ("ENCODER", "E1B E1A E2B E2A", 430 + 5.5 * P),
    ]:
        for name, x, y in row("MD", names, mid, 595):
            rect(x - 5.65, y - 5.5, 11.3, 11, "#f5c53a", 1.6, "#ae741c", 0.45)
            rect(x - 2, y - 2, 4, 4, "#946021")
            rect(x - 1.6, y - 1.7, 3, 3, "#fff3ab")
            text(x, y + 17, name, 5.35, angle=-90)
        if group and group != "ADC":
            text(mid, 584.5, group, 5.2, bold=True)
    for x, y in [(282, 732), (541, 681)]:
        rect(x, y, 37, 47, "#084096", 1.5)
        rect(x + 1, y + 1, 35, 44, "#126cbd", 1)
        for j in range(2):
            v = y + 11.5 + j * 23
            u = x + (24 if x > 500 else 13)
            rect(x + 1, v - 10.5, 35, 21, "#2088d4", 1)
            dot(u, v, 8.6, "#074584")
            dot(u, v, 6.9, TIN, "#728699", 0.7)
            rotate(u, v, 28 - 48 * j)
            line(u - 5, v, u + 5, v, "#425669", 2)
            line(u, v - 4, u, v + 4, "#425669", 1.8)
            end()
            sign = ("-", "+")[j]
            text(x - 6 if x > 500 else x + 42, v, sign, 9, bold=True)
            if x > 500:
                pins["MD.VIN" + sign] = (578, v)
    text(301, 725, "VOUT", 5.8)
    text(557, 734, "VIN", 5.8)
    # Barrel jack and slide switch.
    rect(511, 739, 72, 42, "#10151d", 2, "#64707a", 0.8)
    rect(515, 742, 65, 34, "#191e24", 4)
    rect(518, 745, 58, 6, "#2a3036", 3)
    rect(570, 738, 13, 44, "#12171c", 1)
    for v in (624, 645, 666):
        pad(521, v, 6)
        line(521, v, 551, v, TIN, 3)
    rect(541, 615, 28, 60, DARK, 1)
    rect(545, 615, 24, 59, "#d8d9d3", 2)
    for v in (619, 655):
        rect(551, v, 10, 15, DARK, 1)
    rect(557, 639, 35, 14, "#121820", 1)
    for x in (577, 582, 587):
        line(x, 640, x, 651, "#41464e", 1)
    for j in range(6):
        y = 646 + j * P
        text(317, y, "5V" if j < 3 else "3V3", 5.5)
        for i in range(2):
            x = 290 + i * P
            rect(x - 5.5, y - 5.5, 11, 11, "#181922" if not i else "#d62727", 1, "#972631", 0.8)
            rect(x - 1.8, y - 1.8, 3.6, 3.6, GOLD, 0.4)
    text(296, 634, "G   V", 6)
    text(367, 644, "TB6612FNG", 9, bold=True)
    line(335, 651, 398, 651, SILK, 0.7)
    text(367, 658, "TK-MD220A-V1.0", 7.1, bold=True)
    for a in (0, 120, 240):
        rotate(353, 685, a)
        path("M353 685 l-9 -5 v10 l9 5 Z", "#202631", 0.5, SILK)
        end()
    chip(462, 696, 21, 14, 4, 90)
    rect(445, 646, 35, 33, "#838789", 2, "#c3c7c8", 1)
    rect(448, 647, 29, 30, "#aba8a0", 1)
    text(462, 663, "100", 11, "#515357", True)
    smd(394, 674, 33, 16, "#13171c")
    smd(492, 664, 28, 10, "#11171c", 90)
    for x in (420, 433):
        smd(x, 652, 19, 8, angle=90)
    for i in range(4):
        smd(435, 681 + 7 * i, 10, 4, DARK if i > 1 else "#c9a57a")
        smd(379 + 13 * i, 695, 13, 4, DARK, 90)
    smd(493, 696, 18, 6)
    text(426, 720, "MOTOR DRIVER", 14.8, bold=True)
    text(501, 723, "V1.0", 6.6, bold=True)
    chip(424, 749, 36, 30, 12)
    for x in (365, 478):
        rect(x - 20, 729, 40, 40, "#11151c", 3, "#b8bfc4", 0.8)
        dot(x, 750, 19.7, "#959ca3")
        dot(x, 748, 18.8, "#e2e3df")
        path(f"M{x - 17} 741 C{x - 12} 726 {x + 12} 726 {x + 17} 741 Z", "none", 0, "#555c62")
        text(x, 747, "220", 7.8, DARK, True)
        text(x, 756, "25V", 7.8, DARK, True)
    for i, side in enumerate("AB", 1):
        cx = 430 + (i - 1.5) * 114
        names = f"{side}O1 5V E{i}B E{i}A GND {side}O2"
        socket(side, names, cx, 834)
        for j, name in enumerate(names.split()):
            x = pins[side + "." + name][0]
            pad(x, 805)
            text(x, 792, name, 5.5, angle=-90)
        text(cx, 777, "MOTOR-" + side, 6, bold=True)


def battery():
    shadow(680, 460, 132, 60, 9)
    rect(680, 460, 132, 60, "#a32439", 8)
    for y in (460, 489):
        rect(681, y, 130, 29, "#cb3946", 8)
        rect(688, y + 3, 117, 3, "#e9666e", 1.5)
    for x in (690, 783):
        rect(x, 460, 18, 59, "#2a3342", 4)
        rect(x + 2, 463, 14, 3, "#4b5665", 1)
    for sign, y in [("-", 479), ("+", 500)]:
        pins["Pack." + sign] = (680, y)
    rect(705, 474, 81, 31, "#ae2738", 3)
    text(745, 489, "7.4 V", 17, "#ffffff", True)


def motor(side, x):
    direction = -1 if side == "A" else 1
    wheel = x + direction * 121
    cy = 680
    shadow(wheel - 54, cy - 33 * MM, 108, 66 * MM, 23)
    rect(wheel - 54, cy - 33 * MM, 108, 66 * MM, "#161b21", 24)
    for w, color in [(96, "#252b31"), (76, "#11161c"), (65, "#282d33")]:
        rect(wheel - w / 2, 533, w, 294, color, 18)
    for sign in (-1, 1):
        for j in range(17):
            t = (j - 8) / 9
            v = cy + 139 * (1.38 * t - 0.38 * t**3)
            h = 15 * (1 - 0.72 * t * t)
            u = wheel + sign * (50 - 6 * t**6)
            path(
                f"M{u} {v - h * 0.5} l{-sign * 12} 0 l{-sign * 9} {h * 0.4} h{-sign * 18} v{h * 0.72} h{sign * 20} l{sign * 9} {-h * 0.4} h{sign * 10} Z",
                "#12171d",
                1.6,
                "#343a41",
            )
            path(
                f"M{u - sign * 2} {v - h * 0.5 + 1.3} h{-sign * 10} l{-sign * 9} {h * 0.4} h{-sign * 17}",
                "#545b61",
                1,
            )
            line(u - sign * 4, v - h * 0.42, u - sign * 4, v + h * 0.1, "#282f36", 1.4)
    rect(wheel - 6, 535, 12, 290, "#151a20", 6)
    for j in range(22):
        rect(wheel - 4, 543 + j * 12.7, 8, 9, "#30363d", 1)
    # Hub and axle.
    rect(x - 72 if direction < 0 else x - 56, cy - 10, 128, 20, "#e4a532", 3)
    rect(x - 72 if direction < 0 else x - 56, cy - 7, 128, 4, "#ffdf63", 2)
    rect(x + direction * 63 - 5, cy - 22, 10, 44, "#efae18", 3)
    shadow(x - 49.5, 618, 22 * MM, 70 * MM, 11)
    rect(x - 42, 792, 84, 125, "#707d8a", 10)
    for dx, w, c in [
        (-40, 77, "#a5b0bb"),
        (-35, 65, "#c7cfd2"),
        (-28, 32, "#dee4e5"),
        (-22, 10, "#f9fbfa"),
        (17, 14, "#b5bec4"),
    ]:
        rect(x + dx, 797, w, 112, c, 4)
    for dx in (-20, 20):
        rect(x + dx - 4, 863, 8, 24, "#6d7880", 4, SILK, 0.9)
        rect(x + dx - 3, 864, 6, 21, "#232e34", 3)
    rect(x - 45, 847, 90, 9, "#a9b3b8", 1, "#737e86", 0.9)
    line(x - 34, 849, x + 19, 849, "#fff", 1.6)
    rect(x - 49.5, 618, 99, 190, "#cf8412", 13)
    rect(x - 49, 618, 97, 186, "#ffbf16", 13)
    rect(x - 45, 620, 88, 179, "#ffcf26", 11)
    path(f"M{x - 43} 757 V635 Q{x - 43} 623 {x - 30} 623 H{x + 29}", "#ffe977", 3)
    for y in (637, 770):
        for u in (x - 33, x + 33):
            dot(u, y, 8.6, "#ffe575")
            dot(u, y, 7.6, "#d18b14")
            dot(u, y, 5.7, "#626166" if y == 637 else "#926325")
            if y == 637:
                dot(u, y, 4.9, "#b6b6a5")
                line(u - 3, y, u + 3, y, DARK, 1.5)
                line(u, y - 3, u, y + 3, DARK, 1.5)
    for dx in (-39, 39):
        line(x + dx, 652, x + dx, 699, "#f2b711", 1.5)
        line(x + dx - 1, 652, x + dx - 1, 699, "#ffdb44", 1)
    dot(x, cy, 30, "#f1af12", "#ffec85", 2)
    dot(x, cy, 26, "#ffce24")
    path(f"M{x - 24} 677 Q{x - 21} 659 {x - 4} 656", "#ffe66a", 1.7)
    path(f"M{x + 24} 684 Q{x + 21} 701 {x + 4} 704", "#eeb11b", 1.7)
    dot(x, cy, 10, "#eaa11b", "#ffed88", 1.5)
    dot(x, cy, 6, "#bb8635")
    dot(x - 1, cy - 1, 4.5, "#e7c577")
    for dx in (-32, 32):
        rect(x + dx - 4, 712, 8, 40, "#e5a116", 3)
        rect(x + dx - 2, 713, 4, 38, "#ffdf51", 1)
    rect(x - 12, 732, 24, 12, "#ecaa15", 2, "#ffea88", 1)
    rect(x - 6, 734, 12, 8, "#96601e", 1)
    rect(x - 46, 785, 92, 9, "#e89a13", 2)
    line(x - 43, 786, x + 42, 786, "#fff19b", 1.6)
    pcb(x - 48, 899, 96, 34, "#117350", 3)
    for dx in (-39, 39):
        pad(x + dx, 906, 4.4)
    for dx in (-23, 23):
        smd(x + dx, 905, 9, 4)
    chip(x, 905, 12, 6, 3)
    socket("M" + side, "M- GND A B 5V M+", x, 936)


# Each row runs from the named peripheral to the controller.
GROUPS = [
    ("IMU", BLUE, "SCL:B10 SDA:B11 INT:A5"),
    ("US", TEAL, "Trig:B0 Echo:A12"),
    ("BT", VIOLET, "TXD:A3 RXD:A2"),
    ("OLED", OLED, "GND:B6 VCC:B7 SCL:B8 SDA:B9"),
    ("MD", AMBER, "PWMA:A8 AIN1:B12 AIN2:B13 BIN1:B14 BIN2:B15 PWMB:A11 STBY:A4"),
    ("MD", GREEN, "E1A:A15 E1B:B3 E2A:B4 E2B:B5"),
    ("MD", RED, "5V:5V"),
    ("MD", BLACK, "GND:G"),
]
WIRES = {}
for board, color, pairs in GROUPS:
    for pair in pairs.split():
        src, dst = pair.split(":")
        WIRES[board + "." + src] = ("MCU." + dst, {"VCC": RED, "GND": BLACK}.get(src, color))
for i, side in enumerate("AB", 1):
    for src, dst, color in [
        (side + "O1", "M+", AMBER),
        ("5V", "5V", RED),
        (f"E{i}B", "B", GREEN),
        (f"E{i}A", "A", GREEN),
        ("GND", "GND", BLACK),
        (side + "O2", "M-", AMBER),
    ]:
        WIRES[side + "." + src] = ("M" + side + "." + dst, color)
for sign, color in [("-", BLACK), ("+", RED)]:
    WIRES["Pack." + sign] = ("MD.VIN" + sign, color)


def wire(src, controls):
    dst, color = WIRES[src]
    start, finish = pins[src], pins[dst]
    segments = [start, *controls, finish]
    assert len(segments) % 3 == 1
    routes[src] = segments
    add(f'<g id="wire-{src}" data-to="{dst}">')
    d = f"M{start[0]:.4f} {start[1]:.4f} C" + " ".join(f"{x:.4f} {y:.4f}" for x, y in segments[1:])
    path(d, PAPER, 7.3)
    path(d, "#172b3d", 4.75)
    path(d, color, 3.75)
    add('<g transform="translate(-.55 -.65)">')
    path(d, "#ffffff", 0.9, alpha=0.38)
    end()
    end()


def wiring():
    # Keep PWMA continuous over the four direction wires.
    for src in sorted(WIRES, key=lambda pin: pin == "MD.PWMA"):
        dst, color = WIRES[src]
        x, y = pins[src]
        u, v = pins[dst]
        board, name = src.split(".")
        if src == "IMU.INT":
            wire(src, [(x, 223), (u, 199)])
        elif board == "IMU":
            bend = {"SCL": 89, "SDA": 75}[name]
            wire(src, [(x, y + bend), (u, v - 50)])
        elif board == "US":
            if name == "Echo":
                wire(
                    src,
                    [
                        (x, 202),
                        (407.5, 201),
                        (407.5, 254),
                        (407.5, 272),
                        (392, 271),
                        (392, 285),
                        (392, 310),
                        (u, 300),
                    ],
                )
            else:
                wire(src, [(x, 187), (u - 4, 191), (u - 4, 221), (u - 4, 240), (u, 239)])
        elif board == "BT":
            offset = 11 if name == "RXD" else 0
            wire(
                src,
                [
                    (x - 56, y),
                    (603 + offset, 116 + offset),
                    (594 + offset, 144 + offset),
                    (585 + offset, 172 + offset),
                    (578 + offset, 199 + offset),
                    (543 + offset, 204 + offset),
                    (508 + offset, 209 + offset),
                    (u, 204 + offset),
                ],
            )
        elif board == "OLED":
            wire(src, [(x, y - 20), (u, v + 20)])
        elif board == "MD":
            if color == GREEN:
                lane = 384 + ((u - 430) / P + 0.5) * 9
                wire(src, [(x, 536), (lane, 538), (lane, 457), (lane, 367), (u, 387)])
            elif color in (RED, BLACK):
                lane = 571 if color == BLACK else 561
                wire(src, [(x, 537), (lane, 572), (lane, 482), (lane, 344), (u, 375)])
            elif name == "PWMA":
                wire(
                    src,
                    [(x, 509), (297, 521), (297, 478), (297, 436), (u, 481), (u, 420), (u, 386), (u, 357)],
                )
            elif name == "AIN2":
                wire(src, [(x, 509), (322, 521), (322, 478), (322, 403), (u, 398)])
            elif name == "AIN1":
                wire(src, [(x, 511), (311, 523), (311, 478), (311, 403), (u, 398)])
            elif name == "STBY":
                wire(
                    src,
                    [
                        (x, 504),
                        (356, 493),
                        (356, 412),
                        (356, 356),
                        (441.4, 388),
                        (441.4, 339),
                        (441.4, 307),
                        (u, 312),
                    ],
                )
            else:
                lane = {"BIN1": 333, "BIN2": 344, "PWMB": 371}[name]
                wire(src, [(x, 526), (lane, 546), (lane, 453), (lane, 377), (u, 377)])
        elif board == "Pack":
            lane = 596 if color == BLACK else 605
            wire(src, [(lane, y), (lane, 534), (lane, 590), (lane, 655), (lane, v)])
        else:
            # Concentric cable bends keep the pin order through the U-turn.
            mid = (x + u) / 2 - (10 if board == "A" else -10)
            sign = 1 if x > u else -1
            radius = 67 + (abs(x - u) - 173) * 0.34
            right, left = mid + sign * radius, mid - sign * radius
            y0 = 975
            wire(
                src,
                [
                    (x, 875),
                    (right, 871),
                    (right, 915),
                    (right, 936),
                    (right, 944),
                    (right, y0),
                    (right, y0 + 0.5523 * radius),
                    (mid + sign * 0.5523 * radius, y0 + radius),
                    (mid, y0 + radius),
                    (mid - sign * 0.5523 * radius, y0 + radius),
                    (left, y0 + 0.5523 * radius),
                    (left, y0),
                    (left, 955),
                    (u, 956),
                ],
            )
    for src, (dst, color) in WIRES.items():
        for pin in (src, dst):
            x, y = pins[pin]
            dot(x, y, 3.05, color, "#172b3d", 0.85)
            dot(x - 0.5, y - 0.65, 1.1, "#ffffff")


def pill(x, y, value, color):
    w = fonts[1].text_length(value, 16) + 24
    rect(x - w / 2, y - 14, w, 28, color, 14, alpha=0.12)
    text(x, y, value, 16, INK, True)
    labels[-1] = (x - w / 2, y - 14, x + w / 2, y + 14, value)


def pair(x, y, pin):
    dst, color = WIRES[pin]
    a, b = pin.split(".")[1], dst.split(".")[1]
    text(x - 19 - fonts[0].text_length(a, 16) / 2, y, a, 16, MUTED)
    line(x - 11, y, x + 11, y, color, 3)
    labels.append((x - 11, y - 2, x + 11, y + 2, pin))
    text(x + 19 + fonts[1].text_length(b, 16) / 2, y, b, 16, INK, True)


def captions():
    for x, name, supply in [(126, "MPU-6050", "3.3 V"), (398, "HC-SR04", "5 V"), (709, "HC-05", "5 V")]:
        text(x, 33, name, 20, INK, True)
        pill(x + 87, 33, supply, RED)
    for i, name in enumerate(["SCL", "SDA", "INT"]):
        pair(91, 78 + 24 * i, "IMU." + name)
    pill(92, 170, "I²C + INT", BLUE)
    pill(345, 171, "Trig / Echo", TEAL)
    pair(493, 168, "US.Trig")
    pair(493, 191, "US.Echo")
    pill(663, 178, "UART 9600", VIOLET)
    pair(775, 165, "BT.TXD")
    pair(775, 190, "BT.RXD")
    text(151, 253, "Blue Pill", 26, INK, True)
    text(151, 280, "STM32F103C8T6", 17, MUTED)
    pill(99, 327, "PWM 20 kHz · DIR", AMBER)
    for i, name in enumerate(["PWMA", "AIN1", "AIN2", "PWMB", "BIN1", "BIN2", "STBY"]):
        pair(100, 363 + i * 23, "MD." + name)
    pill(235, 327, "Enc. · 5 V", GREEN)
    for i, name in enumerate(["E1A", "E1B", "E2A", "E2B"]):
        pair(235, 363 + i * 23, "MD." + name)
    text(695, 269, "SSD1306 OLED", 20, INK, True)
    pill(696, 306, "I²C · GPIO power", OLED)
    for i, name in enumerate(["GND", "VCC", "SCL", "SDA"]):
        pair(698, 340 + i * 22, "OLED." + name)
    pill(234, 468, "5 V · GND", RED)
    pair(235, 502, "MD.5V")
    pair(235, 525, "MD.GND")
    text(748, 438, "2S Li-ion", 18, INK, True)
    pill(662, 558, "VIN", RED)
    for v, sign in [(475, "-"), (502, "+")]:
        text(699, v, sign, 18, SILK, True)
    text(430, 912, "XTARK", 17, MUTED, True)
    text(430, 936, "MD220A", 20, INK, True)
    for x, side in [(92, "A"), (768, "B")]:
        text(x, 869, "MC130 " + side, 19, INK, True)
        text(x, 895, "1:48", 16, MUTED)
    for x, side in [(100, "A"), (760, "B")]:
        pill(x, 1039, "Motor + encoder", GREEN)
        for dx, pin in zip((-70, -35, -4, 17, 41, 70), ("M-", "GND", "A", "B", "5V", "M+")):
            text(x + dx, 996, pin, 16, MUTED)
            color = next(c for dst, c in WIRES.values() if dst == "M" + side + "." + pin)
            line(x + dx - 6, 1011, x + dx + 6, 1011, color, 3)


def check():
    assert len(routes) == len(WIRES) == 38
    for src, (dst, _) in WIRES.items():
        assert routes[src][0] == pins[src] and routes[src][-1] == pins[dst], (src, dst)
    for i, (x, y, u, v, name) in enumerate(labels):
        assert 0 < x < u < W and 0 < y < v < H, name
        for left, t, r, b, other in labels[:i]:
            assert x >= r or u <= left or y >= b or v <= t, (name, other)
    for src, points in routes.items():
        for i in range(0, len(points) - 1, 3):
            for step in range(101):
                t = step / 100
                a = 1 - t
                weights = (a**3, 3 * a * a * t, 3 * a * t * t, t**3)
                x, y = [sum(w * z for w, z in zip(weights, axis)) for axis in zip(*points[i : i + 4])]
                for left, top, r, b, name in labels:
                    assert not (left - 3 < x < r + 3 and top - 3 < y < b + 3), (src, name)
    print(f"Endpoint check: {len(routes)} connections, {2 * len(routes)} endpoints matched.")
    print("Label check: all labels in bounds, clear of each other and sampled wires.")


def main():
    add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{2 * W}" height="{2 * H}" viewBox="0 0 {W} {H}">')
    rect(0, 0, W, H, "#e7edf2")
    rect(1, 1, W - 2, H - 2, PAPER, 22)
    imu()
    sonar()
    bluetooth()
    blue_pill()
    oled()
    driver()
    motor("A", 200)
    motor("B", 660)
    battery()
    wiring()
    captions()
    check()
    add("</svg>")
    data = "\n".join(svg)
    OUT.with_suffix(".svg").write_text(data, encoding="utf-8")
    with pymupdf.open(stream=data.encode(), filetype="svg") as doc:
        pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
    im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    im = im.resize((2 * W, 2 * H), Image.Resampling.LANCZOS)
    im.save(OUT.with_suffix(".png"))
    DRAFT.mkdir(exist_ok=True)
    im.resize((W, H), Image.Resampling.LANCZOS).save(DRAFT / "preview_860.png")


if __name__ == "__main__":
    main()
