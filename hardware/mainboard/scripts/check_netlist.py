"""Check an exported netlist against the contract and the firmware pin table. Plain Python 3.

    kicad-cli sch export netlist --format kicadxml -o board.xml mainboard.kicad_sch
    python check_netlist.py board.xml
"""
import sys
import xml.etree.ElementTree as ET

from contract import NC, NETS, PARTS, UNNAMED

# Header positions, counted from the USB end (1-20) and back on the other side (21-40).
BLUEPILL = ("B12 B13 B14 B15 A8 A9 A10 A11 A12 A15 B3 B4 B5 B6 B7 B8 B9 5V G 3.3 "
            "VB C13 C14 C15 A0 A1 A2 A3 A4 A5 A6 A7 B0 B1 B10 B11 R 3.3 G G").split()
MD220A = "E2A E2B E1A E1B ADC GND 5V 3V3 - PWMB BIN2 BIN1 STBY AIN1 AIN2 PWMA".split()
MODULES = {
    "J1": "VCC GND SCL SDA XDA XCL AD0 INT", "J2": "STATE RXD TXD GND VCC EN",
    "J3": "VCC TRIG ECHO GND", "J4": "GND VCC SCL SDA", "J5": "CS SDO SCL SDA 3V3 GND",
    "J6": "INT2 INT1 OCS SCX SDX SDO_AUX", "J16": "DI CLK GND DO CS VCC",
}
# Firmware pin -> places it has to reach, through series resistors or the jumper where there is one.
FIRMWARE = {
    "A2": "J2.RXD", "A3": "J2.TXD", "A4": "J7.STBY", "A8": "J7.PWMA", "A9": "J15.2", "A11": "J7.PWMB",
    "A12": "J3.ECHO", "A15": "J7.E1A", "B3": "J7.E1B", "B6": "J7.E2A", "B7": "J7.E2B", "B0": "J3.TRIG",
    "B10": "J1.SCL", "B11": "J1.SDA", "B12": "J7.AIN1", "B13": "J7.AIN2", "B14": "J7.BIN1", "B15": "J7.BIN2",
    "B5": "J1.INT J6.INT1 J14.3", "C14": "J4.SCL", "C15": "J4.SDA", "B4": "J14.1", "A0": "J7.ADC",
    "A1": "U4.5", "B1": "U5.5", "A5": "J16.CLK J5.SCL", "A6": "J16.DO J5.SDO", "A7": "J16.DI J5.SDA",
    "C13": "J16.CS", "A10": "J5.CS", "B8": "U3.4", "B9": "U3.1",
}
FT = set("A8 A9 A10 A11 A12 A13 A14 A15 B3 B4 B6 B7 B8 B9 B10 B11 B12 B13 B14 B15".split())  # DS5319 table 5
FIVE_VOLT = ["J7.1", "J7.2", "J7.3", "J7.4", "J3.3"]


def pin(name):
    ref, p = name.split(".")
    table = {"J7": MD220A, **{k: v.split() for k, v in MODULES.items()}}.get(ref)
    return name if p.isdigit() or not table else "%s.%d" % (ref, table.index(p) + 1)


def main(path):
    root, bad = ET.parse(path).getroot(), []
    nets = {}
    for n in root.findall("nets/net"):
        pins = {"%s.%s" % (x.get("ref"), x.get("pin")) for x in n.findall("node")}
        nets[n.get("name").rsplit("/", 1)[-1]] = pins
    of = {p: k for k, v in nets.items() for p in v}

    for name, want in NETS.items():
        got = nets.get(of.get(sorted(want)[0]), set())
        if got != want:
            bad.append("net %s: missing %s, extra %s" % (name, sorted(want - got), sorted(got - want)))
        elif name not in UNNAMED and of[sorted(want)[0]] != name:
            bad.append("net %s is called %s" % (name, of[sorted(want)[0]]))
    for p in NC:
        if len(nets.get(of.get(p), {p})) > 1:
            bad.append("%s should be open, is on %s" % (p, of[p]))
    for p in set(of) - set().union(*NETS.values()) - set(NC):
        if not p.startswith(("H", "#")):
            bad.append("%s is not in the contract" % p)

    comps = {c.get("ref"): c for c in root.findall("components/comp") if not c.get("ref").startswith("H")}
    for ref in set(PARTS) ^ set(comps):
        bad.append("part %s is only in the %s" % (ref, "contract" if ref in PARTS else "schematic"))
    for ref in set(PARTS) & set(comps):
        got = (comps[ref].findtext("value"), comps[ref].findtext("footprint"))
        if got != PARTS[ref][:2]:
            bad.append("part %s: %s, want %s" % (ref, got, PARTS[ref][:2]))

    # Second check, not derived from the contract: follow each firmware pin to the modules.
    link = {}
    for ref in comps:
        a, b = ref + ".1", ref + ".2"
        if ref.startswith("R") and a in of and b in of:
            link.setdefault(of[a], set()).add((of[b], ref))
            link.setdefault(of[b], set()).add((of[a], ref))
    for a, b in (("JP1.1", "JP1.2"), ("JP1.2", "JP1.3")):
        if a in of and b in of:
            link.setdefault(of[b if a == "JP1.1" else a], set()).add((of[a if a == "JP1.1" else b], "JP1"))
    for mcu, places in FIRMWARE.items():
        start = of.get("U1.%d" % (BLUEPILL.index(mcu) + 1))
        near = {start} | {n for n, _ in link.get(start, ()) if n not in ("GND", "+3V3", "+5V", "MCU_3V3")}
        reach = set().union(*(nets.get(n, set()) for n in near))
        for place in places.split():
            if pin(place) not in reach:
                bad.append("P%s does not reach %s" % (mcu, place))
    for p in FIVE_VOLT:
        for q in nets.get(of.get(p), ()):
            if q.startswith("U1.") and BLUEPILL[int(q[3:]) - 1] not in FT:
                bad.append("5 V signal %s goes straight into P%s" % (p, BLUEPILL[int(q[3:]) - 1]))

    print("\n".join(bad))
    print("parts %d, nets %d, firmware pins %d, ERRORS: %d" % (len(comps), len(NETS), len(FIRMWARE), len(bad)))
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
