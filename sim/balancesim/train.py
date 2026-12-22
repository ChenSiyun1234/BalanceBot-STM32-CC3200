"""I search for a correction to a linear law on paired batches."""
import argparse
from contextlib import nullcontext
import json
import multiprocessing
import os

import numpy as np

from . import ensemble, tasks
from .lqr import design
from .sim import OUT, POLICY_SIZE

WORKERS = max(1, (os.cpu_count() or 1)-1)


def evaluate(job):
    plant, seed, settings = job
    return tasks.cost(plant, settings, np.random.default_rng(seed))[0]


def search(start, run_settings, rng, save, iterations, workers, batch, directions, top, sigma, step, check,
           baseline="base"):
    top = min(top, directions)
    if min(iterations, workers, batch, top, sigma, step, check) <= 0 or batch > 200:
        raise ValueError("I need positive search settings and at most 200 training plants")
    settings = dict(iterations=iterations, workers=workers, batch=batch, directions=directions,
                    top=top, sigma=sigma, step=step, check=check)
    sample = ensemble.plants(250, 7)
    validation = tasks.held_out(sample)
    vector = start.copy()

    pool = multiprocessing.get_context("spawn").Pool(workers) if workers > 1 else nullcontext()
    with pool as processes:
        def means(candidates, plants):
            designs = [run_settings(v) for v in candidates]
            jobs = [(p, s, design) for design in designs for p, s in plants]
            costs = processes.map(evaluate, jobs) if processes else list(map(evaluate, jobs))
            return np.mean(np.reshape(costs, (len(candidates), len(plants))), axis=1)

        base = means([start], validation)[0]
        best = start
        record = dict(iteration=0, held_out=base, settings=settings)
        record[baseline] = base
        print(f"iteration    training    held-out {baseline:>11}", flush=True)
        for iteration in range(1, iterations+1):
            noise = rng.standard_normal((directions, len(vector)))
            plants = [(sample[i], int(rng.integers(2**32))) for i in rng.choice(200, batch, replace=False)]
            candidates = np.vstack((vector + sigma*noise, vector - sigma*noise))
            plus, minus = means(candidates, plants).reshape(2, directions)
            keep = np.argsort(np.minimum(plus, minus))[:top]
            spread = np.std([plus[keep], minus[keep]])
            if spread:
                vector += step/(top*spread) * ((minus[keep] - plus[keep]) @ noise[keep])

            if iteration % check and iteration != iterations:
                continue
            training = means([vector], plants)[0]
            held = means([vector], validation)[0]
            print(f"{iteration:9} {training:11.5f} {held:11.5f} {base:11.5f}", flush=True)
            if held < record["held_out"]:
                best = vector.copy()
                record.update(iteration=iteration, training=training, held_out=held)
            elif "training" not in record:
                record["training"] = means([best], plants)[0]
            else:
                continue
            save(best, record)
    return best, record


def train(iterations=100, workers=WORKERS, seed=1, batch=6, directions=24, top=8,
          sigma=0.05, step=0.02, check=10, random_hidden=True, gains=None):
    if gains is None:
        gains = dict(design(), ax_cmd_shape=1)
    rng = np.random.default_rng(seed)
    weights = np.zeros(POLICY_SIZE)
    # I draw the first layer to break ties and leave the output zero to start at the base law.
    if random_hidden:
        weights[:60] = rng.normal(0, sigma, 60)

    def run_settings(w):
        return dict(gains=gains, policy=w)

    def save(w, record):
        record["settings"].update(seed=seed, random_hidden=random_hidden)
        data = dict(record, gains=gains, weights=w.tolist())
        (OUT / "policy.json").write_text(json.dumps(data, indent=2, allow_nan=False))

    best, _ = search(weights, run_settings, rng, save, iterations, workers, batch, directions, top,
                     sigma, step, check)
    return best


def main():
    parser = argparse.ArgumentParser(description=__doc__, argument_default=argparse.SUPPRESS)
    for name in ("iterations", "workers", "seed", "batch", "directions", "top", "check"):
        parser.add_argument("--" + name, type=int)
    parser.add_argument("--sigma", type=float)
    parser.add_argument("--step", type=float)
    parser.add_argument("--gains", type=tasks.load_gains)
    parser.add_argument("--zero-start", dest="random_hidden", action="store_false")
    train(**vars(parser.parse_args()))


if __name__ == "__main__":
    main()
