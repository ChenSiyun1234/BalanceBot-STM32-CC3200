"""Run tools/cart_link.py against the cart's own link code, with every bit of the serial line simulated.

    python tools/host_tests/test_cart_link.py        (CC selects the compiler)
"""

import csv
from contextlib import redirect_stderr, redirect_stdout
import ctypes
import io
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import cart_link
from cart_link import CartLink, LinkError, frame

HEADERS = "ax_ursc FreeRTOS task queue timers semphr ax_sys ax_delay ax_led ax_uart1 ax_uart2 ax_mpu6050 OLED"
TICK = 0.02


def build(directory):
    for name in HEADERS.split():
        (directory / f"{name}.h").touch()
    compiler = shlex.split(os.getenv("CC", "")) or [shutil.which("cc") or shutil.which("gcc")]
    if not compiler[0]:
        compiler = [sys.executable, "-m", "ziglang", "cc"]
    library = directory / ("link_cart" + (".dll" if os.name == "nt" else ".so"))
    folders = ("sim/shim", "STM32/Robot", "STM32/Driver", "STM32/Driver/ax_mpu6050", "STM32/Driver/ax_w25q")
    subprocess.run([*compiler, "-std=gnu11", "-O1", "-Wall", "-Wno-pointer-to-int-cast", "-shared",
                    *([] if os.name == "nt" else ["-fPIC"]),
                    "-DAX_BOARD=1", "-DAX_USE_FLASH=1", "-DAX_SYSID_LOG=1", "-DAX_SYSID_EXCITE=1", f"-I{directory}",
                    *(f"-I{ROOT / folder}" for folder in folders),
                    str(ROOT / "tools/host_tests/link_cart.c"), "-lm", "-o", str(library)], check=True)
    return library


def sample_line(data, sender, receiver):
    """Send bytes back to back at one baud rate, receive them at another. Yields (byte, framing error)."""
    bits = [bit for c in data for bit in (0, *(c >> i & 1 for i in range(8)), 1)]
    level = lambda t: bits[int(t * sender)] if t * sender < len(bits) else 1
    t, end, step = 0.0, len(bits) / sender, 1 / receiver / 16
    while t < end:
        if level(t) or (t > 0 and not level(t - step)):     # a start bit is a falling edge
            t += step
            continue
        got = [level(t + (i + 0.5) / receiver) for i in range(10)]
        yield sum(bit << i for i, bit in enumerate(got[1:9])), not got[9]
        t += 9.5 / receiver


class Cart:
    """The library on the far side of a Bluetooth module, as a pyserial port. Reading passes 20 ms."""

    def __init__(self, library, copy, module_baud=9600):
        shutil.copy(library, copy)                          # a fresh set of static variables
        self.lib = ctypes.CDLL(str(copy))
        self.lib.transmit.argtypes = ctypes.c_double, ctypes.c_void_p
        self.module_baud, self.time, self.queue = module_baud, 0.0, bytearray()
        self.off = False
        self.in_waiting = 4096
        self.sent = bytearray()

    def value(self, name, kind=ctypes.c_uint32):
        return kind.in_dll(self.lib, name).value

    def write(self, data):
        self.sent += data
        self.queue += data
        return len(data)

    def read(self, size=4096):
        self.time += TICK
        if self.off:
            self.queue.clear()
            return b""
        room = int(self.module_baud / 10 * TICK)
        burst, self.queue = self.queue[:room], self.queue[room:]
        baud = self.value("cart_baud")
        if baud == self.module_baud:
            for c in burst:
                self.lib.receive(c, 0)
        else:
            for c, bad in sample_line(burst, self.module_baud, baud):
                self.lib.receive(c, int(bad))
        self.lib.tick()
        out = ctypes.create_string_buffer(256)
        n = self.lib.transmit(TICK, out)
        assert n <= size
        if self.value("cart_baud") != self.module_baud:
            return bytes(c for c, bad in sample_line(out.raw[:n], self.value("cart_baud"), self.module_baud) if not bad)
        return out.raw[:n]

    def clock(self):
        return self.time

    def run(self, seconds):
        received = b""
        for _ in range(round(seconds / TICK)):
            received += self.read()
        return received


def expect_error(action, text):
    try:
        action()
    except LinkError as exc:
        assert text in str(exc), exc
    else:
        raise AssertionError(f"expected an error with {text!r}")


