"""Check a finished board against geometry.py, whatever its placement. Run with KiCad's own python:
    python check_layout.py mainboard.kicad_pcb ["parts down" | "parts up" | "standing left" | "standing right"]
The option says how the header goes onto the ICM42688 module; parts down is the seller's way.
"""
import itertools
import math
import sys

import pcbnew as k

import geometry as g

sys.stdout.reconfigure(encoding="utf-8")
board = k.LoadBoard(sys.argv[1])
parts = {f.GetReference(): f for f in board.GetFootprints() if not f.GetReference().startswith("LOGO")}
bad, note = [], []


def at(v):
    return k.ToMM(v.x) - 112, 159.5 - k.ToMM(v.y)


def pads(ref):
    return {p.GetNumber(): at(p.GetPosition()) for p in parts[ref].Pads() if p.GetNumber()}


def box(points):
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def overlap(a, b):
    return min(min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1]))


def fab(f):
    s = [d.GetBoundingBox() for d in f.GraphicalItems() if d.GetLayer() in (k.F_Fab, k.B_Fab) and d.Type() not in (k.PCB_TEXT_T, k.PCB_FIELD_T)]
    s = s or [p.GetBoundingBox() for p in f.Pads()]
    return box([at(k.VECTOR2I(q.GetLeft(), q.GetBottom())) for q in s] + [at(k.VECTOR2I(q.GetRight(), q.GetTop())) for q in s])


# 1. outline and the parts that have to meet the driver
e = board.GetBoardEdgesBoundingBox()
line = max(d.GetWidth() for d in board.GetDrawings() if d.GetLayer() == k.Edge_Cuts) / 2
got = box([at(k.VECTOR2I(int(e.GetLeft() + line), int(e.GetBottom() - line))), at(k.VECTOR2I(int(e.GetRight() - line), int(e.GetTop() + line)))])
if max(abs(a - b) for a, b in zip(got, g.OUTLINE)) > 0.02:
    bad.append("outline is %s, want %s" % (got, g.OUTLINE))
for h, p in g.HOLES.items():
    if math.dist(at(next(iter(parts[h].Pads())).GetPosition()), p) > 0.01:
        bad.append("%s is off" % h)
