"""Generate mainboard.kicad_pcb using KiCad 10 python.exe. All dimensions in mm,
in the MD220A top-view frame defined in geometry.py. Refill the generated board
using its project rules and check against the same schematic.
"""
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew as k

sys.dont_write_bytecode = True
import geometry as g

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / 'mainboard.kicad_pcb'
BIN = Path(sys.executable).parent
LIB = BIN.parent / 'share/kicad/footprints'
CLI = BIN / 'kicad-cli.exe'
TEMP = Path(r'C:\t\balancebot\pcb\main\pcb')
TEMP.mkdir(parents=True, exist_ok=True)
xml = TEMP / 'main.xml'
subprocess.run([CLI, 'sch', 'export', 'netlist', '--format', 'kicadxml',
                '-o', xml, ROOT / 'mainboard.kicad_sch'], check=True)
subprocess.run([sys.executable, '-B', ROOT / 'scripts/check_netlist.py', xml], check=True)
root = ET.parse(xml)
b = k.BOARD()
b.SetCopperLayerCount(4)
F, B = k.F_Cu, k.B_Cu
G, P = k.In1_Cu, k.In2_Cu
# Loading library footprints can consume a variable number of random IDs.
# Give the placed items stable IDs before KiCad orders them for serialization.
serials = {}


def item_id(key):
    return k.KIID.FromName('BalanceBot/mainboard/' + key)


def add_item(item):
    kind = item.GetClass()
    index = serials.get(kind, 0)
    serials[kind] = index + 1
    item.SetUuid(item_id(f'{kind}/{index}'))
    b.Add(item)


def nm(value):
    return round(value * 1_000_000)
b.GetDesignSettings().SetBoardThickness(nm(1.6))
xmin, ymin, xmax, ymax = g.OUTLINE


def point(x, y):
    return k.VECTOR2I(nm(100 + x - xmin), nm(100 + ymax - y))


def shape(a, c, layer=k.Edge_Cuts, width=0.05, mid=None):
    s = k.PCB_SHAPE(b)
    s.SetLayer(layer)
    s.SetWidth(nm(width))
    if mid:
        s.SetShape(k.SHAPE_T_ARC)
        s.SetArcGeometry(point(*a), point(*mid), point(*c))
    else:
        s.SetShape(k.SHAPE_T_SEGMENT)
        s.SetStart(point(*a))
        s.SetEnd(point(*c))
    add_item(s)


r = g.CORNER_R
for x, u in ((xmin, 1), (xmax, -1)):
    shape((x, ymin + r), (x, ymax - r))
    for y, v in ((ymin, 1), (ymax, -1)):
        d = r * (1 - 2**-0.5)
        shape((x + u*r, y), (x, y + v*r), mid=(x + u*d, y + v*d))
for y in (ymin, ymax):
    shape((xmin + r, y), (xmax - r, y))

nets, nodes = {}, {}
for net in root.findall('nets/net'):
    name = net.get('name')
    n = k.NETINFO_ITEM(b, name)
    b.Add(n)
    nets[name.split('/')[-1]] = n
    for node in net.iter('node'):
        nodes[node.get('ref') + '.' + node.get('pin')] = (n, node)


pitch = 2.54
loc = dict(g.PLUGS)
for ref, (x, y) in g.HOLES.items():
    loc[ref] = x, y, 0

# Placement
# J17 is one pitch behind J7 to clear the socket outlines on both faces.

cx, cy = 28.65, 16.25
loc.update(U1=(cx+24.13,cy+7.62,-90),
           J3=(25.19,-7.8,90),J2=(64.5,5.35,0),
           J8=(-7.25,-5.95,0),J9=(-8.35,7.1,0),JP2=(5.4,-4.45,180),
           J15=(62.5,25.5,90),J4=(12.19,44.4,0),
           J1=(28.88,29.95,90), J16=(24.83,29.95,-90),
           J5=(24.11,46.5,90), JP1=(46,48,0),
           J14=(24.11,53.65,90),J17=(14.68,pitch,90),
           D2=(54,-7.5,0),D3=(54,-4.5,0))
for a,driver,motor,shunt,amp in [(1,'J10','J11','R15','U4'),(-1,'J12','J13','R17','U5')]:
    x = 29+a*29
    loc[driver]=x-6.40*a,31.55,90
    loc[motor]=x+6.7*a,31.55,90
    loc[shunt]=x,31.55,90-90*a
    loc[amp]=x,31.55-4.8*a,90+90*a
# Keep the local bypasses clear of the fixed bottom connectors.
loc['C9']=(52.2,27.385,180)
loc['C11']=(1.55,40.78,90)
for i, ref in {22:'R8',25:'C5',26:'C10',27:'R1',30:'R11',32:'R12',34:'C12',36:'R2'}.items():
    loc[ref] = round(cx + (i-30.5)*pitch,6), 12.73, 90
for r, cap in zip(['R3','R16','R18'], ['C5','C10','C12']):
    loc[r] = loc[cap][0], 16.60, -90
for i, ref in enumerate(['C2','C3','C4','R6','R7']):
    loc[ref] = [20,36,39,49,52][i], -5.5, -90 if i in (1,2,4) else 90
loc.update(C1=(12,-5.5,180), D1=(7.5,17.25,180), C6=(8.65,21.15,180),
           U3=(-5.2,16.6,-90), C8=(-5.515,21.9,180), R13=(-9.85,15.2,-90),
           D4=(-5.2,10.6,-90),R14=(-3.2875,-8.6,0))

