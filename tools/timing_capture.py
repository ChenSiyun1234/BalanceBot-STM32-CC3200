"""Record loop timing, six-channel telemetry and system-identification samples from a serial port.

Usage: python tools/timing_capture.py COM5 --baud 230400 --seconds 300 --out timing_run1.csv
The plot CSV is written alongside the timing CSV. t_host is seconds since capture start.
Live and recorded SL lines go to <out>_sysid.csv. Each FS starts a recorded session.
"""

import argparse
import csv
from importlib.util import find_spec
import math
from pathlib import Path
import re
import sys
from time import perf_counter


PLOT_COLUMNS = ("t_host", "ch1", "ch2", "ch3", "ch4", "ch5", "ch6")
TIMING_COLUMNS = ("t_host", "period_cycles", "duration_cycles", "latency_cycles")
SYSID_COLUMNS = ("t_host", "seq", "tilt", "gyro", "enc_a", "enc_b", "pwm_l", "pwm_r", "flags", "vx", "vw")
MAX_LINE_BYTES = 256
UINT32_MAX = 2**32 - 1


def positive_seconds(text):
    seconds = float(text)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("expected a finite, positive number of seconds")
    return seconds


def open_serial(port, baud):
    if find_spec("serial") is None:
        raise SystemExit("pyserial is required. Run pip install pyserial with this Python interpreter.")
    import serial

    try:
        return serial.Serial(port, baud, timeout=0.05)
    except serial.SerialException as exc:
        raise SystemExit(f"Could not open {port}: {exc}") from exc


def serial_lines(port, start, seconds):
    """Yield complete lines with host times. Yield None when polling without a line."""
    pending = b""
    while perf_counter() - start < seconds:
        chunk = port.read(min(port.in_waiting or 1, 4096))
        t_host = perf_counter() - start
        if t_host >= seconds:
            break
        parts = (pending + chunk).split(b"\n")
        # Keep an overlong line invalid until its newline arrives.
        pending = parts.pop()[:MAX_LINE_BYTES + 1]
        if not parts:
            yield t_host, None
        for line in parts:
            yield t_host, line.removesuffix(b"\r")


def integers(line, count, unsigned=False):
    fields = line.split()
    pattern = rb"[0-9]+" if unsigned else rb"[+-]?[0-9]+"
    if len(line) > MAX_LINE_BYTES or len(fields) != count:
        return None
    if not all(re.fullmatch(pattern, field) for field in fields):
        return None
    values = tuple(map(int, fields))
    if unsigned and max(values) > UINT32_MAX:
        return None
    return values


def plot_values(line):
    return integers(line, 6)


def capture(port, seconds, out):
    plot_out = out.with_name(f"{out.stem}_plot.csv")
    sysid_out = out.with_name(f"{out.stem}_sysid.csv")
    timing_rows = plot_rows = dropped = failures = sysid_rows = sysid_dropped = 0
    sessions = 0
    last_te = None
    sysid_file = sysid = None
    with out.open("w", newline="", encoding="utf-8") as timing_file, \
            plot_out.open("w", newline="", encoding="utf-8") as plot_file:
        timing = csv.writer(timing_file)
        plot = csv.writer(plot_file)
        timing.writerow(TIMING_COLUMNS)
        plot.writerow(PLOT_COLUMNS)
        try:
            for t_host, line in serial_lines(port, perf_counter(), seconds):
                if not line or not line.strip():
                    continue
                if len(line) > MAX_LINE_BYTES:
                    failures += 1
                    continue
                if line.startswith(b"TP "):
                    values = integers(line[3:], 3, unsigned=True)
                    if values is None:
                        values = integers(line[3:], 2, unsigned=True)
                        if values is not None:
                            values = (*values, values[1])
                    if values is not None:
                        timing.writerow((t_host, *values))
                        timing_rows += 1
                        continue
                elif line.startswith(b"TE "):
                    values = integers(line[3:], 3, unsigned=True)
                    if values is not None:
                        last_te = values
                        continue
                elif line.startswith(b"TD "):
                    values = integers(line[3:], 1, unsigned=True)
                    if values is not None:
                        dropped = values[0]
                        continue
                elif line.startswith(b"FS "):
                    if integers(line[3:], 1, unsigned=True) is not None:
                        sessions += 1
                        continue
                elif line.startswith(b"FE "):
                    if integers(line[3:], 2, unsigned=True) is not None:
                        continue
                elif line.startswith(b"SL "):
                    values = integers(line[3:], 10)
                    if values is None:
                        legacy = integers(line[3:], 8)
                        if legacy is not None:
                            values = (*legacy, 0, 0)
                    if values is not None:
                        if sysid is None:
                            sysid_file = sysid_out.open("w", newline="", encoding="utf-8")
                            sysid = csv.writer(sysid_file)
                            sysid.writerow(SYSID_COLUMNS)
                        sysid.writerow((t_host, *values))
                        sysid_rows += 1
                        continue
                elif line.startswith(b"SD "):
                    values = integers(line[3:], 1, unsigned=True)
                    if values is not None:
                        sysid_dropped = values[0]
                        continue
                else:
                    values = plot_values(line)
                    if values is not None:
                        plot.writerow((t_host, *values))
                        plot_rows += 1
                        continue
                failures += 1
        except KeyboardInterrupt:
            print("Capture stopped.", file=sys.stderr)
        except OSError as exc:  # pyserial's SerialException is an OSError, e.g. the USB adapter was unplugged
            print(f"Serial port lost ({exc}). Keeping the rows recorded so far.", file=sys.stderr)
        finally:
            if sysid_file is not None:
                sysid_file.close()
    return timing_rows, plot_rows, dropped, failures, sysid_rows, sysid_dropped, last_te, sessions


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("port", help="serial port, e.g. COM5")
    parser.add_argument("--baud", type=int, default=230400)
    parser.add_argument("--seconds", type=positive_seconds, default=300)
    parser.add_argument("--out", type=Path, required=True, help="timing CSV path")
    args = parser.parse_args()
    with open_serial(args.port, args.baud) as port:
        timing_rows, plot_rows, dropped, failures, sysid_rows, sysid_dropped, last_te, sessions = capture(port, args.seconds, args.out)
    print(f"Timing rows: {timing_rows}, telemetry rows: {plot_rows}, "
          f"dropped (last TD): {dropped}, parse failures: {failures}")
    print(f"Flash sessions: {sessions}")
    if last_te is not None:
        print("Last TE", *last_te)
    if sysid_rows:
        print(f"System-identification rows: {sysid_rows}, dropped (last SD): {sysid_dropped}")


if __name__ == "__main__":
    main()
