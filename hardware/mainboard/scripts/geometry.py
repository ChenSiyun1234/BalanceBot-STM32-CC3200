"""Mechanical data for the main board, in one place. Plain Python 3; run it to check the placement.

Frame: origin on the lower left mounting hole of the MD220A, x right, y towards its motor ports, mm, seen from above.
KiCad page: X = 106 + x, Y = 165.5 - y, so the board's top left corner is (100, 100).
Sources: [R3T p4/p6] chassis manual, [photo] scaled from the manual's product photos, [est] usual size of that part type.
"""
import itertools

# Change these three if the header turns out to sit elsewhere.
HEADER_X1 = 9.95          # pin 1 (E2A); the row is centred between the holes in the photo, to 0.1 mm
HEADER_Y = 0.0            # row on the line through the two lower holes, 0.15 mm off in the photo
HOLE_DRILL = 4.3          # M3 screw in a 4.3 mm hole: the board can shift 0.6 mm any way to suit the header

HOLES = {"H1": (0, 0), "H2": (58, 0), "H3": (0, 49), "H4": (58, 49)}   # [R3T p6]
OUTLINE = (-6.0, -16.5, 64.0, 65.5)                                     # 70 x 82, centred on the holes
CORNER_R = 3.0
DECK = (-10.5, 59.5)                                                    # both decks, 70 mm deep [R3T p4]

# Heights above the lower deck
DRIVER_POST = 25.0        # [photo] 23 to 25
SPACER = 15.0             # between the driver and this board; long-tail 1x8 sockets bridge it
BOARD = 1.6
DECK_GAP = 60.0           # [R3T p4]
TALLEST_DRIVER_PART = 11.0  # DC jack [est]
LEAD = 1.7                # solder joint under the board [est]

# ref: (pad 1 x, pad 1 y, KiCad rotation). At 0 a row runs to -y, at 90 to +x, at 180 to +y, at 270 to -x.
PADS = {
    "J7": (HEADER_X1, HEADER_Y, 90),   # on the bottom side; E2A is the left pin of the driver seen from above [R3T p6]
    "U1": (49.12, 3.47, 180),          # USB end at the front edge, SWD pins reachable from the rear
    "J1": (21.89, 24.4, 270),          # GY-521 parts up, body towards the front: VCC on the right
    "J16": (15.85, 8.2, 90),           # W25Q64 parts up, body towards the front: DI on the left
    "J5": (21.95, 27.27, 270),         # LSM6DSO parts up: CS on the right of the front row
    "J6": (9.25, 50.13, 90),           # and INT2 on the left of the rear row, 22.86 mm further back
    "J3": (25.19, -14.2, 90),          # HC-SR04 standing, transducers to the front: VCC on the left
    "J2": (61.35, 63.1, 270),          # HC-05 standing, parts to the rear: STATE on the right
    "J4": (3.99, 54.47, 0),            # OLED standing on its pins, glass to the rear: GND on the left; pads run to +x
}

