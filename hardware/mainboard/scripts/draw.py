"""Regenerate the six sheets and library. Run sockets.py for the footprints."""
import os
import re
from pathlib import Path
from uuid import uuid5, NAMESPACE_URL

from contract import PARTS, NC
from check_netlist import BLUEPILL, MD220A, MODULES

root = Path(__file__).resolve().parents[1]
libs = Path(os.environ["LOCALAPPDATA"]) / "Programs/KiCad/10.0/share/kicad/symbols"
pages = dict(mainboard="System overview", mcu="Controller and sensors",
             power="Motor interface and power", flash_can="SPI flash and CAN",
             current="Motor current sensing", test="Test and UART")
symbols = {}
stroke = "(stroke (width 0) (type default))"


def save(file, data):
    (root / file).write_text(data.strip() + "\n", encoding="utf8")


def mm(n):
    return round(n * 1.27, 3)


def xy(x, y):
    return f"{mm(x)} {mm(y)}"


def effects(align=""):
    return "(effects (font (size 1.27 1.27))" + (f" (justify {align})" if align else "") + ")"


def prop(key, value, x=0, y=0, align="", hide=False, angle=0):
    return (f'(property "{key}" "{value}" (at {xy(x,y)} {angle}) '
            f'{"(hide yes)" if hide else ""}{effects(align)})')


def stock(lib, names):
    data = (libs / (lib + ".kicad_sym")).read_text(encoding="utf8")
    for name in names.split():
        start = data.index(f'\t(symbol "{name}"\n')
        symbols[name] = lib, data[start:data.index("\n\t)", start)+3].strip()


stock("Device", "R C C_Polarized D_Schottky LED")
stock("Connector_Generic", "Conn_01x03 Conn_01x10 Conn_02x05_Odd_Even Conn_02x06_Odd_Even")
stock("Jumper", "SolderJumper_3_Bridged12 Jumper_2_Open")
stock("Mechanical", "MountingHole")
stock("Interface_CAN_LIN", "SN65HVD230")
stock("Power_Protection", "NUP2105L")
stock("power", "+5V +3V3 GND PWR_FLAG")


# Pin offsets run down the sides and left to right on the supply edges.
def block(name, ref, names, w, h, left=(), right=(), top=(), bottom=(), types=None, url=""):
    pins = {}
    for side, entries in enumerate((left, right, top, bottom)):
        for num, d in entries:
            x, y, angle = [(-w-4, -d, 0), (w+4, -d, 180), (d, h+4, 270), (d, -h-4, 90)][side]
            kind = (types or {}).get(num, "passive")
            pins[num] = (f'(pin {kind} line (at {xy(x,y)} {angle}) (length 5.08) '
                         f'(name "{names[num-1]}" {effects()}) (number "{num}" {effects()}))')
    assert sorted(pins) == list(range(1, len(names)+1))
    rect = f'(rectangle (start {xy(-w,h)}) (end {xy(w,-h)}) (stroke (width 0.254) (type default)) (fill (type background)))'
    symbols[name] = "mainboard", "\n".join([
        f'(symbol "{name}" (pin_names (offset 1.27)) (in_bom yes) (on_board yes)',
        prop("Reference", ref, -w, h+4, "left"), prop("Value", name, -w, h+2, "left"),
        prop("Footprint", "", hide=True), prop("Datasheet", url, hide=True),
        f'(symbol "{name}_0_1" {rect})', f'(symbol "{name}_1_1"', *pins.values(), "))"])


control = "AIN1 AIN2 BIN1 BIN2 PWMA PWMB STBY".split()
feedback = "E1A E1B E2A E2B VBAT_ADC".split()
flash = "CAN_TX CAN_RX FLASH_CS SPI_MISO SPI_MOSI SPI_SCK".split()
debug = "IMU_CS IMU_INT PROBE UART_TX".split()
left = [(10,30),(11,34),(14,38),(15,42),(25,48),(26,52),(34,56),
        (1,64),(2,68),(3,72),(4,76),(5,80),(8,84),(29,88),
        (21,94),(37,98),(23,106),(24,110),(33,126),(9,130)]
right = [(35,30),(36,34),(13,46),(30,58),(32,66),(22,70),(7,78),(31,82),
         (27,98),(28,102),(17,110),(16,114),(12,122),(6,126)]
