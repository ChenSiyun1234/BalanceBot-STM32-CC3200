"""Write the three through-hole sockets and the mounting slot. Coordinates in mm, viewed from above."""
from pathlib import Path
from contract import PARTS

folder = Path(__file__).resolve().parents[1] / "mainboard.pretty"
folder.mkdir(exist_ok=True)


def socket(ref, side, pins, bounds):
    name = PARTS[ref][1].split(":")[1]
    x,y,r,b = bounds
    mid = (x+r)/2
    data = [f'(footprint "{name}" (version 20260206) (generator "sockets") (layer "{side}.Cu") (attr through_hole)']
    for field,value,row,layer in [("Reference","REF**",y-1.6,"SilkS"),("Value",name,b+1.6,"Fab")]:
        mirror = "(justify mirror)" if side=="B" else ""
        data.append(f'(property "{field}" "{value}" (at {mid} {row:.2f}) (layer "{side}.{layer}") '
                    f'(effects (font (size 1 1) (thickness 0.15)) {mirror}))')
    for layer,width,gap in [("SilkS",0.15,0),("Fab",0.1,0),("CrtYd",0.05,0.5)]:
        data.append(f'(fp_rect (start {x-gap:.3f} {y-gap:.3f}) (end {r+gap:.3f} {b+gap:.3f}) '
                    f'(stroke (width {width}) (type solid)) (fill no) (layer "{side}.{layer}"))')
    if ref=="U1":
        data += ['(fp_rect (start 3.62 -2.37) (end 11.62 3.63) (stroke (width 0.15) (type solid)) (fill no) (layer "F.SilkS"))',
                 '(fp_text user "USB" (at 7.62 0.63) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))']
    for i,(px,py) in enumerate(pins,1):
        shape = "rect" if i==1 else "circle"
        data.append(f'(pad "{i}" thru_hole {shape} (at {px} {py:.2f}) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask"))')
    (folder/(name+".kicad_mod")).write_text("\n".join(data+[" )\n"]),encoding="utf8")


socket("U1","F",[(0,i*2.54) for i in range(20)]+[(15.24,i*2.54) for i in reversed(range(20))],
       (-3.63,-2.37,18.87,50.63))
socket("J7","B",[(0,i*2.54) for i in range(16)],(-1.33,-1.33,1.33,39.43))
# Right-angle socket, opening away from the pads. Numbered left to right, the reverse of the stock part,
# because the display stands upside down with its glass facing out.
socket("J4","F",[(i*2.54,0) for i in range(4)],(-1.27,-10.03,8.89,1.27))

# Slot for an M3 screw, long side along y. The circle is the washer.
(folder/"Slot_M3_4.3x6.0mm.kicad_mod").write_text("""(footprint "Slot_M3_4.3x6.0mm" (version 20260206) (generator "sockets") (layer "F.Cu")
(attr exclude_from_pos_files exclude_from_bom)
(property "Reference" "REF**" (at 0 -4.8) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
(property "Value" "Slot_M3_4.3x6.0mm" (at 0 5) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
(fp_circle (center 0 0) (end 3.5 0) (stroke (width 0.15) (type solid)) (fill no) (layer "Cmts.User"))
(fp_rect (start -3.75 -4.6) (end 3.75 4.6) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd"))
(fp_rect (start -3.75 -4.6) (end 3.75 4.6) (stroke (width 0.05) (type solid)) (fill no) (layer "B.CrtYd"))
(pad "" np_thru_hole oval (at 0 0) (size 4.3 6) (drill oval 4.3 6) (layers "*.Cu" "*.Mask"))
)
""", encoding="utf8")