fps, pads = {}, {}
for comp in root.findall('components/comp'):
    ref = comp.get('ref')
    lib, ident = comp.findtext('footprint').split(':')
    folder = (ROOT if (ROOT / (lib + '.pretty')).is_dir() else LIB) / (lib + '.pretty')
    fp = k.FootprintLoad(str(folder), ident)
    fp.SetFPIDAsString(lib + ':' + ident)
    fp.SetReference(ref)
    fp.SetValue(comp.findtext('value'))
    fp.SetPath(k.KIID_PATH(comp.find('sheetpath').get('tstamps') + comp.findtext('tstamps')))
    fp.SetUuid(item_id(ref))
    b.Add(fp)
    x, y, a = loc[ref]
    if ref[0] in 'RCDU' and ref not in ('U1','D2','D3'):
        fp.Flip(fp.GetPosition(), k.FLIP_DIRECTION_TOP_BOTTOM)
    fp.SetOrientationDegrees(a)
    if ref in g.PLUGS or ref.startswith('J') and ref != 'JP1' or ref=='U1':
        fp.Move(point(x, y) - fp.FindPadByNumber('1').GetPosition())
    else:
        fp.SetPosition(point(x, y))
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    fp.SetField("Datasheet", comp.findtext("fields/field[@name='Datasheet']"))
    lcsc = comp.findtext("fields/field[@name='LCSC']")
    if lcsc:
        fp.SetField('LCSC', lcsc)
        fp.GetField('LCSC').SetVisible(False)
    for pad in fp.Pads():
        pin = ref + '.' + pad.GetNumber()
        pads[pin] = pad
        if ref in g.HOLES:
            assert pad.GetDrillSize().x == nm(g.HOLE_DRILL)
        elif pad.GetNumber():
            n, node = nodes[pin]
            pad.SetNet(n)
            pad.SetPinFunction(node.get('pinfunction', ''))
            pad.SetPinType(node.get('pintype'))

    for kind, group in [('field', fp.GetFields()), ('pad', fp.Pads()),
                        ('graphic', fp.GraphicalItems()), ('zone', fp.Zones())]:
        for i, child in enumerate(group):
            child.SetUuid(item_id(f'{ref}/{kind}/{i}'))
    fps[ref] = fp


def pos(pin):
    q = pads[pin].GetPosition()
    return round(q.x/1e6 - 100 + xmin, 6), round(100 + ymax - q.y/1e6, 6)



def xy(v):
    return pos(v) if isinstance(v, str) else v


def netof(pin):
    return pads[pin].GetNet() if pin in pads else nets[pin]


def via(net, x, y):
    v = k.PCB_VIA(b)
    v.SetPosition(point(x, y))
    v.SetWidth(nm(.65))
    v.SetDrill(nm(.30))
    v.SetLayerPair(F, B)
    v.SetNet(netof(net))
    add_item(v)
    return x, y


def trace(*path, layer=F, w=.25, net=None):
    """Only horizontal, vertical and exact 45-degree segments."""
    n = netof(net or next(q for q in path if isinstance(q, str)))
    for q in path:
        if isinstance(q, str):
            assert netof(q).GetNetname() == n.GetNetname(), (q, path)
    vertices = []
    for q in path:
        c = point(*xy(q))
        if vertices and c == vertices[-1]:
            continue
        if len(vertices) >= 2:
            a, m = vertices[-2:]
            u,v = m.x-a.x, m.y-a.y
            dx,dy = c.x-m.x, c.y-m.y
            if u*dy == v*dx and u*dx+v*dy > 0:
                vertices.pop()
        vertices.append(c)
    for a, c in zip(vertices, vertices[1:]):
        dx, dy = abs(a.x - c.x), abs(a.y - c.y)
        assert not (dx and dy) or dx == dy, (path, dx, dy)
        if dx or dy:
            t = k.PCB_TRACK(b)
            t.SetStart(a)
            t.SetEnd(c)
            t.SetLayer(layer)
            t.SetWidth(nm(w))
            t.SetNet(n)
            add_item(t)


def jog(a, c, axis, run, **kw):
    """One 45-degree shift between parallel runs. run is the first bend coordinate."""
    i = 0 if axis == 'x' else 1
    x, y = xy(a)[:: 1 - 2 * i]
    u, v = xy(c)[:: 1 - 2 * i]
    delta = abs(y - v)
    if not delta:
        trace(a, c, **kw)
        return
    end = run + (delta if u > x else -delta)
    assert min(x, u) - 1e-6 <= min(run, end) and max(run, end) <= max(x, u) + 1e-6, (a, c)
    trace(a, (run, y)[:: 1 - 2 * i], (end, v)[:: 1 - 2 * i], c, **kw)


def back(*path, w=0.25, net=None):
    trace(*path, layer=B, w=w, net=net)


def feed(*path, net=None):
    back(*path, w=0.5, net=net)


def pair(pin, x, y, dx=0, dy=1):
    a = via(pin, x, y)
    feed(a, via(pin, x + dx, y + dy), net=pin)
    return a


def ground(pin, x, y):
    feed(pin, via('GND', x, y))


# Both sets of XH contacts face each other. The two SOICs must
# rotate with the shunts to preserve the sign of the differential input.
for dref, m, r, u, sign in [('J10', 'J11', 'R15', 'U4', 1), ('J12', 'J13', 'R17', 'U5', -1)]:
    back(dref + '.1', r + '.1', w=2)
    back(m + '.1', r + '.2', w=2)
    back(dref + '.6', m + '.6', w=2)
    for j in range(2, 6):
        trace(f'{dref}.{j}', f'{m}.{j}', w=0.5 if j in (2, 5) else 0.25)
    x, y, _ = loc[r]
    for a, pin, land in [(-sign, '.8', '.1'), (sign, '.1', '.2')]:
        back(
            r + land,
            (x + a * 1.55, y),
            (x + a * 0.35, y - sign * 1.2),
            (x + a * 0.35, y - sign * 1.85),
            (x + a * 1.395, y - sign * 2.895),
            u + pin,
        )
    feed(u + '.2', u + '.3')
    feed(u + '.6', u + '.7')