def check_parameters(cart):
    link = CartLink(cart, cart.clock)
    info = link.connect()
    assert info == dict(link="1", board="1", baud="9600", hz="200", cfg="0", flash="1"), info
    assert list(link.params) == ("bKp bKd vKp vKi tKp tKd dead mid vOn tOn vSign midcal "
                                 "shape accel tau ffA ffV test state log").split(), list(link.params)
    assert link.params["vKp"].value == cart.lib.get(b"vKp")
    assert link.request("vKp", 2450).value == 2450 == cart.lib.get(b"vKp")
    assert link.request("mid", -123).value == -123 == cart.lib.get(b"mid")
    assert link.request("vSign", -1).value == -1 == cart.lib.get(b"vSign")
    assert link.request("test", 0).value == 0 == cart.lib.get(b"test")
    expect_error(lambda: link.request("vKp", 20001), "outside 0..20000")
    expect_error(lambda: link.request("vSign", 0), "outside -1..1")
    expect_error(lambda: link.request("nothing", 1), "no parameter called nothing")
    assert cart.lib.get(b"vKp") == 2450 and cart.lib.get(b"vSign") == -1

    # A damaged request changes nothing and none of its letters reaches the commands.
    cart.write(b"$vKp=1000*0000\n$FBMW" + b"F" * 60 + b"\n")
    reply = cart.run(0.5)
    assert reply.count(b"E ? crc") == 2, reply
    assert cart.lib.get(b"vKp") == 2450 and cart.lib.get(b"vx") == 0
    # A request cut short is dropped, and the letter after it works.
    cart.write(b"$vKp=1")
    cart.run(0.4)
    link.letters("F")
    cart.run(0.1)
    assert cart.lib.get(b"vx") == 250
    link.letters("S")
    cart.run(0.1)
    assert cart.lib.get(b"vx") == 0

    link.save()
    assert cart.lib.get(b"saved_vKp") == 2450 and link.info["cfg"] == "2"
    print("parameters: list, read, set, limits, damaged and cut requests, letters, save")


def check_state(cart, directory):
    link = CartLink(cart, cart.clock)
    link.connect()
    with redirect_stdout(io.StringIO()) as screen:
        count = cart_link.watch(link, 12, directory / "run")
    assert "7.40 V" in screen.getvalue()
    assert 110 <= count <= 121, count
    rows = list(csv.DictReader((directory / "run_state.csv").open()))
    assert len(rows) == count and {row["vin_mv"] for row in rows} == {"7400"}
    assert not link.damaged
    link.connect()
    link.request("state", 10)
    quiet = cart.run(4), cart.run(2), cart.run(2)
    assert b"T" in quiet[0] and not quiet[2], quiet[2]
    expect_error(lambda: cart_link.record(link, directory / "slow", 1), "too slow")
    print(f"state: {count} lines in 12 s at 9600 baud, silent 5 s after the last request")


def check_baud(cart):
    """The module and the cart start at different rates."""
    link = CartLink(cart, cart.clock)
    info = link.connect()
    assert int(info["baud"]) == cart.module_baud == cart.value("cart_baud")
    assert cart.lib.get(b"vx") == 0 and cart.lib.get(b"log_state") == 3
    other = 9600 if cart.module_baud == cart_link.FAST_BAUD else cart_link.FAST_BAUD
    # No request may act as a command while the cart listens at the wrong rate.
    before = link.params
    for request in ("$state", "$log", "$vKp=2400", "$mid=-30", *(f"$state={n}" for n in range(51))):
        cart.lib.restart(other)
        cart.write(cart_link.LEAD + frame(request) + cart_link.LEAD + frame("$log"))
        cart.run(1.5)
        assert cart.lib.get(b"mid") == before["mid"].value and cart.lib.get(b"vx") == 0, request
    link.connect()
    assert link.params == before
    print(f"baud: found a module at {cart.module_baud} from {other}")


def check_record(cart, directory):
    link = CartLink(cart, cart.clock)
    link.connect()
    rows, missing, dropped = cart_link.record(link, directory / "live", 20)
    assert rows >= 3950 and (missing, dropped, link.damaged) == (0, 0, 0), (rows, missing, dropped, link.damaged)
    table = list(csv.reader((directory / "live_sysid.csv").open()))
    assert tuple(table[0]) == cart_link.SYSID_COLUMNS
    assert table[1][3:] == ["1000", "-1", "2", "-3600", "3600", "35", "-250", "60"], table[1]
    seq = [int(row[1]) for row in table[1:]]
    assert seq == list(range(seq[0], seq[0] + rows)) and all(int(row[2]) == -int(row[1]) for row in table[1:])
    assert 19 < float(table[-1][0]) <= 20.1

    # The cart is reset in the middle of a recording and comes back at its starting rate.
    link = CartLink(cart, cart.clock)
    link.connect()
    link.wanted = {"log": 1}
    link.wait(lambda e: False, 2)
    cart.off = True
    link.wait(lambda e: False, 1)
    cart.off = False
    cart.lib.restart(9600)
    assert link.wait(lambda e: e.kind == "S", 8), "no samples after a reset"
    print(f"record: {rows} control steps in 20 s at 115200 baud without a gap, and again after a reset")