block("BluePill", "U", BLUEPILL, 12, 56,
      [(p,y-78) for p,y in left], [(p,y-78) for p,y in right],
      [(18,-6),(20,2),(38,6)], [(19,-4),(39,0),(40,4)],
      {18:"power_in",20:"power_out"})
block("MD220A", "J", MD220A, 8, 30,
      [(14,-20),(15,-16),(12,-12),(11,-8),(16,0),(10,4),(13,12),(9,22)],
      [(3,-20),(4,-16),(1,-12),(2,-8),(5,20)], [(7,-4),(8,4)], [(6,0)],
      {7:"power_out",8:"power_out"})
block("GY-521", "J", MODULES["J1"].split(), 8, 10, [(3,-4),(4,0),(8,6)],
      [(5,-2),(6,2)], [(1,0)], [(2,0),(7,4)])
block("HC-05", "J", MODULES["J2"].split(), 8, 6, [(2,-2),(3,2)], [(1,-2),(6,2)], [(5,0)], [(4,0)])
for name, j, v, g, signal in [("HC-SR04","J3",1,4,2), ("OLED","J4",2,1,3)]:
    block(name,"J",MODULES[j].split(),8,6,[],[(signal,-2),(signal+1,2)],[(v,0)],[(g,0)])
block("ICM42688","J",MODULES["J5"].split(),8,14,[(7,-12),(6,0),(5,4),(3,8),(4,12)],[(8,-12)],[(1,0)],[(2,0)])
block("W25Q64","J",MODULES["J16"].split(),8,16,[(5,-12),(2,-4),(1,4),(4,12)],[],[(6,0)],[(3,0)])
block("CAN_PORT","J","GND CANH CANL GND".split(),8,4,[(2,-1),(3,1)],[(1,-1),(4,1)])
block("MOTOR_PORT","J","M1 5V EB EA GND M2".split(),6,12,[(i+1,4*i-10) for i in range(6)])
# The stock D symbol stacks NC (4) on GND (2). The SOIC permits pin 4 open.
block("INA240A1D","U","IN- GND REF2 NC OUT VS REF1 IN+".split(),10,8,
      [(8,-4),(1,4)],[(5,0),(4,4)],[(6,-4),(7,4)],[(2,-4),(3,4)],
      {1:"input",8:"input",5:"output",6:"power_in",2:"power_in"},
      "https://www.ti.com/lit/ds/symlink/ina240.pdf")

save("mainboard.kicad_sym", "\n".join(['(kicad_symbol_lib (version 20251024) (generator "draw")',
     *(s for lib,s in symbols.values() if lib=="mainboard"), ")"]))
for kind, ext in [("sym","kicad_sym"),("fp","pretty")]:
    save(kind+"-lib-table", f'({kind}_lib_table (version 7)\n (lib (name "mainboard") (type "KiCad") (uri "${{KIPRJMOD}}/mainboard.{ext}") (options "") (descr "")))')


def uid(key):
    return str(uuid5(NAMESPACE_URL, "balancebot/mainboard/" + key))


def uuid(key):
    return f'(uuid "{uid(page+"/"+key)}")'


def start(name):
    global page, items, cache, path
    page, items, cache = name, [], {}
    path = "/" + uid("mainboard") + ("/"+uid("mainboard/"+name) if name!="mainboard" else "")


def finish():
    sheets = '(sheet_instances (path "/" (page "1")))' if page=="mainboard" else ""
    save(page+".kicad_sch", "\n".join([
        f'(kicad_sch (version 20260101) (generator "draw") (uuid "{uid(page)}") (paper "A4")',
        f'(title_block (title "BalanceBot main board") (date "2026-12-18") (rev "A") (comment 1 "{pages[page]}") (comment 2 "Siyun Chen") (comment 3 "github.com/ChenSiyun1234/BalanceBot-STM32-CC3200"))',
        "(lib_symbols", *cache.values(), ")", *items, sheets, ")"]))


def add(s):
    items.append(f'{s} {uuid(s)})')


def wire(*pts):
    for a,b in zip(pts,pts[1:]):
        assert a!=b and (a[0]==b[0] or a[1]==b[1]), (a,b)
        add(f'(wire (pts (xy {xy(*a)}) (xy {xy(*b)})) {stroke}')


