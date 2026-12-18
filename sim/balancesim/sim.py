"""Thin binding. One active controller per process, independent plain plants."""
import ctypes as C
import json
from time import perf_counter

import numpy as np

from .build import ROOT, OUT, EXT

SPEC = json.loads((ROOT / "params/initial.json").read_text(encoding="utf-8"))
DEFAULT = {k: v["value"] for k, v in SPEC.items()}
DT = 1 / 200
BUILD = OUT / "build"
TRACE = np.dtype([("seq", "u2"), *[(f, "i2") for f in "tilt gyro enc_a enc_b pwm_l pwm_r".split()],
                  ("flags", "u2"), *[(f, "f8") for f in "left right phi omega theta rate".split()]])


class Params(C.Structure):
    _fields_ = [(name, C.c_double) for name in (
        "mass wheels height inertia spin radius gravity battery drop resistance gear k efficiency "
        "viscous coulomb stick fresh_delay held_delay latency tilt_bias gyro_bias tilt_noise gyro_noise "
        "substeps force lever duration onset encoder_noise breakaway rotor").split()]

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
lib.sim_create.restype = ptr
lib.sim_reset.argtypes = [ptr, C.c_char_p, State, integer, integer, integer, C.c_uint32]
for fn, types in [(lib.sim_set, [ptr, C.POINTER(Params)]), (lib.sim_destroy, [ptr]),
                  (lib.sim_motor, [C.POINTER(Params), integer, ptr, ptr, ptr]),
                  (lib.sim_step, [ptr, integer, ptr]), (lib.sim_plain, [ptr, integer, num])]:
    fn.argtypes, fn.restype = types, None


class Plant(C.Structure):
    _fields_ = [("p", Params), ("x", State), ("side", integer)]

    def step(self, n=1, pwm=0):
        lib.sim_plain(C.byref(self), n, pwm)
        return self.x


def run(scenario="rest", params=None, *, steps=None, initial=None, polarity=1, seed=1, trace=True, first_fresh=True):
    """Run from power-up. A push uses the force schedule in the parameter file."""
    length = {"rest": 1000, "push": 1200, "motor": 6701, "prbs": 14000}[scenario]
    n = length if steps is None else steps
    module = "sysid" if scenario in ("motor", "prbs") else "normal"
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
        lib.sim_step(s, n, rows.ctypes.data if trace else None)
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
