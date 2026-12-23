"""Watch, tune and record the cart over Bluetooth, with no cable.

    python tools/cart_link.py ports
    python tools/cart_link.py show
    python tools/cart_link.py set vKp=2400 mid=-30 --save
    python tools/cart_link.py watch [--out run]
    python tools/cart_link.py record --out run [--seconds 60]
    python tools/cart_link.py fetch --out run

The port is found by itself when one paired serial device exists, otherwise pass --port COM7.
watch and record take typed lines while they run: vKp=2400 sets a parameter, vKp or ? shows them,
anything else goes to the cart as single-letter commands (F, S, W, G ...), and quit ends it.
record writes <out>_sysid.csv, the file timing_capture.py writes, plus <out>_params.json.
The cart needs firmware built with AX_BT_LINK=1. STM32/Robot/ax_link.h describes the messages.
"""

import argparse
import base64
import binascii
from collections import deque, namedtuple
import csv
from importlib.util import find_spec
import json
from pathlib import Path
import queue
import re
import struct
import sys
import threading
from time import perf_counter, sleep, strftime

from timing_capture import SYSID_COLUMNS, positive_seconds

STATE_FIELDS = ("ms", "tilt", "gyro", "vel_l", "vel_r", "pwm_l", "pwm_r", "vin_mv",
                "mid", "flags", "vx", "vw", "distance", "dropped")
State = namedtuple("State", STATE_FIELDS)
STATE = struct.Struct("<HhhhhhhHhHhhHH")
SAMPLE = struct.Struct("<H6hH2h")          # the fields of SYSID_COLUMNS after t_host
Param = namedtuple("Param", "value low high")
Event = namedtuple("Event", "t kind data")  # t in seconds since the link was opened

FLAGS = {1: "armed", 2: "velocity", 4: "turn", 8: "midcal", 16: "avoiding", 32: "shaping"}
SETTINGS = ("code defaults", "loaded", "saved", "SAVE FAILED")
STREAMS = ("state", "log")
FAST_BAUD = 115200

# At the wrong baud rate these are framing errors for the cart, and it ignores them at the right one.
LEAD = b"\xc0" * 12        # in front of a request, so that a garbled one cannot pass for a command
WAKE = b"\xc0" * 96        # enough errors to make the cart try its other rate


class LinkError(Exception):
    pass


def frame(body):
    data = body.encode("ascii")
    return data + b"*%04X\n" % binascii.crc_hqx(data, 0xFFFF)


def unframe(line):
    """Return the body of a received line, or None if it is damaged."""
    body, star, crc = line.rstrip(b"\r\n").rpartition(b"*")
    if not star or not re.fullmatch(rb"[0-9A-F]{4}", crc) or int(crc, 16) != binascii.crc_hqx(body, 0xFFFF):
        return None
    return body.decode("ascii", "replace")


def decode(body):
    """Return (kind, data) for the body of a message from the cart, None if it makes no sense."""
    try:
        if body[0] in "ST":
            raw = base64.b64decode(body[1:] + "=" * (-len(body[1:]) % 4), validate=True)
            return ("S", SAMPLE.unpack(raw)) if body[0] == "S" else ("T", State(*STATE.unpack(raw)))
        kind, *fields = body.split()
        if kind == "P":
            name, *numbers = fields
            return kind, (name, Param(*map(int, numbers)))
        if kind == "I":
            return kind, dict(field.split("=") for field in fields)
        if kind == "E":
            name, reason = fields
            return kind, (name, reason)
        if kind == "F":
            session, = map(int, fields)
            return kind, session
        if kind == "L":
            records, dropped = map(int, fields)
            return kind, (records, dropped)
    except (ValueError, IndexError, TypeError, struct.error):
        pass
    return None