def dot(x,y):
    add(f'(junction (at {xy(x,y)}) (diameter 0) (color 0 0 0 0)')
    return x,y


def label(name,x,y):
    add(f'(label "{name}" (at {xy(x,y)} 0) {effects("left bottom")}')


def note(msg,x,y):
    add(f'(text "{msg}" (at {xy(x,y)} 0) {effects("left")}')


def part(ref, x, y, name=None, rot=0, text=None, mirror=False):
    power, hole = ref.startswith("#"), ref.startswith("H")
    if power:
        value,fp,code = name,"",""
    elif hole:
        value,fp,code,name = "M3, 3.8 mm hole","mainboard:Hole_M3_3.8mm","","MountingHole"
    else:
        value,fp,code,where = PARTS[ref]
        assert page==where
        name = name or ref[0]
    lib, data = symbols[name]
    key = lib+":"+name
    cache[name] = data.replace(f'(symbol "{name}"',f'(symbol "{key}"',1)
    ds = re.search(r'\(property "Datasheet" "([^"]*)"',data)
    tx,ty,align = text or ((x,y-5,"") if rot else (x+3,y-1,"left"))
    pins = re.findall(r'\(number "(\d+)"',data)
    attrs = "(mirror y)" if mirror else ""
    items.extend([f'(symbol (lib_id "{key}") (at {xy(x,y)} {rot}) {attrs} (unit 1)',
                  f'(in_bom {"no" if hole or ref=="JP1" else "yes"}) (on_board yes) (dnp no) {uuid(ref)}',
                  prop("Reference",ref,tx,ty,align,power,rot%180),
                  prop("Value",value,tx,ty+2,align,False,rot%180),
                  prop("Footprint",fp,x,y,hide=True),prop("Datasheet",ds[1] if ds else "",x,y,hide=True)])
    if code:
        items.append(prop("LCSC",code,x,y,hide=True))
    for p in pins:
        items.append(f'(pin "{p}" {uuid(ref+"."+p)})')
        if ref+"."+p in NC:
            pin = next(s for s in data.split("(pin ") if f'(number "{p}"' in s)
            a,b = re.search(r"\(at (\S+) (\S+)",pin).groups()
            assert not rot and not mirror
            marks.append((x+round(float(a)/1.27), y-round(float(b)/1.27)))
    items.append(f'(instances (project "mainboard" (path "{path}" (reference "{ref}") (unit 1)))))')


marks = []
count = 0


def supply(x,y,v="GND",length=3,angle=90):
    global count
    end = y + (length if v=="GND" else -length)
    if length:
        wire((x,y),(x,end))
    if v.startswith("MCU"):
        align = "right" if angle==180 else "left"
        add(f'(global_label "{v}" (shape bidirectional) (at {xy(x,end)} {angle}) {effects(align)}')
    else:
        count += 1
        part(f"#PWR{count:03}",x,end,v,text=(x,end+(1 if v=="GND" else -5),""))


def done():
    for x,y in marks:
        add(f'(no_connect (at {xy(x,y)})')
    marks.clear()
    finish()

outputs = {"power":feedback, "mcu":control+debug+["CAN_TX","FLASH_CS","SPI_MOSI","SPI_SCK"],
           "flash_can":["CAN_RX","SPI_MISO"],
           "current":["IA_ADC","IB_ADC"], "test":[]}


def direction(sheet,n):
    return "output" if n in outputs[sheet] else "input"


def port(n,x,y,angle=180):
    align = "right" if angle==180 else "left"
    add(f'(hierarchical_label "{n}" (shape {direction(page,n)}) (at {xy(x,y)} {angle}) {effects(align)}')


def sheet(name,x,y,w,h,a,b):
    number = list(pages).index(name)+1
    items.extend([f'(sheet (at {xy(x,y)}) (size {xy(w,h)}) (stroke (width 0.254) (type solid))',
                  f'(fill (color 0 0 0 0)) {uuid(name)}',
                  prop("Sheetname",pages[name],x,y-2,"left"),
                  prop("Sheetfile",name+".kicad_sch",x,y+h+2,"left",True)])
    for pins,edge,angle,align in [(a,x,180,"left"),(b,x+w,0,"right")]:
        for n,row in pins.items():
            items.append(f'(pin "{n}" {direction(name,n)} (at {xy(edge,row)} {angle}) {effects(align)} {uuid(name+n)})')
    items.append(f'(instances (project "mainboard" (path "{path}" (page "{number}")))))')


