"""I check lift and balance from a skid on level ground."""
import argparse
import json
import math

import numpy as np

from . import ensemble
from .lqr import design
from .sim import DEFAULT, DT, OUT, Params, Plant, State, run

GRIP = 0.8
MIN_LOAD = 0.05


def skid(params, lean, out=1.5):
    r = params.get("radius", DEFAULT["radius"])
    l = params.get("height", DEFAULT["height"])
    s, c = math.sin(abs(lean)), math.cos(lean)
    xc = out*l*s
    return dict(reach=xc*c + r*s, rise=xc*s - r*c)


def lift(params, lean, grip, out=1.5, seconds=1.5):
    """I time the whole attempt, including any reverse run."""
    lean = abs(lean)
    p = Params(**(params | skid(params, lean, out)))
    rest = Plant(p, State(theta=lean))
    rest.step(round(0.5/DT))
    limit = round(seconds/DT)
    best = None
    starts = [(0, 0)] + [(u, t) for u in (-3600, -1800) for t in (0.1, 0.2, 0.3, 0.5)]
    for reverse, duration in starts:
        for forward in (3600, 3000, 2400, 1800, 1200, 800):
            cart = Plant(p, rest.x)
            worst = 0.
            for i in range(limit):
                pwm = reverse if i*DT < duration else forward
                traction, normal = cart.grip(pwm)
                if normal <= 0 or abs(traction) > grip*normal:
                    break
                worst = max(worst, abs(traction)/normal)
                x = cart.step(1, pwm)
                if abs(x.theta) > math.radians(100):
                    break
                if abs(x.theta) < math.radians(10):
                    best = dict(time_s=(i+1)*DT, pwm=forward, reverse=reverse,
                                reverse_s=duration, grip=worst)
                    limit = i
                    break
    return best


def grip_needed(rows):
    normal = rows["normal"]
    if np.any(normal <= MIN_LOAD):
        return math.inf
    return float(np.max(abs(rows["traction"])/normal))


def standing(rows, radius):
    end = rows[-round(0.5/DT):]
    stood = np.all(end["flags"] & 2) and np.all(abs(end["theta"]) < math.radians(5))
    return dict(stood=bool(stood), grip=grip_needed(rows[:round(2/DT)]),
                travel_m=np.ptp(rows["phi"])*radius)


def stand(params, lean, gains, out=1.5, seconds=4):
    p = params | skid(params, lean, out)
    rows = run("rest", p, initial=State(theta=lean), steps=round(seconds/DT), gains=gains)
    first = np.flatnonzero(abs(rows["theta"]) < math.radians(5))
    return dict(standing(rows, p.get("radius", DEFAULT["radius"])),
                time_s=first[0]*DT if first.size else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plants", type=int, default=250)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    p = Params()
    ratio = p.mass*p.radius/((p.mass-p.wheels)*p.height)
    grips = (0.6, 0.8, 1.0)
    limits = {mu: math.degrees(math.asin(min(1, mu*ratio))) for mu in grips}
    print("grip              ", *(f"{mu:7.1f}" for mu in grips))
    print("static limit (deg)", *(f"{angle:7.1f}" for angle in limits.values()))
    print("lean (deg)   fastest lift (ms)")
    lifts = {}
    for deg in range(15, 90, 5):
        row = {mu: lift({}, math.radians(deg), mu) for mu in grips}
        lifts[deg] = row
        print(f"{deg:18}", *(f"{a['time_s']*1000:7.0f}" if a else "     --" for a in row.values()))

    sample = ensemble.plants(args.plants, args.seed)
    designs = {"shipped": dict(ax_cmd_shape=1), "lqr": dict(design(), ax_cmd_shape=1)}
    summary = {}
    print(f"\n{len(sample)} plants, seed {args.seed}, skid 1.5, grip {GRIP}")
    print("lean (deg)   shipped  in grip       lqr  in grip")
    for deg in range(15, 45, 5):
        summary[deg] = {}
        cells = []
        for name, gains in designs.items():
            runs = [stand(p, math.radians(deg), gains) for p in sample]
            stood = sum(r["stood"] for r in runs)/len(runs)
            within = sum(r["stood"] and r["grip"] <= GRIP for r in runs)/len(runs)
            summary[deg][name] = dict(stood=stood, within_grip=within)
            cells.append(f"{stood:9.1%} {within:8.1%}")
        print(f"{deg:10}", *cells)
    data = dict(vars(args), static_deg=limits, lift=lifts, stand=summary)
    (OUT / "getup.json").write_text(json.dumps(data, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
