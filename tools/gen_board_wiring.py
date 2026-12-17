"""Draw the STM32 build's wiring the way the boards look: a Blue Pill, the XTARK MD220A driver board and the modules.

Run from the repository root: python tools/gen_board_wiring.py
Writes STM32/images/wiring_boards.png (SVG drawn here, rasterised with PyMuPDF).
The MD220A follows the photo and header labels in XTARK's R3T chassis manual; it is drawn turned 180 degrees so its
signal header faces the Blue Pill, with the silkscreen text kept upright.
"""

from pathlib import Path

import fitz  # PyMuPDF

OUT = Path(__file__).resolve().parent.parent / "STM32" / "images" / "wiring_boards.png"
W, H = 1800, 1640
FONT = "Helvetica, Arial, sans-serif"

# Blue Pill headers, USB on the left, component side up (matches the board's silkscreen).
TOP_ROW = ["G", "G", "3.3", "R", "B11", "B10", "B1", "B0", "A7", "A6", "A5", "A4", "A3", "A2", "A1", "A0",
           "C15", "C14", "C13", "VB"]
BOTTOM_ROW = ["B12", "B13", "B14", "B15", "A8", "A9", "A10", "A11", "A12", "A15", "B3", "B4", "B5", "B6",
              "B7", "B8", "B9", "5V", "G", "3.3"]
# MD220A signal header as seen after turning the board 180 degrees (left to right).
MD_HEADER = [("PWMA", "DRIVER"), ("AIN2", "DRIVER"), ("AIN1", "DRIVER"), ("STBY", "DRIVER"), ("BIN1", "DRIVER"),
             ("BIN2", "DRIVER"), ("PWMB", "DRIVER"), ("3V3", "POWER"), ("5V", "POWER"), ("GND", "POWER"),
             ("ADC", "ADC"), ("E1B", "ENCODER"), ("E1A", "ENCODER"), ("E2B", "ENCODER"), ("E2A", "ENCODER")]

COL = {"motor": "#d64541", "enc": "#2e9e5b", "imu": "#2f7fd1", "bt": "#8e5bc9", "sonar": "#16a3a3",
       "oled": "#e08a1e", "v5": "#c0392b", "gnd": "#333333"}

e = []


def add(s):
    e.append(s)


