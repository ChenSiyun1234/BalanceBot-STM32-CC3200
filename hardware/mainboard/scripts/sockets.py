"""Write the five through-hole sockets and the mounting hole. Coordinates in mm, viewed from above."""
import math
from pathlib import Path
from contract import PARTS

folder = Path(__file__).resolve().parents[1] / "mainboard.pretty"
folder.mkdir(exist_ok=True)


def socket(ref, side, pins, bounds, spare=()):
    name = PARTS[ref][1].split(":")[1]
    x,y,r,b = bounds
    mid = (x+r)/2
    data = [f'(footprint "{name}" (version 20260206) (generator "sockets") (layer "{side}.Cu") (attr through_hole)']
    for field,value,row,layer in [("Reference","REF**",y-1.6,"SilkS"),("Value",name,b+1.6,"Fab")]:
        mirror = "(justify mirror)" if side=="B" else ""
        data.append(f'(property "{field}" "{value}" (at {mid} {row:.2f}) (layer "{side}.{layer}") '
                    f'(effects (font (size 1 1) (thickness 0.15)) {mirror}))')
    areas = [("SilkS",0.15,x,y,r,b),("Fab",0.1,x,y,r,b)]
    if ref=="U1":  # the module sits 11 mm up, only its two socket rows take board space
        areas += [("CrtYd",0.05,c-1.77,-1.77,c+1.77,50.03) for c in (0,15.24)]
    else:
        areas += [("CrtYd",0.05,x-0.5,y-0.5,r+0.5,b+0.5)]
    if ref=="U1":  # no line on the rear edge of the module: the motor sockets stand right behind it
        areas = areas[1:]
        for a,b1,c1,d1 in ((x,y,r,y),(r,y,r,b),(r,b,x,b)):
            data.append(f'(fp_line (start {a} {b1}) (end {c1} {d1}) (stroke (width 0.15) (type solid)) (layer "{side}.SilkS"))')
    for layer,width,left,top,right,low in areas:
        data.append(f'(fp_rect (start {left:.3f} {top:.3f}) (end {right:.3f} {low:.3f}) '
                    f'(stroke (width {width}) (type solid)) (fill no) (layer "{side}.{layer}"))')
    if ref=="U1":
        data += ['(fp_rect (start 3.62 -2.37) (end 11.62 3.63) (stroke (width 0.15) (type solid)) (fill no) (layer "F.SilkS"))',
                 '(fp_text user "USB" (at 7.62 0.63) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))']
    for i,(px,py) in enumerate(pins,1):
        shape = "rect" if i==1 else "circle"
        data.append(f'(pad "{i}" thru_hole {shape} (at {px:.2f} {py:.2f}) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask"))')
    for px,py in spare:
        data.append(f'(pad "" thru_hole circle (at {px:.2f} {py:.2f}) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask"))')
    (folder/(name+".kicad_mod")).write_text("\n".join(data+[" )\n"]),encoding="utf8")


socket("U1","F",[(0,i*2.54) for i in range(20)]+[(15.24,i*2.54) for i in reversed(range(20))],
       (-3.63,-2.37,18.87,50.63))
socket("J7","B",[(0,i*2.54) for i in range(16)],(-1.33,-1.33,1.33,39.43))
# The driver's red power header: supply on the left, ground on the right, 3.3 V at the rear. Its rearmost row stays free.
socket("J18","B",[(i%2*2.54,i//2*2.54) for i in range(10)],(-1.33,-1.33,3.87,11.49))
# Two-row right-angle sockets, opening towards the top of the page. Only the upper row of contacts is used: it holds the
# module 3.8 mm up, clear of the board. Its pads are the ones furthest from the opening; the other row has no number.
# OLED: the display stands upside down with its glass facing out, so GND is on the left.
# HC-05: the module lies parts down with the antenna pointing out, so STATE is on the right.
def right_angle(ref, n, reverse):
    xs = [i*2.54 for i in range(n)]
    socket(ref,"F",[(x,0) for x in (xs[::-1] if reverse else xs)],(-1.27,-12.63,xs[-1]+1.27,1.27),[(x,-2.54) for x in xs])


right_angle("J4",4,False)
right_angle("J2",6,True)

# Loose hole for an M3 screw. The circle is the screw head, 6 mm. A screw head presses on the front and a metal standoff on the
# back, so both outer layers stay free of copper for 3.5 mm: that is the corner of the hexagon plus the play in the hole.
ring = " ".join(f"(xy {3.5*math.cos(math.pi*i/18):.3f} {3.5*math.sin(math.pi*i/18):.3f})" for i in range(36))
(folder/"Hole_M3_3.8mm.kicad_mod").write_text("""(footprint "Hole_M3_3.8mm" (version 20260206) (generator "sockets") (layer "F.Cu")
(attr exclude_from_pos_files exclude_from_bom)
(property "Reference" "REF**" (at 0 -4.8) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
(property "Value" "Hole_M3_3.8mm" (at 0 5) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
(fp_circle (center 0 0) (end 3 0) (stroke (width 0.15) (type solid)) (fill no) (layer "Cmts.User"))
(fp_circle (center 0 0) (end 3.05 0) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd"))
(fp_circle (center 0 0) (end 3.05 0) (stroke (width 0.05) (type solid)) (fill no) (layer "B.CrtYd"))
(pad "" np_thru_hole circle (at 0 0) (size 3.8 3.8) (drill 3.8) (layers "*.Cu" "*.Mask"))
(zone (net 0) (net_name "") (layers "F.Cu" "B.Cu") (name "screw") (hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.25)
(keepout (tracks not_allowed) (vias not_allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))
(fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) (polygon (pts RING)))
)
""".replace("RING", ring), encoding="utf8")
