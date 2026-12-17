"""Run the offline logic analyzer check with python tools/test_la_report.py."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from la_report import read_edges
from test_timing_tools import check_png


def check_report(directory):
    rng = np.random.default_rng(42)
    periods = 40_000 + rng.integers(-120, 121, size=498)
    periods[123] = 56_000
    interrupts = 4_000 + np.r_[0, np.cumsum(periods)]
    rises = interrupts + 120 + rng.integers(-8, 9, size=len(interrupts))
    rises = np.r_[np.delete(rises, 20), interrupts[30] + 10_000]
    widths = 5_600 + rng.integers(-20, 21, size=len(rises))

    samples = np.zeros(20_000_000, dtype=np.uint8)
    samples[0] = 3
    samples[100] ^= 2
    samples[interrupts] ^= 1
    samples[interrupts + 200] ^= 1
    samples[rises] ^= 2
    samples[rises + widths] ^= 2
    samples[-10] ^= 2
    np.bitwise_xor.accumulate(samples, out=samples)

    capture = directory / "capture.sr"
    split = rises[250]
    with ZipFile(capture, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("metadata", "[device 1]\nsamplerate=4 MHz\ntotal probes=2\n"
                         "unitsize=1\nprobe1=INT\nprobe2=Probe\n")
        archive.writestr("logic-1-2", samples[split:].tobytes())
        archive.writestr("logic-1-1", samples[:split].tobytes())

    csv_path = directory / "timing.csv"
    csv_path.write_text("t_host,period_cycles,duration_cycles\n0,720000,100440\n"
                        "0.01,720000,101160\n", encoding="utf-8")
    prefix = directory / "la_run1"
    subprocess.run([sys.executable, str(Path(__file__).with_name("la_report.py")), str(capture),
                    "--int-ch", "0", "--probe-ch", "1", "--out-prefix", str(prefix),
                    "--compare", str(csv_path)], check=True)
    summary = json.loads((directory / "la_run1_summary.json").read_text(encoding="utf-8"))
    assert summary["samplerate_hz"] == 4_000_000
    assert summary["capture_duration_us"] == 5_000_000
    assert summary["resolution_us"] == 0.25
    assert summary["int_falling_edges"] == 499
    assert summary["missed_interrupts"] == summary["interrupts_with_multiple_pulses"] == 1
    assert summary["pulses_without_prior_interrupt"] == 0
    assert summary["period_us"]["samples"] == 498
    assert summary["period_us"]["max"] == 14_000
    assert 9_998 < summary["period_us"]["mean"] < 10_018
    assert 10_020 < summary["period_us"]["p99"] <= 10_030
    assert summary["latency_us"]["samples"] == summary["width_us"]["samples"] == 499
    assert 28 <= summary["latency_us"]["p50"] <= 32
    assert summary["latency_us"]["max"] == 2_500
    assert 1_399 < summary["width_us"]["mean"] < 1_401
    assert len(summary["worst_periods"]) == 5
    assert summary["worst_periods"][0] == {"time_us": interrupts[124] / 4, "period_us": 14_000,
                                            "deviation_us": 14_000 - summary["reference_period_us"]}
    assert 9_990 < summary["reference_period_us"] < 10_010
    assert summary["dwt_width_us"]["mean"] == 1_400
    for name in ("period", "latency", "width", "timeline", "compare"):
        check_png(directory / f"la_run1_{name}.png")
    print("Logic analyzer report: 5 PNGs, summary JSON, and timing checks passed.")


def check_wide_samples(directory):
    capture = directory / "wide.sr"
    with ZipFile(capture, "w") as archive:
        archive.writestr("metadata", "[device 1]\nsamplerate=4000000\ntotal probes=10\nunitsize=2\n")
        archive.writestr("logic-1-10", b"\x00\x00\x01\x00\x00")
        archive.writestr("logic-1-2", b"\x00\x02\x00")
    rate, count, interrupts, rises, falls = read_edges(capture, 9, 8)
    assert (rate, count) == (4_000_000, 4)
    assert interrupts.tolist() == [1] and rises.tolist() == [2] and falls.tolist() == [3]
    print("Wide samples: numeric sample rate, block order, and little-endian channel checks passed.")


def check_csv_report(directory, changes_only):
    rate = 10_000_000
    count = rate // 2
    interrupts = 249_700 + np.arange(48) * 100_000
    rises = interrupts + 300
    samples = np.zeros(count, dtype=np.uint8)
    samples[0] = 1
    samples[interrupts] ^= 1
    samples[interrupts + 200] ^= 1
    samples[rises] ^= 2
    samples[rises + 14_000] ^= 2
    positions = np.flatnonzero(samples) if changes_only else np.arange(count)
    np.bitwise_xor.accumulate(samples, out=samples)

    mode = "changes" if changes_only else "samples"
    capture = directory / f"{mode}.csv"
    with capture.open("w", encoding="utf-8", newline="") as output:
        if changes_only:
            output.write("Time(s),DIO0,DIO1\n")
        else:
            output.write("# Scopy logic analyzer\n# Sample rate: 10 MS/s\n# Synthetic capture\nTime,D0,D1\n")
        for start in range(0, len(positions), 250_000):
            block = positions[start:start + 250_000]
            levels = samples[block]
            data = np.column_stack((block / rate, levels & 1, levels >> 1))
            np.savetxt(output, data, fmt=("%.7f", "%d", "%d"), delimiter=",")

    prefix = directory / mode
    options = ["--samplerate", "10e6", "--compare", str(directory / "timing.csv")] if changes_only else []
    print(f"Checking CSV in {mode} mode with {len(positions):,} rows.", flush=True)
    subprocess.run([sys.executable, str(Path(__file__).with_name("la_report.py")), str(capture),
                    "--int-col", "D0", "--probe-col", "D1", "--out-prefix", str(prefix), *options],
                   check=True)
    summary = json.loads((directory / f"{mode}_summary.json").read_text(encoding="utf-8"))
    assert summary["samplerate_hz"] == rate
    assert summary["samplerate_source"] == ("--samplerate" if changes_only else "CSV metadata")
    assert summary["csv_mode"] == mode and summary["capture_rows"] == len(positions)
    assert summary["capture_samples"] == (None if changes_only else count)
    duration = positions[-1] * 1e6 / rate if changes_only else 500_000
    assert abs(summary["capture_duration_us"] - duration) <= summary["resolution_us"]
    assert summary["int_falling_edges"] == len(interrupts)
    assert summary["missed_interrupts"] == 0
    for name, size, expected in (("period", 47, 10_000), ("latency", 48, 30), ("width", 48, 1_400)):
        stats = summary[f"{name}_us"]
        assert stats["samples"] == size
        assert all(abs(stats[key] - expected) <= summary["resolution_us"] for key in ("min", "max"))
    for name in ("period", "latency", "width", "timeline"):
        check_png(directory / f"{mode}_{name}.png")
    if changes_only:
        assert summary["dwt_width_us"]["mean"] == 1_400
        check_png(directory / f"{mode}_compare.png")
    print(f"CSV {mode}: period 10000 us, latency 30 us, and width 1400 us within 0.1 us.", flush=True)


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        check_report(Path(temp))
        check_wide_samples(Path(temp))
        check_csv_report(Path(temp), changes_only=False)
        check_csv_report(Path(temp), changes_only=True)
