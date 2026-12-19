"""Mechanical data for the main board, in one place. Plain Python 3; run it to check the placement.

Frame: origin on the lower left mounting hole of the MD220A, x right along the wheel axle, y towards its motor ports, mm,
seen from above. KiCad page: X = 112 + x, Y = 159.5 - y, so the board's top left corner is (100, 100).
Sources: [MD220A] its manual, page 4, a drawing to scale; [ruler] measured on the cart, about 0.5 mm, 2 mm for the long ones;
[R3T] chassis manual; [est] usual size of that part type.
"""
import itertools
import math

HEADER_X1 = 9.3           # pin 1 (E2A) [MD220A]; 9.4 [ruler]
HEADER_Y = 0.0            # on the line through the two front screws [MD220A], and seen on the real board
HOLE_DRILL = 3.8          # M3 screw, 0.35 mm of play any way

HOLES = {"H1": (0, 0), "H2": (58, 0), "H3": (0, 49), "H4": (58, 49)}   # [MD220A]
OUTLINE = (-12.0, -10.5, 70.0, 59.5)                                    # 82 along the axle, 70 across: flush with the deck
CORNER_R = 3.0
DECK = (-10.5, 59.5)      # both decks, 70 mm deep [R3T p4]
MOTORS = (-23.5, 81.5)    # 105 mm clear between the motors [ruler]

SPACER = 15.0             # driver to this board; two long-tail 1x8 sockets bridge it
BOARD = 1.6
DRIVER_TO_DECK = 55.0     # top of the driver to the underside of the upper deck [ruler]
TALLEST_DRIVER_PART = 11.0  # [ruler]
LEAD = 1.8                # socket and XH tails below the board [est]

# Tall parts on the driver, x0 y0 x1 y1 [MD220A]. Nothing on this board may hang lower than LEAD above them.
DRIVER_PARTS = {
    "DC jack": (-3.2, 31.1, 11.0, 40.8), "VIN": (-2.9, 18.3, 4.7, 29.0), "switch": (-6.6, 4.3, 4.7, 17.5),
    "cap B": (14.9, 30.1, 23.6, 39.5), "cap A": (40.1, 30.1, 48.9, 39.5), "VOUT": (53.3, 29.8, 61.3, 40.8),
    "5V 3V3 pins": (55.0, 10.4, 60.6, 26.0), "port B": (7.4, 44.5, 25.5, 52.5), "port A": (33.2, 44.5, 51.1, 52.5),
}

# ref: (pad 1 x, pad 1 y, KiCad rotation). At 0 a vertical socket runs to -y, at 90 to +x, at 180 to +y, at 270 to -x.
PADS = {
    "J7": (HEADER_X1, HEADER_Y, 90),   # on the bottom side; E2A is the left pin of the driver seen from above
    "U1": (53.18, 48.82, 270),         # USB end to the right, SWD pins to the left
    "J1": (26.49, 28.2, 270),          # GY-521 parts up, body towards the front, as on the breadboard: VCC on the right
    "J5": (31.11, 28.2, 90),           # ICM42688 parts down, names up, body towards the front: VCC on the left
    "J16": (57.3, 31.48, 180),            # W25Q64 parts up, body towards the right edge: DI at the front
    "J3": (7.19, 4.7, 90),             # HC-SR04 standing, transducers to the front: VCC on the left
}

# name: (centre x, centre y, width, height, lowest point above the board, highest point)
BOXES = {
    "U1 Blue Pill": (29.05, 41.2, 53, 22.5, 11, 21.1),
    "U1 rear row": (29.05, 48.82, 50.8, 2.54, 0, 8.5),
    "U1 front row": (29.05, 33.58, 50.8, 2.54, 0, 8.5),
    "SWD plug": (-4.45, 41.2, 14, 10.5, 12, 16),
    "J1": (17.6, 28.2, 20.32, 2.54, 0, 8.5),
    "GY-521": (17.6, 21.7, 21, 16, 11, 14.6),
    "J5": (40.0, 28.2, 20.32, 2.54, 0, 8.5),
    "ICM42688": (40.0, 23.6, 21.3, 12, 9.8, 12.6),     # 12.0 x 21.3 mm, pins 1.4 mm from the long edge [seller drawing]
    "J2 pads": (37.8, 15.15, 5.1, 15.24, 0, 5.2),
    "J2 body": (30.0, 15.15, 8.6, 15.24, 0, 5.2),
    "HC-05": (7.0, 15.15, 37.4, 16.5, 0.9, 8.5),
    "J3": (11, 4.7, 10.16, 2.54, 0, 8.5),
    "HC-SR04": (11, 4.1, 45, 3.6, 8.6, 31),
    "HC-SR04 transducers": (11, -4.1, 43, 12.8, 10, 27),
    "HC-SR04 view": (11, -40, 43, 59, 10, 27),
    "J4": (47.9, 14.6, 10.16, 13.9, 0, 5.2),
    "OLED": (47.9, 5.5, 27.4, 4.0, 2, 29.5),
    "OLED view": (47.9, -30, 22, 67, 19, 29),
    "W25Q64": (62.9, 37.83, 14.5, 16, 11, 14.6),
    "J16": (57.3, 37.83, 2.54, 15.24, 0, 8.5),
    "J14 TEST": (66.3, 0.8, 5.08, 20.32, 0, 18),
    "J15 UART": (67.5, 16.5, 2.54, 7.62, 0, 18),
    "JP1": (31.5, 25.1, 4.6, 2.5, 0, 1),
    "JP2": (4.15, 55.6, 2.54, 5.08, 0, 11),
    "J7 joints": (HEADER_X1 + 19.05, HEADER_Y, 40.64, 2.0, 0, 2),
}
# JST XH, top entry: 5.75 mm deep, 9.8 mm high with the plug in [JST]. Above that only the wires, which start 1.6 mm inside the ends.
XH = {
    "J12 DRV B": (15.4, 55.6, 6), "J10 DRV A": (42.6, 55.6, 6),
    "J13 MOT B": (-2.3, 26.3, 6), "J11 MOT A": (60.3, 26.3, 6),
    "J9 CAN": (-4.6, 55.6, 4), "J8 CAN": (62.6, 55.6, 4),
}
for name, (x, y, n) in XH.items():
    BOXES[name] = (x, y, 2.5 * (n - 1) + 4.9, 5.75, 0, 9.8)
    BOXES[name.split()[0] + " wires"] = (x, y, 2.5 * (n - 1) + 1.8, 3, 9.8, 18)

