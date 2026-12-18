"""Serial capture format and sequence checks."""
import json

import numpy as np

from .sim import DT, ROOT, OUT, TRACE, run

FIELDS = TRACE.names[:8]
HEADER = "t_host," + ",".join(FIELDS)


def synthetic():
    truth = json.loads((ROOT / "params/synthetic.json").read_text())
    files = []
    for name in ("motor", "prbs"):
        rows = run(name, truth, seed=42)
        data = np.column_stack([np.arange(len(rows))*DT] + [rows[f] for f in FIELDS])
        path = OUT / f"synthetic_{name}_sysid.csv"
        np.savetxt(path, data, delimiter=",", header=HEADER, comments="", fmt=["%.6f"] + ["%d"]*8)
        files.append(path)
    return files, truth


def read(path):
    rows = np.atleast_1d(np.genfromtxt(path, delimiter=",", names=True))
    if rows.dtype.names != tuple(HEADER.split(",")) or not len(rows):
        raise ValueError(f"{path}: expected {HEADER}")
    for key in FIELDS:
        lo, hi = (-3600, 3600) if key.startswith("pwm") else (
            (0, 65535) if key in ("flags", "seq") else (-32768, 32767))
        x = rows[key]
        if not np.all((x >= lo) & (x <= hi) & (x == np.floor(x))):
            raise ValueError(f"{path}: invalid {key}")
    return rows


def active(path, motor):
    rows = read(path)
    flags = rows["flags"].astype(int)
    indices = np.flatnonzero((flags & 12) == (12 if motor else 4))
    expected = 6101 if motor else 12000
    if len(indices) != expected or np.any(np.diff(indices) != 1):
        raise ValueError(f"{path}: need a complete contiguous {expected}-step excitation")
    data = rows[indices]
    if np.any(np.diff(data["seq"]) % 65536 != 1):
        raise ValueError(f"{path}: dropped steps in excitation")
    if not motor and np.any(np.diff(flags[indices] & 1) == 0):
        raise ValueError(f"{path}: PRBS replay requires alternating fresh samples")
    return data


def signals(rows):
    """Firmware coordinates in deg, deg/s and m/s."""
    speed = (rows["enc_a"] - rows["enc_b"])*0.5 * (3.1416*0.066/2496/DT)
    return np.stack([rows["tilt"]*0.01, rows["gyro"]*0.061, speed])
