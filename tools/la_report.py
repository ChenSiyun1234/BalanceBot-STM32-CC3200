"""Report loop timing from a PulseView .sr or Scopy logic analyzer CSV capture.

Connect D0 to PA5 (IMU INT), D1 to PA0 (probe), and share board ground.
Usage: python tools/la_report.py capture.sr --int-ch 0 --probe-ch 1 --out-prefix la_run1
Add --compare timing_run1.csv to compare probe widths with DWT execution times.
"""

import argparse
from configparser import ConfigParser, Error as ConfigError
import csv
from itertools import chain
import json
import math
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

import numpy as np

from timing_report import CLOCK_MHZ, statistics


def sample_rate(value):
    match = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)\s*([kmg]?)(?:hz|s\s*/\s*s)?",
                         value.strip(), re.IGNORECASE)
    if not match:
        raise ValueError(f"Invalid sample rate: {value}")
    scale = {"": 1, "k": 1e3, "m": 1e6, "g": 1e9}
    rate = float(match[1]) * scale[match[2].lower()]
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("Sample rate must be finite and positive")
    return rate


def read_edges(path, int_ch, probe_ch):
    """Read sample chunks and keep edge indices across chunk and file boundaries."""
    with ZipFile(path) as capture:
        config = ConfigParser(interpolation=None)
        config.read_string(capture.read("metadata").decode("utf-8-sig"))
        device = config["device 1"]
        rate = sample_rate(device["samplerate"])
        unitsize = device.getint("unitsize")
        probes = device.getint("total probes")
        if unitsize <= 0 or not 0 < probes <= unitsize * 8:
            raise ValueError("Invalid unitsize or total probes")
        if int_ch == probe_ch or not all(0 <= ch < probes for ch in (int_ch, probe_ch)):
            raise ValueError("Choose two distinct channels within the capture's probe range")
        blocks = sorted((int(name.rsplit("-", 1)[1]), name) for name in capture.namelist()
                        if re.fullmatch(r"logic-1-\d+", name))
        if not blocks:
            raise ValueError("No logic-1-<n> blocks in the capture")

        offset = 0
        pending = b""
        previous = [None, None]
        int_falls, probe_rises, probe_falls = [], [], []
        for _, name in blocks:
            with capture.open(name) as block:
                while data := block.read(1024 * 1024):
                    data = pending + data
                    end = len(data) // unitsize * unitsize
                    pending = data[end:]
                    if not end:
                        continue
                    samples = np.frombuffer(data, dtype=np.uint8, count=end).reshape(-1, unitsize)
                    for line, channel in enumerate((int_ch, probe_ch)):
                        high = (samples[:, channel // 8] & (1 << (channel % 8))) != 0
                        prior = high[0] if previous[line] is None else previous[line]
                        changed = np.flatnonzero(high != np.r_[prior, high[:-1]])
                        rising = high[changed]
                        if line == 0:
                            int_falls.append(changed[~rising] + offset)
                        else:
                            probe_rises.append(changed[rising] + offset)
                            probe_falls.append(changed[~rising] + offset)
                        previous[line] = high[-1]
                    offset += len(samples)
        if pending or not offset:
            raise ValueError("Capture must contain complete samples")
    return rate, offset, np.concatenate(int_falls), np.concatenate(probe_rises), np.concatenate(probe_falls)


CSV_CHUNK_ROWS = 250_000
HIGH = ("1", "true", "high")
LOW = ("0", "false", "low")
CHANNEL = re.compile(r"(?:dio|d|ch)?(\d+)$", re.IGNORECASE)
TIME_SCALE = {"s": 1, "ms": 1e-3, "us": 1e-6, "ns": 1e-9}


def csv_data_row(fields):
    for field in fields:
        if field.strip().lower() not in HIGH + LOW:
            try:
                float(field)
            except ValueError:
                return False
    return bool(fields)


def csv_header(source):
    previous = []
    rate = None
    while True:
        start = source.tell()
        line = source.readline()
        if not line:
            break
        if not line.strip():
            continue
        fields = next(csv.reader([line], skipinitialspace=True))
        if len(previous) > 1 and len(fields) == len(previous) and csv_data_row(fields):
            source.seek(start)
            return [field.strip() for field in previous], rate
        match = re.match(r'\s*#?\s*"?sample[\s_-]*rate"?[\s:=,]+(.+)', line, re.IGNORECASE)
        if match:
            try:
                rate = sample_rate(match[1].strip().strip('"'))
            except ValueError:
                pass
        previous = [] if line.lstrip().startswith("#") else fields
    raise ValueError("CSV header not found. Expected comma-separated column names followed by a data row.")


def csv_column(header, name, option):
    matches = [i for i, field in enumerate(header) if field.lower() == name.lower()]
    if not matches and name.isdecimal() and int(name) < len(header):
        return int(name)
    if not matches and (channel := CHANNEL.fullmatch(name)):
        matches = [i for i, field in enumerate(header)
                   if (candidate := CHANNEL.fullmatch(field)) and int(candidate[1]) == int(channel[1])]
    if len(matches) == 1:
        return matches[0]
    raise ValueError(f"{option} {name!r} must identify one CSV column. Columns: {', '.join(header)}")


def csv_chunks(source, columns):
    try:
        import pandas as pd
    except ImportError:
        rows = (line for line in source if line.strip())
        for first in rows:
            yield np.loadtxt(chain([first], rows), delimiter=",", quotechar='"', comments=None,
                             usecols=columns, dtype=str, ndmin=2, max_rows=CSV_CHUNK_ROWS).T
    else:
        with pd.read_csv(source, header=None, usecols=columns, dtype=str, keep_default_na=False,
                         skipinitialspace=True, chunksize=CSV_CHUNK_ROWS) as reader:
            for chunk in reader:
                yield chunk.to_numpy().T


def read_csv_edges(path, int_col, probe_col, time_col, time_unit, samplerate):
    offset = 0
    previous = [None, None]
    int_falls, probe_rises, probe_falls = [], [], []
    origin = last_time = None
    min_step, max_step = math.inf, 0
    next_progress = 10_000_000
    with path.open(encoding="utf-8-sig", newline="") as source:
        header, metadata_rate = csv_header(source)
        rate = samplerate if samplerate is not None else metadata_rate
        if rate is None:
            raise ValueError("No valid sample rate in CSV metadata. Specify --samplerate, for example 10e6.")
        channels = (csv_column(header, int_col, "--int-col"), csv_column(header, probe_col, "--probe-col"))
        if time_col is not None:
            time_index = csv_column(header, time_col, "--time-col")
        else:
            named_times = [i for i, field in enumerate(header) if "time" in field.lower()]
            if len(named_times) > 1:
                raise ValueError("CSV has multiple time columns. Specify --time-col.")
            time_index = named_times[0] if named_times else None
        if len(set(channels)) != 2 or time_index in channels:
            raise ValueError("Choose distinct CSV columns for IMU INT, probe, and time.")
        try_first = time_index is None and 0 not in channels and not CHANNEL.fullmatch(header[0])
        columns = set(channels)
        if time_index is not None or try_first:
            columns.add(0 if try_first else time_index)
        columns = sorted(columns)
        for chunk in csv_chunks(source, columns):
            count = len(chunk[0])
            if try_first:
                try:
                    candidate = chunk[0][:2].astype(float)
                    if len(candidate) == 2 and candidate[1] > candidate[0]:
                        time_index = 0
                except ValueError:
                    pass
                try_first = False
            positions = None
            if time_index is not None:
                try:
                    times = chunk[columns.index(time_index)].astype(float)
                except ValueError as exc:
                    raise ValueError(f"Invalid timestamp in CSV column {header[time_index]!r}.") from exc
                steps = np.diff(times, prepend=times[0] if last_time is None else last_time)
                steps = steps[1:] if last_time is None else steps
                if not np.isfinite(times).all() or not np.isfinite(steps).all() or np.any(steps <= 0):
                    raise ValueError("CSV timestamps must be finite and strictly increasing.")
                if steps.size:
                    min_step = min(min_step, float(steps.min()))
                    max_step = max(max_step, float(steps.max()))
                if origin is None:
                    origin = times[0]
                last_time = times[-1]
                positions = times - origin
            for line, channel in enumerate(channels):
                levels = np.char.lower(np.char.strip(chunk[columns.index(channel)].astype(str)))
                high = np.isin(levels, HIGH)
                if not np.all(high | np.isin(levels, LOW)):
                    raise ValueError(f"Invalid level in CSV column {header[channel]!r}. "
                                     "Expected 0/1, True/False, or LOW/HIGH.")
                prior = high[0] if previous[line] is None else previous[line]
                changed = np.flatnonzero(high != np.r_[prior, high[:-1]])
                rising = high[changed]
                edges = changed + offset if positions is None else positions[changed]
                if line == 0:
                    int_falls.append(edges[~rising])
                else:
                    probe_rises.append(edges[rising])
                    probe_falls.append(edges[~rising])
                previous[line] = high[-1]
            offset += count
            if offset >= next_progress:
                print(f"Read {next_progress:,} CSV rows.", flush=True)
                next_progress += 10_000_000

    mode = "samples"
    duration = offset / rate
    edges = [np.concatenate(group) for group in (int_falls, probe_rises, probe_falls)]
    if time_index is not None:
        if time_unit is None:
            if min_step >= 1e-3:
                raise ValueError("Cannot infer the CSV time unit. Specify --time-unit s, ms, us, or ns.")
            time_unit = "s"
        scale = TIME_SCALE[time_unit]
        # Keep fractional sample positions so edge timing comes from the CSV timestamps.
        edges = [group * (scale * rate) for group in edges]
        duration = float(last_time - origin) * scale
        if max_step and not math.isclose(min_step, max_step, rel_tol=1e-4):
            mode = "changes"
        else:
            duration += 1 / rate
    return rate, offset, edges, duration, mode


def plot_reports(prefix, values, period_times, dwt_widths, reference):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    for name, label in (("period", "IMU period"), ("latency", "Interrupt latency"),
                        ("width", "Probe pulse width")):
        fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
        ax.hist(values[name], bins=50, log=(name == "period" and values[name].size > 0))
        ax.set(title=label, xlabel=f"{label} (µs)", ylabel="Samples")
        if name == "period":
            if reference is not None:
                ax.axvline(reference, linestyle="--", color="tab:orange", label=f"{reference / 1000:.3f} ms")
                ax.legend()
        fig.savefig(f"{prefix}_{name}.png", dpi=150, facecolor="white")
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4), layout="constrained")
    ax.plot(period_times, values["period"], linewidth=0.8)
    ax.set(title="IMU period over time", xlabel="Capture time (µs)", ylabel="Period (µs)")
    fig.savefig(f"{prefix}_timeline.png", dpi=150, facecolor="white")
    plt.close(fig)

    if dwt_widths is not None:
        fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
        bins = np.histogram_bin_edges(np.r_[values["width"], dwt_widths], bins=50)
        ax.hist(values["width"], bins=bins, histtype="step", label="PA0 probe")
        ax.hist(dwt_widths, bins=bins, histtype="step", label="STM32 DWT")
        ax.set(title="Execution time comparison", xlabel="Execution time (µs)", ylabel="Samples")
        ax.legend()
        fig.savefig(f"{prefix}_compare.png", dpi=150, facecolor="white")
        plt.close(fig)