start("mainboard")
motor = dict(zip(feedback+control,[24,29,34,39,44,53,58,63,68,73,78,83]))
sense = {"IA_ADC":105,"IB_ADC":113}
spi = dict(zip(flash,[24,29,34,39,44,49]))
taps = dict(zip(flash[1:],[98,93,88,83,78]))
probe = dict(zip(debug,[104,109,114,119]))
sheet("mcu",84,17,48,109,motor|sense,spi|probe)
sheet("power",21,17,36,73,{},motor)
sheet("flash_can",174,17,39,39,spi,{})
sheet("current",21,98,36,28,{},sense)
sheet("test",174,71,39,55,taps|probe,{})
for y in (motor|sense).values():
    wire((57,y),(84,y))
for n,y in (spi|probe).items():
    if n in taps:
        x = 143+4*list(taps).index(n)
        wire((132,y),dot(x,y),(174,y))
        wire((x,y),(x,taps[n]),(174,taps[n]))
    else:
        wire((132,y),(174,y))
finish()

start("mcu")
part("U1",100,78,"BluePill",text=(84,18,"right"))
supply(94,18,"MCU_5V",4,180)
wire((102,18),dot(102,16),(106,16),(106,18))
supply(102,16,"MCU_3V3",2,0)
wire((96,138),(96,140),dot(100,140),(104,140),(104,138))
wire((100,138),(100,140))
supply(100,140)
for (p,y),n in zip(left,feedback+["IA_ADC","IB_ADC"]+control):
    port(n,44,y)
    wire((44,y),(84,y))
for y,r,n in [(58,"R11","SPI_SCK"),(66,"R12","SPI_MOSI")]:
    wire((116,y),(123,y))
    part(r,126,y,rot=90)
    wire((129,y),(152,y))
    port(n,152,y,0)
for n,y in zip(["FLASH_CS","CAN_TX","CAN_RX","PROBE","UART_TX"],[70,110,114,122,126]):
    wire((116,y),(152,y))
    port(n,152,y,0)
for j,name,x,y,v,nets in [("J3","HC-SR04",32,128,"+5V",["US_TRIG","US_ECHO"]),
                           ("J4","OLED",54,108,"+3V3",["OLED_SCL","OLED_SDA"])]:
    part(j,x,y,name,text=(x-11,y-1,"right"))
    for row,n in zip([y-2,y+2],nets):
        wire((x+12,row),(84,row))
        label(n,69,row)
    supply(x,y-10,v,1)
    supply(x,y+10,length=1)

part("J1",192,34,"GY-521",text=(203,23,"left"))
supply(192,20,"+3V3",2)
wire((192,48),dot(192,49),(196,49),(196,48))
supply(192,49,length=1)
for y,n in [(30,"I2C_SCL"),(34,"I2C_SDA")]:
    wire((116,y),(180,y))
    label(n,123,y)
part("JP1",170,46,"SolderJumper_3_Bridged12",270,(173,45,"left"))
wire((180,40),(170,40),(170,42))
wire((170,50),(170,66),(180,66))
label("GY521_INT",171,40)
label("ICM_INT1",172,66)
wire((116,46),dot(132,46),(167,46))
wire((132,46),(132,52),(152,52))
port("IMU_INT",152,52,0)

part("J5",192,78,"ICM42688",text=(203,71,"left"))
supply(192,60,"+3V3",1)
supply(192,96,length=1)
part("R2",166,71)
supply(166,68,"+3V3",1)
wire((166,74),(166,78))
wire((116,78),dot(126,78),dot(166,78),(180,78))
wire((116,82),dot(132,82),(180,82))
wire((126,78),(126,74),(152,74))
port("IMU_CS",152,74,0)
wire((132,82),(132,86),(152,86))
port("SPI_MISO",152,86,0)
for y,n in [(86,"SPI_SCK"),(90,"SPI_MOSI")]:
    wire((168,y),(180,y))
    label(n,168,y)

