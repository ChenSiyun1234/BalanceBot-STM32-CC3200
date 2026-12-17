"""Find pushes in a timing_capture.py telemetry CSV and report how the cart recovered from each one.

Usage: python tools/push_report.py push_run2_plot.csv --out-prefix push_run2

A push starts where the tilt leaves a band of +/-THRESHOLD around its resting angle, after at least QUIET
seconds of the cart standing still. The resting angle is the mean tilt over that quiet second, because the cart
rests at its own balance point rather than exactly at 0.

Settling time runs from the moment the tilt leaves the band until the tilt stays within a 2 deg wide band for
0.5 s, i.e. the cart has stopped swinging. The cart usually comes to rest at a slightly different lean than
before, because the speed loop's integral is pulling it back toward where it started, so the end point is
not required to match the old resting angle.
"""

import argparse
import csv
from pathlib import Path

import numpy as np

WINDOW = (-0.5, 4.0)  # seconds around each push used for the metrics
PLOT_END = 2.0        # the plot stops here; later pushes that did not follow a quiet second can show up after it
SETTLE_BAND_DEG = 2.0
SETTLE_HOLD_S = 0.5


def settling_time(rel, dev):
    """First time after the push when the tilt stays inside a SETTLE_BAND_DEG-wide band for SETTLE_HOLD_S."""
    for i in np.flatnonzero(rel > 0):
        end = np.searchsorted(rel, rel[i] + SETTLE_HOLD_S)
        if end >= len(rel):
            break
        window = dev[i:end + 1]
        if window.max() - window.min() <= SETTLE_BAND_DEG:
            return float(rel[i])
    return float("nan")


def find_pushes(t, tilt, threshold, quiet):
    pushes, last = [], -np.inf
    for i in range(1, len(t)):
        if t[i] - last < 2.0:
            continue
        before = (t >= t[i] - quiet) & (t < t[i])
        if before.sum() < 5:
            continue
        rest = float(tilt[before].mean())
        if np.all(np.abs(tilt[before] - rest) <= threshold / 2) and abs(tilt[i] - rest) > threshold:
            pushes.append((float(t[i]), rest))
            last = t[i]
    return pushes


def report(csv_path, out_prefix, threshold=2.0, quiet=1.0):
    with Path(csv_path).open(newline="", encoding="utf-8") as source:
        rows = [(float(r["t_host"]), float(r["ch1"]) / 100, float(r["ch3"]), float(r["ch4"]))
                for r in csv.DictReader(source)]
    t, tilt, left, right = (np.array(column) for column in zip(*rows))
    pushes = find_pushes(t, tilt, threshold, quiet)

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax_tilt, ax_wheel) = plt.subplots(2, 1, sharex=True, figsize=(9, 6.5), layout="constrained")
    results = []
    for n, (t0, rest) in enumerate(pushes, 1):
        stop = min(t0 + WINDOW[1], pushes[n][0] - 0.2) if n < len(pushes) else t0 + WINDOW[1]
        mask = (t >= t0 + WINDOW[0]) & (t <= stop)
        rel, dev = t[mask] - t0, tilt[mask] - rest
        after = rel >= 0
        first = dev[after][np.argmax(np.abs(dev[after]) > threshold)]
        peak = float(np.abs(dev[after]).max())
        overshoot = float(max(0.0, (-np.sign(first) * dev[after]).max()))
        settle = settling_time(rel, dev)
        results.append({"push": n, "t_s": round(t0, 3), "rest_deg": round(rest, 2), "peak_deg": round(peak, 2),
                        "overshoot_deg": round(overshoot, 2),
                        "settle_s": None if np.isnan(settle) else round(settle, 3)})
        shown = rel <= PLOT_END
        ax_tilt.plot(rel[shown], dev[shown], color="tab:blue", alpha=0.35, linewidth=1)
        ax_wheel.plot(rel[shown], ((left[mask] + right[mask]) / 2)[shown], color="tab:orange", alpha=0.35, linewidth=1)
    for ax in (ax_tilt, ax_wheel):
        ax.axvline(0, color="0.5", linestyle=":")
        ax.grid(alpha=0.25)
    ax_tilt.axhspan(-1, 1, color="tab:green", alpha=0.08)
    ax_tilt.set(title=f"{len(pushes)} pushes, aligned where the tilt left the ±{threshold:g}° band",
                ylabel="Tilt from resting angle (°)")
    ax_wheel.set(xlabel="Time from the push (s)", ylabel="Wheel speed (mm/s)", xlim=(WINDOW[0], PLOT_END))
    fig.savefig(f"{out_prefix}_pushes.png", dpi=150, facecolor="white")
    plt.close(fig)

    with Path(f"{out_prefix}_pushes.csv").open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=list(results[0]) if results else ["push"])
        writer.writeheader()
        writer.writerows(results)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("plot_csv", type=Path)
    parser.add_argument("--out-prefix", required=True)
    parser.add_argument("--threshold-deg", type=float, default=2.0)
    parser.add_argument("--quiet-s", type=float, default=1.0)
    args = parser.parse_args()
    results = report(args.plot_csv, args.out_prefix, args.threshold_deg, args.quiet_s)
    settled = [r for r in results if r["settle_s"] is not None]
    print(f"Pushes: {len(results)}, settled before the next push or within 4 s: {len(settled)}")
    if results:
        peak = np.array([r["peak_deg"] for r in results])
        print(f"Peak tilt from rest (deg): median {np.median(peak):.2f}, max {peak.max():.2f}")
    if settled:
        settle = np.array([r["settle_s"] for r in settled])
        print(f"Settling time (s): median {np.median(settle):.2f}, max {settle.max():.2f}")


if __name__ == "__main__":
    main()
