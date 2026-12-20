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
            if pin in ('J4.1','J15.1','J16.3'):
                pad.SetLocalZoneConnection(k.ZONE_CONNECTION_FULL)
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


def jog(a, c, axis, run=None, **kw):
    """One 45-degree shift between parallel runs. run is the first bend coordinate."""
    i = 0 if axis == 'x' else 1
    x, y = xy(a)[::1-2*i]
    u, v = xy(c)[::1-2*i]
    delta = abs(y - v)
    if not delta:
        trace(a, c, **kw)
        return
    if run is None:
        run = (x + u - (delta if u > x else -delta)) / 2
    end = run + (delta if u > x else -delta)
    assert min(x, u)-1e-6 <= min(run, end) and max(run, end) <= max(x, u)+1e-6, (a, c)
    trace(a, (run, y)[::1-2*i], (end, v)[::1-2*i], c, **kw)


def turn(a, c, axis, cut, **kw):
    """Chamfer a single orthogonal corner."""
    x, y = xy(a)
    u, v = xy(c)
    dx, dy = min(cut, abs(u-x), abs(v-y)), min(cut, abs(u-x), abs(v-y))
    if x > u:
        dx = -dx
    if y > v:
        dy = -dy
    if axis == 'x':
        trace(a, (u-dx, y), (u, y+dy), c, **kw)
    else:
        trace(a, (x, v-dy), (x+dx, v), c, **kw)



# The screw footprints approximate a circle with chords. Add a slightly
# larger copper boundary to protect the full 3.50 mm disk between vertices.
import math
def reserve(name, layers, poly):
    z = k.ZONE(b)
    z.SetIsRuleArea(True)
    z.SetZoneName(name)
    z.SetLayerSet(layers)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowPads(name.startswith('HC-05'))
    z.SetDoNotAllowFootprints(False)
    z.AddPolygon(k.VECTOR_VECTOR2I([point(*q) for q in poly]))
    add_item(z)

for ref,(x,y) in g.HOLES.items():
    reserve(ref+' hardware', k.LSET.ExternalCuMask(),
            [(x+3.6*math.cos(i*math.pi/24), y+3.6*math.sin(i*math.pi/24)) for i in range(48)])
# Vertical HC-05: antenna at the free end, approx 48 mm above F.Cu.
reserve('HC-05 outer edge', k.LSET.AllCuMask(4),
        [(66,-10.5),(70,-10.5),(70,8),(66,8)])

def back(*path,w=.25,net=None):
    trace(*path, layer=B, w=w, net=net)

def feed(*path,net=None):
    back(*path,w=.5,net=net)

def pair(pin,x,y,dx=0,dy=1):
    a=via(pin,x,y)
    feed(a,via(pin,x+dx,y+dy),net=pin)
    return a

def ground(pin,x,y):
    feed(pin,via('GND',x,y))

# Both sets of XH contacts face each other. The two SOICs must
# rotate with the shunts to preserve the sign of the differential input.
for d,m,r,u,s in [('J10','J11','R15','U4',1),('J12','J13','R17','U5',-1)]:
    back(d+'.1',r+'.1',w=2)
    back(m+'.1',r+'.2',w=2)
    back(d+'.6',m+'.6',w=2)
    for j in range(2,6):
        trace(f'{d}.{j}',f'{m}.{j}',w=.5 if j in (2,5) else .25)
    x,y,_=loc[r]
    for a,pin,land in [(-s,'.8','.1'),(s,'.1','.2')]:
        back(r+land,(x+a*1.55,y),(x+a*.35,y-s*1.2),
             (x+a*.35,y-s*1.85),(x+a*1.395,y-s*2.895),u+pin)
    feed(u+'.2',u+'.3')
    feed(u+'.6',u+'.7')
