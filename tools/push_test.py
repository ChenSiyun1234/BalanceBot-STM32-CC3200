"""Record a push test in a Windows terminal and plot the response to each push.

Usage: python tools/push_test.py COM5 --seconds 60 --out push1
Push the cart, then press Enter to mark the event. Ctrl+C ends the capture early.
"""

import argparse
import csv
from pathlib import Path
from time import perf_counter

import numpy as np

from timing_capture import PLOT_COLUMNS, open_serial, plot_values, positive_seconds, serial_lines

EVENT_COLUMNS = ("event", "t_host", "peak_deg", "recovery_s", "overshoot_deg", "status")
STABLE_ANGLE_DEG = 1.0
STABLE_SECONDS = 0.5
MAX_SAMPLE_GAP_S = 0.1


def response_metrics(relative, angle):
    """Use the first out-of-band excursion to set the direction for overshoot."""
    if not len(angle):
        return float("nan"), float("nan"), float("nan")

    within_band = np.abs(angle) <= STABLE_ANGLE_DEG
    excursions = np.flatnonzero(~within_band)
    first = int(excursions[0]) if len(excursions) else -1
    start = max(first + 1, np.searchsorted(relative, 0.0))
    recovery = float("nan")
    stop = len(angle)
    for i in range(start, len(angle)):
        if not within_band[i]:
            continue
        end = np.searchsorted(relative, relative[i] + STABLE_SECONDS)
        if end >= len(angle):
            break
        if within_band[i:end + 1].all() and (np.diff(relative[i:end + 1]) <= MAX_SAMPLE_GAP_S).all():
            recovery = float(relative[i])
            stop = i
            break

    overshoot = 0.0
    if first >= 0:
        opposite = -np.sign(angle[first]) * angle[first:stop]
        overshoot = max(0.0, float(opposite.max()))
    return float(np.abs(angle).max()), recovery, overshoot


def analyze_push(csv_path, event_times, out_prefix):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    with Path(csv_path).open(newline="", encoding="utf-8") as source:
        records = [[float(row[column]) for column in PLOT_COLUMNS] for row in csv.DictReader(source)]
    samples = np.asarray(records).reshape(-1, len(PLOT_COLUMNS))
    fig, (tilt, wheels) = plt.subplots(2, 1, sharex=True, figsize=(9, 7), layout="constrained")
    rows = []
    for event, t_host in enumerate(event_times, 1):
        relative = samples[:, 0] - t_host
        mask = (relative >= -0.5) & (relative <= 4.0)
        relative = relative[mask]
        angle = samples[mask, 1] / 100.0
        peak, recovery, overshoot = response_metrics(relative, angle)
        status = "未恢复" if np.isnan(recovery) else "已恢复"
        rows.append(dict(zip(EVENT_COLUMNS, (event, t_host, peak, recovery, overshoot, status))))
        if len(angle):
            first_trace = not tilt.lines
            line, = tilt.plot(relative, angle, label=f"Push {event} · max {peak:.2f}°")
            wheels.plot(relative, samples[mask, 3], color=line.get_color(),
                        label="Left" if first_trace else None)
            wheels.plot(relative, samples[mask, 4], "--", color=line.get_color(),
                        label="Right" if first_trace else None)

    if tilt.lines:
        tilt.legend()
        wheels.legend()
    for ax in (tilt, wheels):
        ax.axvline(0, color="0.5", linestyle=":")
        ax.grid(alpha=0.25)
    tilt.set(title="Push response", ylabel="Tilt (°)")
    wheels.set(xlabel="Time from Enter (s)", ylabel="Wheel speed (mm/s)", xlim=(-0.5, 4))
    fig.savefig(f"{out_prefix}_curve.png", dpi=150, facecolor="white")
    plt.close(fig)

    with Path(f"{out_prefix}_events.csv").open("w", newline="", encoding="utf-8") as result:
        writer = csv.writer(result)
        writer.writerow(EVENT_COLUMNS)
        for row in rows:
            values = (row[column] for column in EVENT_COLUMNS)
            writer.writerow("NaN" if isinstance(value, float) and np.isnan(value) else value
                            for value in values)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("port", help="serial port, e.g. COM5")
    parser.add_argument("--baud", type=int, default=230400)
    parser.add_argument("--seconds", type=positive_seconds, default=60)
    parser.add_argument("--out", type=Path, required=True, help="output prefix")
    args = parser.parse_args()

    import msvcrt

    csv_path = Path(f"{args.out}.csv")
    events = []
    with open_serial(args.port, args.baud) as port, csv_path.open("w", newline="", encoding="utf-8") as result:
        writer = csv.writer(result)
        writer.writerow(PLOT_COLUMNS)
        print("推一下后按回车。", flush=True)
        start = perf_counter()
        try:
            for t_host, line in serial_lines(port, start, args.seconds):
                while msvcrt.kbhit():
                    key = msvcrt.getwch()
                    if key == "\r":
                        event_time = perf_counter() - start
                        if event_time < args.seconds:
                            events.append(event_time)
                            print(f"Push {len(events)} at {event_time:.3f} s. 推一下后按回车。", flush=True)
                if line is not None:
                    values = plot_values(line)
                    if values is not None:
                        writer.writerow((t_host, *values))
        except KeyboardInterrupt:
            print("Capture stopped.")
    analyze_push(csv_path, events, args.out)
    print(f"Saved telemetry and analyzed {len(events)} push events.")


if __name__ == "__main__":
    main()
