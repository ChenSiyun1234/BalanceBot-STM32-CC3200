"""Thin binding. One active controller per process, independent plain plants."""
import ctypes as C
import json
from math import ceil
from operator import index
from time import perf_counter

import numpy as np

from .build import ROOT, OUT, EXT

SPEC = json.loads((ROOT / "params/initial.json").read_text(encoding="utf-8"))
DEFAULT = {k: v["value"] for k, v in SPEC.items()}
DT = 1 / 200
POLICY_SIZE = 12*5 + 12
# Arrive one interrupt past a task tick so the wait shows up in the response.
DRIVE = ((1.005, 250, 0), (6.005, 0, 0))
BUILD = OUT / "build"
TRACE = np.dtype([("seq", "u2"), *[(f, "i2") for f in "tilt gyro enc_a enc_b pwm_l pwm_r".split()],
                  ("flags", "u2"), *[(f, "f8") for f in "left right phi omega theta rate traction normal".split()],
                  *[(f, "i2") for f in "vx vw balance_out velocity_out ref".split()]], align=True)


class Params(C.Structure):
    _fields_ = [(name, C.c_double) for name in (
        "mass wheels height inertia spin radius gravity battery drop resistance gear k efficiency "
        "viscous coulomb stick fresh_delay held_delay latency tilt_bias gyro_bias tilt_noise gyro_noise "
        "substeps force lever duration onset encoder_noise breakaway rotor "
        "slope ripple wavelength bump bump_at bump_length reach rise scrape").split()]

    def __init__(self, **values):
        for name, value in values.items():
            low, high = SPEC[name]["bounds"]
            if not low <= value <= high:
                raise ValueError(f"{name} outside [{low}, {high}]")
        super().__init__(**(DEFAULT | values))


class State(C.Structure):
    _fields_ = [(k, C.c_double) for k in ("phi", "omega", "theta", "rate")]


lib = C.CDLL(str(BUILD / ("plant" + EXT)))
ptr, num, integer = C.c_void_p, C.c_double, C.c_int
lib.plant_slope.argtypes, lib.plant_slope.restype = [C.POINTER(Params), num], num
lib.sim_create.restype = ptr
lib.sim_module.argtypes, lib.sim_module.restype = [ptr], ptr
lib.sim_reset.argtypes = [ptr, C.c_char_p, State, integer, integer, integer, C.c_uint32]
for fn, types in [(lib.sim_set, [ptr, C.POINTER(Params)]), (lib.sim_destroy, [ptr]),
                  (lib.plant_grip, [ptr, num, num, C.POINTER(num), C.POINTER(num)]),
                  (lib.sim_motor, [C.POINTER(Params), integer, ptr, ptr, ptr]),
                  (lib.sim_step, [ptr, integer, ptr]), (lib.sim_plain, [ptr, integer, num])]:
    fn.argtypes, fn.restype = types, None


class Plant(C.Structure):
    _fields_ = [("p", Params), ("x", State), ("side", integer)]

    def step(self, n=1, pwm=0):
        lib.sim_plain(C.byref(self), n, pwm)
        return self.x

    def slope(self, s):
        return lib.plant_slope(C.byref(self.p), s)

    def grip(self, pwm=0):
        traction, normal = num(), num()
        lib.plant_grip(C.byref(self), pwm, 0, C.byref(traction), C.byref(normal))
        return traction.value, normal.value


def _int16(value):
    value = index(value)
    if not -32768 <= value <= 32767:
        raise ValueError(f"{value} outside int16 range")
    return value


