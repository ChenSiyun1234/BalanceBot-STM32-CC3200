"""Measure a drive command from arrival through the end of the stop."""
import argparse
import json
from pathlib import Path

import numpy as np

from .sim import DEFAULT, DRIVE, DT, OUT, run


def speeds(rows, radius=DEFAULT["radius"]):
    """Return axle and firmware wheel speeds in mm/s, with their original signs.

    omega is absolute wheel rate, so rolling without slip gives dx/dt = radius*omega.
    The encoders measure rotation relative to the pitching body with opposite sign.
    """
    return 1000*radius*rows["omega"], 500*(rows["left"] + rows["right"])


def rollback(x):
    """Depth and duration of the first excursion behind zero, excluding idle time."""
    forward = np.flatnonzero(x > 0)
    trough = np.argmin(x[:forward[0]+1] if forward.size else x)
    if x[trough] >= 0:
        return 0., 0.
    first = np.flatnonzero(x < 0)[0]
    return -x[trough], (trough-first+1)*DT


def metrics(rows, vx=DRIVE[0][1], start=DRIVE[0][0], stop=DRIVE[1][0], radius=DEFAULT["radius"]):
    """Score one rest-to-vx-to-rest step. Rise and stop times include the task wait.

    Positive vx requests negative axle travel in this model. Error is target minus
    mean speed along the command. Rollback ends at the deepest point before first
    passing the starting position. Hold is when the speed last enters the band of
    20 % around the target and stays in it until the stop. Stop distance sums
    travel in both directions.
    None means unreached or an incomplete window after a fall or disarm.
    """
    t = np.arange(len(rows))*DT
    a, b = np.searchsorted(t, [start, stop])
    if not 0 < a < b < len(rows) or not 0 < abs(vx) <= 700:
        raise ValueError("Need a baseline, a nonzero step within +/-700 mm/s and a stop")
    fallen = abs(rows["theta"]) > np.pi/4
    off = (rows["flags"] & 2) == 0
    failed = np.flatnonzero(fallen | off)
    end = failed[0] if failed.size else len(rows)
    target = abs(vx)
    direction = -np.sign(vx)
    speed, _ = speeds(rows, radius)
    v = direction*speed[a:min(b, end)]
    x = direction*1000*radius*(rows["phi"] - rows["phi"][a])
    result = {}
    for percent in (10, 63, 90):
        hit = np.flatnonzero(v >= target*percent/100)
        result[f"t{percent}_s"] = t[a+hit[0]] - start if hit.size else None

    back = back_time = overshoot = error = tilt = hold = settle = distance = None
    if end >= b:
        back, back_time = rollback(x[a:b])
        overshoot = 100*max(0, v.max()-target)/target
        error = target - v[-round(1/DT):].mean()
        wide = np.flatnonzero(abs(v - target) > target/5)
        if not wide.size:
            hold = 0.
        elif wide[-1]+1 < len(v):
            hold = t[a+wide[-1]+1] - start
        tilt = np.degrees(abs(rows["theta"][a:b] - rows["theta"][a-1]).max())
    if not failed.size:
        outside = np.flatnonzero(abs(speed[b:]) >= target/10)
        first = b + outside[-1]+1 if outside.size else b
        if first < len(rows):
            settle = t[first] - stop
        distance = abs(np.diff(x[b:])).sum()
    return dict(result, back_mm=back, back_s=back_time, overshoot_pct=overshoot, hold_s=hold,
                error_mm_s=error, tilt_deg=tilt, stop_s=settle, stop_mm=distance,
                fell=bool(fallen.any()), disarmed=bool(off.any()))


def plot(rows, radius):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = np.arange(len(rows))*DT
    axle, wheel = speeds(rows, radius)
    fig, axes = plt.subplots(3, 1, sharex=True, figsize=(10, 7), layout="constrained")
    ax, tilt, pwm = axes
    ax.step(t, rows["vx"], where="post", label="Applied vx", color="black")
    ax.plot(t, wheel, label="Firmware wheels", lw=0.7, alpha=0.6)
    ax.plot(t, -axle, label="Axle (F positive)")
    ax.set(ylabel="Speed (mm/s)", title="Simulated drive and stop")
    ax.legend(ncol=3)
    tilt.plot(t, np.degrees(rows["theta"]))
    tilt.set_ylabel("Body tilt (deg)")
    pwm.step(t, (rows["pwm_l"] + rows["pwm_r"])/2, where="post")
    pwm.set(ylabel="Mean PWM", xlabel="Time from reset (s)")
    for panel in axes:
        panel.grid(alpha=0.22)
    fig.savefig(OUT / "response.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--params", type=Path)
    parser.add_argument("--vx", type=int, default=DRIVE[0][1])
    parser.add_argument("--gain", action="extend", nargs="+", default=[], metavar="name=value")
    args = parser.parse_args()
    params = json.loads(args.params.read_text(encoding="utf-8")) if args.params else {}
    radius = params.get("radius", DEFAULT["radius"])
    try:
        gains = {name: int(value) for name, value in (s.split("=") for s in args.gain)}
        rows = run("drive", params, schedule=[(DRIVE[0][0], args.vx, 0), DRIVE[1]], gains=gains)
        result = metrics(rows, args.vx, radius=radius)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Simulation, vx = {args.vx} mm/s")
    for name, value in result.items():
        if value is None:
            shown = "invalid" if result["fell"] or result["disarmed"] else "not reached"
        else:
            shown = str(value) if isinstance(value, bool) else f"{value:.3f}"
        print(f"{name:16} {shown:>12}")
    plot(rows, radius)