feed('C9.1', 'U4.7')
feed('C11.1', (0.72, 39.83), (0.42, 39.53), (0.42, 37.965), (1.4, 36.985), 'U5.6')
ground('U4.2', 62.1, 27.385)
ground('U5.2', -4.5, 35.715)
ground('C9.2', 49.8, 27.385)
feed('C11.2', (2.55, 41.73), via('GND', 3.6, 40.68))
# Local series and RC networks, long axis on a common 2.54 mm grid.
for pin, c, r in [(25, 'C5', 'R3'), (26, 'C10', 'R16'), (34, 'C12', 'R18')]:
    x, y = pos(c + '.1')
    back(f'U1.{pin}', c + '.1')
    back(
        c + '.1', (x + 0.82, y), (x + 1.095, y + 0.275), (x + 1.095, 15.4125), (x + 0.82, 15.6875), r + '.2'
    )
    ground(c + '.2', x, 14.65)
for pin, r in [(27, 'R1'), (30, 'R11'), (32, 'R12')]:
    back(f'U1.{pin}', r + '.1')
back('U1.22', (5.88, 9.81), (5.88, 13.25), (6.2725, 13.6425), 'R8.2')
jog('D1.1', 'C6.1', 'y', 19.5, layer=B, w=0.65)
back('C6.1', 'U1.18', w=0.65)
back('R14.1', 'J8.2')
jog('R14.2', 'JP2.1', 'x', -0.25, layer=B)
trace('J8.2', (-4.75, -4.1), (-5.85, -3), 'J9.2')
trace('J8.3', (-2.25, -4.1), (-4.35, -2.0), (-4.35, 4), (-3.35, 5), 'J9.3')
back('J8.3', (-2.25, -4.72), (-1.58, -4.05), (3.26, -4.05), 'JP2.2')
jog('J9.2', 'D4.1', 'y', 8.68, layer=B)
jog('J9.3', 'D4.2', 'y', 8.68, layer=B)
jog('D4.1', 'U3.7', 'y', 12.34, layer=B)
jog('D4.2', 'U3.6', 'y', 12.34, layer=B)
back('R13.1', (-7.705, 16.1125), (-7.105, 15.5125), 'U3.8')
feed('U3.3', 'C8.1')
feed('C8.1', pair('+3V3', -4.565, 23.2, 1, 0))
ground('C8.2', -6.465, 23.2)
ground('U3.2', -5.835, 17.5)
ground('D4.3', -5.2, 8.55)
ground('R13.2', -9.85, 12.9)

# Bypass and bulk capacitors, diode input and indicator feeds.
ground('C6.2', 7.7, 20.05)
feed('D1.2', pair('+5V', 5.5, 14.1, -1, 0))
feed('R8.1', pair('+3V3', 10.4, 11.8175, 1, 0))
feed('R2.1', pair('+3V3', 40.95, 11.8175, -1, 0))
feed('C1.1', (14.8, -2.05))
pair('+5V', 14.8, -2.05, 0.9, 0)
ground('C1.2', 11.7, -5.5)
feed('C2.1', (21.5, -6.45), pair('+5V', 22.9, -7.85, 0, -0.95))
ground('C2.2', 21.3, -4.55)
for x, c in [(36, 'C3'), (39, 'C4')]:
    feed(c + '.1', (x, -3.2))
    pair('+3V3', x - (0.45 if c == 'C3' else 0.9), -3.2, 0.9, 0)
    ground(c + '.2', x, -7.6)
feed('R6.1', (49, -7.6))
pair('+5V', 48.375, -7.6, 1, 0)
feed('R7.1', pair('+3V3', 52, -3.2, -1, 0))
back('R6.2', (49.8, -4.5875), (50.4, -5.1875), via('R6.2', 50.4, -8.65))
trace((50.4, -8.65), (54.5875, -8.65), (54.9375, -8.3), 'D2.2')
back('R7.2', (54.64, -6.4125), via('R7.2', 54.9375, -6.115))
trace((54.9375, -6.115), 'D3.2')
trace('D2.1', 'D3.1', w=0.5)
trace('D2.1', via('GND', 51.8, -7.5), w=0.5)

# J18 feed turns below the last row to clear the ground contacts.
feed('J18.5', 'J18.7', 'J18.9')
feed('J18.9', (58.24, 10), pair('+5V', 63, 10, 1, 0))

# Stitch the perimeter and the copper on either side of the test header.
for x in (-10.6, 68.6):
    for y in (11, 23, 35, 47):
        via('GND', x, y)
for x in (5, 41, 53):
    via('GND', x, 52)
via('GND', 60, -8)

# Below the motor contacts, the analogue supply and the two current signals
# run on the back. Keep the inner planes free of tracks.
trace('U1.20', (4.52, 33.1), w=0.5)
trace((4.3, 33.1), (5.2, 33.1), net='U5.6', w=0.5)
pair('U5.6', 4.3, 33.1, 0.9, 0)
feed((4.3, 33.1), (4.3, 35.065), (3.65, 35.715), 'U5.7')
feed(
    'U1.20',
    (4.52, 26.2),
    (6.14, 27.82),
    (16.1, 27.82),
    (18.72, 25.2),
    (52.185, 25.2),
    (53.1, 26.115),
    'U4.6',
)
for x in (53.1, 54.1):
    via('U4.6', x, 26.115)
trace('U1.38', (54.6, 15.53), (54.6, 25.615), (54.1, 26.115), (53.1, 26.115), w=0.5)
trace('U1.38', (41.61, 2.54), 'J17.10', layer=P, w=0.5)
back('U4.5', (55.525, 23.5), (52.325, 20.3), (18.72, 20.3), (17.22, 18.8), 'R16.1')
back(
    'U5.5',
    (3.8, 38.255),
    (4.255, 37.8),
    (7.2, 37.8),
    (9, 36),
    (9, 29.4),
    (9.9, 28.5),
    (30.29, 28.5),
    via('U5.5', 31.19, 27.6),
)
trace((31.19, 27.6), via('U5.5', 31.19, 17.5125), net='U5.5')
back((31.19, 17.5125), 'R18.1')

