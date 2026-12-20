"""Compare both directions against physical values independent of the DBC."""
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import cantools


ROOT = Path(__file__).resolve().parents[2]
WHEEL = 3.1416 * 66 * 200 / 2496
CASES = [
    ("Motion", 0x200, 20, "Tilt TiltRate WheelLeft WheelRight", [
        (-327.68, 1998.787, -32768 * WHEEL, -32767 * WHEEL),
        (327.67, -1998.848, 32767 * WHEEL, 32768 * WHEEL),
        (-12.34, 567 * 0.061, -12 * WHEEL, -34 * WHEEL),
    ]),
    ("Motors", 0x201, 20, "PwmLeft PwmRight Armed Fell TestRunning", [
        (-3600, 3600, 1, 0, 0), (3600, -3600, 0, 1, 0), (123, -456, 0, 0, 1),
    ]),
    ("Power", 0x202, 100, "Battery CurrentA CurrentB", [
        (0, -32.768, 32.767), (65.535, 32.767, -32.768), (7.812, -0.567, 0.901),
    ]),
    ("Heartbeat", 0x203, 1000, "Uptime TxErrors RxErrors LastError BusOff Dropped", [
        (0, 0, 0, 0, 0, 0), (0xffffff, 255, 255, 7, 1, 65535), (0x123456, 128, 17, 3, 0, 9876),
    ]),
    ("Drive", 0x100, 20, "Forward Turn Counter", [
        (-700, 60, 0), (700, -60, 255), (250, -37, 123),
    ]),
]


def main():
    db = cantools.database.load_file(ROOT / "STM32/Driver/ax_can/balancebot.dbc")
    vectors = []
    for row in range(3):
        for name, frame_id, period, signals, values in CASES:
            msg = db.get_message_by_name(name)
            assert msg.frame_id == frame_id and not msg.is_extended_frame
            assert msg.length == 8 and msg.cycle_time == period
            assert all(s.byte_order == "little_endian" for s in msg.signals)
            expected = dict(zip(signals.split(), values[row], strict=True))
            vectors.append((msg, expected, msg.encode(expected)))

    compiler = [sys.executable, "-m", "ziglang", "cc"] if os.name == "nt" else ["cc"]
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "codec.exe"
        subprocess.run(compiler + ["-O1", "-DCAN_DBC", "-ISTM32/Robot", "tools/host_tests/test_can.c",
                                   "-lm", "-o", str(exe)], cwd=ROOT, check=True)
        reference = "".join(data.hex() + "\n" for _, _, data in vectors)
        result = subprocess.run([str(exe)], input=reference, stdout=subprocess.PIPE, text=True, check=True)

    for line, (msg, expected, reference) in zip(result.stdout.splitlines(), vectors, strict=True):
        frame_id, payload = line.split()
        assert int(frame_id) == msg.frame_id
        data = bytes.fromhex(payload)
        decoded = msg.decode(data)
        for key, value in expected.items():
            assert math.isclose(decoded[key], value, abs_tol=1e-9), (msg.name, key, decoded[key], value)
        assert data == reference, (msg.name, data, reference)
    print(f"CAN DBC OK: {len(CASES)} messages, {len(vectors)} vectors each way, physical values and bytes")


if __name__ == "__main__":
    main()