feed('C9.1','U4.7')
feed('C11.1',(1.55,39.16),(.9,38.51),(.9,37.485),(1.4,36.985),'U5.6')
ground('U4.2',62.1,27.385)
ground('U5.2',-4.1,35.715)
ground('C9.2',49.75,27.385)
feed('C11.2',(2.95,41.73),(3.85,40.83),via('GND',3.85,40.35))
# Local series and RC networks, long axis on a common 2.54 mm grid.
for pin,c,r in [(25,'C5','R3'),(26,'C10','R16'),(34,'C12','R18')]:
    x,y=pos(c+'.1')
    back(f'U1.{pin}',c+'.1')
    back(c+'.1',(x+.82,y),(x+1.095,y+.275),(x+1.095,15.4125),
         (x+.82,15.6875),r+'.2')
    ground(c+'.2',x,14.65)
for pin,r in [(27,'R1'),(30,'R11'),(32,'R12')]:
    back(f'U1.{pin}',r+'.1')
back('U1.22',(7.06,10.20),(5.88,11.38),(5.88,13.25),(6.2725,13.6425),'R8.2')
trace('U1.26','J17.2')
trace('J17.3',(19.76,3.8),(20.29,4.33),(33.67,4.33),(37.54,8.2),'U1.34')

# Input bulk and bypass. Use individual pairs to reach the two power planes.
feed('C1.1',(14.8,-4.65),(15.55,-3.9),pair('+5V',15.55,-3.25,0,1))
ground('C1.2',9.2,-3.65)
for c in ['C2','C3','C4','R6','R7']:
    x,y=pos(c+'.1')
    dy=1 if y>-5.5 else -1
    if c=='C4':
        feed(c+'.1',(x,y+.7),(x-.5,y+1.2),pair(c+'.1',x-.5,y+1.32,0,.9))
    else:
        feed(c+'.1',pair(c+'.1',x,y+dy*1.3,0,dy))
    if c[0]=='C':
        x,y=pos(c+'.2')
        if c=='C2':
            ground(c+'.2',x-1.68,y)
        else:
            ground(c+'.2',x,y-dy*1.25)
feed('D1.2',pair('+5V',5.5,14.9,-1,0))
jog('D1.1','C6.1','y',19.5,layer=B,w=.65)
back('C6.1','U1.18',w=.65)
ground('C6.2',6.18,21.15)
for p,dx in [('R8.1',4.6),('R2.1',-1.35)]:
    x,y=pos(p)
    feed(p,pair('+3V3',x+dx,y,1 if dx>0 else -1,0))
# LED anodes
back('R6.2',(49.8,-4.5875),(50.4,-5.1875),via('R6.2',50.4,-7.5))
trace((50.4,-7.5),(50.4,-8.0),(51.4,-9),(54.2375,-9),(54.9375,-8.3),'D2.2')
back('R7.2',(54.9375,-6.4125),via('R7.2',55.2375,-6.1125))
jog((55.2375,-6.1125),'D3.2','y',-5.71)
# Analogue supply from Blue Pill. Isolated from the driver's +3V3.
feed('U1.20',(2.5,21.85),(2.5,8.36),(4.36,6.50),(45.57,6.50),'U1.38')
feed('J17.10',(37.54,6.50))
trace('U1.20',(4.52,33.15),w=.5)
trace((4.15,33.15),(5.05,33.15),net='U5.6',w=.5)
pair('U5.6',4.15,33.15,.9,0)
feed((4.15,33.15),(4.15,36.465),(3.63,36.985),'U5.6')
trace('U1.38',(47.7,12.3),(54.1,18.7),
      pair('U4.6',54.1,26.115,0,1),(54.1,27.115),w=.5)
feed('U4.6',(54.1,26.115))
# CAN pair compresses to 0.8 mm pitch around the left front screw.
for pin,x in [(2,-5.15),(3,-4.35)]:
    a,c=f'J8.{pin}',f'J9.{pin}'
    u=pos(a)[0]
    v=pos(c)[0]
    back(a,(u,-3.95),(x,-3.95+abs(u-x)),(x,5.1-abs(v-x)),(v,5.1),c)