# The upper SPI connector has reversed pin order. Only MISO crosses on B.
for i in range(3):
    trace(f'J5.{i + 3}', f'J14.{5 + 2 * i}')
for i in range(2):
    jog(f'J16.{2 - i}', f'J5.{3 + i}', 'y', 34.5 - i * 1.05)
back('J16.4', (17.21, 36), (19.21, 38), (32.27, 38), (34.27, 40), 'J5.5')
trace('J1.8', (46.66, 43.2), (44.7, 45.16), 'JP1.1')
trace('J5.7', (42.75, 49.9), (46.5, 49.9), (47.3, 49.1), 'JP1.3')
trace('U1.7', (37.77, 24.1), (37.77, 45.54), 'J5.6')

# Header lanes between the flash and the MPU socket.
trace('U1.12', (24.84, 25.4), (21.02, 29.22), (21.02, 49.46), (24.11, 52.55), 'J14.1')
back('J16.5', (14.67, 36), (20.67, 42), via('J16.5', 27.92, 42))
trace((27.92, 42), (27.92, 54.12), (28.72, 54.92), (35.54, 54.92), 'J14.11')
trace('U1.13', via('U1.13', 22.3, 26.6))
back(
    (22.3, 26.6),
    (32.6, 26.6),
    (35.23, 29.23),
    (35.23, 41.4),
    (39.08, 45.25),
    via('U1.13', 46, 45.25),
    net='U1.13',
)
trace((46, 45.25), 'JP1.2')
back('J14.3', (29.15, 51.15), (41.3, 51.15), (46, 46.45), (46, 45.25))
back('J5.6', (35.01, 48.3), (22.85, 48.3), (22.3, 48.85), (22.3, 54.38), 'J14.2')

# OLED and two wire sensors
for i in range(2):
    x = pos(f'U1.{23 + i}')[0]
    u = x + 3.81
    h = 14.8 - 1.05 * i
    trace(
        f'U1.{23 + i}',
        (x, h),
        (u, h + 3.81),
        (u, 37 - 1.05 * i),
        (x + 7.67, 40.86 - 1.05 * i),
        f'J4.{3 + i}',
    )
    j = f'J1.{3 + i}'
    v = 33.73 + 2.54 * i
    trace(f'U1.{35 + i}', (v + 6.35, 10.1 + 1.05 * i), (v, 16.45 + 1.05 * i), (v, 29.72), j)

# SPI from the controller. Each lane is centred between two controller pins.
trace('U1.31', (28.2, 10.35), (24.48, 10.35), (21.03, 13.8), (21.03, 26.13), 'J16.4')
back('R11.2', via('R11.2', 26.11, 13.6425))
back('R12.2', via('R12.2', 28.65, 13.6425))
trace((26.11, 13.6425), (26.11, 26.13), 'J16.2')
trace((28.65, 13.6425), (28.65, 27.18), (25.88, 29.95), 'J16.1')

# CAN transceiver and rear probe
back('U3.1', via('U3.1', -8.5, 19.075))
trace((-8.5, 19.075), (-7.725, 18.3), (8.5, 18.3), (12.14, 21.94), 'U1.17')
back('U3.4', via('U3.4', -1.8, 19.075))
trace((-1.8, 19.075), (4.825, 19.075), (8.33, 22.58), via('U3.4', 8.33, 26.3), net='U3.4')
back('U1.16', (12.25, 26.3), (8.33, 26.3))
trace((8.33, 26.3), (8.33, 50.3), (12.95, 54.92), (25.38, 54.92), 'J14.4')
back(
    'R8.2',
    (7.06, 14.6),
    (7.25, 14.79),
    (7.25, 18.5),
    (5.79, 19.96),
    (5.79, 24.83),
    (7.91, 26.95),
    via('R8.2', 14.67, 26.95),
)
trace((14.67, 26.95), 'J16.5')
back('U1.17', (12.14, 11.6), (10.87, 10.33), via('U1.17', 10.87, 1.7))
trace((10.87, 1.7), (11.3, 1.27), (31.19, 1.27), 'J17.8')

# Encoder pairs
trace('U1.14', (17.9, 22.01), (17.9, 13.8), (15.95, 11.85), (15.95, 7.85), (9.3, 1.2), 'J7.1')
trace('U1.15', (17.22, 16.2), (13.41, 12.39), via('U1.15', 13.41, 6.25))

back((13.41, 6.25), (13.41, 1.57), 'J7.2')
back('U1.10', (27.65, 21.6), via('U1.10', 20, 21.6))
back('U1.11', (25.81, 22.3), via('U1.11', 19.4, 22.3))
trace(
    (20, 21.6),
    (20, 13.4),
    (21.03, 12.37),
    (21.03, 7.34),
    (19.34, 5.65),
    via('U1.10', 17.9, 5.65),
    net='U1.10',
)
trace((19.4, 22.3), (18.55, 21.45), via('U1.11', 18.55, 6.31), net='U1.11')
back((17.9, 5.65), (15.95, 3.7), (15.95, 1.57), 'J7.3')
back((18.55, 6.31), (18.55, 1.63), 'J7.4')
back(
    'R3.1',
    (13.9, 17.5125),
    (13.41, 17.0225),
    (13.41, 7.6),
    (13.91, 7.1),
    (20.41, 7.1),
    (21.03, 6.48),
    (21.03, 1.57),
    'J7.5',
)

