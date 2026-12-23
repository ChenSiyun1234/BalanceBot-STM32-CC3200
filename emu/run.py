"""I build or load a Rev A ELF and capture a cold boot."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time

from decode import decode
from pins import CASES, PARTS, check
import talk

HERE = Path(__file__).resolve().parent
# "module" is the identification build started with the button of the Bluetooth module held.
BOOTS = (*CASES, "module")


def build(case, directory):
    bus = case[-1] if case.startswith("bus") else "0"
    suffix = {"timing": "_timing", "sysid": "_sysid", "link": "_sysid", "module": "_sysid"}
    target = "balancebot" + suffix.get(case, "")
    flags = [f"-DAX_USE_{p.upper()}={int(p in CASES.get(case, ()))}" for p in PARTS]
    subprocess.run(["cmake", "-S", HERE.parent / "STM32", "-B", directory, "-G", "Ninja",
                    "-DCMAKE_TOOLCHAIN_FILE=cmake/arm-none-eabi.cmake", "-DAX_BOARD=1",
                    f"-DAX_IMU_BUS={bus}", *flags], check=True)
    subprocess.run(["cmake", "--build", directory, "--target", target], check=True)
    return directory / (target + ".elf")


DEVICES = {"gpioPortA": 0x40010800, "gpioPortB": 0x40010c00, "gpioPortC": 0x40011000,
           "gpioPortD": 0x40011400, "afio": 0x40010000, "exti": 0x40010400,
           "timer1": 0x40012c00, "timer2": 0x40000000, "timer3": 0x40000400,
           "timer4": 0x40000800, "usart1": 0x40013800, "usart2": 0x40004400,
           "usart3": 0x40004800, "i2c1": 0x40005400, "i2c2": 0x40005800, "dma1": 0x40020000}


def capture(case, elf, out, seconds, volts):
    symbols = {}
    for line in subprocess.check_output(["arm-none-eabi-nm", "--defined-only", elf], text=True).splitlines():
        addr, kind, name = line.split(maxsplit=2)
        if kind != "W":
            symbols[name] = int(addr, 16)
    script = [f'include @{HERE.as_posix()}/models/RevA.cs', 'mach create "reva"',
              f'machine LoadPlatformDescription @{HERE.as_posix()}/reva.repl',
              f'sysbus LoadELF @{elf.resolve().as_posix()}',
              f'usart1 CreateFileBackend @{out}/uart.txt true',
              f'board Open @{out}/writes', 'logLevel 3']
    for channel, voltage in zip((0, 1, 9), volts):
        script.append(f"board Input {channel} {round(voltage * 4095 / 3.3)}")
    for name, address in DEVICES.items():
        if name.startswith("gpio"):
            for offset in (0, 4):
                script.append(f"sysbus WriteDoubleWord {address+offset:#x} 0x44444444")
        script.append(f"board Watch {name} {address:#x}")
    talk.write(case, Path(out) / "talk.txt")
    script.append(f"board Bluetooth usart2 {talk.RATE.get(case, 9600)} {str(case == 'module').lower()} "
                  f"@{out}/talk.txt @{out}/bluetooth.bin")
    # I use the SPL mask only to distinguish a floating input write from an untouched pin.
    mark = ("self.GetMachine()['sysbus.board'].Mark(self.GetRegister(0).RawValue, "
            "self.GetMachine()['sysbus'].ReadWord(self.GetRegister(1).RawValue))")
    script.append(f'cpu AddHook {symbols["GPIO_Init"]:#x} "{mark}"')
    if "mpu_init" in symbols:
        script.append(f"""cpu AddHook {symbols['mpu_init']:#x} "self.GetMachine()['sysbus.board'].MpuAttempt()" """)
    if "DMA1_Channel1_IRQHandler" in symbols:
        handler = symbols["DMA1_Channel1_IRQHandler"]
        script.append(f"""cpu AddHook {handler:#x} "self.GetMachine()['sysbus.board'].Handler(11)" """)
    for mips, duration in [(2, min(seconds, 1.45)), (50, seconds - 1.45)]:
        if duration > 0:
            script.extend([f"cpu PerformanceInMips {mips}", f'emulation RunFor "{duration:.6f}"'])
    reads = {key: symbols[key] for key in ("xSchedulerRunning", "xTickCount", "g_balance_isr_cnt",
             "ax_icm_ready", "zeroed", "ax_log_state", "g_imu_bus_errors", "ax_dmp_ready", "g_dmp_data_cnt")
             if key in symbols}
    script.append(f'''board Close
python
"""
b = self.Machine["sysbus"]
f = open("{out}/snapshot", "w")
for key, addr in {reads!r}.items():
    read = b.ReadByte if key in ("ax_icm_ready", "zeroed", "ax_log_state", "ax_dmp_ready") else b.ReadDoubleWord
    f.write("%s %d\\n" % (key, read(addr)))
for irq in range(60):
    if b.ReadDoubleWord(0xe000e100 + irq // 32 * 4) & (1 << (irq % 32)):
        f.write("irq%d %d\\n" % (irq, b.ReadByte(0xe000e400 + irq) >> 4))
f.write("bt_rate %d\\n" % b.ReadWord(0x0800fc14))
f.write("pc %d\\n" % self.Machine["sysbus.cpu"].PC.RawValue)
f.close()
"""''')
    (Path(out) / "snapshot").unlink(missing_ok=True)
    script_file = Path(out) / "boot.resc"
    script_file.write_text("\n".join(script) + "\n")
    log_path = Path(out) / "renode.log"
    with log_path.open("w") as log:
        subprocess.run([os.environ.get("RENODE", "renode"), "--disable-xwt", "--console",
                        "--plain", "-e", f"include @{script_file.as_posix()}; quit"],
                       stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, check=True)
    if not (Path(out) / "snapshot").exists() or "[ERROR]" in log_path.read_text(errors="replace"):
        raise RuntimeError(f"Renode capture failed, see {log_path}")


def report(case, out, elapsed, seconds, volts):
    with (out / "writes").open() as trace:
        d = decode(trace, (out / "snapshot").read_text().splitlines())
    d.update(case=case, seconds=seconds, wall_seconds=round(elapsed, 3), volts=volts)
    heard = (out / "bluetooth.bin").read_bytes()
    d["errors"] = ([] if case == "module" else check(d)) + talk.check(case, heard)
    (out / "report.json").write_text(json.dumps(d, indent=2) + "\n")
    return d


def boot(case, out, elf=None, seconds=None, volts=None):
    out.mkdir(parents=True, exist_ok=True)
    if volts is None:
        volts = (0 if case == "usb" else 7.4 / 11, 1.65, 1.65)
    if elf is None:
        elf = build(case, out / "build")
    if seconds is None:
        seconds = talk.SECONDS.get(case, 3.5)
    start = time.monotonic()
    capture(case, elf, out.resolve().as_posix(), seconds, volts)
    return report(case, out, time.monotonic() - start, seconds, volts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=BOOTS, default="bus0")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--volts", nargs=3, metavar=("PA0", "PA1", "PB1"), type=float)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--elf", type=Path)
    source.add_argument("--build-only", action="store_true")
    args = parser.parse_args()
    if args.seconds is not None and not 0 < args.seconds < float("inf"):
        parser.error("expected a positive duration")
    if args.volts and not all(0 <= v <= 3.3 for v in args.volts):
        parser.error("ADC inputs must be in [0, 3.3] V")
    if args.build_only:
        build(args.case, args.out / "build")
    else:
        result = boot(args.case, args.out, args.elf, args.seconds, args.volts)
        print(args.out / "report.json", result["drivers"], result["errors"])
