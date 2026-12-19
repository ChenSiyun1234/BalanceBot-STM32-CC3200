"""Mechanical data for the main board, in one place. Plain Python 3; run it to check the placement.

Frame: origin on the lower left mounting hole of the MD220A, x right along the wheel axle, y towards its motor ports, mm,
seen from above. KiCad page: X = 112 + x, Y = 153.5 - y, so the board's top left corner is (100, 100).
Sources: [ruler] measured on the cart, about 0.5 mm, 2 mm for the long ones; [R3T] chassis manual; [photo] scaled from the
manual's photos; [est] usual size of that part type.
"""
import itertools
import math

# The header finds its own place; the slots take up the difference. Change these two if it sits elsewhere.
HEADER_X1 = 9.7           # pin 1 (E2A): 9.2 to 9.7 [ruler], 9.95 [photo]
HEADER_Y = 0.6            # 0 to 0.4 [photo], 0.7 to 1.7 [ruler]
HOLE_SLOT = (4.3, 6.0)    # M3 in a slot along y: 0.6 mm of play in x, 1.45 mm in y

HOLES = {"H1": (0, 0), "H2": (58, 0), "H3": (0, 49), "H4": (58, 49)}   # [ruler] and [R3T p6] agree
OUTLINE = (-12.0, -16.5, 70.0, 53.5)                                    # 82 along the axle, 70 across
CORNER_R = 3.0
DECK = (-10.5, 59.5)      # both decks, 70 mm deep [R3T p4]
MOTORS = (-23.5, 81.5)    # 105 mm clear between the motors [ruler]

SPACER = 15.0             # driver to this board; two long-tail 1x8 sockets bridge it
BOARD = 1.6
DRIVER_TO_DECK = 55.0     # top of the driver to the underside of the upper deck [ruler]
DRIVER_TOP = 5.0          # top of the driver above the lower deck: 60 [R3T p4] - 55
TALLEST_DRIVER_PART = 11.0  # [ruler]
LEAD = 1.8                # socket and XH tails below the board [est]
WHEEL_R = 32.5            # [R3T p4]; the axle lies in the plane of the lower deck

# ref: (pad 1 x, pad 1 y, KiCad rotation). At 0 a row runs to -y, at 90 to +x, at 180 to +y, at 270 to -x.
PADS = {
    "J7": (HEADER_X1, HEADER_Y, 90),   # on the bottom side; E2A is the left pin of the driver seen from above [R3T p6]
    "U1": (45.63, 39.62, 270),         # USB end to the right, SWD pins to the left
    "J1": (26.61, 4.0, 90),            # GY-521 parts up, body towards the rear: VCC on the left
    "J16": (53.65, 42.8, 90),          # W25Q64 parts up, body towards the front: DI on the left
    "J5": (14.75, -5.93, 270),         # LSM6DSO parts up: CS on the right of the front row
    "J6": (2.05, 16.93, 90),           # and INT2 on the left of the rear row, 22.86 mm further back
    "J3": (40.19, -5.6, 90),           # HC-SR04 standing, transducers to the front: VCC on the left
    "J2": (5.65, -14.2, 90),           # HC-05 standing, parts to the front: STATE on the left
    "J4": (33.69, 42.4, 0),            # OLED standing on its pins, glass to the rear: GND on the left; pads run to +x
}

# name: (centre x, centre y, width, height, lowest point above the board, highest point)
BOXES = {
    "U1 Blue Pill": (21.5, 32, 53, 22.5, 11, 21.1),
    "U1 rear row": (21.5, 39.62, 50.8, 2.54, 0, 8.5),
    "U1 front row": (21.5, 24.38, 50.8, 2.54, 0, 8.5),
    "SWD plug": (-12, 32, 14, 10.5, 12, 16),
    "J3": (44, -5.6, 10.16, 2.54, 0, 8.5),
    "HC-SR04": (44, -6.2, 45, 3.6, 8.6, 31),
    "HC-SR04 transducers": (44, -14.2, 43, 13, 10, 27),
    "HC-SR04 view": (44, -50, 43, 58.6, 10, 27),
    "J2": (12, -14.2, 15.24, 2.54, 0, 8.5),
    "HC-05": (12, -14.2, 16, 6, 8.6, 46.5),
    "J4": (37.5, 46.78, 10.16, 11.3, 0, 3),
    "OLED": (37.5, 55.5, 27, 3.8, -1, 27),
    "LSM6DSO": (8.4, 5.5, 25.4, 25.4, 11, 15.6),
    "J5": (8.4, -5.93, 15.24, 2.54, 0, 8.5),
    "J6": (8.4, 16.93, 15.24, 2.54, 0, 8.5),
    "GY-521": (35.5, 10.5, 21, 16, 11, 14.6),
    "J1": (35.5, 4.0, 20.32, 2.54, 0, 8.5),
    "W25Q64": (60, 37.2, 16, 14.5, 11, 14.6),
    "J16": (60, 42.8, 15.24, 2.54, 0, 8.5),
    "J10 DRV A": (60.2, 21, 17.4, 5.75, 0, 18),
    "J11 MOT A": (60.2, 9, 17.4, 5.75, 0, 18),
    "J12 DRV B": (14, 49.5, 17.4, 5.75, 0, 18),
    "J13 MOT B": (-8.1, 13, 5.75, 17.4, 0, 18),
    "J14 TEST": (58.6, 26.8, 20.32, 5.08, 0, 26),
    "J15 UART": (27, 49.5, 7.62, 2.54, 0, 26),
    "J8 CAN": (-4.8, -12.4, 12.4, 5.75, 0, 18),
    "J9 CAN": (-8.1, -2.9, 5.75, 12.4, 0, 18),
    "JP1": (23.1, 9, 2.5, 4.6, 0, 1),
    "JP2": (-1.8, -7.0, 5.08, 2.54, 0, 9),
    "J7 joints": (HEADER_X1 + 19.05, HEADER_Y, 40.64, 2.0, 0, 2),
}
OFF_BOARD = {"OLED", "SWD plug", "HC-SR04", "HC-SR04 transducers", "HC-SR04 view", "HC-05"}