# name: (centre x, centre y, width, height, lowest point above the board, highest point)
BOXES = {
    "U1 Blue Pill": (41.5, 27.6, 22.5, 53, 11, 21.1),
    "U1 left row": (33.88, 27.6, 2.54, 50.8, 0, 8.5),
    "U1 right row": (49.12, 27.6, 2.54, 50.8, 0, 8.5),
    "SWD plug": (41.5, 61.2, 10.5, 14, 12, 16),
    "J3": (29, -14.2, 10.16, 2.54, 0, 8.5),
    "HC-SR04": (29, -13.6, 45, 3.6, 8.6, 31),
    "J2": (55, 63.1, 15.24, 2.54, 0, 8.5),
    "HC-05": (55, 62.2, 16, 5, 8.6, 46),
    "J4": (7.8, 58.85, 10.16, 11.3, 0, 3),
    "OLED": (7.8, 68.5, 27, 3.5, -1, 27),
    "LSM6DSO": (15.6, 38.7, 25.4, 25.4, 11, 15.6),
    "J5": (15.6, 38.7 - 11.43, 15.24, 2.54, 0, 8.5),
    "J6": (15.6, 38.7 + 11.43, 15.24, 2.54, 0, 8.5),
    "GY-521": (13, 17.9, 21, 16, 11, 14.6),
    "J1": (13, 24.4, 20.32, 2.54, 0, 8.5),
    "W25Q64": (22.2, 2.6, 16, 14.5, 11, 14.6),
    "J16": (22.2, 8.2, 15.24, 2.54, 0, 8.5),
    "J12 DRV B": (-2.1, 32.4, 5.75, 17.4, 0, 10),
    "J13 MOT B": (-2.1, 13.4, 5.75, 17.4, 0, 10),
    "J10 DRV A": (60.1, 32.4, 5.75, 17.4, 0, 10),
    "J11 MOT A": (60.1, 13.4, 5.75, 17.4, 0, 10),
    "J14 TEST": (5.2, -7.2, 20.32, 5.08, 0, 11),
    "J8 CAN": (42.5, -7.4, 12.4, 5.75, 0, 10),
    "J9 CAN": (56.3, -7.4, 12.4, 5.75, 0, 10),
    "JP1": (6.3, 5.3, 2.54, 7.62, 0, 9),
    "J15 UART": (10.4, 5.3, 2.54, 7.62, 0, 11),
    "JP2": (33, -7.2, 5.08, 2.54, 0, 9),
    "J7 joints": (HEADER_X1 + 19.05, HEADER_Y, 40.64, 2.0, 0, 2),
}
OFF_BOARD = {"OLED", "SWD plug", "HC-SR04", "HC-05"}


def edges(b):
    x, y, w, h = b[:4]
    return x - w / 2, y - h / 2, x + w / 2, y + h / 2


def main():
    bad = []
    for (a, A), (b, B) in itertools.combinations(BOXES.items(), 2):
        p, q = edges(A), edges(B)
        ox, oy = min(p[2], q[2]) - max(p[0], q[0]), min(p[3], q[3]) - max(p[1], q[1])
        if min(ox, oy, min(A[5], B[5]) - max(A[4], B[4])) > 0.02:
            bad.append("%s hits %s by %.1f x %.1f" % (a, b, ox, oy))
    for n, b in BOXES.items():
        e = edges(b)
        if n not in OFF_BOARD:
            gap = min(e[0] - OUTLINE[0], e[1] - OUTLINE[1], OUTLINE[2] - e[2], OUTLINE[3] - e[3])
            if gap < 0.99:
                bad.append("%s is %.2f mm from the edge" % (n, gap))
        for h, (x, y) in HOLES.items():
            d = (max(e[0] - x, 0, x - e[2]) ** 2 + max(e[1] - y, 0, y - e[3]) ** 2) ** 0.5
            if b[4] < 4 and d < 3.6:
                bad.append("%s is %.1f mm from the centre of %s, the screw head needs 3.6" % (n, d, h))
    base = DRIVER_POST + BOARD + SPACER + BOARD
    under = {n: b[5] for n, b in BOXES.items() if edges(b)[1] < DECK[1] and edges(b)[3] > DECK[0] and n not in ("HC-05", "HC-SR04")}
    top = max(under, key=under.get)
    print("\n".join(bad))
    print("board %.0f x %.0f mm, ERRORS: %d" % (OUTLINE[2] - OUTLINE[0], OUTLINE[3] - OUTLINE[1], len(bad)))
    print("joints clear the driver by %.1f mm" % (SPACER - LEAD - TALLEST_DRIVER_PART))
    print("tallest part between the decks: %s, %.1f mm of %.0f" % (top, base + under[top], DECK_GAP))
    second = sorted(under.values())[-2]
    print("next tallest: %.1f mm" % (base + second))
    return bool(bad)


if __name__ == "__main__":
    raise SystemExit(main())
