"""Write BOM.csv from the contract, plus the module and the loose hardware. Plain Python 3.

Qty is for one board. Buy adds spares for hand soldering; LCSC may round it up to its own minimum.
"""
import csv
import re
from pathlib import Path

from contract import PARTS

LCSC, DIGIKEY, TAOBAO = "LCSC", "DigiKey", "Taobao or LCSC"
PIECES = {"U1": 2}        # two strips of that part
BUY = {"C2060769": 3, "C12084": 2, "C14486": 5, "C2904229": 5, "C970684": 2, "C83852": 3, "C2297": 5}
NOT_BOUGHT_BY_REF = ("J7", "JP1")   # J7 is in LOOSE, JP1 is copper
LOOSE = [
    ("J5 J6", "SparkFun 18020, LSM6DSO breakout", "1568-18020-ND", 1, 1, DIGIKEY, "solder 2.54 mm pin headers to it"),
    ("J7", "1x8 stacking socket, 8.5 mm body, 11 mm tails", "", 2, 3, TAOBAO, "cut the tails after soldering"),
    ("", "M3x15 female-female standoff", "C551335", 4, 5, TAOBAO, "driver to main board"),
    ("", "M3 washer, 7 mm", "", 4, 10, TAOBAO, "over the 4.3 mm holes"),
    ("JP2", "2.54 mm jumper cap", "C100114", 1, 5, TAOBAO, ""),
    ("J10 J12", "XH 6-pin cable, both ends, about 100 mm", "", 2, 4, TAOBAO, "get both pin orders, choose with a meter"),
    ("J8 J9", "XH 4-pin cable, both ends, about 200 mm", "", 1, 2, TAOBAO, "for a second CAN node"),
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
        w.writerow(["Refs", "Value", "Package", "Order number", "Qty", "Buy", "Source", "Note"])
        for code, parts in sorted(rows.items(), key=lambda kv: min(key(p[0]) for p in kv[1])):
            refs = sorted((p[0] for p in parts), key=key)
            n = sum(PIECES.get(r, 1) for r in refs)
            plug = refs[0][0] in "UJ" and "Pin" in parts[0][2] + "Pin" * (refs[0] == "U1") or "JST" in parts[0][2] or refs[0].startswith("JP")
            buy = BUY.get(code, n + 1 if plug else max(10, 2 * n))
            w.writerow([" ".join(refs), " / ".join(dict.fromkeys(p[1] for p in parts)), parts[0][2], code, n, buy,
                        TAOBAO if plug else LCSC, "no stock at DigiKey or Mouser" if code == "C2060769" else ""])
        w.writerows(LOOSE_ROW for LOOSE_ROW in ((r, v, "", c, n, b, s, t) for r, v, c, n, b, s, t in LOOSE))
    print(out.name, len(rows), "parts +", len(LOOSE), "others; no order number:", [r for r, p in PARTS.items() if not p[2] and r != "JP1"])


if __name__ == "__main__":
    main()