OFF_BOARD = {"OLED", "OLED view", "W25Q64", "SWD plug", "HC-SR04", "HC-SR04 transducers", "HC-SR04 view", "HC-05"}


def edges(b):
    x, y, w, h = b[:4]
    return x - w / 2, y - h / 2, x + w / 2, y + h / 2


def stacked():
    """Seen from above, module bodies may not cover each other or another module's socket. The HC-SR04 transducers and the SWD
    plug are the two exceptions."""
    modules = {"U1 Blue Pill": "U1", "GY-521": "J1", "ICM42688": "J5", "HC-05": "J2", "HC-SR04": "J3", "OLED": "J4", "W25Q64": "J16"}
    out = []
    for n, own in modules.items():
        p = edges(BOXES[n])
        for m, b in BOXES.items():
            other = m in modules and list(modules).index(m) > list(modules).index(n)
            socket = m.split()[0] in modules.values() and m not in modules and m.split()[0] != own
            q = edges(b)
            ox, oy = min(p[2], q[2]) - max(p[0], q[0]), min(p[3], q[3]) - max(p[1], q[1])
            if (other or socket) and min(ox, oy) > 0.02:
                out.append("%s covers %s by %.1f x %.1f" % (n, m, ox, oy))
    return out


def main():
    bad = stacked()
    for (a, A), (b, B) in itertools.combinations(BOXES.items(), 2):
        p, q = edges(A), edges(B)
        ox, oy = min(p[2], q[2]) - max(p[0], q[0]), min(p[3], q[3]) - max(p[1], q[1])
        same = a.split()[0] == b.split()[0]
        if min(ox, oy, min(A[5], B[5]) - max(A[4], B[4])) > 0.02 and not same:
            bad.append("%s hits %s by %.1f x %.1f" % (a, b, ox, oy))
        if not same and A[4] == B[4] == 0 and min(A[5], B[5]) > 3 and min(ox, oy) > -0.98:
            bad.append("%s and %s are %.2f mm apart, the courtyards need 1.0" % (a, b, -min(ox, oy)))
    for n, b in BOXES.items():
        e = edges(b)
        if n not in OFF_BOARD:
            gap = min(e[0] - OUTLINE[0], e[1] - OUTLINE[1], OUTLINE[2] - e[2], OUTLINE[3] - e[3])
            if gap < 0.99:
                bad.append("%s is %.2f mm from the edge" % (n, gap))
        if e[0] < MOTORS[0] + 3 or e[2] > MOTORS[1] - 3:
            bad.append("%s is within 3 mm of a motor" % n)
        for h, (x, y) in HOLES.items():
            d = math.hypot(max(e[0] - x, 0, x - e[2]), max(e[1] - y, 0, y - e[3]))
            if b[4] < 4 and d < 3.5:
                bad.append("%s is %.1f mm from the screw at %s, the head needs 3.5" % (n, d, h))
    room = DRIVER_TO_DECK - SPACER - BOARD
    under = {n: b[5] for n, b in BOXES.items() if edges(b)[1] < DECK[1] and edges(b)[3] > DECK[0] - 0.5}
    for n, top in under.items():
        if top > room - 3:
            bad.append("%s needs %.1f mm, there is %.1f under the upper deck" % (n, top, room))
    for n, b in BOXES.items():
        e = edges(b)
        if "view" not in n and (e[1] < DECK[0] - 0.02 or e[3] > DECK[1] + 0.02):
            bad.append("%s sticks out past the deck" % n)
    print("\n".join(bad))
    print("board %.0f x %.0f mm, ERRORS: %d" % (OUTLINE[2] - OUTLINE[0], OUTLINE[3] - OUTLINE[1], len(bad)))
    print("joints clear the driver by %.1f mm" % (SPACER - LEAD - TALLEST_DRIVER_PART))
    top = max(under, key=under.get)
    print("under the upper deck: tallest is %s, %.1f of %.1f mm" % (top, under[top], room))
    return bool(bad)


if __name__ == "__main__":
    raise SystemExit(main())
