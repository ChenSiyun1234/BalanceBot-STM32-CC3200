"""I compare balance laws on the same push-selected plants."""
import argparse
import json
from math import sqrt

import numpy as np

from . import ensemble
from .lqr import design
from .response import metrics
from .sim import DEFAULT, DRIVE, DT, OUT, SPEC, run


def designs(p, nominal):
    kd = 0.1*nominal["ax_balance_kd"]
    return {
        "shipped": dict(gains={"ax_cmd_shape": 1}),
        "lqr nominal": dict(gains=nominal),
        "lqr per plant": dict(gains=dict(design(p), ax_cmd_shape=1)),
        "super-twisting": dict(gains=nominal, law=(1, kd, kd*sqrt(100), 0)),
        "super-twisting, integral": dict(gains=nominal, law=(1, kd, kd*sqrt(30), 3000)),
        "lqr + super-twisting": dict(gains=nominal, law=(2, kd, 0.3*kd*sqrt(10), 0)),
    }


def failed(rows):
    return bool(np.any(abs(rows["theta"]) > np.pi/4) or
                np.any((rows["flags"][round(1/DT):] & 2) == 0))


def push(p, **settings):
    rows = run("push", p, **settings)
    onset = round(p.get("onset", DEFAULT["onset"])/DT)
    phi = rows["phi"][onset:]
    travel = abs(phi - phi[0]).max()*p.get("radius", DEFAULT["radius"])
    if failed(rows):
        return dict(failed=True, peak_deg=None, settle_s=None, travel_m=travel)
    tilt = rows["tilt"]*0.01
    dev = tilt[onset:] - tilt[onset-round(0.5/DT):onset].mean()
    crossing = np.flatnonzero(abs(dev) > 2)
    settle = 0.
    if crossing.size:
        rel = (np.arange(len(dev)) - crossing[0])*DT
        settle = ensemble.REPORT["settling_time"](rel, dev)
    return dict(failed=False, peak_deg=abs(dev).max(), settle_s=settle if np.isfinite(settle) else None,
                travel_m=travel)


def rest(p, **settings):
    rows = run("rest", p, **settings)
    if failed(rows):
        return dict(failed=True, span_deg=None, change_rms=None, pwm_rms=None)
    rows = rows[round(2/DT):]
    pwm = (rows["pwm_l"] + rows["pwm_r"])/2
    return dict(failed=False, span_deg=np.ptp(rows["tilt"]*0.01),
                change_rms=np.sqrt(np.mean(np.diff(pwm)**2)), pwm_rms=np.sqrt(np.mean(pwm**2)))


def drive(p, vx, **settings):
    schedule = [(DRIVE[0][0], vx, 0), DRIVE[1]]
    rows = run("drive", p, schedule=schedule, **settings)
    result = metrics(rows, vx, radius=p.get("radius", DEFAULT["radius"]))
    return dict(failed=failed(rows), held=result["hold_s"] is not None,
                hold_s=result["hold_s"], overshoot_pct=result["overshoot_pct"],
                stop_mm=result["stop_mm"], tilt_deg=result["tilt_deg"])


def scenarios(p, settings):
    force = SPEC["force"]["bounds"]
    late = np.clip(p["latency"] + 0.010, *SPEC["latency"]["bounds"])
    noisy = dict(p, gyro_noise=1., tilt_noise=0.1, encoder_noise=1.)
    return {
        "push": push(p, **settings),
        "hard push": push(dict(p, force=np.clip(2.5*p["force"], *force)), **settings),
        "bump": push(dict(p, force=np.clip(4*p["force"], *force), lever=0), **settings),
        "late": push(dict(p, latency=late), **settings),
        "low battery": push(dict(p, battery=6.4), **settings),
        "rest": rest(p, **settings),
        "noisy rest": rest(noisy, **settings),
        "drive 250": drive(p, 250, **settings),
        "drive 700": drive(p, 700, **settings),
    }


def summary(results):
    report = {}
    for scenario, scores in results[0].items():
        stats = {}
        for key in scores:
            if key == "peak_deg" and scenario in ("late", "low battery"):
                continue
            if key == "settle_s" and scenario == "hard push":
                continue
            values = [r[scenario][key] for r in results if r[scenario][key] is not None]
            if key in ("failed", "held"):
                stats[key] = sum(values)/len(results)
            else:
                stats[key] = np.median(values) if values else None
            if key == "settle_s" and scenario in ("push", "late"):
                stats["p90_s"] = np.percentile(values, 90) if values else None
        report[scenario] = stats
    return report


def tables(report):
    for scenario, stats in next(iter(report.values())).items():
        print(f"\n{scenario:25}", *(f"{k:>10}" for k in stats))
        for name, result in report.items():
            cells = []
            for key, value in result[scenario].items():
                fmt = ".1%" if key in ("failed", "held") else ".2f"
                cell = "n/a" if value is None else format(value, fmt)
                cells.append(cell.rjust(max(10, len(key))))
            print(f"{name:25}", *cells)


def plot(report):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    panels = [("push", "settle_s", "Push settling (s)"),
              ("hard push", "failed", "Hard push failures (%)"),
              ("low battery", "failed", "6.4 V failures (%)"),
              ("rest", "change_rms", "Rest PWM change (RMS)"),
              ("drive 250", "hold_s", "Hold at 250 mm/s (s)"),
              ("drive 700", "hold_s", "Hold at 700 mm/s (s)")]
    fig, axes = plt.subplots(3, 2, figsize=(11, 7), sharey=True, layout="constrained")
    for ax, (scenario, key, title) in zip(axes.flat, panels):
        values = [r[scenario][key] for r in report.values()]
        scale = 100 if key == "failed" else 1
        widths = [scale*(v or 0) for v in values]
        bars = ax.barh(list(report), widths, color="#286982")
        labels = ["n/a" if v is None else f"{scale*v:.2f}" for v in values]
        ax.bar_label(bars, labels, padding=4)
        ax.set_title(title)
        ax.set_xlim(0, max(widths)*1.2 or 1)
    axes[0, 0].invert_yaxis()
    fig.savefig(OUT / "compare.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plants", type=int, default=250)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    sample = ensemble.plants(args.plants, args.seed)
    nominal = dict(design(), ax_cmd_shape=1)
    results = {}
    for p in sample:
        for name, settings in designs(p, nominal).items():
            results.setdefault(name, []).append(scenarios(p, settings))
    report = {name: summary(runs) for name, runs in results.items()}
    tables(report)
    data = dict(vars(args), summary=report, results=results)
    (OUT / "compare.json").write_text(json.dumps(data, indent=2, allow_nan=False))
    plot(report)


if __name__ == "__main__":
    main()