wire((78,98),(84,98))
label("NRST",78,98)
part("J17",12,50,"Conn_01x10",mirror=True,text=(12,37,""))
for i,n in enumerate(["GND","IA_ADC","IB_ADC","GND","I2C_SCL","I2C_SDA","GND","CAN_TX","NRST"]):
    y = 42+2*i
    if n=="GND":
        wire((16,y),(31,y) if i==0 else dot(31,y))
    else:
        wire((16,y),(18,y))
        label(n,18,y)
wire((31,42),(31,62))
supply(31,62,length=1)
supply(16,60,"MCU_3V3",0,0)
part("J2",204,108,"HC-05",text=(212,98,"left"))
supply(204,98,"+5V",1)
supply(204,118)
part("R1",144,98,rot=90)
wire((116,98),(141,98))
wire((147,98),(176,98),(176,106),(192,106))
wire((116,102),(172,102),(172,110),(192,110))
label("BT_TX",123,98)
label("BT_RXD",153,98)
label("BT_TXD",123,102)
done()

start("power")
part("J7",68,86,"MD220A",text=(56,49,"right"))
for y,n in zip([66,70,74,78,86,90,98],control):
    port(n,28,y)
    wire((28,y),(56,y))
for y,n in zip([66,70,74,78],feedback):
    wire((80,y),(172,y))
    port(n,172,y,0)
wire((68,120),dot(68,123),(76,123))
supply(68,123)
part("#FLG01",76,123,"PWR_FLAG",text=(76,118,""))

wire((18,24),dot(34,24),dot(52,24),dot(64,24),(79,24))
wire((64,24),(64,52))
supply(64,24,"+5V")
part("D1",82,24,"D_Schottky",180)
note("Blocks USB power from the 5 V rail",70,31)
wire((85,24),dot(110,24),(121,24))
part("#FLG02",121,24,"PWR_FLAG",text=(121,19,""))
supply(110,24,"MCU_5V",5,180)
wire((72,52),(72,46),(136,46),dot(136,24),dot(154,24),dot(172,24),(190,24))
supply(136,24,"+3V3")
for x,ref in [(34,"C1"),(52,"C2"),(110,"C6"),(154,"C3"),(172,"C4")]:
    part(ref,x,33,"C_Polarized" if ref=="C1" else "C")
    wire((x,24),(x,30))
    supply(x,36)
for x,r,d in [(18,"R6","D2"),(190,"R7","D3")]:
    part(r,x,30)
    wire((x,24),(x,27))
    part(d,x,43,"LED",90,(x+6,42,"left"))
    wire((x,33),(x,40))
    supply(x,46)
for y,r,shunt,n,out in [(106,"R3","C5","VBAT_DIV","VBAT_ADC")]:
    part(r,112,y,rot=90)
    wire((80,y),(109,y))
    label(n,89,y)
    wire((115,y),dot(136,y),(172,y))
    port(out,172,y,0)
    part(shunt,136,y+7)
    wire((136,y),(136,y+4))
    supply(136,y+10,length=1)
part("J18",200,96,"Conn_02x05_Odd_Even",text=(201,85,""))
for y,x in [(92,188),(94,188),(96,182),(98,182),(100,182)]:
    wire((196,y),(x,y) if y in (92,100) else dot(x,y))
    wire((206,y),(212,y) if y==92 else dot(212,y))
wire((188,92),(188,94))
wire((182,96),(182,100))
wire((212,92),(212,100))
supply(188,92,"+3V3",2)
supply(182,96,"+5V",6)
supply(212,100,length=2)
note("Second plug into the driver: more power pins, better grip",164,114)
for i in range(4):
    part(f"H{i+1}",26+24*i,141,text=(26+24*i,146,""))
done()

start("test")
part("J14",92,72,"Conn_02x06_Odd_Even",text=(93,61,""))
for i,n in enumerate(["PROBE","IMU_INT","SPI_SCK","SPI_MOSI","SPI_MISO","FLASH_CS"]):
    port(n,60,68+2*i)
    wire((60,68+2*i),(88,68+2*i))
for y,n in [(68,"IMU_CS"),(70,"CAN_RX")]:
    wire((98,y),(124,y))
    port(n,124,y,0)
for y in (72,74,76,78):
    wire((98,y),(110,y))
    if y > 72:
        wire((110,y-2),dot(110,y))
