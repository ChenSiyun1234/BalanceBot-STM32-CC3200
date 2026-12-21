"""I compare drive commands on models with similar push recovery."""
import argparse
from functools import cache
import json
import runpy

import numpy as np

from .response import metrics
from .sim import DEFAULT, DRIVE, DT, OUT, ROOT, SPEC, run

REPORT = runpy.run_path(str(ROOT.parent / "tools/push_report.py"))
METRICS = ("t90_s", "overshoot_pct", "tilt_deg", "stop_mm", "hold_s")


def draw(n, seed):
    rng = np.random.default_rng(seed)
    spread = np.log(1.5)
    varied = "mass wheels height inertia spin resistance k viscous coulomb breakaway".split()
    for _ in range(n):
        p = dict(gyro_noise=0.3, tilt_noise=0.02, encoder_noise=0.35)
        for name in varied:
            value = DEFAULT[name]*np.exp(rng.uniform(-spread, spread))
            p[name] = float(np.clip(value, *SPEC[name]["bounds"]))
        p["breakaway"] = max(p["breakaway"], p["coulomb"])
        p.update(efficiency=rng.uniform(0.6, 0.95), battery=rng.uniform(7, 8.4),
                 drop=rng.uniform(0, 0.6), latency=rng.uniform(0, 0.008), rotor=rng.uniform(0, 6e-4))
        yield p


@cache
def cart_pushes():
    rows = np.genfromtxt(ROOT.parent / "measurements/2026-12-17/push_run2_plot.csv",
                         names=True, delimiter=",")
    t, tilt = rows["t_host"], rows["ch1"]/100
    events = REPORT["find_pushes"](t, tilt, 2, 1)
    start, end = REPORT["WINDOW"]
    peaks, times = [], []
    for i, (time, rest) in enumerate(events):
        stop = time + end
        if i+1 < len(events):
            stop = min(stop, events[i+1][0]-0.2)
        mask = (t >= time+start) & (t <= stop)
        rel, dev = t[mask]-time, tilt[mask]-rest
        peaks.append(abs(dev[rel >= 0]).max())
        times.append(REPORT["settling_time"](rel, dev))
    return np.median(peaks), *np.nanpercentile(times, [10, 90])


def _push(params, force):
    rows = run("push", dict(params, force=force))
    if np.any(abs(rows["theta"]) > np.pi/4) or np.any((rows["flags"][round(1/DT):] & 2) == 0):
        return None
    onset = round(params.get("onset", DEFAULT["onset"])/DT)
    tilt = rows["tilt"]*0.01
    before = tilt[onset-round(1/DT):onset]
    if np.ptp(before) > 2:
        return None
    return tilt[onset:] - before[-round(0.5/DT):].mean()


def accept(params):
    dev = _push(params, 1)
    if dev is None:
        return None
    target, low, high = cart_pushes()
    peak = abs(dev).max()
    if peak == 0 or target/peak > SPEC["force"]["bounds"][1]:
        return None
    force = float(target/peak)
    dev = _push(params, force)
    if dev is None or not 7 <= abs(dev).max() <= 12:
        return None
    crossing = np.flatnonzero(abs(dev) > 2)[0]
    rel = (np.arange(len(dev)) - crossing)*DT
    settle = REPORT["settling_time"](rel, dev)
    return force if low <= settle <= high else None


def plants(n=250, seed=7):
    if n < 1:
        raise ValueError("Need at least one plant")
    path = OUT / f"plants-{n}-{seed}.json"
    if path.exists():
        return json.loads(path.read_text())
    accepted = []
    for p in draw(40*n, seed):
        force = accept(p)
        if force is not None:
            accepted.append(dict(p, force=force))
            if len(accepted) == n:
                path.write_text(json.dumps(accepted, indent=2))
                return accepted
    raise RuntimeError(f"I accepted only {len(accepted)} of {40*n} draws")


def kv(params):
    p = DEFAULT | params
    nk = p["gear"]*p["k"]
    slope = nk + p["resistance"]*p["viscous"]/(p["efficiency"]*nk)
    return 3600*slope/(p["radius"]*(p["battery"] - p["drop"]))


def score(plants, gains, vx=250):
    schedule = [(DRIVE[0][0], vx, 0), DRIVE[1]]
    results = []
    for p in plants:
        settings = gains(p) if callable(gains) else gains
        rows = run("drive", p, gains=settings, schedule=schedule)
        results.append(metrics(rows, vx, radius=p.get("radius", DEFAULT["radius"])))
    return results


def _values(results, key):
    return [r[key] for r in results if r[key] is not None]


def summary(results):
    stats = {"failed": sum(r["fell"] or r["disarmed"] for r in results)/len(results),
             "held": len(_values(results, "hold_s"))/len(results)}
    for key in METRICS:
        values = _values(results, key)
        stats[key] = np.percentile(values, [50, 90]).tolist() if values else [None, None]
    return stats


def plot(designs):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    for ax, key, label in zip(axes, ("overshoot_pct", "hold_s"), ("Overshoot (%)", "Hold time (s)")):
        for name, results in designs.items():
            values = sorted(_values(results, key))
            ax.plot(100*np.arange(1, len(values)+1)/len(results), values, label=name)
        ax.set(xlabel="Share of all plants (%)", ylabel=label, xlim=(0, 100))
        ax.grid(alpha=0.22)
    axes[0].legend()
    fig.savefig(OUT / "ensemble.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plants", type=int, default=250)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--vx", type=int, default=250)
    args = parser.parse_args()
    sample = plants(args.plants, args.seed)
    gains = {"shipped": {}, "shaped": {"ax_cmd_shape": 1},
             "shaped+vKp-kv": lambda p: {"ax_cmd_shape": 1, "ax_ff_vel": round(2300-kv(p))}}
    designs = {}
    report = {}
    print(f"{'median/p90':14} failed   held", *(f"{k:>15}" for k in METRICS))
    for name, settings in gains.items():
        designs[name] = score(sample, settings, args.vx)
        stats = summary(designs[name])
        report[name] = stats
        pairs = ["n/a" if a is None else f"{a:.2f}/{b:.2f}" for a, b in (stats[k] for k in METRICS)]
        print(f"{name:14} {stats['failed']:6.1%} {stats['held']:6.1%}", *(f"{p:>15}" for p in pairs))
    data = dict(vars(args), summary=report, results=designs)
    (OUT / "ensemble.json").write_text(json.dumps(data, indent=2, allow_nan=False))
    plot(designs)


if __name__ == "__main__":
    main()