def run(scenario="rest", params=None, *, steps=None, initial=None, polarity=1, seed=1, trace=True,
        first_fresh=True, schedule=None, command_period=4, gains=None, module=None, law=None,
        policy=None):
    """Run from power-up. A push uses the force schedule in the parameter file.

    Apply (arrival_s, vx, vw), (arrival_s, letter) or (arrival_s, "name=value") on the
    first task tick at or after arrival. sysid_drive sends G unless a schedule is supplied.
    command_period counts interrupts. Use 1 for direct interrupt updates.
    """
    length = {"rest": 1000, "push": 1200, "motor": 6701, "prbs": 14000, "drive": 2004,
              "sysid_drive": 4800}[scenario]
    n = length if steps is None else steps
    if schedule is None:
        schedule = {"drive": DRIVE, "sysid_drive": [(1., "G")]}.get(scenario, ())
    command_period = index(command_period)
    if command_period < 1:
        raise ValueError("command_period must be positive")
    if module is None:
        module = "sysid" if scenario in ("motor", "prbs", "sysid_drive") else "normal"
    p = Params(**(params or {}))
    if scenario != "push":
        p.force = 0
    rows = np.empty(n, dtype=TRACE) if trace else None
    s = lib.sim_create()
    if not s:
        raise MemoryError
    try:
        lib.sim_set(s, C.byref(p))
        path = str(BUILD / (module + EXT)).encode()
        if lib.sim_reset(s, path, initial or State(), scenario == "motor", polarity, first_fresh, seed):
            raise OSError(f"Cannot load controller {path!r}")
        # Borrow the loaded module so sim_destroy still resets all static state.
        controller = C.CDLL(module, handle=lib.sim_module(s))
        controller.set_gain.argtypes = [C.c_char_p, C.c_int16]
        controller.command.argtypes = [C.c_int16, C.c_int16]
        controller.command.restype = None
        controller.letter.argtypes = [C.c_char]
        controller.letter.restype = None
        if policy is not None:
            if module != "normal" or law is not None:
                raise ValueError("I need the normal module and no other law for a policy")
            weights = np.ascontiguousarray(policy, dtype=np.float32)
            if weights.shape != (POLICY_SIZE,) or not np.isfinite(weights).all():
                raise ValueError(f"I need {POLICY_SIZE} finite policy weights")
            controller.set_policy.argtypes = [ptr]
            controller.set_policy.restype = None
            controller.set_policy(weights.ctypes.data)
        if law is not None:
            which, kd, k1, k2 = law
            if module != "normal" or which not in (0, 1, 2) or (which and kd <= 0):
                raise ValueError("I need the normal module, law 0, 1 or 2 and positive kd for laws 1 and 2")
            controller.set_law.argtypes = [integer, C.c_float, C.c_float, C.c_float]
            controller.set_law.restype = None
            controller.set_law(which, kd, k1, k2)
        for name, value in (gains or {}).items():
            if "\0" in name or controller.set_gain(name.encode(), _int16(value)):
                raise ValueError(f"Unknown gain: {name}")

        start = 0
        for time, *command in sorted(schedule, key=lambda item: item[0]):
            if time < 0:
                raise ValueError("Negative command time")
            # Keep decimal tick boundaries from rounding up a whole task period.
            tick = ceil(round(time / (DT * command_period), 12)) * command_period
            if tick >= n:
                break
            lib.sim_step(s, tick-start, rows[start:].ctypes.data if trace else None)
            if len(command) == 1 and "=" in command[0]:
                name, value = command[0].split("=")
                if controller.set_gain(name.encode(), _int16(int(value))):
                    raise ValueError(f"Unknown gain: {name}")
            elif len(command) == 1:
                controller.letter(command[0].encode("ascii"))
            else:
                vx, vw = command
                controller.command(_int16(vx), _int16(vw))
            start = tick
        lib.sim_step(s, n-start, rows[start:].ctypes.data if trace else None)
    finally:
        lib.sim_destroy(s)
    return rows


if __name__ == "__main__":
    n = 1_000_000
    plant = Plant(Params())
    for name, task in [("plain", lambda: plant.step(n, 300)),
                       ("firmware", lambda: run(steps=n, params={"gyro_noise": 0.1}, trace=False))]:
        start = perf_counter()
        task()
        print(f"{name}: {n/(perf_counter()-start):.0f} periods/s ({n} x 5 ms)")
