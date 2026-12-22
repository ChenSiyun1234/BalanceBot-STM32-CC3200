"""I score eleven manoeuvres on the same plants and sensor draws for each design."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import compare, ensemble, getup
from .lqr import design
from .response import metrics
from .sim import DEFAULT, DRIVE, DT, OUT, SPEC, State, run

FAILURE = 10
GRIP_PENALTY = 5
TRAVEL = 2
UP_TIME = 0.5
SETTLE = 1
UNSETTLED = 4
PEAK = 1/20
SPAN = 1
PWM_CHANGE = 1/200
HOLD = 0.5
NO_HOLD = 2.5
OVERSHOOT = 1/100
STOP = 1/300
TILT = 1/10
DRIFT = 10
SHARES = ("failed", "held", "stood", "over_grip")


def held_out(sample):
    return [(p, seed) for seed, p in enumerate(sample[200:], 1)]


def load_gains(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("gains"), dict):
        raise argparse.ArgumentTypeError("I need a JSON file with a gains object")
    return data["gains"]


def episodes(plant, rng):
    p = plant
    force = p.get("force", DEFAULT["force"])
    hard = dict(p, force=np.clip(2.5*force, *SPEC["force"]["bounds"]))
    bump = dict(p, force=np.clip(4*force, *SPEC["force"]["bounds"]), lever=0)
    late = np.clip(p.get("latency", DEFAULT["latency"]) + 0.010, *SPEC["latency"]["bounds"])
    lean = np.radians(rng.uniform(15, 42))
    contact = getup.skid(p, lean, rng.uniform(1.3, 2))
    # I redraw the foot if it exceeds the model's reach on a tall plant.
    while contact["reach"] > SPEC["reach"]["bounds"][1]:
        contact = getup.skid(p, lean, rng.uniform(1.3, 2))
    noisy = dict(p, gyro_noise=1., tilt_noise=0.1, encoder_noise=1.)
    # I enter the bump at -0.4 m because positive vx drives towards negative x.
    rough = dict(p, ripple=0.002, wavelength=0.15, bump=0.008, bump_length=0.06, bump_at=-0.46)
    fast = [(DRIVE[0][0], 700, 0), DRIVE[1]]
    runs = [
        ("get up", dict(scenario="rest", params=p | contact, initial=State(theta=lean), steps=round(4/DT))),
        ("push", dict(scenario="push", params=p)),
        ("hard push", dict(scenario="push", params=hard)),
        ("bump", dict(scenario="push", params=bump)),
        ("low battery", dict(scenario="push", params=dict(p, battery=6.4))),
        ("noisy rest", dict(scenario="rest", params=noisy)),
        ("drive", dict(scenario="drive", params=p)),
        ("fast drive", dict(scenario="drive", params=p, schedule=fast)),
        ("rough drive", dict(scenario="drive", params=rough)),
        ("slope", dict(scenario="rest", params=dict(p, slope=rng.uniform(-0.09, 0.09)))),
        ("late push", dict(scenario="push", params=dict(p, latency=late))),
    ]
    for _, kwargs in runs:
        kwargs["seed"] = int(rng.integers(2**32))
    return runs


def score(name, scenario, params, **settings):
    if scenario == "push":
        record = compare.push(params, **settings)
        settle = record["settle_s"]
        loss = SETTLE*(UNSETTLED if settle is None else settle) + TRAVEL*record["travel_m"]
        if name == "low battery":
            del record["peak_deg"]
        else:
            loss += PEAK*(record["peak_deg"] or 0)
        return record, loss
    if name == "noisy rest":
        record = compare.rest(params, **settings)
        del record["pwm_rms"]
        return record, SPAN*(record["span_deg"] or 0) + PWM_CHANGE*(record["change_rms"] or 0)

    rows = run(scenario, params, **settings)
    radius = params.get("radius", DEFAULT["radius"])
    failed = compare.failed(rows)
    if name == "get up":
        record = getup.standing(rows, radius)
        outside = np.flatnonzero(abs(rows["theta"]) >= np.radians(3))
        time = (outside[-1]+1)*DT if outside.size else 0.
        record.update(failed=failed or not record["stood"], time_s=time if time < len(rows)*DT else None)
        return record, TRAVEL*record["travel_m"] + UP_TIME*time
    if name == "slope":
        end = rows[-round(2/DT):]
        drift = np.ptp(end["phi"])*radius
        span = np.ptp(end["tilt"]*0.01)
        return dict(failed=failed, drift_m=drift, span_deg=span), DRIFT*drift + SPAN*span

    result = metrics(rows, 700 if name == "fast drive" else 250, radius=radius)
    hold = result["hold_s"]
    record = dict(failed=failed, held=hold is not None, grip=getup.grip_needed(rows))
    loss = NO_HOLD if hold is None else 0.
    if name != "rough drive":
        record["hold_s"] = hold
        loss += HOLD*(hold or 0)
    if name == "drive":
        record.update(overshoot_pct=result["overshoot_pct"], stop_mm=result["stop_mm"])
        loss += OVERSHOOT*(result["overshoot_pct"] or 0) + STOP*(result["stop_mm"] or 0)
    else:
        record["tilt_deg"] = result["tilt_deg"]
        loss += TILT*(result["tilt_deg"] or 0)
    return record, loss


def cost(plant, settings, rng):
    records = {}
    for name, kwargs in episodes(plant, rng):
        record, loss = score(name, **kwargs, **settings)
        loss += FAILURE*record["failed"]
        if "grip" in record:
            record["over_grip"] = record["grip"] > getup.GRIP
            loss += GRIP_PENALTY*record["over_grip"]
            if np.isinf(record["grip"]):
                record["grip"] = None
        records[name] = dict(record, cost=loss)
    return sum(r["cost"] for r in records.values())/len(records), records


def summary(runs):
    report = {}
    for name, fields in runs[0].items():
        stats = {}
        for key in fields:
            values = [r[name][key] for r in runs if r[name][key] is not None]
            if key in SHARES or key == "cost":
                stats[key] = np.mean(values)
            else:
                stats[key] = np.median(values) if values else None
        report[name] = stats
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plants", type=int, default=50)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--gains", type=load_gains)
    parser.add_argument("--policy", type=Path)
    args = parser.parse_args()
    if args.seed == 7:
        if not 1 <= args.plants <= 50:
            parser.error("I need 1 to 50 held-out plants")
        sample = held_out(ensemble.plants(250, 7))[:args.plants]
    else:
        # Another seed draws plants that neither the search nor the choice of checkpoint has seen.
        sample = [(p, i) for i, p in enumerate(ensemble.plants(args.plants, args.seed), 1)]
    nominal = dict(design(), ax_cmd_shape=1)
    designs = {"shipped": dict(gains=dict(ax_cmd_shape=1)), "lqr": dict(gains=nominal)}
    if args.gains is not None:
        designs["tuned"] = dict(gains=args.gains)
    if args.policy:
        policy = json.loads(args.policy.read_text(encoding="utf-8"))
        gains = policy.get("gains", nominal)
        base = "lqr" if gains == nominal else "tuned"
        designs[base + " + net"] = dict(gains=gains, policy=policy["weights"])
    results, report, means = {}, {}, {}
    for label, settings in designs.items():
        scores = [cost(p, settings, np.random.default_rng(seed)) for p, seed in sample]
        results[label] = [r for _, r in scores]
        means[label] = np.mean([c for c, _ in scores])
        report[label] = summary(results[label])
    for name, fields in report["lqr"].items():
        print(f"\n{name:12}", *(f"{key:>9}" for key in fields))
        for label, stats in report.items():
            cells = []
            for key, value in stats[name].items():
                fmt = ".1%" if key in SHARES else ".3f"
                cell = "n/a" if value is None else format(value, fmt)
                cells.append(cell.rjust(max(9, len(key))))
            print(f"{label:12}", *cells)
    print("\nmean cost")
    for label, value in means.items():
        print(f"{label:12} {value:9.5f}")
    data = dict(plants=args.plants, seed=args.seed, mean=means, summary=report, results=results)
    (OUT / "tasks.json").write_text(json.dumps(data, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
