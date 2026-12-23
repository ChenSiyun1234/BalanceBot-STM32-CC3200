"""I stand at the PC end of the Bluetooth module: what I say to the cart in each case, and what must come back.

Requests are built and answers are read with tools/cart_link.py, so both ends of the protocol are the real ones.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cart_link import FAST_BAUD, LEAD, WAKE, decode, frame, unframe

LINKED = ("sysid", "link")          # builds with AX_BT_LINK


def ask(*requests):
    return b"".join(LEAD + frame("$" + request) for request in requests)


CHANGES = ask("vKp=2450", "vKp=20001", "nothing") + b"$mid=5*0000\n"
# Seconds since power-on. The scheduler starts at 1.7 s with the ICM-42688 and at 2.7 s without an MPU-6050.
TALK = {
    "sysid": [(2.9, ask("?")), (3.6, CHANGES), (3.8, ask("state=10") + b"f")],
    "link": [(2.0, ask("?")), (2.1, WAKE), (2.3, ask("?")), (2.5, CHANGES), (2.6, ask("state=10", "log=1")),
             (2.8, b"F"), (3.2, b"S"), (3.4, ask("log=2"))],
    "module": [],
}
SECONDS = {"flash": 4, "three": 4, "sysid": 4.6, "link": 5.8, "module": 2.5}
RATE = {"link": FAST_BAUD}          # the module's data rate, 9600 otherwise


def write(case, path):
    talk = TALK.get(case, [(3.0, ask("?"))])
    path.write_text("".join(f"{round(t * 1e6)} {data.hex()}\n" for t, data in talk))


def check(case, heard):
    if case == "module":
        # The model rejects the first command, as the real one often does.
        want = b"AT\r\nAT\r\nAT+UART?\r\nAT+UART=115200,0,0\r\n"
        return [] if heard == want else [f"module: heard {heard}"]
    if case not in LINKED:
        return [f"bluetooth: this build must stay silent, heard {heard[:40]}"] if heard else []

    bad = []

    def expect(ok, text):
        if not ok:
            bad.append("bluetooth: " + text)

    lines = heard.split(b"\n")[:-1]         # the run can end inside a line
    messages = [decode(body) if body else None for body in map(unframe, lines)]
    expect(None not in messages, f"{messages.count(None)} damaged lines")
    messages = [m for m in messages if m]
    listed = [data for kind, data in messages if kind == "P"]
    info = next((data for kind, data in messages if kind == "I"), {})
    errors = [data for kind, data in messages if kind == "E"]
    states = [data for kind, data in messages if kind == "T"]
    names = [name for name, _ in listed]
    expect(names[:4] == ["bKp", "bKd", "vKp", "vKi"] and names[17:20] == ["test", "state", "log"], f"parameters {names}")
    expect(info.get("baud") == str(RATE.get(case, 9600)) and info.get("board") == "1", f"info {info}")
    expect([p.value for name, p in listed if name == "vKp"] == [2300, 2450], "vKp was not set once")
    expect(errors == [("vKp", "range"), ("nothing", "unknown"), ("?", "crc")], f"errors {errors}")
    expect(len(states) >= 6 and all(s.mid == states[0].mid for s in states), f"{len(states)} state lines")
    expect({s.vx for s in states} >= {250}, "the letter F did not reach the drive target")
    if case == "link":
        expect(all(7300 < s.vin_mv < 7500 for s in states), "battery voltage")
        kinds = [kind for kind, _ in messages]
        start = kinds.index("F") if "F" in kinds else len(kinds)
        live, stored = ([data for kind, data in part if kind == "S"] for part in (messages[:start], messages[start:]))
        for name, rows, least in (("live", live, 140), ("stored", stored, 100)):
            gaps = sum((b[0] - a[0]) % 65536 != 1 for a, b in zip(rows, rows[1:]))
            expect(len(rows) >= least and not gaps, f"{name}: {len(rows)} control steps with {gaps} gaps")
        expect({row[8] for row in live} == {0, 250}, "drive target in the control steps")
        sent = {row[0]: row for row in live}
        both = [row for row in stored if row[0] in sent]
        expect(len(both) >= 100 and all(row == sent[row[0]] for row in both), "the flash holds other values than I heard live")
        ends = [data for kind, data in messages if kind == "L"]
        expect(len(ends) == 1 and ends[0][0] == len(stored), f"end of the recording {ends}, read {len(stored)}")
    return bad