class CartLink:
    """The protocol on top of an open pyserial port (or anything with read, write and in_waiting)."""

    def __init__(self, port, clock=perf_counter):
        self.port, self.clock = port, clock
        self.start = clock()
        self.params, self.info = {}, {}
        self.wanted = {}            # streams to keep running, e.g. {"state": 10}
        self.damaged = 0            # received lines that failed the CRC
        self.pending = b""
        self.events = deque()
        self.heard = self.due = self.start
        self.woken = False

    def send(self, name, value=None):
        self.port.write(LEAD + frame(f"${name}" if value is None else f"${name}={value}"))

    def letters(self, text):
        """The single-letter commands of the phone app."""
        self.port.write(text.encode("ascii"))

    def poll(self):
        """Read what has arrived and keep the wanted streams going. Returns the new events."""
        now = self.clock()
        if self.wanted and now >= self.due:
            # Silence means the cart was reset and may be back at its starting rate.
            self.woken = now - self.heard > 1.5 and not self.woken
            if self.woken:
                self.port.write(WAKE)
                self.due = now + 0.25
            else:
                for name, value in self.wanted.items():
                    known = self.params.get(name)
                    self.send(name, None if known and known.value == value else value)
                self.due = now + 1
        chunk = self.port.read(min(self.port.in_waiting or 1, 4096))
        t = self.clock() - self.start
        *lines, self.pending = (self.pending + chunk).split(b"\n")
        self.pending = self.pending[:256]
        for line in lines:
            body = unframe(line)
            message = decode(body) if body else None
            if message is None:
                self.damaged += 1
                continue
            self.heard = self.clock()
            kind, data = message
            if kind == "P":
                self.params[data[0]] = data[1]
            elif kind == "I":
                self.info = data
            self.events.append(Event(t, kind, data))
        events = list(self.events)
        self.events.clear()
        return events

    def wait(self, match, seconds):
        """Poll until match(event) is true and return that event, or None. The other events stay queued."""
        end = self.clock() + seconds
        kept = []
        found = None
        while found is None and self.clock() < end:
            for event in self.poll():
                if found is None and match(event):
                    found = event
                else:
                    kept.append(event)
        self.events.extendleft(reversed(kept))
        return found

    def connect(self, attempts=6):
        """List every parameter. Switches the cart to the module's baud rate if they differ."""
        for attempt in range(attempts):
            self.params, self.info = {}, {}
            damaged = self.damaged
            if attempt % 2:
                self.port.write(WAKE)
                sleep(0.2)
            self.send("?")
            if self.wait(lambda e: e.kind == "I", 2) and self.damaged == damaged:
                self.events.clear()
                return self.info
        raise LinkError("The cart does not answer. It needs firmware with the Bluetooth link "
                        "(target XTARK_ROBOT_SYSID or balancebot_sysid), and the phone has to be disconnected.")

    def request(self, name, value=None):
        """Read or set one parameter and return it as the cart reports it back."""
        for _ in range(3):
            asked = self.clock() - self.start       # older answers may still be queued
            self.send(name, value)
            event = self.wait(lambda e: e.t > asked and (
                e.kind == "P" and e.data[0] == name and value in (None, e.data[1].value)
                or e.kind == "E" and e.data[0] in (name[:12], "?")), 1)
            if event and event.kind == "P":
                return event.data[1]
            if event and event.data[1] != "crc":
                limits = self.params.get(name)
                raise LinkError(f"{name}={value} is outside {limits.low}..{limits.high}" if limits
                                else f"the cart has no parameter called {name}")
        raise LinkError(f"no answer for {name}")

    def save(self):
        """Store the gains and the midpoint in the settings page, like the W key."""
        self.letters("W")
        sleep(0.2)                  # the cart is deaf while it writes its flash
        info = self.connect()
        if info.get("cfg") != "2":
            raise LinkError("the cart could not write its settings page")

    def stop(self):
        """End both streams. The cart also does this on its own after 5 s without a request."""
        self.wanted = {}
        try:
            for name in STREAMS:
                self.send(name, 0)
        except OSError:
            pass                    # the connection is gone already


def bluetooth_ports():
    """Outgoing Bluetooth serial ports. The incoming ones carry an all-zero device address."""
    from serial.tools import list_ports

    return [port for port in list_ports.comports()
            if re.search(r"BTHENUM.*&(?!0{12})[0-9A-F]{12}_", port.hwid or "", re.IGNORECASE)]


def open_port(name=None):
    if find_spec("serial") is None:
        raise LinkError("pyserial is required. Run pip install pyserial with this Python interpreter.")
    import serial

    if name is None:
        found = bluetooth_ports()
        if len(found) != 1:
            names = ", ".join(port.device for port in found) or "none"
            raise LinkError(f"Paired Bluetooth serial ports: {names}. Pair the HC-05 first, or choose with --port.")
        name = found[0].device
    print(f"Opening {name} ...", file=sys.stderr)
    try:
        # The rate is that of the virtual port. The module's own rate is set in the module.
        return serial.serial_for_url(name, FAST_BAUD, timeout=0.02, write_timeout=2)
    except (serial.SerialException, ValueError) as exc:
        raise LinkError(f"Could not open {name}: {exc}\n"
                        "Is the cart switched on, and is the phone disconnected from it?") from exc


