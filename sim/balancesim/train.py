"""I search for a correction to the nominal LQR on paired batches."""
import argparse
from contextlib import nullcontext
import json
import multiprocessing
import os

import numpy as np

from . import ensemble, tasks
from .lqr import design
from .sim import OUT, POLICY_SIZE


def evaluate(job):
    plant, seed, gains, policy = job
    return tasks.cost(plant, dict(gains=gains, policy=policy), np.random.default_rng(seed))[0]


def train(iterations=100, workers=max(1, (os.cpu_count() or 1)-1), seed=1, batch=6,
          directions=24, top=8, sigma=0.05, step=0.02, check=10, random_hidden=True):
    top = min(top, directions)
    if min(iterations, workers, batch, top, sigma, step, check) <= 0 or batch > 200:
        raise ValueError("I need positive search settings and at most 200 training plants")
    settings = dict(iterations=iterations, workers=workers, seed=seed, batch=batch, directions=directions,
                    top=top, sigma=sigma, step=step, check=check, random_hidden=random_hidden)
    sample = ensemble.plants(250, 7)
    validation = tasks.held_out(sample)
    gains = dict(design(), ax_cmd_shape=1)
    rng = np.random.default_rng(seed)
    weights = np.zeros(POLICY_SIZE)
    # Opposite perturbations tie at all-zero weights, so the search cannot leave that point.
    # I draw the first layer and keep the output weights zero: the start is still exactly the linear law.
    if random_hidden:
        weights[:60] = rng.normal(0, sigma, 60)

    pool = multiprocessing.get_context("spawn").Pool(workers) if workers > 1 else nullcontext()
    with pool as processes:
        def means(candidates, plants):
            jobs = [(p, s, gains, w) for w in candidates for p, s in plants]
            costs = processes.map(evaluate, jobs) if processes else list(map(evaluate, jobs))
            return np.mean(np.reshape(costs, (len(candidates), len(plants))), axis=1)

        linear = means([None], validation)[0]
        best = dict(weights=weights.tolist(), iteration=0, held_out=linear, linear=linear, settings=settings)
        print("iteration    training    held-out      linear", flush=True)
        for iteration in range(1, iterations+1):
            noise = rng.standard_normal((directions, POLICY_SIZE))
            plants = [(sample[i], int(rng.integers(2**32))) for i in rng.choice(200, batch, replace=False)]
            candidates = np.vstack((weights + sigma*noise, weights - sigma*noise))
            plus, minus = means(candidates, plants).reshape(2, directions)
            keep = np.argsort(np.minimum(plus, minus))[:top]
            spread = np.std([plus[keep], minus[keep]])
            if spread:
                weights += step/(top*spread) * ((minus[keep] - plus[keep]) @ noise[keep])

            if iteration % check and iteration != iterations:
                continue
            training = means([weights], plants)[0]
            held = means([weights], validation)[0]
            print(f"{iteration:9} {training:11.5f} {held:11.5f} {linear:11.5f}", flush=True)
            if held < best["held_out"]:
                best.update(weights=weights.tolist(), iteration=iteration, training=training, held_out=held)
            elif "training" not in best:
                best["training"] = means([best["weights"]], plants)[0]
            else:
                continue
            (OUT / "policy.json").write_text(json.dumps(best, indent=2, allow_nan=False))
    return np.array(best["weights"])


def main():
    parser = argparse.ArgumentParser(description=__doc__, argument_default=argparse.SUPPRESS)
    for name in ("iterations", "workers", "seed", "batch", "directions", "top", "check"):
        parser.add_argument("--" + name, type=int)
    parser.add_argument("--sigma", type=float)
    parser.add_argument("--step", type=float)
    parser.add_argument("--zero-start", dest="random_hidden", action="store_false")
    train(**vars(parser.parse_args()))


if __name__ == "__main__":
    main()
