"""Write BOM.csv from the contract, plus the module and the loose hardware. Plain Python 3.

Qty is for one board and there are no spares; the shop's minimum order may force more. Step is the one in BRINGUP.md that first needs
the part, First run counts what step 1 needs. Every LCSC number was in stock on szlcsc.com on 2026-12-18.
Bought as is the part in the 2026-12-19 cart where that differs from the number in the schematic.
"""
import csv
import re
from pathlib import Path

from contract import PARTS

LCSC, TAOBAO = "szlcsc.com", "Taobao"
PIECES = {"U1": 2}        # two strips of that part
FEMALE, MALE = "C343636, cut from 1x40", "C2337, cut from 1x40"
BOUGHT = {"C2905423": FEMALE, "C54876730": FEMALE, "C40877": FEMALE, "C54876726": FEMALE, "C492423": MALE + ", two rows of 6",
          "C49257": MALE, "C492409": MALE, "C492401": MALE, "C83852": "C7420316", "C2297": "C2985999, both red", "C49678": "C282732",
          "C83170": "C128911", "C970684": "C47023100", "C2904229": "C5158267, 1 W", "C17634": "C2759666", "C149504": "C2907217",
          "C17513": "C2907232", "C17414": "C2907219", "C17909": "C2933584", "C14486": "C5180299"}
STEPS = {2: "R3 C5", 3: "J16 R8 R11 R12", 4: "U3 C8 R13 D4 J8 J9 R14 JP2",
         5: "J10 J11 J12 J13 R15 R16 R17 R18 U4 U5 C9 C10 C11 C12", 6: "J5 R2"}
STEP = {ref: step for step, refs in STEPS.items() for ref in refs.split()}     # everything else belongs to step 1
NOT_BOUGHT_BY_REF = ("J7", "J18", "JP1")   # J7 and J18 are in LOOSE, JP1 is copper
LOOSE = [
    ("J7", "1x8 stacking socket, 8.5 mm body, 11 mm tails", "", 2, 1, TAOBAO, "leave the tails on, they are the probe pins"),
    ("J18", "1x5 stacking socket, 8.5 mm body, 11 mm tails", "", 2, 1, TAOBAO, "bought as 1x8 and cut down; cut the tails to 2 mm after soldering"),
    ("", "M3x15 female-female standoff", "C551335", 4, 1, LCSC, "driver to main board"),
    ("", "M3x16 screw with spring washer", "", 4, 1, TAOBAO, "from below: lower deck, driver, standoff"),
    ("", "M3x6 screw", "C357543", 4, 1, LCSC, "from above"),
    ("JP2", "2.54 mm jumper cap", "C100114", 1, 4, LCSC, ""),
    ("J10 J12", "XH 6-pin cable, 200 mm, 26 AWG, opposite-side plugs", "C5151672", 2, 5, LCSC, "must join pin 1 to pin 1; check with a meter"),
    ("J8 J9", "XH 4-pin cable, both ends, about 200 mm", "", 1, 4, TAOBAO, "only for a second CAN node"),
]


def key(ref):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", ref)]


def main():
    rows = {}
    for ref, (value, footprint, code, _) in PARTS.items():
        if ref not in NOT_BOUGHT_BY_REF:
            rows.setdefault(code, []).append((ref, value, footprint.split(":")[1]))
    out = Path(__file__).resolve().parents[1] / "BOM.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["Refs", "Value", "Package", "Order number", "Bought as", "Qty", "Buy", "First run", "Step", "Source", "Note"])
        for code, parts in sorted(rows.items(), key=lambda kv: min(key(p[0]) for p in kv[1])):
            refs = sorted((p[0] for p in parts), key=key)
            n = sum(PIECES.get(r, 1) for r in refs)
            first = sum(PIECES.get(r, 1) for r in refs if r not in STEP)
            steps = " ".join(map(str, sorted({STEP.get(r, 1) for r in refs})))
            w.writerow([" ".join(refs), " / ".join(dict.fromkeys(p[1] for p in parts)), parts[0][2], code, BOUGHT.get(code, ""), n, n, first, steps,
                        LCSC, "8800 in stock; none at DigiKey or Mouser" if code == "C2060769" else ""])
        w.writerows([r, v, "", c, "", n, n, n if step == 1 else 0, step, shop, note] for r, v, c, n, step, shop, note in LOOSE)
    print(out.name, len(rows), "parts +", len(LOOSE), "others; no order number:", [r for r, p in PARTS.items() if not p[2] and r != "JP1"])


if __name__ == "__main__":
    main()