class Keyboard:
    """Lines typed while the cart keeps sending."""

    def __init__(self, source=sys.stdin):
        self.lines = queue.Queue()
        threading.Thread(target=self._read, args=(source,), daemon=True).start()

    def _read(self, source):
        for line in source:
            self.lines.put(line.strip())

    def take(self):
        try:
            return self.lines.get_nowait()
        except queue.Empty:
            return None


def handle(link, line):
    """Act on one typed line. Returns False to finish."""
    if line.lower() in ("quit", "exit"):
        return False
    name, equals, value = (part.strip() for part in line.partition("="))
    if line == "?":
        print_params(link)
    elif name in link.params and (equals or not value):
        try:
            print(f"\n{name} = {link.request(name, int(value) if equals else None).value}")
        except (LinkError, ValueError) as exc:
            print(f"\n{exc}")
    elif re.fullmatch(r"[A-Za-z0-9+-]", line):
        link.letters(line)
    elif line:
        print(f"\n{line!r} is neither a parameter nor a single-letter command")
    return True


def print_params(link):
    print()
    for name, (value, low, high) in link.params.items():
        if name not in STREAMS:
            print(f"  {name:8}{value:7}   {low} .. {high}")
    print("  " + "  ".join(f"{key}={value}" for key, value in link.info.items()))


def describe(state):
    flags = " ".join(name for bit, name in FLAGS.items() if state.flags & bit)
    battery = f"  {state.vin_mv / 1000:.2f} V" if state.vin_mv else ""
    return (f"tilt {state.tilt / 100:+6.2f}  rate {state.gyro * 0.061:+7.1f}  "
            f"speed {state.vel_l:+5d} {state.vel_r:+5d} mm/s  pwm {state.pwm_l:+5d} {state.pwm_r:+5d}{battery}  "
            f"mid {state.mid / 100:+.2f}  settings {SETTINGS[state.flags >> 6 & 3]}  [{flags}]")


def output(out, suffix):
    out = Path(out)
    if out.suffix == ".csv":
        out = out.with_suffix("")
    out.parent.mkdir(parents=True, exist_ok=True)
    return out.with_name(out.name + suffix)


def write_params(link, out):
    with output(out, "_params.json").open("w", encoding="utf-8") as result:
        json.dump({"started": strftime("%Y-%m-%dT%H:%M:%S"), "cart": link.info,
                   "parameters": {k: v.value for k, v in link.params.items() if k not in STREAMS}}, result, indent=2)


def watch(link, seconds=None, out=None, rate=10, keyboard=None):
    """Show the state until the time is up or quit is typed. Returns the number of state lines."""
    count = 0
    file = output(out, "_state.csv").open("w", newline="", encoding="utf-8") if out else None
    try:
        if file:
            write_params(link, out)
            table = csv.writer(file)
            table.writerow(("t_host", *STATE_FIELDS))
        link.wanted = {"state": rate}
        end = None if seconds is None else link.clock() + seconds
        while end is None or link.clock() < end:
            line = keyboard.take() if keyboard else None
            if line is not None and not handle(link, line):
                break
            for event in link.poll():
                if event.kind == "T":
                    count += 1
                    if file:
                        table.writerow((f"{event.t:.6f}", *event.data))
                    print("\r" + describe(event.data) + "   ", end="", flush=True)
    finally:
        if file:
            file.close()
        link.stop()
    print()
    return count