# Front test sockets
trace('U1.26', 'J17.2')
trace('J17.3', (22.22, 5), (34.54, 5), (37.54, 8), 'U1.34')
trace('J17.5', (26.69, 4.39), (38.84, 4.39), (40.08, 5.63), 'U1.35')
trace('J17.6', (28.63, 3.79), (39.6, 3.79), (42.62, 6.81), 'U1.36')
trace('U1.33', (33.72, 7.35), via('U1.33', 28.65, 7.35))
trace('U1.9', (32.46, 14.2), via('U1.9', 31.19, 12.93))
for pin, x, y, j in [('U1.33', 28.65, 7.35, 'J3.2'), ('U1.9', 31.19, 12.93, 'J3.3')]:
    back((x, y), (x, 1.77), (x + 0.5, 1.27), (x + 1.74, 1.27), (x + 2.24, 0.77), (x + 2.24, -4.64), j)
trace('U1.29', (27.37, 6.1), via('U1.29', 34.45, 6.1))
back((34.45, 6.1), (37.3, 6.1), (39.78, 3.62), 'J7.13')
trace('U1.37', (45.16, 7.94), (38.49, 1.27), (36.27, 1.27), 'J17.9')
trace('U1.8', via('U1.8', 35, 16.7))
back((35, 16.7), (33.73, 15.43), via('J7.10', 33.73, 1.95), net='J7.10')
trace((33.73, 1.95), (33.73, 1.57), 'J7.10')

# HC-05
back(
    'R1.2',
    (20.7, 13.6425),
    (21.03, 13.3125),
    (21.03, 8.23),
    (23.57, 5.69),
    (23.57, 0.9),
    via('R1.2', 23.27, 0.6),
)
back('U1.28', (26.11, 4.82), (26.11, 0.9), via('U1.28', 25.81, 0.6))
trace((23.27, 0.6), (23.27, -0.7), (24.57, -2), (49.85, -2), (56.55, 4.7), (62.61, 4.7), 'J2.2')
trace((25.81, 0.6), (25.81, -0.7), (26.41, -1.3), via('U1.28', 49.55, -1.3), net='U1.28')
back((49.55, -1.3), (50.6, -1.3), (55.9, 4), (60.77, 4), 'J2.3')

# Console and mode select
back('R2.2', via('R2.2', 41.25, 13.6425))
trace((41.25, 13.6425), (41.25, 20.16), 'U1.7')
trace('U1.6', (44.31, 28.1), (62.44, 28.1), 'J15.2')

# Keep the four vias on the same 45 degree shifts to clear the socket outline.
for i in range(4):
    pin = f'U1.{4 - i}'
    u = 43.89 + 2.54 * i
    turn = via(pin, u + 0.82, 19.1)
    trace(pin, (u + 1.27, 19.55), turn)
    back(turn, (u, 18.28), net=pin)
back((43.89, 18.28), (43.89, 3.29), (41.05, 0.45), (41.05, -0.45), (40.3, -1.2), (35.9, -1.2), 'J7.11')
back((46.43, 18.28), (46.43, 3.05), via('J7.12', 45.08, 1.7), net='J7.12')
trace((45.08, 1.7), (39.62, 1.7), (37.92, 0), 'J7.12')
trace('U1.5', (42.62, 17.7), (46.43, 13.89), (46.43, 0.97), 'J7.16')
back((48.97, 18.28), (48.97, 4.11), 'J7.15')
back((51.51, 18.28), (51.51, 2.41), (47.9, -1.2), (43.52, -1.2), 'J7.14')

# Screw head clearance is measured to the chords, including between vertices.
import math


def clearance(name, layers, vertices, hardware=False):
    z = k.ZONE(b)
    z.SetIsRuleArea(True)
    z.SetZoneName(name)
    z.SetLayerSet(layers)
    z.SetDoNotAllowTracks(hardware)
    z.SetDoNotAllowVias(hardware)
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    z.AddPolygon(k.VECTOR_VECTOR2I([point(*q) for q in vertices]))
    add_item(z)


def rectangle(left, front, right, rear):
    return [(left, front), (right, front), (right, rear), (left, rear)]


def window(name, box, side=None):
    layers = k.LSET.ExternalCuMask()
    if side is not None:
        layers = k.LSET()
        layers.AddLayer(side)
    clearance(name, layers, rectangle(*box))


def pour(layer, name, vertices, priority=0):
    z = k.ZONE(b)
    z.SetLayer(layer)
    z.SetNet(nets[name])
    z.SetAssignedPriority(priority)
    z.SetLocalClearance(nm(0.25))
    z.SetMinThickness(nm(0.6 if layer in (F, B) else 0.25))
    z.SetThermalReliefGap(nm(0.25))
    z.SetThermalReliefSpokeWidth(nm(0.30))
    z.SetPadConnection(k.ZONE_CONNECTION_THT_THERMAL)
    z.SetIslandRemovalMode(k.ISLAND_REMOVAL_MODE_ALWAYS)
    z.AddPolygon(k.VECTOR_VECTOR2I([point(*q) for q in vertices]))
    add_item(z)


for ref, (x, y) in g.HOLES.items():
    clearance(
        ref + ' hardware',
        k.LSET.ExternalCuMask(),
        [(x + 3.6 * math.cos(i * math.pi / 24), y + 3.6 * math.sin(i * math.pi / 24)) for i in range(48)],
        hardware=True,
    )

# Copper stays out of the pin rows and the routed middle. Both faces use the same
# frames for the sockets; the front edge is filled on the component side.
window('Motor B', (-8.6, 29.4, 7.6, 45.5))
window('Motor A', (50, 30.2, 66.6, 45.5))
window('Sensors', (7.6, 30.2, 50, 52))
window('Logic test', (7.6, 52, 39.5, 57.7))
window('Controller', (3.4, 6.5, 60.5, 30.2))
window('Sense A', (60.5, 23.3, 63.6, 30.2))
window('UART', (63.6, 23.3, 68.8, 26.9))
window('Driver row', (7.6, -4, 66, 6.5))
window('Radio', (63, -9, 66, -4))
window('CAN sockets', (-9.6, -7.4, 7.6, 8.6), F)
window('Sonar', (22, -9, 34, -4), F)
window('Power lights', (47.6, -9, 56.2, -4), F)
window('CAN', (-10.7, 8.6, 3.4, 24.4), B)
window('CAN sockets', (-10.7, -7.4, 7.6, 8.6), B)
window('CAN terminator', (-6.2, -9, 7.6, -7.4), B)
window('Auxiliary feed', (60.5, 6.5, 66, 12), B)
window('Power input', (7.6, -9, 56.2, -4), B)

