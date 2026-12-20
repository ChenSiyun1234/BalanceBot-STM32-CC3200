"""Measure a drive command from arrival through the end of the stop."""
import argparse
import json
from pathlib import Path

import numpy as np

from .logs import FIELDS, read
from .sim import DEFAULT, DRIVE, DT, OUT, TRACE, run


def speeds(rows, radius=DEFAULT["radius"]):
    """Return axle and firmware wheel speeds in mm/s, with their original signs.

    omega is absolute wheel rate, so rolling without slip gives dx/dt = radius*omega.
    The encoders measure rotation relative to the pitching body with opposite sign.
    """
    return 1000*radius*rows["omega"], 500*(rows["left"] + rows["right"])


def capture(path, params=None):
    """Reconstruct a TRACE at 200 Hz, assuming equal wheels rolling without slip.

    A counts backwards and B forwards relative to the body in plant coordinates.
    Their mean signed increment measures d(phi - theta). Add the pitch increment
    from the logged gyro (opposite sign, held between updates). Assume 2496 counts
    per turn, calibrated biases and a fixed rolling radius. The axle travels
    radius * phi from the first sample, with forward along negative x. Use a
    centered difference for speed since counts cover the preceding interval.
    """
    data = read(path)
    if len(data) < 2 or np.any(np.diff(data["seq"]) % 65536 != 1):
        raise ValueError("Need contiguous control steps in the capture")
    p = DEFAULT | (params or {})
    rows = np.zeros(len(data), dtype=TRACE)
    for key in FIELDS:
        rows[key] = data[key]
    rows["theta"] = np.deg2rad(p["tilt_bias"] - data["tilt"]*0.01)
    rows["rate"] = np.deg2rad(p["gyro_bias"] - data["gyro"]*0.061)
    relative = (data["enc_b"] - data["enc_a"])*np.pi/2496
    rows["phi"][1:] = np.cumsum((relative + rows["rate"]*DT)[1:])
    rows["omega"] = np.gradient(rows["phi"], DT)
    scale = 3.1416*0.066/2496/DT
    rows["left"] = data["enc_a"]*scale
    rows["right"] = -data["enc_b"]*scale
    return rows


def replay(rows, params, gains=None):
    """Apply the logged targets on their original interrupts, without a second task delay."""
    changes = (np.diff(rows["vx"]) != 0) | (np.diff(rows["vw"]) != 0)
    schedule = [(i*DT, rows["vx"][i], rows["vw"][i]) for i in np.r_[0, np.flatnonzero(changes)+1]]
    return run("drive", params, steps=len(rows), first_fresh=int(rows["flags"][0] & 1),
               schedule=schedule, command_period=1, gains=gains)


def rollback(x):
    """Depth and duration of the first excursion behind zero, excluding idle time."""
    forward = np.flatnonzero(x > 0)
    trough = np.argmin(x[:forward[0]+1] if forward.size else x)
    if x[trough] >= 0:
        return 0., 0.
    first = np.flatnonzero(x < 0)[0]
    return -x[trough], (trough-first+1)*DT


def metrics(rows, vx=DRIVE[0][1], start=DRIVE[0][0], stop=DRIVE[1][0], radius=DEFAULT["radius"]):
    """Score one drive step. Times start at the supplied command boundaries.

    Use arrival times to include the task wait or logged transitions to exclude it.

    Positive vx requests negative axle travel in this model. Error is target minus
    mean speed along the command. Rollback ends at the deepest point before first
    passing the starting position. Hold is when the speed last enters the band of
    20 % around the target and stays in it until the stop. Stop distance sums
    travel in both directions.
    Pass stop=None for a direct reversal or truncated drive.
    None means unreached or an incomplete window after a fall or disarm.
    """
    t = np.arange(len(rows))*DT
    a = np.searchsorted(t, start)
    b = len(rows) if stop is None else np.searchsorted(t, stop)
    if not 0 < a < b or (stop is not None and b == len(rows)) or not 0 < abs(vx) <= 700:
        raise ValueError("Need a baseline, a nonzero step within +/-700 mm/s and valid boundaries")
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
    if stop is not None and not failed.size:
        outside = np.flatnonzero(abs(speed[b:]) >= target/10)
        first = b + outside[-1]+1 if outside.size else b
        if first < len(rows):
            settle = t[first] - stop
        distance = abs(np.diff(x[b:])).sum()
    return dict(result, back_mm=back, back_s=back_time, overshoot_pct=overshoot, hold_s=hold,
                error_mm_s=error, tilt_deg=tilt, stop_s=settle, stop_mm=distance,
                fell=bool(fallen.any()), disarmed=bool(off.any()))