back('R14.1','J8.2')
jog('R14.2','JP2.1','x',-0.25,layer=B)
trace('J8.3',(-2.25,-4.72),(-1.58,-4.05),(3.26,-4.05),'JP2.2')
jog('J9.2', 'D4.1','y',8.68,layer=B)
jog('J9.3','D4.2','y',8.68,layer=B)
jog('D4.1','U3.7','y',12.34,layer=B)
jog('D4.2','U3.6','y',12.34,layer=B)
back('R13.1',(-7.705,16.1125),(-7.105,15.5125),'U3.8')
feed('U3.3','C8.1')
feed('C8.1',pair('+3V3',-4.565,23.2,1,0))
ground('C8.2',-6.465,23.2)
ground('U3.2',-5.835,17.5)
ground('D4.3',-5.2,8.55)

# Both analogue outputs have their own corridor along the controller.
back('U4.5',(54.5,24.845),(54.15,24.495),(54.15,22.35),(51.8,20),
     (18.42,20),(17.22,18.8),'R16.1')
back('U5.5',(3.85,38.255),(4.305,37.8),(7.2,37.8),(8.7,36.3),(8.7,30),
     (10.8,27.9),(10.8,23.24),(12.57,21.47),via('U5.5',37.54,21.47))
trace((37.54,21.47),via('U5.5',37.54,18.95),net='U5.5')
back((37.54,18.95),'R18.1')

# One continuous ground reference and two single polygon feeds.
def pour(layer,name,vertices,priority=0):
    z=k.ZONE(b)
    z.SetLayer(layer)
    z.SetNet(nets[name])
    z.SetAssignedPriority(priority)
    z.SetLocalClearance(nm(.21))
    z.SetMinThickness(nm(.2))
    z.SetThermalReliefGap(nm(.25))
    z.SetThermalReliefSpokeWidth(nm(.3))
    z.SetPadConnection(k.ZONE_CONNECTION_FULL if layer in (G,P) else k.ZONE_CONNECTION_THT_THERMAL)
    z.SetIslandRemovalMode(k.ISLAND_REMOVAL_MODE_ALWAYS)
    z.AddPolygon(k.VECTOR_VECTOR2I([point(*q) for q in vertices]))
    add_item(z)

for layer in (F,G,P,B):
    pour(layer,'GND',[(xmin,ymin),(xmax,ymin),(xmax,ymax),(xmin,ymax)])
pour(P,'+5V',[(3,15),(3,8),(6,5),(6,-7),(8,-9),(17,-9),(18,-10),
    (64,-10),(65.9,-8.1),(65.9,-2),(61,2.9),(61,15),(58.5,17.5),(54,17.5),
    (53,16.5),(53,-5),(52,-6),(27,-6),(25.8,-4.8),(25.8,.4),(24.8,1.4),
    (14,1.4),(9,6.4),(9,15),(7,17),(5,17)],1)
# At the filters keep In2 ground below both lands, including fill clearance.
# Separate reference areas for the two B.Cu outputs.
pour(P,'+3V3',[(26.1,-4.6),(27.2,-5.7),(51.7,-5.7),(52.7,-4.7),
    (52.7,16.7),(53.8,17.8),(58,17.8),(58,22.4),(57,23.4),(55.4,23.4),
    (55,23),(55,21.5),(52.5,19),(40.84,19),(38.60,16.76),
    (36,16.76),(34.26,18.5),(19.99,18.5),(18.25,16.76),(16.4,16.76),
    (16.15,17.01),(16.15,18.6),(17.9,20.35),(41.4,20.35),(44.4,23.35),
    (44.4,26),(42.4,28),(32,28),(26,34),(26,47),(24,49),(14,49),(11,46),
    (11,29.5),(13,27.5),(13,26),(14,25),(38.3,25),(39.3,24),(39.3,22.5),
    (37.88,21.08),(14,21.08),(13,20.08),(9,20.08),(8,21.08),(8,23),
    (7,24),(-6,24),(-7,23),(-7,20),(-6,19),(7,19),(10,16),
    (10,10),(12,8),(13,8),(13,15.5),(13.72,16.22),(16.1,16.22),(16.32,16.44),(18.12,16.44),
    (18.34,16.22),(36.42,16.22),(36.64,16.44),(38.44,16.44),(38.66,16.22),(38.85,16.22),
    (39.4,15.67),(39.4,8),(40,7.4),(40,6),(37,3),(27.1,3),(26.1,2)],2)