for layer in (F, G, P, B):
    pour(layer, 'GND', rectangle(xmin, ymin, xmax, ymax))

# Both supplies are rectangles joined edge to edge. Their borders run midway
# between pins, and the controller supply passes outside them.
pour(P, '+5V', [(3, -10), (67, -10), (67, 12), (62, 12), (62, -5),
                (26, -5), (26, 4), (6, 4), (6, 15), (3, 15)], 2)
pour(P, '+3V3', [(-8, 15), (6, 15), (6, 4), (26, 4), (26, -5), (54, -5), (54, -2), (31, -2),
                 (31, 10), (58, 10), (58, 27), (43, 27), (43, 49), (10, 49), (10, 28), (-8, 28)], 1)


# Add standard socket bodies to the board instances. The project
# footprints deliberately describe just the lands and mechanical drawings.
def socket_model(ref, rows, n, style='Vertical', offset=0, azimuth=0):
    m=k.FP_3DMODEL()
    m.m_Filename=('${KICAD10_3DMODEL_DIR}/Connector_PinSocket_2.54mm.3dshapes/'
                  f'PinSocket_{rows}x{n:02d}_P2.54mm_{style}.step')
    m.m_Offset.x=offset
    m.m_Rotation.z=azimuth
    fps[ref].Add3DModel(m)


socket_model('U1',1,20)
socket_model('U1',1,20,offset=6*pitch)
socket_model('J7',1,16,azimuth=180)
socket_model('J18',1,5,azimuth=180)
socket_model('J18',1,5,offset=pitch,azimuth=180)
for ref,count in [('J4',4)]:
    socket_model(ref,2,count,'Horizontal',pitch*(count-1),90)

# LEGEND

def legend(text,x,y,angle=0,back=False,size=.8,pen=.15):
    # Reference fields remain editable as such in the PCB editor.
    if text in fps and not back:
        o=fps[text].Reference()
        back=fps[text].GetLayer()==B
        o.SetVisible(True)
        o.SetKeepUpright(False)
    else:
        o=k.PCB_TEXT(b)
        o.SetText(text)
        add_item(o)
    o.SetLayer(k.B_SilkS if back else k.F_SilkS)
    o.SetMirrored(back)
    o.SetTextSize(k.VECTOR2I(nm(size), nm(size)))
    o.SetTextThickness(nm(pen))
    o.SetTextAngleDegrees(angle)
    o.SetPosition(point(x,y))


def bar(x,y,u,v,back=False,w=.15):
    shape((x,y),(u,v),k.B_SilkS if back else k.F_SilkS,w)


# Match the stock outline strokes to the zone rules on this board only.
for fp in fps.values():
    for item in fp.GraphicalItems():
        if item.GetLayer() in (k.F_SilkS,k.B_SilkS) and item.GetClass()=='PCB_SHAPE':
            item.SetWidth(nm(.15))


def title(t,x,y,back=False,angle=0):
    legend(t,x,y,angle,back,1)


def label(t,x,y,angle=0,back=False):
    legend(t,x,y,angle,back,.8)


def line(points,back=False):
    for a,c in zip(points,points[1:]):
        bar(*a,*c,back)


def frame(left,bottom,right,top,name='',gap=0,back=False,at=None,low=False,
          skip=(),radius=.66):
    """Round the corners and interrupt the horizontal lines at titles or hardware."""
    x=at if at is not None else (left+right)/2
    top_or_bottom=bottom if low else top
    if name:
        title(name,x,top_or_bottom,back)
    for y,sign in ((bottom,1),(top,-1)):
        cuts=[(x-gap,x+gap)] if name and y==top_or_bottom else []
        cuts+= [(a,c) for height,a,c in skip if height==y]
        start=left+radius
        for a,c in sorted(cuts)+[(right-radius,right)]:
            if a>start:
                bar(start,y,a,y,back)
            start=c
        if radius:
            for u,direction in ((left,1),(right,-1)):
                d=radius*(1-2**-.5)
                shape((u,y+sign*radius),(u+direction*radius,y),
                      k.B_SilkS if back else k.F_SilkS,.15,
                      (u+direction*d,y+sign*d))
    for u in (left,right):
        bar(u,bottom+radius,u,top-radius,back)


# Keep library outlines as the boundaries of the sockets. Reference fields
# are editable on the assembly layer. J7 and J18 already face the back.
for ref,fp in fps.items():
    if ref!='J18' and (ref.startswith('J') or ref in ('U1','D2','D3')):
        field=fp.Reference()
        field.SetLayer(k.F_Fab)
        field.SetVisible(True)
        field.SetTextSize(k.VECTOR2I(nm(.8),nm(.8)))
        field.SetTextThickness(nm(.15))
# J7 is populated from the back, but its tails are probed from the front.
field=fps['J7'].Reference()
field.SetMirrored(False)
field.SetTextAngleDegrees(0)
field.SetPosition(point(28.35,0))
for item in fps['U1'].GraphicalItems():
    if item.GetLayer()==k.F_SilkS and item.GetClass()=='PCB_TEXT':
        item.SetTextSize(k.VECTOR2I(nm(.8),nm(.8)))


