"""Summarize and plot loop timing recorded by timing_capture.py.

Usage: python tools/timing_report.py timing_run1.csv --out-prefix timing_run1
Deviations are measured from the median period unless --target-us is given.
"""

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

CLOCK_MHZ = 72.0


def statistics(values):
    p50, p99, p999 = np.percentile(values, [50, 99, 99.9])
    return {name: float(value) for name, value in zip(
        ("min", "mean", "max", "std", "p50", "p99", "p99.9"),
        (values.min(), values.mean(), values.max(), values.std(), p50, p99, p999),
    )}


def report(csv_path, out_prefix, clock_mhz=CLOCK_MHZ, target_us=None):
    if not math.isfinite(clock_mhz) or clock_mhz <= 0:
        raise ValueError("clock frequency must be finite and positive")
    with Path(csv_path).open(newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        fields = reader.fieldnames or ()
        columns = ["period_cycles", "duration_cycles"]
        if "latency_cycles" in fields:
            columns.append("latency_cycles")
        records = [(float(row.get("t_host", 0)), *(int(row[key]) for key in columns))
                   for row in reader]
    if not records:
        raise ValueError("no timing samples in the CSV")
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    host_time, period, duration, *latency = np.array(records).T
    period /= clock_mhz
    duration /= clock_mhz

    if target_us is not None and (not math.isfinite(target_us) or target_us <= 0):
        raise ValueError("target period must be finite and positive")
    reference = float(np.median(period)) if target_us is None else float(target_us)
    deviation = period - reference
    worst = np.argsort(-np.abs(deviation), kind="stable")[:5]
    summary = {
        "samples": len(period),
        "clock_mhz": clock_mhz,
        "reference_period_us": reference,
        "reference": "median" if target_us is None else "target",
        "deviation_us": statistics(deviation),
        "period_us": statistics(period),
        "duration_us": statistics(duration),
        "worst_periods": [{"index": int(i), "period_us": float(period[i]),
                           "deviation_us": float(deviation[i])} for i in worst],
    }

    if latency:
        summary["latency_us"] = statistics(latency[0] / clock_mhz)

    for name, values, label in (("period", period, "Period"), ("duration", duration, "Execution time")):
        fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
        ax.hist(values, bins=50, log=(name == "period"), color="tab:blue")
        ax.set(title=label, xlabel=f"{label} (µs)", ylabel="Samples")
        if name == "period":
            ax.axvline(reference, linestyle="--", color="tab:orange", label=f"{reference / 1000:.3f} ms")
            ax.legend()
        fig.savefig(f"{out_prefix}_{name}.png", dpi=150, facecolor="white")
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4), layout="constrained")
    time = host_time if "t_host" in fields else np.cumsum(period) / 1e6
    ax.plot(time, period, linewidth=0.8)
    ax.set(title="Loop period over time", xlabel="Elapsed time (s)", ylabel="Period (µs)")
    fig.savefig(f"{out_prefix}_timeline.png", dpi=150, facecolor="white")
    plt.close(fig)

    Path(f"{out_prefix}_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv", type=Path)
    parser.add_argument("--out-prefix", type=Path, required=True)
    parser.add_argument("--clock-mhz", type=float, default=CLOCK_MHZ)
    parser.add_argument("--target-us", type=float, help="reference period; default is the median")
    args = parser.parse_args()
    try:
        summary = report(args.csv, args.out_prefix, args.clock_mhz, args.target_us)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Samples: {summary['samples']}")
    for label, key in (("Period", "period_us"), ("Execution time", "duration_us"), ("Latency", "latency_us")):
        if key not in summary:
            continue
        stats = ", ".join(f"{name}={value:.3f}" for name, value in summary[key].items())
        print(f"{label} (us): {stats}")
    print(f"Largest deviations from {summary['reference_period_us']:.3f} us ({summary['reference']}, zero-based sample index):")
    for point in summary["worst_periods"]:
        print(f"  {point['index']}: {point['period_us']:.3f} us ({point['deviation_us']:+.3f} us)")


if __name__ == "__main__":
    main()