# Match the logic analyser header to the SPI contact order. The flash clock
# and MOSI lanes share one 45 degree translation. MISO passes on F.Cu.
for j,pin in enumerate(('J5.3','J5.4','J5.5')):
    trace(pin, f'J14.{5+2*j}')
jog('J16.2','J5.3','y',34.9,layer=B)
jog('J16.1','J5.4','y',33.85,layer=B)
trace('J16.4',(32.61,45.35),(33.12,45.35),'J5.5')

# SPI1 out of the controller. Hold clock and data launches on the same
# centre lines as their source resistors and cross the socket row in the gaps.
for r in ('R11.2','R12.2'):
    back(r,via(r,pos(r)[0],18.8))
trace((27.38,18.8),(27.38,20.6),(26.11,21.87),(26.11,26.13),'J16.2')
trace((32.46,18.8),(32.46,19.6),(31.19,20.87),(31.19,24.95),
      (26.19,29.95),'J16.1')
trace('U1.31',(29.92,15.08),(23.57,21.43),(23.57,25.13),
      (20.1,28.6),(18.56,28.6),'J16.4')


# Remaining low-current signals. Explicit vertices, including all transitions
# between the external layers. '*' denotes a tap on the same net.
V='via'
def signal(pin, dest, layer, *path):
    if dest!='*':
        assert netof(pin).GetNetname()==netof(dest).GetNetname()
    points=[]
    for vertex in path:
        if vertex==V:
            trace(*points,layer=layer,net=pin)
            points=[via(pin,*points[-1])]
            layer=F if layer==B else B
        else:
            points.append(vertex)
    trace(*points,layer=layer,net=pin)