def record(link, out, seconds=None, keyboard=None, fetch=False):
    """Write control steps to <out>_sysid.csv, live or from the flash recorder.
    Returns (rows, steps missing between them, steps the cart dropped)."""
    if "log" not in link.params or link.params["log"].high < (2 if fetch else 1):
        raise LinkError("This firmware has no flash recorder." if fetch
                        else "This firmware does not record control steps. Flash XTARK_ROBOT_SYSID.")
    if not fetch and int(link.info["baud"]) < FAST_BAUD:
        raise LinkError("The Bluetooth module runs at 9600 baud, too slow for 200 steps a second. "
                        "Change it once (STM32/TUNING.en.md, section 3.6), or use watch --out for 10 lines a second.")
    write_params(link, out)
    rows = missing = sessions = dropped = 0
    previous = None
    ended = False
    with output(out, "_sysid.csv").open("w", newline="", encoding="utf-8") as result:
        table = csv.writer(result)
        table.writerow(SYSID_COLUMNS)
        begin = shown = link.clock()
        link.request("log", 2 if fetch else 1)
        # Reading log keeps a fetch alive without asking for a second one.
        link.wanted = {"log": link.params["log"].value} if fetch else {"log": 1, "state": 2}
        try:
            while not ended and (seconds is None or link.clock() - begin < seconds):
                line = keyboard.take() if keyboard else None
                if line is not None and not handle(link, line):
                    break
                for event in link.poll():
                    if event.kind == "S":
                        rows += 1
                        if previous is not None:
                            missing += (event.data[0] - previous - 1) % 65536
                        previous = event.data[0]
                        table.writerow((f"{event.t - begin + link.start:.6f}", *event.data))
                    elif event.kind == "T":
                        dropped = event.data.dropped
                    elif event.kind == "F":
                        sessions += 1
                        previous = None
                    elif event.kind == "L":
                        dropped = event.data[1]
                        ended = True
                    elif fetch and event.kind == "P" and event.data[0] == "log" and not event.data[1].value:
                        ended = True        # the closing line itself was lost
                if link.clock() - shown > 0.5:
                    shown = link.clock()
                    print(f"\r{rows} steps, {missing} missing  ", end="", file=sys.stderr, flush=True)
        except OSError as exc:      # out of range or switched off
            print(f"\nConnection lost ({exc}). Keeping the steps recorded so far.", file=sys.stderr)
        finally:
            link.stop()
    print(file=sys.stderr)
    if fetch:
        print(f"Sessions: {sessions}")
    return rows, missing, dropped


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", help="the module's outgoing COM port, found by itself if there is only one")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ports", help="list paired Bluetooth serial ports")
    commands.add_parser("show", help="print every parameter with its limits")
    change = commands.add_parser("set", help="change parameters by name")
    change.add_argument("changes", nargs="+", metavar="name=value")
    change.add_argument("--save", action="store_true", help="also store them in the cart (the W key)")
    live = commands.add_parser("watch", help="live state, and tuning by typing")
    live.add_argument("--out", help="also write <out>_state.csv")
    live.add_argument("--rate", type=int, default=10, choices=range(1, 51), metavar="1-50",
                      help="lines per second, at most 15 at 9600 baud (default 10)")
    full = commands.add_parser("record", help="record all 200 control steps a second, needs 115200 baud")
    full.add_argument("--out", required=True)
    flash = commands.add_parser("fetch", help="read the flash recorder of the Rev A board")
    flash.add_argument("--out", required=True)
    for timed in (live, full):
        timed.add_argument("--seconds", type=positive_seconds, help="stop by itself (default: until quit)")
    args = parser.parse_args(argv)

    try:
        if args.command == "ports":
            for port in bluetooth_ports():
                print(port.device, port.description)
            return
        with open_port(args.port) as port:
            link = CartLink(port)
            link.connect()
            if args.command == "show":
                print_params(link)
            elif args.command == "set":
                for change in args.changes:
                    name, _, value = change.partition("=")
                    if not re.fullmatch(r"-?\d+", value):
                        raise LinkError(f"expected name=value with a whole number, got {change}")
                    print(f"{name} = {link.request(name, int(value)).value}")
                if args.save:
                    link.save()
                    print("saved")
            elif args.command == "watch":
                watch(link, args.seconds, args.out, args.rate, Keyboard())
            else:
                fetch = args.command == "fetch"
                rows, missing, dropped = record(link, args.out, None if fetch else args.seconds, Keyboard(), fetch)
                print(f"Control steps: {rows}, missing: {missing}, dropped by the cart: {dropped}, "
                      f"damaged lines: {link.damaged}")
                print(output(args.out, "_sysid.csv"))
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
    except (LinkError, OSError) as exc:     # pyserial's SerialException is an OSError
        raise SystemExit(str(exc))


if __name__ == "__main__":
    main()
