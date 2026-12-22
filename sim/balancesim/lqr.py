"""I design feedback and command feed-forward for the cart at 200 Hz."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.linalg import logm, solve_discrete_are

from .sim import DEFAULT, DT, Params, Plant, State

RADIUS = 0.033  # I use the firmware radius even when I vary the plant.
SHIPPED = dict(ax_balance_kp=950, ax_balance_kd=50, ax_velocity_kp=2300, ax_velocity_ki=4400)
UNITS = np.array([18/np.pi, 18/np.pi, RADIUS, RADIUS])


def linear(params=None):
    """I perturb lean, lean rate, shaft speed, shaft angle and PWM about upright."""
    values = {k: v for k, v in (params or {}).items() if k in DEFAULT}
    values.update(force=0, coulomb=0, breakaway=0, tilt_noise=0, gyro_noise=0, encoder_noise=0)
    p = Params(**values)

    def step(theta, rate, w, psi, pwm):
        cart = Plant(p, State(psi + theta, w + rate, theta, rate))
        x = cart.step(1, pwm)
        return np.array([x.theta, x.rate, x.omega - x.rate, x.phi - x.theta])

    delta = [1e-4, 1e-3, 1e-2, 1e-3, 20]
    columns = [(step(*d) - step(*-d))/(2*h) for d, h in zip(np.diag(delta), delta)]
    return np.column_stack(columns[:4]), columns[4]


def dlqr(A, B, Q, R):
    """I minimize the sum of z.T Q z + R u^2 with u = -K z."""
    P = solve_discrete_are(A, B[:, None], Q, [[R]])
    return (B @ P @ A)/(R + B @ P @ B)


def weights(lean=0.1, rate=2.0, speed=0.5, travel=0.1, pwm=2000):
    limits = np.array([lean, rate, speed/RADIUS, travel/RADIUS])
    return np.diag((pwm/limits)**2)


def firmware(K):
    return dict(zip(SHIPPED, -np.asarray(K)/UNITS))


def vector(gains):
    return -UNITS * [gains[name] for name in SHIPPED]


def feed_forward(A, B, K):
    """I solve for steady lean and PWM per unit shaft speed and acceleration."""
    held = np.eye(5)
    held[:4, :4] = A
    held[:4, 4] = B
    # I use the lean and shaft acceleration rows of the continuous model.
    rows = logm(held).real[1:3]/DT
    system = rows[:, [0, 4]]
    theta_w, u_w = np.linalg.solve(system, -rows[:, 2])
    theta_a, u_a = np.linalg.solve(system, [0, 1])
    return dict(ax_ff_vel=-(K[0]*theta_w + K[2] + u_w)/RADIUS,
                ax_ff_accel=-(K[0]*theta_a + u_a)/RADIUS)


def design(params=None, effort=10, **limits):
    A, B = linear(params)
    K = dlqr(A, B, weights(**limits), effort)
    gains = firmware(K) | feed_forward(A, B, K)
    return {name: round(value) for name, value in gains.items()}


def modes(A, B, K):
    """I list natural frequency (rad/s) and damping ratio from slowest to fastest."""
    poles = np.linalg.eigvals(A - np.outer(B, K))
    rates = np.log(poles.astype(complex))/DT
    return sorted((abs(s), -s.real/abs(s) if s else 1.) for s in rates)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--params", type=Path)
    parser.add_argument("--effort", type=float, default=10)
    args = parser.parse_args()
    if args.effort <= 0:
        parser.error("I need a positive effort weight")
    params = {}
    if args.params:
        data = json.loads(args.params.read_text(encoding="utf-8"))
        params = {k: v["value"] if isinstance(v, dict) else v
                  for k, v in data.items() if k in DEFAULT}
    A, B = linear(params)
    for name, gains in [("shipped", SHIPPED), ("designed", design(params, args.effort))]:
        print(name)
        for key, value in gains.items():
            print(f"  {key:16} {value:6}")
        print("  wn (rad/s)    zeta")
        for wn, zeta in modes(A, B, vector(gains)):
            print(f"  {wn:10.3f} {zeta:7.3f}")


if __name__ == "__main__":
    main()
