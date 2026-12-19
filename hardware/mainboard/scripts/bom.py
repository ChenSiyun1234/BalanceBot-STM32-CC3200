"""Write BOM.csv from the contract, plus the module and the loose hardware. Plain Python 3.

Qty is for one board. Buy adds spares for hand soldering. Every LCSC number was in stock on szlcsc.com on 2026-12-18.
"""
import csv
import re
from pathlib import Path

from contract import PARTS

LCSC, TAOBAO = "szlcsc.com", "Taobao"
PIECES = {"U1": 2}        # two strips of that part
BUY = {"C2060769": 3, "C12084": 2, "C14486": 5, "C2904229": 5, "C970684": 2, "C83852": 3, "C2297": 5}
NOT_BOUGHT_BY_REF = ("J7", "J18", "JP1")   # J7 and J18 are in LOOSE, JP1 is copper
LOOSE = [
    ("J7", "1x8 stacking socket, 8.5 mm body, 11 mm tails", "", 2, 3, TAOBAO, "leave the tails on, they are the probe pins"),
    ("J18", "1x5 stacking socket, 8.5 mm body, 11 mm tails", "", 2, 3, TAOBAO, "cut the tails to 2 mm after soldering"),
    ("", "M3x15 female-female standoff", "C551335", 4, 5, LCSC, "driver to main board"),
    ("", "M3x16 screw with spring washer", "", 4, 6, TAOBAO, "from below: lower deck, driver, standoff"),
    ("", "M3x6 screw", "", 4, 6, TAOBAO, "from above"),
    ("JP2", "2.54 mm jumper cap", "C100114", 1, 5, LCSC, ""),
    ("J10 J12", "XH 6-pin cable, 200 mm, same-side plugs", "C55554395", 2, 2, LCSC, "use one kind only, choose with a meter"),
    ("J10 J12", "XH 6-pin cable, 200 mm, opposite-side plugs", "C55554542", 2, 2, LCSC, "use one kind only, choose with a meter"),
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
            plug = any(word in parts[0][2] for word in ("Pin", "Socket", "JST"))
            buy = BUY.get(code, n + 1 if plug else max(10, 2 * n))
            w.writerow([" ".join(refs), " / ".join(dict.fromkeys(p[1] for p in parts)), parts[0][2], code, n, buy,
                        LCSC, "8800 in stock; none at DigiKey or Mouser" if code == "C2060769" else ""])
        w.writerows(LOOSE_ROW for LOOSE_ROW in ((r, v, "", c, n, b, s, t) for r, v, c, n, b, s, t in LOOSE))
    print(out.name, len(rows), "parts +", len(LOOSE), "others; no order number:", [r for r, p in PARTS.items() if not p[2] and r != "JP1"])


if __name__ == "__main__":
    main()
