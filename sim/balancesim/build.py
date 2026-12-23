"""I build the host plant and three controller modules."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
EXT = ".dll" if os.name == "nt" else ".so"


def build():
    out = OUT / "build"
    out.mkdir(parents=True, exist_ok=True)
    # Unused peripheral and RTOS headers included by ax_robot.h.
    for name in ("ax_ursc FreeRTOS task queue timers semphr ax_sys ax_delay ax_led "
                 "ax_uart1 ax_uart2 ax_mpu6050 OLED").split():
        (out / (name + ".h")).touch()
    cc = shlex.split(os.getenv("CC", ""))
    if not cc:
        compiler = shutil.which("gcc") or shutil.which("cc")
        cc = [compiler] if compiler else [sys.executable, "-m", "ziglang", "cc"]
    flags = ["-std=c11", "-O3", "-ffp-contract=off", "-shared", "-DAX_IMU_BUS=0",
             "-Icore", "-Ishim", "-Iout/build", "-I../STM32/Robot",
             "-I../STM32/Driver", "-I../STM32/Driver/ax_mpu6050"]
    link = [] if os.name == "nt" else ["-lm", "-ldl", "-Wl,-z,defs"]
    if os.name != "nt":
        flags += ["-fPIC", "-fvisibility=hidden"]
    firmware = ["shim/controller.c", "../STM32/Robot/ax_robot.c"]
    shaped = firmware + ["-DAX_CMD_SHAPE=1"]
    for name, sources in [
        ("plant", ["core/plant.c", "core/sil.c"]),
        ("stock", firmware + ["-DAX_CMD_SHAPE=0"]),
        ("normal", shaped),
        ("sysid", shaped + ["-DAX_SYSID_LOG=1", "-DAX_SYSID_EXCITE=1", "-DAX_BT_LINK=0"]),
    ]:
        target = out / (name + EXT)
        subprocess.run(cc + flags + sources + link + ["-o", str(target)], cwd=ROOT, check=True)
        print("built", target.name)


if __name__ == "__main__":
    build()
