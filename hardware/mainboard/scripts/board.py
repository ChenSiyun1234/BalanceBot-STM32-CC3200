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
k.KIID.SeedGenerator(202612)
b = k.BOARD()
b.SetCopperLayerCount(4)
F, B = k.F_Cu, k.B_Cu
G, P = k.In1_Cu, k.In2_Cu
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
    b.Add(s)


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

cx, cy = 28.65, 16.85
loc.update(U1=(cx+24.13,cy+7.62,-90),
           J3=(25.19,-7.8,90),J2=(64.5,5.35,0),
           J8=(-7.25,-5.95,0),J9=(-8.35,7.1,0),JP2=(5.1,-7.4,180),
           J15=(62.5,25.5,90),J4=(12.19,44.4,0),
           J1=(28.48,29.95,90), J16=(24.83,29.95,-90),
           J5=(24.11,46.5,90), JP1=(46,48,0),
           J14=(24.11,53.65,90),J17=(14.68,2.4,90),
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
    loc[ref] = round(cx + (i-30.5)*pitch,6), cy-4.12, 90
for r, cap in zip(['R3','R16','R18'], ['C5','C10','C12']):
    loc[r] = loc[cap][0], cy, -90
for i, ref in enumerate(['C2','C3','C4','R6','R7']):
    loc[ref] = [20,36,39,49,52][i], -5.5, -90 if i in (1,2,4) else 90
loc.update(C1=(12,-5.5,180), D1=(7.5,17.25,180), C6=(8.65,21.65,180),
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
    b.Add(v)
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
            b.Add(t)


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
    b.Add(z)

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
    back(c+'.1',(x+.82,y),(x+1.095,y+.275),(x+1.095,15.6625),
         (x+.82,15.9375),r+'.2')
    ground(c+'.2',x,14.78)
for pin,r in [(27,'R1'),(30,'R11'),(32,'R12')]:
    back(f'U1.{pin}',r+'.1')
back('U1.22',(7.06,10.20),(5.88,11.38),(5.88,13.25),(6.2725,13.6425),'R8.2')
trace('U1.26','J17.2')
trace('J17.3',(19.76,3.8),(20.66,4.7),(34.04,4.7),(37.54,8.2),'U1.34')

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
ground('C6.2',7.7,20.4)
for p,dx in [('R8.1',4.6),('R2.1',-1.35)]:
    x,y=pos(p)
    feed(p,pair('+3V3',x+dx,y,1 if dx>0 else -1,0))
# LED anodes
back('R6.2',(49.8,-4.5875),(50.4,-5.1875),via('R6.2',50.4,-7.5))
trace((50.4,-7.5),(50.4,-8.0),(51.4,-9),(54.2375,-9),(54.9375,-8.3),'D2.2')
back('R7.2',(54.9375,-6.4125),via('R7.2',55.2375,-6.1125))
jog((55.2375,-6.1125),'D3.2','y',-5.71)
# Analogue supply from Blue Pill. Isolated from the driver's +3V3.
feed('U1.20',(2.5,22.45),(2.5,9.4),(4.9,7),(45.47,7),'U1.38')
feed('J17.10',(37.54,7))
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
jog('R14.2','JP2.1','x',1.9,layer=B)
trace('J8.3',(-2.25,-4.72),(-1.58,-4.05),(4.29,-4.05),'JP2.2')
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
     (10.8,27.9),(10.8,23.75),(13,21.55),via('U5.5',37.54,21.55))
trace((37.54,21.55),via('U5.5',37.54,18.95),net='U5.5')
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
    b.Add(z)

for layer in (F,G,P,B):
    pour(layer,'GND',[(xmin,ymin),(xmax,ymin),(xmax,ymax),(xmin,ymax)])
pour(P,'+5V',[(3,15),(3,8),(6,5),(6,-7),(8,-9),(17,-9),(18,-10),
    (64,-10),(65.9,-8.1),(65.9,-2),(61,2.9),(61,15),(58.5,17.5),(54,17.5),
    (53,16.5),(53,-5),(52,-6),(27,-6),(25.8,-4.8),(25.8,.4),(24.8,1.4),
    (14,1.4),(9,6.4),(9,15),(7,17),(5,17)],1)
# Narrow the In2 feed to 0.50 mm only between the two lands of each filter.
# Separate reference areas for the two B.Cu outputs.
pour(P,'+3V3',[(26.1,-4.6),(27.2,-5.7),(51.7,-5.7),(52.7,-4.7),
    (52.7,16.7),(53.8,17.8),(58,17.8),(58,22.4),(57,23.4),(55.4,23.4),
    (55,23),(55,21.5),(52.5,19),(40.5,19),(38.60,17.10),
    (36,17.10),(34.60,18.5),(19.65,18.5),(18.25,17.10),(16.4,17.10),
    (16.15,17.35),(16.15,18.6),(17.9,20.35),(41.4,20.35),(44.4,23.35),
    (44.4,26),(42.4,28),(32,28),(26,34),(26,47),(24,49),(14,49),(11,46),
    (11,29.5),(13,27.5),(13,26),(14,25),(38.3,25),(39.3,24),(39.3,22.5),
    (37.95,21.15),(14,21.15),(13,20.15),(9,20.15),(8,21.15),(8,23),
    (7,24),(-6,24),(-7,23),(-7,20),(-6,19),(7,19),(10,16),
    (10,10),(12,8),(13,8),(13,15.5),(14.10,16.6),(38.85,16.6),
    (39.4,16.05),(39.4,8),(40,7.4),(40,6),(37,3),(27.1,3),(26.1,2)],2)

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

signal('J1.8', 'JP1.1', F, (46.3, 29.9), (46.3, 45.0), (44.7, 46.6), 'JP1.1')
signal('J5.7', 'JP1.3', F, (39.4, 46.5), (42.8, 49.9), (46.5, 49.9), (47.3, 49.1), 'JP1.3')
signal('U1.7', 'J5.6', F, 'U1.7', (37.54, 26.47), (37.37, 26.64), (37.37, 45.94), (36.81, 46.5))
signal('R2.2', '*', B, (42.6, 13.6), (42.6, 14.7), V, (42.6, 19.3), (37.5, 24.4), (37.5, 24.5))
signal('J14.2', '*', B, (24.1, 56.2), (25.4, 54.9), (25.4, 53.2), (30.5, 48.1), (35.21, 48.1), (36.81, 46.5))
signal('R8.2', 'J16.5', B, (7.1, 13.6), (7.1, 15.2), V, (15.9, 24.0), (15.9, 28.7), (14.7, 29.9))
signal('J14.11', '*', F, (36.8, 53.7), (35.9, 53.7), (34.7, 54.9), (28.7, 54.9), (27.9, 54.1), (27.9, 43.2), (14.7, 30.0), (14.7, 29.9))
signal('J1.3', 'U1.35', F, (33.6, 29.9), (36.3, 27.2), (36.3, 13.8), (40.1, 10.0), (40.1, 9.2))
signal('J17.5', '*', F, 'J17.5', (26.64, 4.2), (35.0, 4.2), (40.0, 9.2), (40.1, 9.2))
signal('J1.4', 'U1.36', B, (36.1, 29.9), (36.1, 27.6), (38.9, 24.8), (38.9, 21.9), V, (38.9, 15.5), (39.6, 14.8), V, (39.6, 11.5), (41.9, 9.2), (42.6, 9.2))
signal('J17.6', '*', B, 'J17.6', (27.38, 2.68), (30.4, 5.7), V, (31.2, 6.5), (31.2, 9.7), (32.3, 10.8), (38.3, 10.8), V, (39.5, 12.0), (39.6, 12.0))
signal('U1.13', 'JP1.2', B, (22.3, 24.5), (27.3, 29.5), (27.3, 31.0), (41.55, 45.25), (44.95, 45.25), (46.0, 46.3), V, 'JP1.2')
signal('J14.3', '*', B, (26.6, 53.7), (31.3, 49.0), (41.4, 49.0), (43.1, 47.3), (43.1, 45.25))
signal('J14.1', 'U1.12', B, (24.1, 53.7), (24.1, 48.9), (21.1, 45.9), (21.1, 29.2), V, (21.1, 28.6), (24.8, 24.9), (24.8, 24.5))
signal('U1.23', 'J4.3', F, (9.6, 9.2), (9.6, 15.9), (16.0, 22.3), V, (16.0, 43.13), 'J4.3')
signal('U1.24', 'J4.4', F, (12.1, 9.2), (15.5, 12.6), (15.5, 19.2), (18.5, 22.2), V, (18.5, 43.09), 'J4.4')
signal('U3.4', 'U1.16', B, (-3.3, 19.1), (-2.6, 19.1), (4.0, 25.7), (7.7, 25.7), V, (13.5, 25.7), (14.7, 24.5))
signal('J14.4', '*', F, (26.6, 56.2), (25.3, 54.9), (25.3, 42.3), (13.4, 30.4), (13.4, 25.7))
signal('U3.1', 'U1.17', B, (-7.1, 19.1), (-8.6, 19.1), V, (7.4, 19.1), (12.1, 23.8), (12.1, 24.5))
signal('J17.8', '*', F, 'J17.8', (32.2, 2.4), (30.8, 1.0), (30.8, -0.5), (30.1, -1.2), (8.3, -1.2), (5.8, 1.3), (5.8, 14.2), (6.4, 14.8), (6.4, 19.1))
signal('U1.14', 'J7.1', F, (19.8, 24.5), (10.8, 15.5), (10.8, 2.6), (9.3, 1.1), 'J7.1')
signal('U1.15', 'J7.2', F, (17.2, 24.5), (8.4, 15.7), (8.4, 3.4), V, (11.8, 0.0))
signal('U1.10', 'J7.3', B, (29.9, 24.5), (27.7, 22.3), (21.2, 22.3), V, (16.0, 17.1), (16.0, 1.32), (14.68, 0.0), (14.38, 0.0))
signal('U1.11', 'J7.4', B, (27.4, 24.5), (25.9, 23.0), (22.9, 23.0), V, (18.5, 18.6), (18.5, 1.6), (16.9, 0.0))
signal('R3.1', 'J7.5', B, 'R3.1', (13.8, 17.7625), (13.5, 17.4625), (13.5, 8.0), V, (15.3, 6.2), V, (17.6, 3.9), (17.8, 3.9), (18.5, 3.2), (18.5, 1.0), (19.5, 0.0))
signal('U1.1', 'J7.14', F, (52.8, 24.5), (52.8, 18.6), V, (52.8, 16.2), V, (48.9, 12.3), (48.9, 6.5), (42.4, 0.0), (42.3, 0.0))
signal('U1.2', 'J7.15', F, (50.2, 24.5), (50.2, 15.7), (46.4, 11.9), (46.4, 5.0), V, (46.4, 1.5), (44.9, 0.0))
signal('U1.3', 'J7.12', F, (47.7, 24.5), (47.7, 13.9), (43.8, 10.0), (43.8, 8.5), (38.8, 3.5), (38.8, 1.6), (37.2, 0.0))
signal('U1.4', 'J7.11', F, 'U1.4', (45.16, 13.46), (41.3, 9.6), (41.3, 8.2), (36.2, 3.1), (36.2, 1.5), 'J7.11')
signal('U1.5', 'J7.16', F, (42.6, 24.5), (44.45, 22.65), (44.45, 14.25), V, (48.9, 9.8), (48.9, 1.5), 'J7.16')
signal('U1.8', 'J7.10', F, (35.0, 24.5), (35.0, 11.5), V, (35.0, 10.9), (36.2, 9.7), (36.2, 8.5), V, (33.7, 6.0), V, (33.7, 1.5), (32.2, 0.0))
signal('U1.29', 'J7.13', B, (24.8, 9.2), (26.2, 7.8), (45.1, 7.8), V, (45.1, 5.3), (39.8, 0.0))
signal('U1.37', 'J17.9', F, (45.2, 9.2), (41.8, 5.8), (41.8, 5.3), V, (41.8, 4.8), (38.2, 1.2), (36.2, 1.2), (35.0, 2.4))
signal('U1.6', 'J15.2', F, (40.1, 24.5), (43.7, 20.9), (43.7, 19.3), V, (54.7, 19.3), (56.1, 20.7), (60.2, 20.7), (65.0, 25.5))
signal('U1.33', 'J3.2', F, (35.0, 9.2), (31.2, 5.4), V, (31.2, 0.7), (30.9, 0.4), (30.9, -1.2), (31.0, -1.3), V, (31.0, -4.5), (27.7, -7.8))
signal('U1.9', 'J3.3', F, (32.5, 24.5), (32.5, 20.3), (33.2, 19.6), (33.2, 18.6), (30.3, 15.7), V, (29.2, 14.6), V, (29.2, 12.8), (26.1, 9.7), (26.1, 6.0), (25.5, 5.4), (24.9, 5.4), V, (24.9, 4.5), (23.5, 3.1), (23.5, 0.6), (23.3, 0.4), (23.3, -0.8), (30.3, -7.8))
signal('R1.2', 'J2.2', B, (19.8, 13.6), (21.2, 13.6), (27.1, 19.5), (34.2, 19.5), (36.8, 16.9), (49.6, 16.9), (63.7, 2.8), (64.5, 2.8))
signal('U1.28', 'J2.3', F, (22.3, 9.2), (25.3, 6.2), V, (26.1, 5.4), (26.1, 0.7), (25.9, 0.5), (25.9, -0.5), (27.4, -2.0), (35.3, -2.0), (35.8, -1.5), (54.1, -1.5), (56.4, -3.8), (60.4, -3.8), (64.5, 0.3))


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
def legend(text,x,y,angle=0,back=False,size=1,pen=.15):
    # Reference fields remain editable as such in the PCB editor.
    if text in fps:
        o=fps[text].Reference()
        back=fps[text].GetLayer()==B
        o.SetVisible(True)
        o.SetKeepUpright(False)
    else:
        o=k.PCB_TEXT(b)
        o.SetText(text)
        b.Add(o)
    o.SetLayer(k.B_SilkS if back else k.F_SilkS)
    o.SetMirrored(back)
    o.SetTextSize(k.VECTOR2I(nm(size), nm(size)))
    o.SetTextThickness(nm(pen))
    o.SetTextAngleDegrees(angle)
    o.SetPosition(point(x,y))


def bar(x,y,u,v,back=False,w=.15):
    shape((x,y),(u,v),k.B_SilkS if back else k.F_SilkS,w)


def mark(x,y,back=False):
    bar(x-.22,y,x+.22,y,back,.42)




# Functional labels. Viewed from the front the transducers are at -Y.
def row(ref,labels,y,angle=0,start=1,stride=1):
    for i,text in enumerate(labels.split()):
        x=pos(f'{ref}.{start+i*stride}')[0]
        legend(text,x,y,angle)

# All 16 solder tails remain accessible from the front.
row('J7','E2A E2B E1A E1B ADC GND 5V 3V3 NC PWMB BIN2 BIN1 STBY AIN1 AIN2 PWMA',-3.25,90)
legend('J7',6.1,-.05)
mark(7.74,0)
legend('J17',10.95,2.4)
row('J17','G IA IB G SC SD G CT NR 3V3',4.69)
legend('AUX',6.65,2.4)
legend('J14',40.75,54.9)
row('J14','P I CK DI DO CS',51.29,0,1,2)
row('J14','IC CR G G G G',58.32,0,2,2)
legend('J15',59.05,25.45)
row('J15','G TX NC',23.10)
for x,t in [(41.8,'I = INT'),(51.1,'P = B4')]:
    legend(t,x,51.67)
# Centre the pressure warning between the two housings, clear of the cables.
for x,left,right,names in [(.28,'J13','J12',('MOT B','DRV B')),
                           (58.64,'J10','J11',('DRV A','MOT A'))]:
    for offset,r,name in [(-2.55,left,names[0]),(2.55,right,names[1])]:
        u=x+offset
        for y,txt in [(31.35,'M1'),(35.1,r),(40.05,name),(44.6,'M2')]:
            legend(txt,u,y,90)
    legend('Check 5V/GND',x-.87,37.8,90)
    legend('before plugging',x+.87,37.8,90)

# CAN in/out and the removable termination.
for i,val in enumerate('GHLG'):
    legend(val,-9.35+i*1.85,-2.0)
    legend(val,-8.35+i*2.5,10.8)
legend('J8',-9.55,.75)
legend('CAN',-6.1,.75)
legend('J9',-9.55,2.65)
legend('CAN',-6.1,2.65)
legend('JP2',4.93,-9.65)
legend('120R',5.65,-2.33)

# Module identification and pin 1.
legend('U1',-9.6,25.3)
legend('Blue Pill',-3.55,25.3,size=1.16,pen=.18)
legend('SWD',-.55,16.85,90)
legend('B12',56.69,26.96)
mark(54.45,24.47)
legend('J3',12,-5.45)
legend('HC-SR04',17.75,-5.45)
legend('VCC',24.74,-5.45)
mark(23.2,-7.8)
legend('J2',58.05,8.35)
legend('HC-05',62.5,8.35)
legend('STATE',64.5,10.2)
mark(62.45,5.35)
legend('J4',8.15,54.55)
legend('OLED',7.95,52.6)
legend('GND',8,50.65)
mark(12.19,42.25)
for ref,name,pin,x1,x2,x3,y in [
    ('J16','W25Q64','DI',13.45,18.65,24.83,32.3),
    ('J1','GY-521','VCC',33.4,38.85,28.48,32.3),
    ('J5','ICM42688','VCC',29,35.55,24.1,44.16)]:
    legend(ref,x1,y)
    legend(name,x2,y)
    legend(pin,x3,y)
    mark(pos(ref+'.1')[0],pos(ref+'.1')[1]-1.98 if ref!='J5' else 48.55)
legend('GY',44.9,45.42)
legend('ICM',50.5,48.05)
legend('JP1',46,50.42)
bar(44.75,49.44,45.85,49.44,w=.25)
for i,val in enumerate(['5V','3V3']):
    y=loc['D'+str(i+2)][1]
    legend('D'+str(i+2),54,-9.35 if not i else -2.6)
    legend(val,57.1,y)
legend('BalanceBot main board',55,56.6,size=1.3,pen=.2)
legend('Rev A  2026-12',55,54.05,size=1.05,pen=.16)
bar(43.25,52.6,66.75,52.6,w=.18)

# A second key remains in view after the flat sensors and flash are fitted.
for y,txt in [(57.79,'J5   ICM42688'),(55.91,'J1   GY-521'),(54.03,'J16  W25Q64')]:
    legend(txt,-5.0,y)
    legend('DI' if 'W25' in txt else 'VCC',2.45,y)
bar(4.58,53.07,4.58,58.62)
# Assembly references viewed from below.
for r in ('R8','C5','C10','R1','R11','R12','C12','R2'):
    x,y,a=loc[r]
    legend(r,x-(.42 if r=='C5' else 0),6.6,90)
for r in ('R3','R16','R18'):
    legend(r,loc[r][0]+(-1.32 if r=='R18' else 0),20.8,90)
for r in ('C2','C3','C4','R6','R7'):
    legend(r,loc[r][0]+(1.9 if r=='C2' else -1.55 if r=='R6' else 0),-8.52)
for r,x,y,a in [
    ('R15',58,34.25,0),('R17',0,28.65,0),
    ('U4',63.12,28.35,0),('U5',-1.55,40.15,0),
    ('C9',48.15,27.385,0),('C11',-1.55,41.98,0),
    ('D4',-1.65,11.2,0),('U3',-1.45,16.6,90),
    ('C8',-1.7,21.9,0),('R13',-9.85,19.35,90),
    ('R14',1.65,-8.55,0),('D1',2.45,17.25,90),
    ('C1',17.6,-5.5,90),('C6',4.8,21.65,0),
    ('J7',6.1,2.25,0),('J18',57.7,8.5,0)]:
    legend(r,x,y,a)
legend('E2A',5.93,-.2,back=True)
for t,x,y in [('3V3',52.7,20.66),('5V',53.2,14.31),('GND',62.65,16.85)]:
    legend(t,x,y,back=True)
legend('BalanceBot main board',30.5,38.7,back=True,size=1.4,pen=.21)
legend('Rev A  2026-12',30.5,35.95,back=True,size=1.1,pen=.17)

# Save the board only. Saving the fresh BOARD's empty project would reset the rules.
if not k.SaveBoard(str(FILE), b, True):
    raise OSError(f'Failed to write {FILE}')
subprocess.run([CLI, 'pcb', 'drc', '--refill-zones', '--save-board', '--all-track-errors',
                '--schematic-parity', '--severity-all', '--exit-code-violations',
                '-o', TEMP / 'build.rpt', FILE], check=True)
subprocess.run([sys.executable, '-B', ROOT / 'scripts/check_layout.py', FILE, 'standing left'], check=True)

