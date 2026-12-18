"""Fit a complete motor capture and a complete balancing capture."""
import argparse
import ctypes as C
import json
from pathlib import Path

import numpy as np
from scipy.optimize import differential_evolution, least_squares

from .logs import active, signals, synthetic
from .sim import DEFAULT, SPEC, OUT, Params, lib, run

MOTOR = ("efficiency", "viscous", "coulomb", "breakaway")
BODY = ("height", "inertia")
SPLIT = 8000


class IncompletePRBS(ValueError):
    """A simulated candidate lost balance or never triggered the signal."""


def nrmse(pred, obs):
    return np.sqrt(np.mean((pred-obs)**2, axis=-1)) / np.std(obs, axis=-1)


def motor_fit(data, base):
    pwm = (data["pwm_l"] + data["pwm_r"])/2
    fresh = (data["flags"] % 2).copy()
    measured = np.cumsum((data["enc_b"] - data["enc_a"])/2)
    phase = np.empty_like(pwm)
    # Hold out the last step pair and negative ramp. Compare displacements over 20 ms.
    i = np.arange(4, len(data))
    # The live balance loop can spin the free wheels before the sequence starts.
    train = ((i >= 64) & (i < 2800)) | ((i >= 3204) & (i < 4700))
    test = ((i >= 2804) & (i < 3200)) | (i >= 4704)
    obs = measured[i] - measured[i-4]

    def predict(p):
        lib.sim_motor(C.byref(Params(**p)), len(data), pwm.ctypes.data, fresh.ctypes.data,
                      phase.ctypes.data)
        return phase[i] - phase[i-4]

    # Fit drive scale, viscous loss and running friction from moving samples.
    keys = MOTOR[:3]
    moving = train & (i < 2800) & (abs(obs) > 3)
    if not moving.any():
        raise ValueError("No wheel motion in motor steps")
    bounds = np.array([SPEC[k]["bounds"] for k in keys]).T

    def residual(x):
        return (predict(base | dict(zip(keys, x))) - obs)[moving]

    fit = least_squares(residual, [base[k] for k in keys], bounds=bounds,
                        x_scale="jac", diff_step=0.001)
    p = base | dict(zip(keys, fit.x))
    # Breakaway is discrete. Search PWM thresholds on the positive ramp.
    torque_per_count = (p["battery"]-p["drop"])*p["gear"]*p["k"]*p["efficiency"]/3600/p["resistance"]
    ramp = (i >= 3204) & (i < 4600)
    thresholds = np.arange(0.5, 700, 1)*torque_per_count
    thresholds = thresholds[(thresholds >= p["coulomb"]) & (thresholds <= SPEC["breakaway"]["bounds"][1])]
    if not len(thresholds):
        raise ValueError("No physical breakaway threshold within ramp")

    def loss(value):
        return np.mean((predict(p | {"breakaway": value})[ramp]-obs[ramp])**2)

    p["breakaway"] = min(thresholds, key=loss)
    print("motor NRMSE train/held %.4f %.4f" % (nrmse(predict(p)[train], obs[train]),
                                               nrmse(predict(p)[test], obs[test])))
    sensitivity(p, MOTOR, lambda q: predict(q)[train])
    return p


def replay(data, params, n=12000):
    rows = run("prbs", params, steps=2000+n, first_fresh=int(data["flags"][0]) & 1)[2000:]
    if not np.all(rows["flags"] & 4):
        raise IncompletePRBS("Simulated PRBS did not stay active for the requested interval")
    return signals(rows)


def sensitivity(p, keys, predict):
    ref = predict(p)
    for key in keys:
        delta = -0.05 if p[key]*1.05 > SPEC[key]["bounds"][1] else 0.05
        try:
            changed = predict(p | {key: p[key]*(1+delta)})
        except IncompletePRBS:
            print(f"{key}={p[key]:.5g}  {delta:+.0%} perturbation: simulated PRBS interrupted")
            continue
        print(f"{key}={p[key]:.5g}  {delta:+.0%} perturbation: mean normalized change "
              f"{np.mean(nrmse(changed, ref)):.4f}")


def body_fit(data, base):
    obs = signals(data)

    if np.any(obs[:, :SPLIT].std(axis=1) == 0):
        raise ValueError("Missing PRBS response in tilt, gyro or speed")

    def train(p):
        return replay(data, p, SPLIT)

    def loss(x):
        try:
            pred = train(base | dict(zip(BODY, x)))
        except IncompletePRBS:
            return np.inf
        return np.mean(nrmse(pred, obs[:, :SPLIT])**2)

    fit = differential_evolution(loss, [SPEC[k]["bounds"] for k in BODY], seed=42,
                                 x0=[base[k] for k in BODY], popsize=7, maxiter=25,
                                 polish=False, tol=0.002)
    p = base | dict(zip(BODY, fit.x))
    pred = replay(data, p)
    for name, idx in (("train", slice(None, SPLIT)), ("held", slice(SPLIT, None))):
        print(f"PRBS {name} tilt/gyro/speed NRMSE", " ".join(
            f"{v:.4f}" for v in nrmse(pred[:, idx], obs[:, idx])))
    sensitivity(p, BODY, train)
    m = p["mass"] - p["wheels"]
    print("conditional m*l=%.5g kg m, axle inertia=%.5g kg m^2" %
          (m*p["height"], p["inertia"] + m*p["height"]**2))
    return p


def fit(motor, prbs, base=DEFAULT):
    a, b = active(motor, True), active(prbs, False)
    return body_fit(b, motor_fit(a, base))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="*", type=Path, help="motor then PRBS CSV")
    parser.add_argument("--synthetic", action="store_true")
    parser.add_argument("--params", type=Path, help="flat JSON overrides for fixed assumptions")
    args = parser.parse_args()
    if args.synthetic:
        logs, truth = synthetic()
    elif len(args.logs) == 2:
        logs = args.logs
    else:
        parser.error("use --synthetic or supply motor and PRBS logs")
    base = DEFAULT | (json.loads(args.params.read_text()) if args.params else {})
    p = fit(*logs, base=base)
    print("Fixed mass, spin, voltage, gear, k and R. Drive and drag are effective combinations.")
    if args.synthetic:
        for key in MOTOR + BODY:
            print(f"{key}: truth {truth[key]:g}, recovered {p[key]:.5g}, error {p[key]/truth[key]-1:+.2%}")
    name = "synthetic_fit.json" if args.synthetic else "fit.json"
    (OUT / name).write_text(json.dumps(p, indent=2)+"\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
