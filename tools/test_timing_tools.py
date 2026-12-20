"""Run offline checks with python tools/test_timing_tools.py."""

import csv
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from push_test import analyze_push
from timing_capture import PLOT_COLUMNS, TIMING_COLUMNS, capture
from timing_report import report


def check_png(path):
    with path.open("rb") as image:
        assert image.read(8) == b"\x89PNG\r\n\x1a\n", path
    assert path.stat().st_size > 1000, path


def check_capture(directory):
    class FakePort:
        in_waiting = 4096

        def __init__(self):
            self.chunks = iter([b"TP 720", b"", b"000 108000\r\n-1 2 3 4 5 6\r\nTD 4\n",
                                b"TP bad 1\nTP 4294967296 1\n" + b"x" * 300,
                                b"\nTE 1 1 0\nTP 721000 108001 151200\nTE 3 2 1\nTE -1 0 0\n"
                                b"FS 23\nSL 7 -12 30 3 -3 -450 -450 3\n"
                                b"FS 24\nSL 8 12 -30 -3 3 450 450 19 -250 60\nFE 2 3\nFS -1\nFE 2\nSL 9 bad\nSD 2\nTP 725"])

        def read(self, size):
            chunk = next(self.chunks, None)
            if chunk is None:
                raise KeyboardInterrupt
            assert len(chunk) <= size
            return chunk

    out = directory / "capture.csv"
    assert capture(FakePort(), 5, out) == (2, 1, 4, 7, 2, 2, (3, 2, 1), 2)
    with out.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
        assert [int(row["period_cycles"]) for row in rows] == [720000, 721000]
        assert [int(row["duration_cycles"]) for row in rows] == [108000, 108001]
        assert [int(row["latency_cycles"]) for row in rows] == [108000, 151200]
    with (directory / "capture_plot.csv").open(newline="", encoding="utf-8") as source:
        assert [int(row["ch1"]) for row in csv.DictReader(source)] == [-1]
    with (directory / "capture_sysid.csv").open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
        assert [(int(r["seq"]), int(r["tilt"]), int(r["pwm_l"]), int(r["flags"])) for r in rows] == [
            (7, -12, -450, 3), (8, 12, 450, 19)]
        assert [(int(r["vx"]), int(r["vw"])) for r in rows] == [(0, 0), (-250, 60)]
    print("capture: 2 timing rows, 1 telemetry row, 4 drops, 7 parse failures, 2 system-identification rows, 2 flash sessions")


def check_report(directory):
    rng = np.random.default_rng(23)
    period = np.rint(rng.normal(10_000, 12, 1000) * 72).astype(int)
    period[123] = 14_000 * 72
    duration = np.rint(rng.normal(1_500, 4, 1000) * 72).astype(int)
    prefix = directory / "timing"
    csv_path = prefix.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as result:
        writer = csv.writer(result)
        writer.writerow(("period_cycles", "duration_cycles"))
        writer.writerows(zip(period, duration))

    summary = report(csv_path, prefix, target_us=10_000)
    assert "latency_us" not in summary
    assert summary["reference"] == "target"
    with csv_path.open("w", newline="", encoding="utf-8") as result:
        writer = csv.writer(result)
        writer.writerow(TIMING_COLUMNS)
        writer.writerows(zip(np.cumsum(period) / 72_000_000, period, duration, duration + 36_000))
    assert report(csv_path, prefix)["reference"] == "median"
    summary = report(csv_path, prefix, target_us=10_000)
    assert summary["samples"] == 1000
    assert summary["period_us"]["max"] == 14_000
    assert 9_999 < summary["period_us"]["mean"] < 10_006
    assert 10_010 < summary["period_us"]["p99"] < 10_100
    assert 1_499 < summary["duration_us"]["mean"] < 1_501
    assert 1_999 < summary["latency_us"]["mean"] < 2_001
    assert len(summary["worst_periods"]) == 5
    assert summary["worst_periods"][0] == {"index": 123, "period_us": 14_000, "deviation_us": 4_000}
    assert json.loads((directory / "timing_summary.json").read_text(encoding="utf-8")) == summary
    for name in ("period", "duration", "timeline"):
        check_png(directory / f"timing_{name}.png")
    print("report: 1000 samples, 14000 us at index 123, 3 PNGs and summary JSON")


def check_push(directory):
    prefix = directory / "push"
    csv_path = prefix.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as result:
        writer = csv.writer(result)
        writer.writerow(PLOT_COLUMNS)
        for event in (1, 6):
            for step in range(-25, 201):
                angle = 0
                if -4 <= step < 10:
                    angle = 400
                elif 10 <= step < 30:
                    angle = -180
                if event == 6 and step >= 30:
                    angle = 150
                writer.writerow((event + step / 50, angle, 0, 40, -40, 0, 0))

    recovered, unrecovered = analyze_push(csv_path, [1, 6], prefix)
    assert recovered["peak_deg"] == 4.0
    assert math.isclose(recovered["recovery_s"], 0.6)
    assert recovered["overshoot_deg"] == 1.8
    assert math.isnan(unrecovered["recovery_s"])
    assert unrecovered["status"] == "未恢复"
    with (directory / "push_events.csv").open(newline="", encoding="utf-8") as source:
        events = list(csv.DictReader(source))
        assert len(events) == 2 and events[1]["recovery_s"] == "NaN"
    check_png(directory / "push_curve.png")
    print("push: peak 4.0 deg, recovery 0.600 s, overshoot 1.8 deg; second push unrecovered")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        check_capture(directory)
        check_report(directory)
        check_push(directory)
    print("All timing tool checks passed.")