def border(points):
    """Open section boundary, with the same corner radius as frame()."""
    start=points[0]
    for a,c,d in zip(points,points[1:],points[2:]):
        def towards(p):
            return tuple((v-u)*.66/math.dist(p,c) for u,v in zip(c,p))
        u,v=towards(a),towards(d)
        p=tuple(x+y for x,y in zip(c,u))
        q=tuple(x+y for x,y in zip(c,v))
        m=tuple(x+(y+z)*(1-2**-.5) for x,y,z in zip(c,u,v))
        bar(*start,*p)
        shape(p,q,k.F_SilkS,.15,m)
        start=q
    bar(*start,*points[-1])


def pins(ref,words,y,angle=0):
    for i,txt in enumerate(words.split(),1):
        if txt!='-':
            label(txt,pos(f'{ref}.{i}')[0],y,angle)


# Opposing XH pairs. Keep the two labels in the aisle clear of both plugs.
for ch,left,right in (('B','J13','J12'),('A','J10','J11')):
    mid=(pos(left+'.1')[0]+pos(right+'.1')[0])/2+.525
    for dx,ref in ((-1.95,left),(1.95,right)):
        u=mid+dx
        label('M1',u,pos(ref+'.1')[1])
        label(('DRV ' if ref in ('J10','J12') else 'MOT ')+ch,u,38,90)
label('Check 5V/GND',-4.75,25.65)
label('before plugging',-4.75,24.05)

# The 1.16 mm between the Blue Pill and the Dupont plug also contains
# two library outlines. Group each return with the pins following it.
pins('J7','E2A E2B E1A E1B BAT GND 5V 3V3 - PWMB BIN2 BIN1 STBY AIN1 AIN2 PWMA',-3.40,90)
for start,words,x0 in ((1,'G IA IB',39.98),(4,'G SCL SDA',44.63),(7,'G CTX RST 3V3',49.28)):
    names=words.split()
    x=pos(f'J17.{start}')[0]
    bar(x-.55,4.46,x+(len(names)-1)*pitch+.55,4.46)
    for i,t in enumerate(names):
        label(t,x0+1.34*i,2.70,90)
    bar(x0-.50,4.46,x0+1.34*(len(names)-1)+.50,4.46)
title('TEST',10.02,2.86)
border([(7.68,.96),(7.68,-5.82),(49.10,-5.82),(49.10,.96)])
frame(7.68,-9.63,49.1,-6.37,skip=[(-6.37,23.40,34.60)])
title('HC-SR04',15.3,-7.99)
label('VCC',21.55,-7.99)
for i,val in enumerate(('5V','3V3')):
    label(val,57,pos('D'+str(i+2)+'.1')[1])
frame(49.65,-9.63,59.25,-2.55,skip=[(-2.55,54.9,59.25)])

# The CAN pin names use the same offset on both connectors.
for ref in ('J8','J9'):
    pins(ref,'- H L -',pos(ref+'.1')[1]+3.18)
title('CAN',-6.55,.65)
label('120R',5.36,-7.05)
title('HC-05',64.89,8.25)
border([(61.75,8.25),(56.60,8.25),(56.60,3.95)])
border([(68.03,8.25),(68.80,8.25),(68.80,-9.32),(62,-9.32),(62,3.90)])
label('STATE',60.1,5.35)
pins('J15','G TX -',23.15)

# Use the top edge of the sensor area for module titles.
title('Blue Pill',28.65,16.25)
label('SWD',.35,16.25,90)
# Shared baseline leaves 0.20 mm over J14's outline and 0.50 to the edge.
rear=58.378
title('OLED',10,rear)
border([(7.28,rear),(4.35,rear),(4.35,47.7),(10.43,47.7)])
border([(12.72,rear),(21.50,rear),(21.50,43.24)])
label('GND',8.1,50.3)
label('GY',44.65,45.48)
label('ICM',50.4,48.01)
bar(44.75,49.45,45.9,49.45,w=.20)
for ref,pin in (('J16','DI'),('J1','VCC'),('J5','VCC')):
    px,py=pos(ref+'.1')
    label(pin,px,py+(2.22 if ref!='J5' else -2.32))
border([(10.4,28.00),(10.4,41.55),(14.8,41.55)])
bar(22.5,41.55,34.35,41.55)
border([(41.15,41.55),(48.47,41.55),(48.47,28.00)])
bar(26.72,28.00,26.72,41.55)
title('W25Q64',18.65,41.55)
title('GY-521',37.75,41.55)
frame(22.05,43.2,48.47,51.15,'ICM42688',4.55,at=34.1,low=True)

# J14: follow the physical 2 x 6 pin order, with one wide cell for ground.
x0,step=38.69,4.98
x1=x0+6*step
lo,mid,hi=52.72,55.60,rear
title('LOGIC TEST',30.40,hi)
bar(25.3,hi,22.71,hi)
bar(35.5,hi,x0,hi)
border([(x0,hi),(x1,hi),(x1,lo),(x0,lo)])
bar(x0,mid,x1,mid)
for i in range(6):
    x=x0+i*step
    bar(x,lo,x,mid if i>=3 else hi)
for i,t in enumerate(('IMU CS','CAN RX','GND')):
    label(t,x0+(i+.5 if i<2 else 4)*step,(mid+hi)/2)
for i,t in enumerate(('PB4','INT','SCK','MOSI','MISO')):
    label(t,x0+(i+.5)*step,(lo+mid)/2)
label('FLASH',x0+5.5*step,54.80)
label('CS',x0+5.5*step,53.49)


def logo(ref,ident,x,y):
    fp=k.FootprintLoad(str(ROOT/'mainboard.pretty'),ident)
    fp.SetFPIDAsString('mainboard:'+ident)
    fp.SetReference(ref)
    fp.SetUuid(item_id(ref))
    for kind,group in [('field',fp.GetFields()),('graphic',fp.GraphicalItems())]:
        for i,child in enumerate(group):
            child.SetUuid(item_id(f'{ref}/{kind}/{i}'))
    fp.SetPosition(point(x,y))
    b.Add(fp)


