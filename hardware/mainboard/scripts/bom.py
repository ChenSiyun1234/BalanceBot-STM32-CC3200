"""Write BOM.csv for one board from the contract, plus the loose hardware. Plain Python 3."""
import csv
import re
from pathlib import Path

from contract import PARTS

# Bought by the strip or in pieces: ref -> how many of that LCSC part
PIECES = {"U1": 2}
# J7 bridges 15 mm, so it needs long tails; the stock 8.5 mm socket only reaches 11 mm.
LOOSE = [
    ("J7", "1x8 stacking socket, 8.5 mm body, 11 mm tails", "", 2, "Taobao; cut the tails after soldering"),
    ("", "M3x15 female-female standoff", "C551335", 4, "driver to main board"),
    ("", "M3x10 male-female standoff", "", 4, "lifts the upper deck by 10 mm"),
    ("", "M3 washer, 7 mm", "", 4, "over the 4.3 mm holes"),
    ("JP2", "2.54 mm jumper cap", "C100114", 1, ""),
    ("J10 J12", "XH 6-pin cable, both ends, about 100 mm", "", 2, "check the pin order with a meter before use"),
]


def main():
    rows = {}
    for ref, (value, footprint, code, _) in PARTS.items():
        if ref not in ("J7", "JP1"):
            rows.setdefault((code, value if code in ("", None) else code), []).append((ref, value, footprint.split(":")[1]))
    key = lambda r: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", r)]
    out = Path(__file__).resolve().parents[1] / "BOM.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["Refs", "Value", "Package", "LCSC", "Qty", "Note"])
        for (code, _), parts in sorted(rows.items(), key=lambda kv: key(sorted((p[0] for p in kv[1]), key=key)[0])):
            refs = sorted((p[0] for p in parts), key=key)
            values = " / ".join(dict.fromkeys(p[1] for p in parts))
            w.writerow([" ".join(refs), values, parts[0][2], code, sum(PIECES.get(r, 1) for r in refs), ""])
        for refs, value, code, n, note in LOOSE:
            w.writerow([refs, value, "", code, n, note])
    missing = [r for r, p in PARTS.items() if not p[2] and r != "JP1"]
    print(out.name, len(rows), "lines + hardware, no LCSC number:", missing)


if __name__ == "__main__":
    main()
