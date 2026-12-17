"""Capture loop timing with an ADALM2000 and summarize it across many short buffers.

Wiring: DIO0 to PA5 (IMU INT), DIO1 to PA0 (timing probe), grounds joined.
Usage: python tools/m2k_capture.py OUT_DIR --count 100
       python tools/m2k_capture.py OUT_DIR --analyze-only

Each buffer is read in one piece with iio_readdev (it ships with Scopy) and saved as a PulseView .sr
file. Edges are measured inside each buffer only, so the gaps between buffers never count as a period.
"""

import argparse
import json
import subprocess
import zipfile
from pathlib import Path

import numpy as np

from la_report import read_edges
from timing_report import statistics

SCOPY = Path(r"C:\Program Files\Analog Devices\Scopy")
DEVICE = "m2k-logic-analyzer-rx"


def metadata(rate):
    probes = "".join(f"probe{i + 1}=D{i}\n" for i in range(16))
    return ("[global]\nsigrok version=0.5.2\n\n[device 1]\ncapturefile=logic-1\ntotal probes=16\n"
            f"samplerate={rate / 1e6:g} MHz\ntotal analog=0\n{probes}unitsize=2\n")


def capture(out_dir, count, samples, rate, uri, scopy):
    context = ["-u", uri] if uri else ["-a", "usb"]
    subprocess.run([str(scopy / "iio_attr.exe"), *context, "-d", DEVICE, "sampling_frequency", str(rate)],
                   check=True, capture_output=True)
    for i in range(count):
        raw = subprocess.run([str(scopy / "iio_readdev.exe"), *context, "-T", "20000", "-b", str(samples),
                              "-s", str(samples), DEVICE], check=True, capture_output=True).stdout
        if len(raw) != samples * 2:
            raise SystemExit(f"Buffer {i}: expected {samples * 2} bytes, got {len(raw)}")
        with zipfile.ZipFile(out_dir / f"la_{i:03d}.sr", "w", zipfile.ZIP_DEFLATED) as capture_file:
            capture_file.writestr("version", "2")
            capture_file.writestr("metadata", metadata(rate))
            capture_file.writestr("logic-1-1", raw)
        print(f"Buffer {i + 1}/{count}", flush=True)


def analyze(out_dir, int_ch=0, probe_ch=1):
    values = {"int_period": [], "isr_period": [], "latency": [], "width": []}
    orphan_pulses = multi_pulses = 0
    paths = sorted(out_dir.glob("la_*.sr"))
    if not paths:
        raise SystemExit(f"No la_*.sr files in {out_dir}")
    for path in paths:
        rate, _, interrupts, rises, falls = read_edges(path, int_ch, probe_ch)
        resolution = 1e6 / rate
        # A buffer can start in the middle of a probe pulse.
        falls = falls[falls > rises[0]] if rises.size else falls[:0]
        rises = rises[:len(falls)]
        owners = np.searchsorted(interrupts, rises, side="left") - 1
        matched = owners >= 0
        multi_pulses += int((np.bincount(owners[matched], minlength=len(interrupts)) > 1).sum())
        orphan_pulses += int((~matched).sum())
        values["int_period"].append(np.diff(interrupts) * resolution)
        values["isr_period"].append(np.diff(rises) * resolution)
        values["latency"].append((rises[matched] - interrupts[owners[matched]]) * resolution)
        values["width"].append((falls - rises) * resolution)
    values = {name: np.concatenate(parts) for name, parts in values.items()}

    summary = {"buffers": len(paths), "resolution_us": resolution,
               "probe_pulses_without_prior_int": orphan_pulses, "ints_with_multiple_pulses": multi_pulses}
    for name, data in values.items():
        summary[f"{name}_us"] = {"samples": int(data.size), **statistics(data)}
    width = values["width"]
    for label, mask in (("short", width < 1000), ("long", width >= 1000)):
        summary[f"width_{label}_mode_us"] = statistics(width[mask]) if mask.any() else None
    for name in ("int_period", "isr_period"):
        deviation = np.abs(values[name] - np.median(values[name]))
        summary[f"{name}_deviation_over_50us"] = int((deviation > 50).sum())
    np.savez_compressed(out_dir / "values.npz", **values)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--count", type=int, default=100, help="number of buffers (default: 100)")
    parser.add_argument("--samples", type=int, default=4_194_304, help="samples per buffer (default: 4M)")
    parser.add_argument("--rate", type=int, default=10_000_000, help="sample rate in Hz (default: 10 MHz)")
    parser.add_argument("--uri", help="libiio context, for example usb:3.1.5 (default: first USB device)")
    parser.add_argument("--scopy-dir", type=Path, default=SCOPY, help="folder with iio_attr.exe and iio_readdev.exe")
    parser.add_argument("--analyze-only", action="store_true", help="skip the capture and reuse the .sr files")
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if not args.analyze_only:
        capture(args.out_dir, args.count, args.samples, args.rate, args.uri, args.scopy_dir)
    summary = analyze(args.out_dir)
    print(f"Buffers: {summary['buffers']}, resolution {summary['resolution_us']:g} us")
    for name in ("int_period", "isr_period", "latency", "width"):
        stats = summary[f"{name}_us"]
        print(f"{name} (us, {stats['samples']} samples): min={stats['min']:.3f} p50={stats['p50']:.3f} "
              f"p99.9={stats['p99.9']:.3f} max={stats['max']:.3f}")
    print(f"Probe pulses without an IMU edge: {summary['probe_pulses_without_prior_int']}, "
          f"IMU edges with more than one pulse: {summary['ints_with_multiple_pulses']}")


if __name__ == "__main__":
    main()