logo('LOGO1','Logo_Egret_12mm_Front',-3.1,55.03)
logo('LOGO2','Logo_Egret_20mm_Back',29.7,39.3)


# Bottom component references, grouped by common baselines.
for ref in ('R8','C5','C10','R1','R11','R12','C12','R2'):
    legend(ref,loc[ref][0]+{'C5':-.32,'R1':.32}.get(ref,0),10.39)
for ref in ('R3','R16','R18'):
    legend(ref,loc[ref][0]+{'R3':-.25,'R16':.40}.get(ref,0),19.15)
for ref in ('C2','C3','C4','R6','R7'):
    legend(ref,loc[ref][0],-8.50)
for ref,x,y,ang in [
    ('R15',58,34.25,0),('R17',0,28.65,0),
    ('U4',63.12,27.1,0),('U5',-1.55,40.15,0),
    ('C9',48.44,27.1,0),('C11',-1.55,41.98,0),
    ('D4',-1.65,11.2,0),('U3',-1.45,16.6,0),
    ('C8',-1.7,21.9,0),('R13',-9.85,19.35,90),
    ('R14',1.15,-8.50,0),('D1',2.87,17.25,0),
    ('C1',17.64,-5.5,90),('C6',5.61,21.15,0),
    ('J18',57.7,8.5,0)]:
    legend(ref,x,y,ang)
label('J7',6.1,2.25,back=True)
for txt,x,y in [('E2A',5.93,-.2),('3V3',52.7,20.66),('5V',53.2,14.31),('GND',62.65,16.85)]:
    label(txt,x,y,back=True)
title('BalanceBot main board',29.7,50.85,back=True)
title('Rev A  2026-12',29.7,49.05,back=True)

# Bottom assembly groups.
frame(-10.98,25.50,10.08,45.88,'SENSE B',4.34,True,at=0)
line([(54,25.50),(46.15,25.50),(45.49,26.16),(45.49,30.99),(47.88,33.38),
      (47.88,45.22),(48.54,45.88),(53.66,45.88)],True)
title('SENSE A',58,45.88,True)
line([(62.34,45.88),(68.34,45.88),(69,45.22),(69,25.5)],True)
line([(54,25.50),(54,24.16),(54.16,24),(55.25,24)],True)
line([(60.75,24.16),(68.34,24.16),(69,24.82),(69,25.5)],True)
title('CAN',-5.3,24.18,True)
line([(-7.7,24.18),(-10.37,24.18),(-11.03,23.52),(-11.03,-8.3),(-9.78,-9.55),(-5.85,-9.55)],True)
line([(-2.9,24.18),(-.18,24.18),(.48,23.52),(.48,5.9),(-3.61,1.81),(-3.61,-2.22),(-2.95,-2.88),
      (1.81,-2.88),(3.27,-4.34),(3.27,-9.16),(2.61,-9.82),(-1.2,-9.82)],True)
frame(1.0,15.17,11.48,22.24,'5V',1.38,True,at=2.99)
title('FILTERS',28.65,21.93,True)
line([(23.86,21.93),(12.66,21.93),(12,21.27),(12,15.31),(11.34,14.65),
      (3.46,14.65),(2.8,13.99),(2.8,7.26),(3.46,6.60),(45.77,6.60),
      (46.43,7.26),(46.43,21.27),(45.77,21.93),(33.44,21.93)],True)
line([(55.75,6.60),(55.18,6.60),(54.52,7.26),(54.52,9.66),(53.86,10.32),
      (51.09,10.32),(50.43,10.98),(50.43,21.90),(51.09,22.56),(53.86,22.56),
      (54.94,23.64),(65.24,23.64),(65.9,22.98),(65.9,7.26),(65.24,6.60),(63.75,6.60)],True)
title('DRIVER',59.75,6.60,True)
frame(3.88,-1.69,50.28,5.33,'MD220A',4.4,True,skip=[(-1.69,3.88,7.52)],radius=.39)
frame(6.98,-9.68,54.18,-2.80,'POWER',4.0,True,at=27.76,skip=[(-2.80,8.1,15.90)])
# The board house prints its order number over this string.
title('JLCJLCJLCJLC',28.65,19.25)

# Save the board only. Saving the fresh BOARD's empty project would reset the rules.
if not k.SaveBoard(str(FILE), b, True):
    raise OSError(f'Failed to write {FILE}')
subprocess.run([CLI, 'pcb', 'drc', '--refill-zones', '--save-board', '--all-track-errors',
                '--schematic-parity', '--severity-all', '--exit-code-violations',
                '-o', TEMP / 'build.rpt', FILE], check=True)
# check_layout.fab() expects pads or Fab geometry on every footprint.
# For the mechanical check only, include the actual ink bounds of each
# padless logo as a Fab rectangle. Never save these to the production PCB.
mechanical = TEMP / 'mechanical.kicad_pcb'
assembly = k.LoadBoard(str(FILE))
for fp in assembly.GetFootprints():
    if fp.GetReference() not in ('LOGO1','LOGO2'):
        continue
    bounds = fp.GetBoundingBox(False, False)
    box = k.PCB_SHAPE(fp)
    box.SetLayer(k.B_Fab if fp.IsFlipped() else k.F_Fab)
    box.SetShape(k.SHAPE_T_RECT)
    box.SetStart(bounds.GetOrigin())
    box.SetEnd(bounds.GetEnd())
    box.SetWidth(nm(.05))
    fp.Add(box)
if not k.SaveBoard(str(mechanical), assembly, True):
    raise OSError(f'Failed to write {mechanical}')
print('Checking mechanical copy with logo bounds:', mechanical, flush=True)
subprocess.run([sys.executable, '-B', ROOT / 'scripts/check_layout.py',
                mechanical, 'standing left'], check=True)