x, y, _ = g.PLUGS["J7"]
want = {"J7": {str(i + 1): (x + 2.54 * i, y) for i in range(16)}}
x, y, _ = g.PLUGS["J18"]
want["J18"] = {str(i + 1): (x + 2.54 * (i % 2), y - 2.54 * (i // 2)) for i in range(10)}
for ref, w in want.items():
    p = pads(ref)
    if any(math.dist(p[n], w[n]) > 0.01 for n in w) or not parts[ref].IsFlipped():
        bad.append("%s does not meet the driver" % ref)

# 2. module bodies
bodies = {}


def place(name, origin, u, v, b):
    bodies[name] = box([(origin[0] + s * u[0] + t * v[0], origin[1] + s * u[1] + t * v[1]) for s in b[:2] for t in b[2:4]]) + b[4:]


icm = sys.argv[2] if len(sys.argv) > 2 else "parts down"
facing = None
for ref, shapes in g.MODULES.items():
    p = pads(ref)
    first, last = p["1"], p[str(len(p))]
    mid, size = ((first[0] + last[0]) / 2, (first[1] + last[1]) / 2), math.dist(first, last)
    u = ((last[0] - first[0]) / size, (last[1] - first[1]) / size)
    v = (-u[1], u[0])
    spare = [at(q.GetPosition()) for q in parts[ref].Pads() if not q.GetNumber()]
    if spare:                              # angled socket: it opens on the side of the unused row
        c = (sum(q[0] for q in spare) / len(spare), sum(q[1] for q in spare) / len(spare))
        v, shapes = ((c[0] - mid[0]) / 2.54, (c[1] - mid[1]) / 2.54), g.ANGLED[ref]
    if ref == "J5":
        shapes = {"ICM42688": shapes["ICM42688 " + icm]}
    for n, b in shapes.items():
        place(n, mid, u, v, b)
    if ref == "J3":
        facing = (-v[0], -v[1])
p = pads("U1")
mid = (sum(q[0] for q in p.values()) / 40, sum(q[1] for q in p.values()) / 40)
u = ((p["20"][0] - p["1"][0]) / 48.26, (p["20"][1] - p["1"][1]) / 48.26)
v = (-u[1], u[0])
w, d, lo, hi = g.BLUE_PILL
place("Blue Pill", mid, u, v, (-w / 2, w / 2, -d / 2, d / 2, lo, hi))
s, d, lo, hi = g.SWD_PLUG
place("SWD plug", mid, u, v, (w / 2, w / 2 + s, -d / 2, d / 2, lo, hi))
place("USB plug", mid, u, v, (-w / 2 - 25, -w / 2, -6, 6, 10, 18))

real = {n: b for n, b in bodies.items() if n != "USB plug"}
for (a, A), (b, B) in itertools.combinations(real.items(), 2):
    if a.split()[0] != b.split()[0] and overlap(A, B) > 0.02:
        bad.append("%s and %s overlap by %.1f mm" % (a, b, overlap(A, B)))
own = {"GY-521": "J1", "W25Q64": "J16", "ICM42688": "J5", "HC-SR04": "J3", "HC-05": "J2", "OLED": "J4", "Blue": "U1", "SWD": "U1"}
front = {r: fab(f) for r, f in parts.items() if not f.IsFlipped() and r not in g.HOLES}
for n, b in real.items():
    for r, q in front.items():
        if r == own[n.split()[0]] or r in ("U1", "J16") and n == "SWD plug":
            continue
        if overlap(b, q) > 0.02:
            bad.append("%s covers %s by %.1f mm" % (n, r, overlap(b, q)))
for n, b in real.items():
    out = (g.OUTLINE[0] - b[0], b[2] - g.OUTLINE[2], g.OUTLINE[1] - b[1], b[3] - g.OUTLINE[3])
    limit = (6, 6, 16, 3) if n.startswith("HC-SR04") else (6, 6, 3, 3)
    if any(o > lim + 0.02 for o, lim in zip(out, limit)):
        bad.append("%s sticks out too far: left %.1f right %.1f front %.1f rear %.1f" % ((n,) + out))
if overlap(bodies["USB plug"], bodies["W25Q64"]) > 0 or any(overlap(bodies["USB plug"], b) > 0 and b[5] > 10 for n, b in real.items()):
    note.append("a module stands in the way of the USB plug")

# 3. what the sonar and the display look at
s = bodies["HC-SR04"]
if facing is None or facing[1] > -0.99 or abs((s[0] + s[2]) / 2 - g.CENTRE_X) > 0.5:
    bad.append("the HC-SR04 has to sit in the middle (x = %.0f) and face the front" % g.CENTRE_X)
t = bodies["HC-SR04 transducers"]
for n, b in real.items():
    if not n.startswith("HC-SR04") and b[1] < t[1] and min(b[2], t[2]) - max(b[0], t[0]) > 0 and b[5] > 10:
        bad.append("%s stands in front of the HC-SR04" % n)
o = bodies["OLED"]
if min(o[0] - g.OUTLINE[0], g.OUTLINE[2] - o[2], o[1] - g.OUTLINE[1], g.OUTLINE[3] - o[3]) > 3:
    bad.append("the OLED is not at an edge")

# 4. parts on the back
HEIGHT = {"C1": 5.4, "D1": 2.4, "D4": 1.1, "U3": 1.75, "U4": 1.75, "U5": 1.75}
joints = [(at(q.GetPosition()), k.ToMM(q.GetSize(k.B_Cu).x) / 2, "%s.%s" % (r, q.GetNumber())) for r, f in parts.items()
          for q in f.Pads() if q.GetAttribute() == k.PAD_ATTRIB_PTH]
for r, f in sorted(parts.items()):
    if r[0] not in "UCRD" or r == "U1":
        continue
    if not f.IsFlipped():
        if r not in ("D2", "D3"):
            bad.append("%s belongs on the back" % r)
        continue
    b = fab(f)
    if HEIGHT.get(r, 1.4) > g.bottom_room(*b):
        bad.append("%s is %.1f mm high, there is room for %.1f" % (r, HEIGHT.get(r, 1.4), g.bottom_room(*b)))
    near = min((math.hypot(max(b[0] - c[0], 0, c[0] - b[2]), max(b[1] - c[1], 0, c[1] - b[3])) - rad, n) for c, rad, n in joints)
    if near[0] < 0.95:
        bad.append("%s is %.2f mm from the joint %s" % (r, near[0], near[1]))
for r, f in parts.items():
    if r not in g.HOLES:
        b = fab(f)
        gap = min(b[0] - g.OUTLINE[0], b[1] - g.OUTLINE[1], g.OUTLINE[2] - b[2], g.OUTLINE[3] - b[3])
        if gap < 0.94:
            bad.append("%s is %.2f mm from the edge" % (r, gap))

for n, b in sorted(bodies.items()):
    print("  %-22s x %6.1f..%6.1f  y %6.1f..%6.1f  z %4.1f..%4.1f" % (n, b[0], b[2], b[1], b[3], b[4], b[5]))
print("\n".join(["note: " + n for n in note] + bad))
print("ERRORS: %d" % len(bad))
raise SystemExit(bool(bad))