def rect(x, y, w, h, fill, stroke="none", sw=0, rx=0, op=1, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="{sw}" opacity="{op}"{d}/>')


def circle(cx, cy, r, fill, stroke="none", sw=0):
    add(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')


def text(x, y, s, size=13, fill="#222", weight="normal", anchor="middle", rot=0, italic=False):
    t = f' transform="rotate({rot} {x:.1f} {y:.1f})"' if rot else ""
    st = ' font-style="italic"' if italic else ""
    add(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" fill="{fill}" '
        f'font-weight="{weight}" text-anchor="{anchor}"{st}{t}>{s}</text>')


def path(d, stroke, sw=3, fill="none", op=1):
    add(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round" '
        f'stroke-linecap="round" opacity="{op}"/>')


def pins(x, y, n, pitch, body="#1b1b1b", metal="#c9a227", vertical=False, size=16):
    pts = []
    for i in range(n):
        cx, cy = (x, y + i * pitch) if vertical else (x + i * pitch, y)
        rect(cx - size / 2, cy - size / 2, size, size, body, rx=2)
        rect(cx - 3.5, cy - 3.5, 7, 7, metal, rx=1)
        pts.append((cx, cy))
    return pts


def wire(points, colour, sw=3.2):
    """Orthogonal wire through the points, rounded corners, white halo so crossings stay readable."""
    d = f"M {points[0][0]:.1f} {points[0][1]:.1f}"
    for (x0, y0), (x1, y1), (x2, y2) in zip(points, points[1:], points[2:]):
        l0 = max(abs(x1 - x0), abs(y1 - y0)) or 1
        l1 = max(abs(x2 - x1), abs(y2 - y1)) or 1
        rr = min(10, l0 / 2, l1 / 2)
        ax, ay = x1 - (x1 - x0) / l0 * rr, y1 - (y1 - y0) / l0 * rr
        bx, by = x1 + (x2 - x1) / l1 * rr, y1 + (y2 - y1) / l1 * rr
        d += f" L {ax:.1f} {ay:.1f} Q {x1:.1f} {y1:.1f} {bx:.1f} {by:.1f}"
    d += f" L {points[-1][0]:.1f} {points[-1][1]:.1f}"
    path(d, "#ffffff", sw + 3)
    path(d, colour, sw)


def tag(x, y, s, colour):
    w = 7.3 * len(s) + 20
    rect(x - w / 2, y - 13, w, 25, "#ffffff", colour, 1.6, rx=12)
    text(x, y + 4.5, s, 12.5, colour, "bold")


def mark(pt, colour):
    circle(pt[0], pt[1], 11, "none", colour, 3)


def caption(x, y, title, sub, colour):
    text(x, y, title, 16, colour, "bold")
    if sub:
        text(x, y + 19, sub, 12.5, "#555")


def board(x, y, w, h, fill, edge="#00000040", holes=True):
    rect(x + 4, y + 6, w, h, "#000", rx=8, op=0.10)
    rect(x, y, w, h, fill, edge, 1.5, rx=8)
    if holes:
        for hx, hy in [(x + 12, y + 12), (x + w - 12, y + 12), (x + 12, y + h - 12), (x + w - 12, y + h - 12)]:
            circle(hx, hy, 5, "#ffffff", "#cfd6e0", 1.5)


# ============================================================================ Blue Pill
BP_X, BP_Y, BP_W, BP_H = 560, 430, 700, 290
PITCH = 33.2
x0 = BP_X + (BP_W - PITCH * 19) / 2 + 6
rect(BP_X + 6, BP_Y + 8, BP_W, BP_H, "#000", rx=10, op=0.12)
rect(BP_X, BP_Y, BP_W, BP_H, "#1f5fbf", "#164a96", 2, rx=10)
top_xy = pins(x0, BP_Y + 26, 20, PITCH)
bot_xy = pins(x0, BP_Y + BP_H - 26, 20, PITCH)
top_pins = {n: p for n, p in zip(TOP_ROW, top_xy)}
bot_pins = {n: p for n, p in zip(BOTTOM_ROW, bot_xy) if n not in bot_pins_skip} if (bot_pins_skip := ()) == () else {}
bot_pins = dict(zip(BOTTOM_ROW[:18], bot_xy[:18]))
bot_pins["G"] = bot_xy[18]
for n, (cx, cy) in zip(TOP_ROW, top_xy):
    text(cx, cy + 27, n, 11.5, "#e9f0ff")
for n, (cx, cy) in zip(BOTTOM_ROW, bot_xy):
    text(cx, cy - 17, n, 11.5, "#e9f0ff")
rect(BP_X - 26, BP_Y + BP_H / 2 - 22, 40, 44, "#b8bec6", "#8a9099", 1.5, rx=4)          # micro-USB
rect(BP_X - 20, BP_Y + BP_H / 2 - 12, 26, 24, "#3a3f45", rx=3)
swd = pins(BP_X + BP_W - 26, BP_Y + 92, 4, PITCH, vertical=True)                       # SWD header
for (cx, cy), lab in zip(swd, ["3.3", "DIO", "DCLK", "G"]):
    text(cx - 18, cy + 4, lab, 11, "#e9f0ff", anchor="end")
cx, cy = BP_X + BP_W * 0.52, BP_Y + BP_H / 2                                           # LQFP48 at 45 deg
add(f'<g transform="rotate(45 {cx} {cy})">')
rect(cx - 52, cy - 52, 104, 104, "#1d1d1f", "#000", 1, rx=4)
for i in range(12):
    o = -44 + i * 8
    rect(cx + o - 2, cy - 60, 4, 8, "#b9bec4"); rect(cx + o - 2, cy + 52, 4, 8, "#b9bec4")
    rect(cx - 60, cy + o - 2, 8, 4, "#b9bec4"); rect(cx + 52, cy + o - 2, 8, 4, "#b9bec4")
circle(cx - 36, cy - 36, 4, "#333")
add("</g>")
text(cx, cy - 4, "STM32", 15, "#d9d9d9", "bold")
text(cx, cy + 14, "F103C8T6", 12, "#bdbdbd")
rect(cx + 96, cy - 30, 30, 60, "#d0d4d9", "#9aa0a8", 1.5, rx=14)
text(cx + 111, cy + 4, "8M", 10, "#555")
rect(cx + 150, cy - 28, 34, 46, "#2a2a2a", rx=3)
rect(BP_X + 112, cy - 60, 30, 30, "#e8e8e8", "#999", 1, rx=3)
circle(BP_X + 127, cy - 45, 9, "#333")
text(BP_X + 127, cy - 70, "RESET", 10, "#e9f0ff")
for jy in (cy + 6, cy + 34):
    rect(BP_X + 70, jy - 9, 40, 18, "#f1c40f", "#b7950b", 1, rx=3)
text(BP_X + 90, cy + 62, "BOOT", 10, "#e9f0ff")
circle(BP_X + 170, cy + 42, 5, "#ff5a4f")
circle(BP_X + 190, cy + 42, 5, "#7CFC6a")
caption(BP_X - 150, BP_Y + 120, "Blue Pill", None, "#1f5fbf")
text(BP_X - 150, BP_Y + 142, "STM32F103C8T6", 13, "#444")
text(BP_X - 150, BP_Y + 160, "72 MHz Cortex-M3", 13, "#444")

# ============================================================================ top modules
gx, gy = 150, 130                                                                       # GY-521
board(gx, gy, 200, 130, "#2a62c7")
rect(gx + 78, gy + 30, 44, 44, "#1c1c1c", rx=3)
text(gx + 100, gy + 56, "MPU", 10, "#ccc")
gy_pins = dict(zip(["VCC", "GND", "SCL", "SDA", "XDA", "XCL", "AD0", "INT"], pins(gx + 26, gy + 112, 8, 21)))
for n, (px, py) in gy_pins.items():
    text(px, py - 16, n, 8.5, "#e9f0ff")
caption(gx + 100, gy - 32, "MPU-6050 (GY-521)", "I²C + data-ready interrupt", COL["imu"])

hx, hy = 690, 130                                                                       # HC-05
board(hx, hy, 230, 120, "#2a62c7")
rect(hx + 30, hy + 18, 170, 58, "#1e8a4c", "#14693a", 1, rx=4)
path(" ".join(f"{'M' if i == 0 else 'L'} {hx + 150 + (i % 2) * 36:.0f} {hy + 24 + i * 6:.0f}" for i in range(9)),
     "#d4af37", 2)
rect(hx + 50, hy + 32, 40, 30, "#222", rx=2)
bt_pins = dict(zip(["STATE", "RXD", "TXD", "GND", "VCC", "EN"], pins(hx + 52, hy + 102, 6, 25)))
for n, (px, py) in bt_pins.items():
    text(px, py - 14, n, 8.5, "#e9f0ff")
caption(hx + 115, hy - 32, "HC-05 Bluetooth", "UART, 9600 baud", COL["bt"])

sx, sy = 1190, 130                                                                      # HC-SR04
board(sx, sy, 260, 130, "#2a62c7")
for ox in (62, 198):
    circle(sx + ox, sy + 52, 38, "#c7ccd2", "#9aa1aa", 2)
    circle(sx + ox, sy + 52, 28, "#6e757d")
    circle(sx + ox, sy + 52, 24, "#8d949c")
rect(sx + 116, sy + 28, 28, 16, "#d0d4d9", rx=7)
sr_pins = dict(zip(["VCC", "Trig", "Echo", "Gnd"], pins(sx + 90, sy + 112, 4, 27)))
for n, (px, py) in sr_pins.items():
    text(px, py - 14, n, 9, "#e9f0ff")
caption(sx + 130, sy - 32, "HC-SR04 ultrasonic", "trigger and echo", COL["sonar"])

# ============================================================================ OLED (right)
ox, oy = 1470, 470
board(ox, oy, 200, 170, "#2a62c7")
rect(ox + 16, oy + 46, 168, 98, "#0b0b0d", "#333", 1, rx=3)
for i, line in enumerate(["A:+003 M:+0000", "P:0950 D:050", "vP:02300"]):
    text(ox + 28, oy + 76 + i * 22, line, 13, "#58b7ff", anchor="start")
oled_pins = dict(zip(["GND", "VCC", "SCL", "SDA"], pins(ox + 62, oy + 18, 4, 25)))
for n, (px, py) in oled_pins.items():
    text(px, py + 23, n, 9, "#e9f0ff")
caption(ox + 100, oy + 196, "0.96″ OLED (SSD1306)", "I²C status screen", COL["oled"])

# ============================================================================ MD220A driver board (turned 180)
DX, DY, DW, DH = 470, 880, 560, 470
rect(DX + 5, DY + 7, DW, DH, "#000", rx=18, op=0.14)
rect(DX, DY, DW, DH, "#151517", "#000", 1.5, rx=18)
rect(DX + DW / 2 - 52, DY + DH - 46, 104, 50, "#ffffff")                               # edge notch
for hx_, hy_ in [(DX + 30, DY + 30), (DX + DW - 30, DY + 30), (DX + 30, DY + DH - 30), (DX + DW - 30, DY + DH - 30)]:
    circle(hx_, hy_, 17, "#d8dbe0", "#9aa0a8", 2); circle(hx_, hy_, 9, "#ffffff")
# signal header (yellow) with group boxes like the silkscreen
hx0, hp = DX + 82, 27.5
md_xy = pins(hx0, DY + 54, 15, hp, body="#f4d03f", metal="#b7950b", size=18)
md_pins = {n: p for (n, _), p in zip(MD_HEADER, md_xy)}
for (n, _), (px, py) in zip(MD_HEADER, md_xy):
    text(px + 4, py + 18, n, 10, "#e8e8e8", anchor="start", rot=90)
for grp, a, b in (("DRIVER", 0, 6), ("POWER", 7, 9), ("ADC", 10, 10), ("ENCODER", 11, 14)):
    xa, xb = md_xy[a][0] - 14, md_xy[b][0] + 14
    rect(xa, DY + 30, xb - xa, 78, "none", "#e8e8e8", 1, rx=3, dash="3 3")
    text((xa + xb) / 2, DY + 124, grp, 10, "#cfcfcf", "bold")
# left side: VOUT terminal and the red 3V3 / 5V output header
rect(DX - 18, DY + 300, 66, 92, "#1f6fd1", "#16559f", 1.5, rx=4)
for k in range(2):
    circle(DX + 14, DY + 324 + k * 44, 13, "#c9ced6", "#8a929c", 1.5)
text(DX + 62, DY + 396, "VOUT", 9, "#cfcfcf", anchor="start")
pins(DX + 28, DY + 150, 6, 22, body="#d63a3a", metal="#f0c24b", vertical=True, size=16)
pins(DX + 50, DY + 150, 6, 22, body="#d63a3a", metal="#f0c24b", vertical=True, size=16)
for k, lab in enumerate(["3V3"] * 3 + ["5V"] * 3):
    text(DX + 66, DY + 154 + k * 22, lab, 9, "#cfcfcf", anchor="start")
# right side: power switch, VIN terminal, DC jack
rect(DX + DW - 70, DY + 140, 90, 52, "#b9bec4", "#80868e", 1.5, rx=3)
rect(DX + DW + 14, DY + 158, 18, 16, "#222", rx=2)
rect(DX + DW - 30, DY + 228, 66, 92, "#1f6fd1", "#16559f", 1.5, rx=4)
for k in range(2):
    circle(DX + DW + 2, DY + 252 + k * 44, 13, "#c9ced6", "#8a929c", 1.5)
rect(DX + DW - 70, DY + 340, 96, 70, "#0e0e0e", "#3a3a3a", 1.5, rx=4)
circle(DX + DW - 34, DY + 375, 16, "#2a2a2a", "#555", 2)
text(DX + DW - 80, DY + 270, "VIN", 9, "#cfcfcf", anchor="end")
# centre parts and silkscreen
text(DX + DW / 2, DY + 168, "MOTOR DRIVER", 30, "#f2f2f2", "bold", italic=True)
text(DX + DW / 2 + 128, DY + 168, "V1.0", 12, "#f2f2f2", italic=True, anchor="start")
rect(DX + 300, DY + 200, 82, 82, "#3a3d42", "#666", 1.5, rx=6)
text(DX + 341, DY + 248, "100", 22, "#b8bcc2", "bold")
rect(DX + 150, DY + 214, 52, 30, "#141414", "#3a3a3a", 1, rx=2)
text(DX + 205, DY + 300, "TB6612FNG", 15, "#f2f2f2", "bold")
text(DX + 205, DY + 318, "TK-MD220A-V1.0", 11, "#d8d8d8")
for cx_ in (DX + 170, DX + 390):                                                       # 220 uF capacitors
    circle(cx_, DY + 370, 36, "#e9eaec", "#a0a4aa", 2)
    text(cx_, DY + 366, "220", 11, "#333", "bold"); text(cx_, DY + 380, "25V", 9, "#333")
rect(DX + 250, DY + 340, 60, 30, "#0c0c0c", "#444", 1, rx=2)                           # TB6612 chip
for k in range(12):
    rect(DX + 253 + k * 4.6, DY + 334, 2.2, 6, "#b9bec4"); rect(DX + 253 + k * 4.6, DY + 370, 2.2, 6, "#b9bec4")
# motor sockets on the (now) bottom edge
sockets = {}
for k, (lab, sx_) in enumerate((("MOTOR-A", DX + 70), ("MOTOR-B", DX + DW - 70 - 150))):
    rect(sx_, DY + DH - 20, 150, 46, "#f6f6f2", "#bcbcb4", 1.5, rx=4)
    for j in range(6):
        rect(sx_ + 16 + j * 22, DY + DH - 4, 10, 18, "#d9d9d2")
    text(sx_ + 75, DY + DH - 30, lab, 10, "#cfcfcf", "bold")
    sockets[lab] = (sx_ + 75, DY + DH + 26)
caption(DX + DW / 2, DY + DH + 120, "XTARK MD220A driver / power board", "TB6612FNG, 5 V and 3.3 V outputs", COL["motor"])


# ============================================================================ motors with encoders
def motor(x, y, flip=False):
    s = -1 if flip else 1
    gx_ = x if not flip else x - 170
    rect(gx_, y, 170, 66, "#f2c230", "#c79a12", 1.5, rx=6)                             # TT gearbox
    rect(gx_ + 64, y + 14, 42, 38, "#e0ae1c", rx=4)
    can_x = gx_ + 170 if not flip else gx_ - 74
    rect(can_x, y + 8, 74, 50, "#c3c8ce", "#8a9098", 1.5, rx=8)                        # motor can
    enc_x = can_x + 74 if not flip else can_x - 20
    rect(enc_x, y - 2, 20, 70, "#1e8a4c", "#14693a", 1, rx=3)                          # encoder board
    wx = gx_ + 40
    circle(wx, y + 108, 40, "#222", "#000", 2); circle(wx, y + 108, 20, "#f2c230")     # wheel below
    rect(wx - 3, y + 66, 6, 22, "#f6f6f6")
    return (enc_x + 10, y - 2)


MY = DY + DH + 72
ma = motor(310, MY, flip=False)
mb = motor(1190, MY, flip=True)
for (sock, enc), dxs in (((sockets["MOTOR-A"], ma), -1), ((sockets["MOTOR-B"], mb), 1)):
    for j, c in enumerate(["#d63a3a", "#222", "#f1c40f", "#2e9e5b", "#2f7fd1", "#eeeeee"]):
        o = (j - 2.5) * 4
        path(f"M {sock[0] + o:.1f} {sock[1]:.1f} C {sock[0] + o:.1f} {sock[1] + 30:.1f} "
             f"{enc[0] + o:.1f} {enc[1] - 30:.1f} {enc[0] + o:.1f} {enc[1]:.1f}", c, 2.2)
text(310 + 132, MY + 178, "motor A (MC130, 13-line encoder)", 12.5, "#555")
text(1190 - 132, MY + 178, "motor B", 12.5, "#555")

# ============================================================================ wires
for name, bp, ymid in (("SCL", "B10", 330), ("SDA", "B11", 345), ("INT", "A5", 360)):      # IMU
    p0, p1 = gy_pins[name], top_pins[bp]
    wire([p0, (p0[0], ymid), (p1[0], ymid), p1], COL["imu"]); mark(p1, COL["imu"])
tag(330, 300, "I²C + INT", COL["imu"])
for name, bp, ymid in (("TXD", "A3", 300), ("RXD", "A2", 285)):                           # Bluetooth
    p0, p1 = bt_pins[name], top_pins[bp]
    wire([p0, (p0[0], ymid), (p1[0], ymid), p1], COL["bt"]); mark(p1, COL["bt"])
tag(880, 284, "USART2", COL["bt"])
p0, p1 = sr_pins["Trig"], top_pins["B0"]                                                  # ultrasonic
wire([p0, (p0[0], 380), (p1[0], 380), p1], COL["sonar"]); mark(p1, COL["sonar"])
p0, p1 = sr_pins["Echo"], bot_pins["A12"]
wire([p0, (p0[0], 395), (1410, 395), (1410, 790), (p1[0], 790), p1], COL["sonar"]); mark(p1, COL["sonar"])
tag(1330, 380, "trigger / echo", COL["sonar"])
for name, bp, yy in (("SCL", "B8", 445), ("SDA", "B9", 430)):                             # OLED
    p0, p1 = oled_pins[name], bot_pins[bp]
    wire([p1, (p1[0], 760 if name == "SCL" else 770), (1445, 760 if name == "SCL" else 770), (1445, yy),
          (p0[0], yy), p0], COL["oled"])
    mark(p1, COL["oled"])
tag(1500, 760, "I²C", COL["oled"])
# motor control from the bottom row down to the DRIVER pins
ctrl = [("PWMA", "A8"), ("AIN2", "B13"), ("AIN1", "B12"), ("STBY", None), ("BIN1", "B14"), ("BIN2", "B15"),
        ("PWMB", "A11")]
lanes = {"AIN1": 770, "AIN2": 780, "BIN1": 790, "BIN2": 800, "PWMA": 810, "PWMB": 820}
for name, bp in ctrl:
    if bp is None:
        continue
    p0, p1 = md_pins[name], bot_pins[bp]
    wire([p1, (p1[0], lanes[name]), (p0[0], lanes[name]), p0], COL["motor"]); mark(p1, COL["motor"])
p0, p1 = md_pins["STBY"], top_pins["A4"]                                                  # STBY from the top row
wire([p1, (p1[0], 405), (530, 405), (530, 840), (p0[0], 840), p0], COL["motor"], 2.6); mark(p1, COL["motor"])
tag(668, 748, "PWM 20 kHz + direction", COL["motor"])
for name, bp, lane in (("E1B", "B3", 845), ("E1A", "A15", 835), ("E2B", "B5", 825), ("E2A", "B4", 815)):
    p0, p1 = md_pins[name], bot_pins[bp]
    wire([p1, (p1[0], lane), (p0[0], lane), p0], COL["enc"]); mark(p1, COL["enc"])
tag(952, 748, "encoders (5 V, A/B)", COL["enc"])
# power: 5V and GND from the driver board to the Blue Pill
p0, p1 = md_pins["5V"], bot_pins["5V"]
wire([p0, (p0[0], 892), (p1[0], 892), p1], COL["v5"], 3.6); mark(p1, COL["v5"])
p0, p1 = md_pins["GND"], bot_pins["G"]
wire([p0, (p0[0], 902), (p1[0], 902), p1], COL["gnd"], 3.6); mark(p1, COL["gnd"])
tag(1182, 800, "5 V + GND", COL["v5"])

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}">'
       f'<rect width="{W}" height="{H}" fill="#ffffff"/>' + "".join(e) + "</svg>")
doc = fitz.open(stream=svg.encode("utf-8"), filetype="svg")
pix = doc[0].get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
pix.save(str(OUT))
print(OUT, pix.width, "x", pix.height)
