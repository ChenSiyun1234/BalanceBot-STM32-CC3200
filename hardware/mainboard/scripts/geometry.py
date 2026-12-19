"""Mechanical facts for the main board: the driver below, the modules on top. No placement in here.

Frame: origin on the lower left mounting hole of the MD220A, x right along the wheel axle, y towards its motor ports (the rear of
the cart), mm, seen from above. KiCad page: X = 112 + x, Y = 159.5 - y, so the board's top left corner is (100, 100).
Sources: [MD220A] its manual, pages 4 and 5, and its schematic; [ruler] measured on the cart; [seller] drawing of the module;
[est] usual size of that part type.
"""
import math

# The board hangs on the driver by these. They cannot move.
HOLES = {"H1": (0, 0), "H2": (58, 0), "H3": (0, 49), "H4": (58, 49)}   # [MD220A]
HOLE_DRILL = 3.8
PLUGS = {                                  # pad 1 and KiCad rotation, both sockets on the back
    "J7": (9.3, 0.0, 90),                  # yellow header, on the line through the two front screws [MD220A, ruler]
    "J18": (56.47, 21.93, 0),              # red header: 3.3 V at the rear, 5 V at the front, ground on the right [MD220A]
}
OUTLINE = (-12.0, -10.5, 70.0, 59.5)       # 82 along the axle, 70 across: flush with the lower deck
CORNER_R = 3.0
MOTORS = (-23.5, 81.5)                     # 105 mm clear between the motors [ruler]
CENTRE_X = 29.0                            # middle of the cart

SPACER = 15.0                              # driver to this board
TALLEST_DRIVER_PART = 11.0                 # [ruler]
DRIVER_PARTS = {                           # its tall parts, x0 y0 x1 y1 [MD220A]
    "DC jack": (-3.2, 31.1, 11.0, 40.8), "VIN": (-2.9, 18.3, 4.7, 29.0), "switch": (-6.6, 4.3, 4.7, 17.5),
    "cap B": (14.9, 30.1, 23.6, 39.5), "cap A": (40.1, 30.1, 48.9, 39.5), "VOUT": (53.3, 29.8, 61.3, 40.8),
    "5V 3V3 pins": (55.0, 10.4, 60.6, 26.0), "port B": (7.4, 44.5, 25.5, 52.5), "port A": (33.2, 44.5, 51.1, 52.5),
}
LOW_BOTTOM, HIGH_BOTTOM = 2.5, 6.0         # tallest part on the back above one of DRIVER_PARTS, and anywhere else
STANDOFF_R = 3.5                           # screw heads and standoffs: no parts and no copper on the outer layers

# Module bodies, relative to the middle of their pin row. u runs from pin 1 towards the last pin, v is 90 degrees to the left of u.
# (u0, u1, v0, v1, lowest, highest point above the board). A straight socket is 8.5 high, a module on it starts at 11.
MODULES = {
    "J1": {"GY-521": (-10.5, 10.5, -1.5, 14.5, 11, 14.6)},
    "J16": {"W25Q64": (-8, 8, -12.9, 1.7, 11, 14.6)},
    # The ICM42688 has no header yet. Soldered on the parts side it lies parts down, on the other side parts up; angled pins make it stand.
    "J5": {"ICM42688 parts down": (-10.65, 10.65, -10.6, 1.4, 9.8, 12.6), "ICM42688 parts up": (-10.65, 10.65, -1.4, 10.6, 11, 14),
           "ICM42688 standing right": (-10.65, 10.65, -4.1, 1.3, 8.5, 23.2), "ICM42688 standing left": (-10.65, 10.65, -1.3, 4.1, 8.5, 23.2)},
    "J3": {"HC-SR04": (-22.5, 22.5, -2.4, 1.2, 8.6, 31), "HC-SR04 transducers": (-21.5, 21.5, -15.1, -2.4, 10, 27)},   # faces -v
    "J2": {"HC-05": (-8, 8, -6, 6, 8.5, 48.1)},                 # straight socket: stands on its own angled pins
    "J4": {"OLED": (-13.7, 13.7, -26.3, 1.5, 11, 15)},          # straight socket: lies flat, glass up; the text runs along u
}
# With the two-row angled sockets: distance in front of the numbered pad row, along the way the socket opens.
ANGLED = {
    "J2": {"HC-05": (-8, 8, 14.9, 51.6, 0.9, 8.5)},             # lies flat, parts down, antenna at the far end; 39 mm long [ruler]
    "J4": {"OLED": (-13.7, 13.7, 15.2, 18.1, 2, 29.5)},         # stands, glass facing out
}
BLUE_PILL = (53.0, 22.5, 11, 21.1)         # centred on its two rows; the USB plug needs room past pin 1, the SWD plug past pin 20
SWD_PLUG = (14.0, 10.5, 12, 16)
XH_HIGH = 9.8                              # plug in place; above that only the wires, which start 1.6 mm inside the ends


def bottom_room(x0, y0, x1, y1):
    """Tallest part allowed on the back inside this rectangle, 0 if none."""
    def over(a, b, c, d):
        return min(x1, c) - max(x0, a) > 0 and min(y1, d) - max(y0, b) > 0
    if over(7.7, -1.6, 49.0, 1.6) or over(54.9, 10.2, 60.6, 23.5):      # the two sockets
        return 0
    if any(math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)) < STANDOFF_R for x, y in HOLES.values()):
        return 0
    return LOW_BOTTOM if any(over(*p) for p in DRIVER_PARTS.values()) else HIGH_BOTTOM