supply(110,78,length=8)
part("J15",182,72,"Conn_01x03",text=(182,60,""))
wire((178,70),(156,70))
supply(156,70)
port("UART_TX",172,72)
wire((172,72),(178,72))
done()

start("current")
for ch,y,j,r,u,c,enc in [("A",27,10,15,4,9,"E1"),("B",84,12,17,5,11,"E2")]:
    m = f"M{ch}_"
    top = y+18
    part(f"J{j}",22,top+10,"MOTOR_PORT",mirror=True,text=(22,top-7,""))
    part(f"J{j+1}",206,top+10,"MOTOR_PORT",text=(206,top-7,""))
    # The amplifier taps leave right at the two ends of the shunt.
    part(f"R{r}",68,top,rot=90,text=(74,top-5,"right"))
    wire((32,top),dot(64,top),(65,top))
    wire((71,top),dot(72,top),(196,top))
    wire((64,top),(64,y-4),(96,y-4))
    wire((72,top),(72,y+4),(96,y+4))
    label(m+"DRV1",36,top)
    label(m+"MOT1",180,top)
    for k,n in enumerate(["ENC5V",enc+"B",enc+"A","ENCGND","DRV2"],1):
        wire((32,top+4*k),(196,top+4*k))
        label(m+n,36,top+4*k)
    note("25 mR x 20 = 0.5 V/A, 1.65 V at zero",20,y+2)
    part(f"U{u}",110,y,"INA240A1D",text=(121,y+8,"left"))
    wire((106,y-12),dot(106,y-14),dot(114,y-14),(132,y-14),(132,y-12))
    supply(106,y-14,"MCU_3V3",0,180)
    wire((114,y-14),(114,y-12))
    wire((106,y+12),dot(110,y+12),(114,y+12))
    supply(110,y+12,length=1)
    part(f"C{c}",132,y-9)
    supply(132,y-6,length=0)
    part(f"R{r+1}",152,y,rot=90)
    wire((124,y),(149,y))
    label(f"I{ch}_OUT",138,y)
    wire((155,y),dot(170,y),(188,y))
    port(f"I{ch}_ADC",188,y,0)
    part(f"C{c+1}",170,y+7)
    wire((170,y),(170,y+4))
    supply(170,y+10,length=1)
done()

start("flash_can")
part("J16",150,42,"W25Q64",text=(161,27,"left"))
supply(150,22,"+3V3")
supply(150,62)
port("FLASH_CS",32,30)
wire((32,30),dot(100,30),(138,30))
part("R8",100,23)
supply(100,20,"+3V3",2)
wire((100,26),(100,30))
note("PC13 sinks 3 mA max, LED already uses most of it",45,23)
for y,n in [(38,"SPI_SCK"),(46,"SPI_MOSI"),(54,"SPI_MISO")]:
    port(n,32,y)
    wire((32,y),(138,y))

part("U3",70,92,"SN65HVD230",text=(77,82,"left"))
wire((70,86),dot(70,73),(94,73),(94,75))
supply(70,73,"+3V3")
part("C8",94,78)
supply(94,81,length=2)
supply(70,100)
port("CAN_TX",32,90)
wire((32,90),(62,90))
port("CAN_RX",32,92)
wire((32,92),(62,92))
part("R13",42,106)
wire((62,96),(42,96),(42,103))
supply(42,109)
wire((78,92),dot(108,92),dot(128,92),dot(172,92),(182,92))
wire((78,94),dot(112,94),dot(164,94),dot(177,94),(182,94))
label("CAN_H",86,92)
label("CAN_L",86,94)
part("D4",110,106,"NUP2105L",text=(104,105,"right"))
wire((108,92),(108,102))
wire((112,94),(112,102))
supply(110,110)
part("R14",136,109,rot=90)
part("JP2",156,109,"Jumper_2_Open",text=(156,103,""))
wire((128,92),(128,109),(133,109))
wire((139,109),(152,109))
wire((160,109),(164,109),(164,94))
note("Fit on the two end nodes only",135,116)
for j,y in [("J8",93),("J9",113)]:
    part(j,194,y,"CAN_PORT",text=(194,y-8,""))
    wire((206,y-1),(208,y-1),dot(208,y+1),(206,y+1))
    supply(208,y+1)
wire((172,92),(172,112),(182,112))
wire((177,94),(177,114),(182,114))
done()