signal('J1.8', 'JP1.1', F, 'J1.8', (46.66, 44.64), (44.7, 46.6), 'JP1.1')
signal('J5.7', 'JP1.3', F, (39.4, 46.5), (42.8, 49.9), (46.5, 49.9), (47.3, 49.1), 'JP1.3')
signal('U1.7', 'J5.6', F, 'U1.7', (37.54, 26.47), (37.77, 26.70), (37.77, 45.54), (36.81, 46.5))
signal('R2.2', '*', B, (42.6, 13.6), (42.6, 14.7), V, (42.6, 19.3), (38.03, 23.87), 'U1.7')
signal('J14.2', '*', B, (24.1, 56.2), (25.4, 54.9), (25.4, 53.2), (30.5, 48.1), (35.21, 48.1), (36.81, 46.5))
signal('R8.2', 'J16.5', B, (7.1, 13.6), (7.1, 14.6), V, (15.95, 23.45), (15.95, 28.65), (14.7, 29.9))
signal('J14.11', '*', F, (36.8, 53.7), (35.9, 53.7), (34.7, 54.9), (28.7, 54.9), (27.9, 54.1), (27.9, 43.2), (14.7, 30.0), (14.7, 29.9))
signal('J1.3', 'U1.35', F, 'J1.3', (36.3, 27.61), (36.3, 13.8), (40.08, 10.02), 'U1.35')
signal('J17.5', '*', F, 'J17.5', (26.14, 3.84), (35.29, 3.84), 'U1.35')
signal('J1.4', 'U1.36', B, 'J1.4', (36.5, 27.2), (38.9, 24.8), (38.9, 21.9), V, (38.9, 15.5), (39.6, 14.8), V, (39.6, 11.5), (42.47, 8.63), 'U1.36')
signal('J17.6', '*', B, 'J17.6', (27.38, 2.68), (30.4, 5.7), V, (31.2, 6.5), (31.2, 9.7), (32.3, 10.8), (38.3, 10.8), V, (39.5, 12.0), (39.6, 12.0))
signal('U1.13', 'JP1.2', B, 'U1.13', (27.3, 28.87), (27.3, 31.0), (41.55, 45.25), (44.95, 45.25), (46.0, 46.3), V, 'JP1.2')
signal('J14.3', '*', B, (26.6, 53.7), (31.3, 49.0), (41.4, 49.0), (43.1, 47.3), (43.1, 45.25))
signal('J14.1', 'U1.12', B, (24.1, 53.7), (24.1, 48.9), (21.1, 45.9), (21.1, 29.2), V, (21.1, 28.6), (24.8, 24.9), (24.8, 23.87))
signal('U1.23', 'J4.3', F, 'U1.23', (9.6, 15.3), (16.54, 22.24), V, (16.0, 22.78), (16.0, 43.13), 'J4.3')
signal('U1.24', 'J4.4', F, 'U1.24', (15.5, 11.99), (15.5, 18.6), (19.14, 22.24), V, (18.5, 22.88), (18.5, 43.09), 'J4.4')
signal('U3.4', 'U1.16', B, (-3.3, 19.1), (-2.6, 19.1), (4.0, 25.7), (7.7, 25.7), V, (12.85, 25.7), 'U1.16')
signal('J14.4', '*', F, (26.6, 56.2), (25.3, 54.9), (25.3, 42.3), (13.4, 30.4), (13.4, 26.25), (12.85, 25.7))
signal('U3.1', 'U1.17', B, (-7.1, 19.1), (-8.6, 19.1), V, (7.37, 19.1), 'U1.17')
signal('J17.8', '*', F, 'J17.8', (32.34, 2.54), (30.8, 1.0), (30.8, -0.5), (30.1, -1.2), (8.3, -1.2), (5.8, 1.3), (5.8, 14.2), (6.4, 14.8), (6.4, 19.1))
signal('U1.14', 'J7.1', F, 'U1.14', (10.8, 14.91), (10.8, 2.6), (9.3, 1.1), 'J7.1')
signal('U1.15', 'J7.2', F, 'U1.15', (8.4, 15.05), (8.4, 3.4), V, (11.8, 0.0))
signal('U1.10', 'J7.3', B, 'U1.10', (28.00, 21.95), (21.5, 21.95), (21.2, 22.25), V, (16.0, 17.05), (16.0, 1.32), (14.68, 0.0), (14.38, 0.0))
signal('U1.11', 'J7.4', B, 'U1.11', (26.12, 22.61), (22.9, 22.61), V, (18.5, 18.21), (18.5, 1.6), (16.9, 0.0))
signal('R3.1', 'J7.5', B, 'R3.1', (13.8, 17.5125), (13.5, 17.2125), (13.5, 7.4), V, (15.25, 5.65), V, (17.0, 3.9), (17.8, 3.9), (18.5, 3.2), (18.5, 1.0), (19.5, 0.0))
signal('U1.1', 'J7.14', F, (52.8, 23.87), (52.8, 18.6), V, (52.8, 16.2), V, (48.9, 12.3), (48.9, 6.5), (42.4, 0.0), (42.3, 0.0))
signal('U1.2', 'J7.15', F, (50.2, 23.87), (50.2, 15.7), (46.4, 11.9), (46.4, 5.0), V, (46.4, 1.5), (44.9, 0.0))
signal('U1.3', 'J7.12', F, (47.7, 23.87), (47.7, 13.9), (43.88, 10.08), (43.88, 8.16), (38.8, 3.08), (38.8, 1.6), (37.2, 0.0))
signal('U1.4', 'J7.11', F, 'U1.4', (45.16, 13.46), (41.34, 9.64), (41.34, 8.18), (36.2, 3.04), (36.2, 1.5), 'J7.11')
signal('U1.5', 'J7.16', F, 'U1.5', (44.45, 22.04), (44.45, 14.25), V, (48.9, 9.8), (48.9, 1.5), 'J7.16')
signal('U1.8', 'J7.10', F, (35.0, 23.87), (35.0, 11.5), V, (35.0, 10.9), (36.27, 9.63), (36.27, 7.99), V, (33.7, 5.42), V, (33.7, 1.5), (32.2, 0.0))
signal('U1.29', 'J7.13', B, 'U1.29', (26.18, 7.29), (44.80, 7.29), V, (44.80, 5.00), (39.8, 0.0))
signal('U1.37', 'J17.9', F, 'U1.37', (42.05, 5.52), (42.05, 5.05), V, (38.2, 1.2), (36.34, 1.2), 'J17.9')
signal('U1.6', 'J15.2', F, 'U1.6', (43.7, 20.25), (43.7, 19.3), V, (54.7, 19.3), (56.1, 20.7), (60.2, 20.7), (65.0, 25.5))
signal('U1.33', 'J3.2', F, 'U1.33', (31.77, 5.4), (31.2, 5.4), V, (31.2, 0.7), (30.9, 0.4), (30.9, -1.2), (31.0, -1.3), V, (31.0, -4.5), (27.7, -7.8))
signal('U1.9', 'J3.3', F, (32.5, 23.87), (32.5, 20.3), (33.2, 19.6), (33.2, 18.6), (30.3, 15.7), V, (29.2, 14.6), V, (29.2, 12.8), (26.1, 9.7), (26.1, 5.45), (25.65, 5.00), (24.65, 5.00), V, (24.65, 4.25), (23.5, 3.1), (23.5, 0.6), (23.3, 0.4), (23.3, -0.8), (30.3, -7.8))
signal('R1.2', 'J2.2', B, (19.8, 13.6), (21.2, 13.6), (27.1, 19.5), (33.55, 19.5), (36.45, 16.6), (49.9, 16.6), (63.7, 2.8), (64.5, 2.8))
signal('U1.28', 'J2.3', F, 'U1.28', (25.24, 5.69), (25.3, 5.69), V, (26.1, 4.89), (26.1, 0.7), (25.9, 0.5), (25.9, -0.5), (27.4, -2.0), (35.3, -2.0), (35.8, -1.5), (54.1, -1.5), (56.4, -3.8), (60.4, -3.8), (64.5, 0.3))