def responses(rows, radius=DEFAULT["radius"]):
    """Score each nonzero vx change through its own stop, ignoring earlier disarms."""
    vx = rows["vx"]
    changes = np.r_[np.flatnonzero(np.diff(vx))+1, len(rows)]
    for i, a in enumerate(changes[:-1]):
        if not vx[a]:
            continue
        b = changes[i+1]
        stopped = b < len(rows) and vx[b] == 0
        end = changes[i+2] if stopped else b
        stop = (b-a+1)*DT if stopped else None
        yield a, metrics(rows[a-1:end], int(vx[a]), DT, stop, radius)


def plot(rows, radius, *, captured=False, simulation=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = np.arange(len(rows))*DT
    fig, axes = plt.subplots(3, 1, sharex=True, figsize=(10, 7), layout="constrained")
    ax, tilt, pwm = axes
    ax.step(t, rows["vx"], where="post", label="Applied vx", color="black")
    if not captured:
        ax.plot(t, speeds(rows, radius)[1], label="Firmware wheels", lw=0.7, alpha=0.6)
    traces = [(rows, "Capture" if captured else "Simulation")]
    if simulation is not None:
        traces.append((simulation, "Simulation"))
    for trace, label in traces:
        line, = ax.plot(t, -speeds(trace, radius)[0], label=label + " axle (F positive)")
        tilt.plot(t, np.degrees(trace["theta"]), color=line.get_color())
        pwm.step(t, (trace["pwm_l"] + trace["pwm_r"])/2, where="post", color=line.get_color())
    ax.set(ylabel="Speed (mm/s)", title="Drive and stop")
    ax.legend(ncol=3)
    tilt.set_ylabel("Body tilt (deg)")
    pwm.set(ylabel="Mean PWM", xlabel="Time from first sample (s)")
    for panel in axes:
        panel.grid(alpha=0.22)
    fig.savefig(OUT / "response.png", dpi=150)
    plt.close(fig)


def table(title, result, comparison=None):
    def show(value):
        if value is None:
            return "n/a"
        return str(value) if isinstance(value, bool) else f"{value:.3f}"

    print(title)
    if comparison is not None:
        print(f"{'Metric':16} {'Capture':>12} {'Simulation':>12}")
    for name, value in result.items():
        other = f" {show(comparison[name]):>12}" if comparison is not None else ""
        print(f"{name:16} {show(value):>12}{other}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--params", type=Path)
    parser.add_argument("--vx", type=int, default=DRIVE[0][1])
    parser.add_argument("--gain", action="extend", nargs="+", default=[], metavar="name=value")
    args = parser.parse_args()
    params = json.loads(args.params.read_text(encoding="utf-8")) if args.params else {}
    radius = params.get("radius", DEFAULT["radius"])
    try:
        gains = {name: int(value) for name, value in (s.split("=") for s in args.gain)}
        if args.capture:
            rows = capture(args.capture, params)
            simulation = replay(rows, params, gains) if args.params else None
            comparisons = dict(responses(simulation, radius)) if simulation is not None else {}
            results = list(responses(rows, radius))
            if not results:
                parser.error("No nonzero vx step found. Keep a sample before the command.")
            for i, result in results:
                table(f"Capture step {i} ({i*DT:.3f} s), vx = {rows['vx'][i]} mm/s",
                      result, comparisons.get(i))
            plot(rows, radius, captured=True, simulation=simulation)
        else:
            rows = run("drive", params, schedule=[(DRIVE[0][0], args.vx, 0), DRIVE[1]], gains=gains)
            table(f"Simulation, vx = {args.vx} mm/s", metrics(rows, args.vx, radius=radius))
            plot(rows, radius)
    except ValueError as exc:
        parser.error(str(exc))