def check_fetch(cart, directory):
    ctypes.c_uint32.in_dll(cart.lib, "flash_left").value = 3000
    link = CartLink(cart, cart.clock)
    link.connect()
    rows, _, dropped = cart_link.record(link, directory / "flash", fetch=True)
    assert (rows, dropped, cart.lib.get(b"log_state")) == (3000, 3, 3), (rows, dropped)
    table = list(csv.reader((directory / "flash_sysid.csv").open()))[1:]
    assert [int(row[2]) for row in table] == list(range(3000))
    took = float(table[-1][0]) - float(table[0][0])
    rows, *_ = cart_link.record(link, directory / "part", 1, fetch=True)
    cart.run(0.2)
    assert 0 < rows < 3000 and cart.lib.get(b"log_state") == 3
    print(f"fetch: 3000 recorded steps in {took:.1f} s, and a cancelled fetch goes back to recording")


def check_module_setup(library, directory):
    """The button routine against an HC-05 in AT mode, then with no module answering."""
    step_type = ctypes.CFUNCTYPE(None)
    for before, after, saved in ((9600, 115200, False), (9600, 115200, True), (115200, 9600, False), (None, None, False)):
        cart = Cart(library, directory / f"setup{before}{saved}{library.suffix}")
        if saved:                                   # a cart that already holds saved gains
            for slot, value in enumerate((0xB6C9, 950, 50, 2222, 4400, 1000, 5000, 0, -1, 120, 0xFFFF)):
                cart.lib.store(slot, value)
            cart.lib.restart(0)
            assert cart.value("cart_baud") == 9600 and cart.lib.get(b"vKp") == 2222
        state = dict(baud=before, heard=b"", first=True)

        def step():
            out = ctypes.create_string_buffer(256)
            count = cart.lib.transmit(0.001, out)
            state["heard"] += out.raw[:count]
            line, end, rest = state["heard"].partition(b"\r\n")
            if not end or before is None:
                return
            state["heard"] = rest
            assert cart.value("cart_baud") == 38400
            if state["first"]:                      # an HC-05 often rejects the first command
                state["first"] = False
                answer = b"ERROR:(0)\r\n"
            elif line == b"AT":
                answer = b"OK\r\n"
            elif line == b"AT+UART?":
                answer = b"+UART:%d,0,0\r\nOK\r\n" % state["baud"]
            else:
                assert line == b"AT+UART=%d,0,0" % after, line
                state["baud"] = after
                answer = b"OK\r\n"
            for c in answer:
                cart.lib.receive(c, 0)

        stopped = cart.lib.setup_module(step_type(step))
        assert state["baud"] == after and stopped == (before is not None)
        if before is None:
            assert cart.value("cart_baud") == 9600 and cart.value("cart_ms") <= 300
        else:
            screen = bytes((ctypes.c_char * 85).in_dll(cart.lib, "oled"))
            assert b"is now at" in screen[17:34] and b"%06d baud" % after in screen[34:51], screen
            # After the power cycle the first key pressed on a phone works, and the gains are still there.
            cart.module_baud = after
            cart.lib.restart(0)
            cart.write(b"F")
            cart.run(0.1)
            assert cart.lib.get(b"vx") == 250 and cart.lib.get(b"saved_rate") == after // 100
            if saved:
                assert cart.lib.get(b"saved_vKp") == 2222 and cart.lib.get(b"saved_magic") == 0xB6C9
                for letter, magic in ((b"W", 0xB6C9), (b"Z", 0xFFFF)):
                    cart.write(letter)
                    cart.run(0.1)
                    assert cart.lib.get(b"saved_magic") == magic and cart.lib.get(b"saved_rate") == 1152, letter
    print("module: 9600 to 115200, back to 9600, and 0.3 s at most without a module in AT mode")


def main():
    # Progress lines of the tool go nowhere, only the results below are printed.
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder, redirect_stderr(io.StringIO()):
        directory = Path(folder)
        library = build(directory)
        names = iter(range(100))
        carts = []

        def cart(baud=9600):
            carts.append(Cart(library, directory / f"cart{next(names)}{library.suffix}", baud))
            cart_link.sleep = carts[-1].run
            return carts[-1]

        check_parameters(cart())
        check_state(cart(), directory)
        check_baud(cart(115200))
        slow = cart(9600)
        slow.lib.restart(115200)
        check_baud(slow)
        check_record(cart(115200), directory)
        check_fetch(cart(115200), directory)
        check_module_setup(library, directory)


if __name__ == "__main__":
    main()