# Reference stitching, regular perimeter rows plus the unobstructed grid sites.
for x in [5, 11, 17, 23, 35, 41, 47, 53, 59, 65]:
    via('GND',x,58)
for x in [-10.5, 68.5]:
    via('GND',x,54)
for x in [-7, 17, 33, 65]:
    via('GND',x,51)
for x in [-10.5, 68.5]:
    via('GND',x,48)
for x in [9, 33, 41, 49]:
    via('GND',x,43)
for x in [-10.5, 68.5]:
    via('GND',x,42)
for x in [-10.5, 68.5]:
    via('GND',x,36)
for x in [33, 41, 49]:
    via('GND',x,35)
for x in [-10.5, 68.5]:
    via('GND',x,30)
for x in [-7, 1, 9, 17, 33, 41, 65]:
    via('GND',x,27)
for x in [-10.5, 68.5]:
    via('GND',x,24)
for x in [41, 65]:
    via('GND',x,19)
for x in [68.5]:
    via('GND',x,18)
for x in [-10.5, 68.5]:
    via('GND',x,12)
for x in [-7, 1, 25]:
    via('GND',x,11)
for x in [-10.5]:
    via('GND',x,6)
for x in [41]:
    via('GND',x,3)
for x in [-10.5]:
    via('GND',x,0)
for x in [-7, 33, 41, 49]:
    via('GND',x,-3)
for x in [-10.5]:
    via('GND',x,-6)
for x in [11, 17, 23, 29, 41, 59, 65]:
    via('GND',x,-9)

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
title('JLCJLCJLCJLC',58,55.5,back=True)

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