def edges(b):
    x, y, w, h = b[:4]
    return x - w / 2, y - h / 2, x + w / 2, y + h / 2


def floor_angle(y, h):
    """Tilt in degrees at which a point y from the axle and h above it reaches the floor."""
    r = math.hypot(y, h)
    return math.degrees(math.acos(-WHEEL_R / r) - math.atan2(y, h)) if r > WHEEL_R else 180


def main():
    bad = []
    for (a, A), (b, B) in itertools.combinations(BOXES.items(), 2):
        p, q = edges(A), edges(B)
        ox, oy = min(p[2], q[2]) - max(p[0], q[0]), min(p[3], q[3]) - max(p[1], q[1])
        if min(ox, oy, min(A[5], B[5]) - max(A[4], B[4])) > 0.02 and not ("HC-SR04" in a and "HC-SR04" in b):
            bad.append("%s hits %s by %.1f x %.1f" % (a, b, ox, oy))
    for n, b in BOXES.items():
        e = edges(b)
        if n not in OFF_BOARD:
            gap = min(e[0] - OUTLINE[0], e[1] - OUTLINE[1], OUTLINE[2] - e[2], OUTLINE[3] - e[3])
            if gap < 0.99:
                bad.append("%s is %.2f mm from the edge" % (n, gap))
        if e[0] < MOTORS[0] + 3 or e[2] > MOTORS[1] - 3:
            bad.append("%s is within 3 mm of a motor" % n)
        for h, (x, y) in HOLES.items():
            slot = (HOLE_SLOT[1] - HOLE_SLOT[0]) / 2
            d = math.hypot(max(e[0] - x, 0, x - e[2]), max(e[1] - y - slot, 0, y - slot - e[3]))
            if b[4] < 4 and d < 3.5:
                bad.append("%s is %.1f mm from the screw at %s, the head and washer need 3.5" % (n, d, h))
    room = DRIVER_TO_DECK - SPACER - BOARD
    under = {n: b[5] for n, b in BOXES.items() if edges(b)[1] < DECK[1] and edges(b)[3] > DECK[0] - 0.5}
    for n, top in under.items():
        if top > room - 3:
            bad.append("%s needs %.1f mm, there is %.1f under the upper deck" % (n, top, room))
    mid, base = sum(DECK) / 2, DRIVER_TOP + SPACER
    deck = floor_angle(DECK[1] - mid, 0)
    for n, b in BOXES.items():
        if "view" not in n:
            for y in edges(b)[1::2]:
                for h in b[4:6]:
                    a = floor_angle(abs(y - mid), base + BOARD + h)
                    if a < deck + 1:
                        bad.append("%s reaches the floor at %.0f degrees, the deck only at %.0f" % (n, a, deck))
    print("\n".join(bad))
    print("board %.0f x %.0f mm, ERRORS: %d" % (OUTLINE[2] - OUTLINE[0], OUTLINE[3] - OUTLINE[1], len(bad)))
    print("joints clear the driver by %.1f mm" % (SPACER - LEAD - TALLEST_DRIVER_PART))
    top = max(under, key=under.get)
    print("under the upper deck: tallest is %s, %.1f of %.1f mm" % (top, under[top], room))
    print("past the deck: %.1f mm at the front, %.1f at the rear" % (DECK[0] - OUTLINE[1], OUTLINE[3] - DECK[1]))
    return bool(bad)


if __name__ == "__main__":
    raise SystemExit(main())
