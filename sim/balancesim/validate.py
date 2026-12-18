"""Compare measured pushes or a complete PRBS capture with simulation."""
import argparse
import json
from pathlib import Path
import runpy

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .fit import SPLIT, replay, nrmse
from .logs import active, signals
from .sim import DEFAULT, DT, OUT, ROOT, run


def finish(fig, axes, path):
    for ax in axes:
        ax.grid(alpha=0.22)
    axes[0].legend(loc="upper right")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(path.name)


def push(params):
    repo = ROOT.parent
    report = runpy.run_path(str(repo / "tools/push_report.py"))
    rows = np.genfromtxt(repo / "measurements/2026-12-17/push_run2_plot.csv",
                         names=True, delimiter=",")
    t, tilt = rows["t_host"], rows["ch1"]/100
    vel = (rows["ch3"] + rows["ch4"])/2
    events = report["find_pushes"](t, tilt, 2, 1)
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(9, 6), layout="constrained")
    start, end = report["WINDOW"]

    def draw(rel, dev, speed, label, color, alpha):
        after = rel >= 0
        direction = np.sign(dev[after][0])
        shown = (rel >= start) & (rel <= report["PLOT_END"])
        for ax, y in zip(axes, (dev, speed)):
            ax.plot(rel[shown], direction*y[shown], color=color, alpha=alpha, label=label)
        return abs(dev[after]).max(), report["settling_time"](rel, dev)

    stats = []
    for i, (time, rest) in enumerate(events):
        stop = min(time+end, events[i+1][0]-0.2) if i+1 < len(events) else time+end
        mask = (t >= time+start) & (t <= stop)
        stats.append(draw(t[mask]-time, tilt[mask]-rest, vel[mask],
                          "Cart, individual pushes" if not i else None, "#23569e", 0.32))
    peaks, settles = np.array(stats).T
    print(f"cart n={len(events)} peak deg min/median/max {peaks.min():.2f} "
          f"{np.median(peaks):.2f} {peaks.max():.2f}, settle s median/max "
          f"{np.nanmedian(settles):.2f} {np.nanmax(settles):.2f}")
    sim = run("push", params)
    y, _, v = signals(sim)
    t = np.arange(len(y))*DT
    rest = y[t < params.get("onset", DEFAULT["onset"])].mean()
    rel = t - t[np.flatnonzero(abs(y-rest) > 2)[0]]
    mask = (rel >= start) & (rel <= end)
    peak, settle = draw(rel[mask], y[mask]-rest, v[mask]*1000,
                        "Simulated pulse", "#c14816", 1)
    print(f"simulation peak deg {peak:.2f}, settle s {settle:.2f}")
    axes[0].set(title="Push recovery, aligned by initial lean direction",
                ylabel="Tilt from rest (deg)")
    axes[1].set(xlabel="Time from first 2 deg crossing (s)", ylabel="Wheel speed (mm/s)")
    finish(fig, axes, OUT / "push.png")


def prbs(path, params):
    data = active(path, False)
    obs, pred = signals(data), replay(data, params)
    fig, axes = plt.subplots(3, 1, sharex=True, figsize=(11, 7), layout="constrained")
    t = np.arange(len(data))*DT
    for ax, y, z, name in zip(axes, obs, pred, ("Tilt (deg)", "Gyro (deg/s)", "Wheel speed (m/s)")):
        ax.plot(t, y, label="CSV", lw=1.4, color="#23569e")
        ax.plot(t, z, label="Simulation", lw=0.7, color="#c14816")
        ax.axvspan(t[SPLIT], t[-1], color="grey", alpha=0.12)
        ax.set_ylabel(name)
        print(f"{name} held NRMSE {nrmse(z[SPLIT:], y[SPLIT:]):.4f}")
    axes[0].set_title(f"{path.name} - shaded interval held out")
    axes[-1].set_xlabel("Time from first PRBS chip (s)")
    finish(fig, axes, OUT / "prbs.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prbs", type=Path)
    parser.add_argument("--params", type=Path)
    args = parser.parse_args()
    params = json.loads(args.params.read_text()) if args.params else {}
    if args.prbs:
        prbs(args.prbs, params)
    else:
        push(params)