def summarize(values):
    names = ("min", "mean", "max", "std", "p50", "p99", "p99.9")
    return {"samples": len(values), **(statistics(values) if len(values) else dict.fromkeys(names))}


def report(path, prefix, int_ch, probe_ch, compare, *, int_col="D0", probe_col="D1",
           time_col=None, time_unit=None, samplerate=None):
    csv_details = {}
    if path.suffix.lower() == ".csv":
        rate, row_count, (interrupts, rises, falls), duration, mode = read_csv_edges(
            path, int_col, probe_col, time_col, time_unit, samplerate)
        sample_count = row_count if mode == "samples" else None
        csv_details = {"capture_rows": row_count, "csv_mode": mode,
                       "samplerate_source": "--samplerate" if samplerate is not None else "CSV metadata"}
        duration_us = duration * 1e6
    else:
        rate, sample_count, interrupts, rises, falls = read_edges(path, int_ch, probe_ch)
        duration_us = sample_count * (1e6 / rate)
    resolution = 1e6 / rate
    # A capture can start or end in the middle of a high pulse.
    falls = falls[falls > rises[0]] if rises.size else falls[:0]
    rises = rises[:len(falls)]
    owners = np.searchsorted(interrupts, rises, side="left") - 1
    matched = owners >= 0
    pulse_counts = np.bincount(owners[matched], minlength=len(interrupts))
    period_times = interrupts[1:] * resolution
    values = {
        "period": np.diff(interrupts) * resolution,
        "latency": (rises[matched] - interrupts[owners[matched]]) * resolution,
        "width": (falls - rises) * resolution,
    }
    reference = float(np.median(values["period"])) if values["period"].size else None
    deviation = values["period"] - (reference or 0.0)
    worst = np.argsort(-np.abs(deviation), kind="stable")[:5]
    summary = {
        "samplerate_hz": rate,
        "capture_samples": sample_count,
        "capture_duration_us": duration_us,
        "resolution_us": resolution,
        "int_falling_edges": len(interrupts),
        "missed_interrupts": int(np.count_nonzero(pulse_counts == 0)),
        "interrupts_with_multiple_pulses": int(np.count_nonzero(pulse_counts > 1)),
        "pulses_without_prior_interrupt": int(np.count_nonzero(~matched)),
        "reference_period_us": reference,
        "worst_periods": [{"time_us": float(period_times[i]), "period_us": float(values["period"][i]),
                           "deviation_us": float(deviation[i])} for i in worst],
    }
    summary.update(csv_details)
    summary.update({f"{name}_us": summarize(data) for name, data in values.items()})
    dwt_widths = None
    if compare is not None:
        with compare.open(newline="", encoding="utf-8") as source:
            dwt_widths = np.array([int(row["duration_cycles"]) for row in csv.DictReader(source)]) / CLOCK_MHZ
        if not dwt_widths.size:
            raise ValueError("No timing samples in the comparison CSV")
        summary["dwt_width_us"] = summarize(dwt_widths)

    plot_reports(prefix, values, period_times, dwt_widths, reference)
    Path(f"{prefix}_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def format_stat(value):
    return "n/a" if value is None else f"{value:.3f}"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     epilog="Connect D0 to PA5, D1 to PA0, and share board ground.")
    parser.add_argument("capture", type=Path, help="PulseView .sr or Scopy .csv capture")
    parser.add_argument("--int-ch", type=int, default=0, help="IMU INT channel (default: 0)")
    parser.add_argument("--probe-ch", type=int, default=1, help="PA0 probe channel (default: 1)")
    parser.add_argument("--int-col", default="D0", help="CSV IMU INT column name or zero-based index")
    parser.add_argument("--probe-col", default="D1", help="CSV PA0 probe column name or zero-based index")
    parser.add_argument("--time-col", help="CSV timestamp column name or zero-based index")
    parser.add_argument("--time-unit", choices=TIME_SCALE, help="unit of CSV timestamps")
    parser.add_argument("--samplerate", type=sample_rate, help="override the CSV sample rate, for example 10e6")
    parser.add_argument("--out-prefix", type=Path, required=True, help="prefix for the PNG and JSON files")
    parser.add_argument("--compare", type=Path, help="timing CSV with STM32 duration_cycles at 72 MHz")
    args = parser.parse_args()
    try:
        summary = report(args.capture, args.out_prefix, args.int_ch, args.probe_ch, args.compare,
                         int_col=args.int_col, probe_col=args.probe_col, time_col=args.time_col,
                         time_unit=args.time_unit, samplerate=args.samplerate)
    except (OSError, ValueError, KeyError, BadZipFile, ConfigError, csv.Error) as exc:
        parser.exit(1, f"{exc}\n")

    rate_source = f" ({summary['samplerate_source']})" if "samplerate_source" in summary else ""
    print(f"Sample rate: {summary['samplerate_hz']:.12g} Hz{rate_source}")
    count = (f"{summary['capture_rows']} change rows" if summary["capture_samples"] is None
             else f"{summary['capture_samples']} samples")
    print(f"Capture duration: {summary['capture_duration_us'] / 1e6:.6f} s ({count})")
    print(f"Sample resolution: {summary['resolution_us']:.6g} us")
    for name, label in (("period", "Period"), ("latency", "Latency"), ("width", "Pulse width")):
        stats = summary[f"{name}_us"]
        metrics = ", ".join(f"{key}={format_stat(value)}" for key, value in stats.items() if key != "samples")
        print(f"{label} (us, {stats['samples']} samples): {metrics}")
    print(f"Largest deviations from the median period {format_stat(summary['reference_period_us'])} us (time of the second edge):")
    for point in summary["worst_periods"]:
        print(f"  {point['time_us']:.3f} us: {point['period_us']:.3f} us ({point['deviation_us']:+.3f} us)")
    print(f"IMU falling edges: {summary['int_falling_edges']}")
    print(f"IMU edges without a complete probe pulse: {summary['missed_interrupts']}")
    print(f"IMU edges with multiple complete probe pulses: {summary['interrupts_with_multiple_pulses']}")
    print(f"Complete probe pulses without a prior IMU edge: {summary['pulses_without_prior_interrupt']}")
    if args.compare is not None:
        print(f"{'Execution time (us)':<22} {'PA0 probe':>12} {'STM32 DWT':>12}")
        for key in ("min", "mean", "max"):
            print(f"{key:<22} {format_stat(summary['width_us'][key]):>12} {format_stat(summary['dwt_width_us'][key]):>12}")


if __name__ == "__main__":
    main()
