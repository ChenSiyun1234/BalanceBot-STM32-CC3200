"""I tune the six LQR gains on the task cost."""
import argparse
import json

import numpy as np

from .lqr import design
from .sim import OUT
from .train import WORKERS, search


def tune(iterations=120, workers=WORKERS, seed=1, batch=6, directions=8, top=4,
         sigma=0.08, step=0.04, check=10):
    nominal = design()

    def run_settings(vector):
        gains = {name: int(np.clip(round(value*scale), 0, 32767))
                 for (name, value), scale in zip(nominal.items(), np.exp(vector))}
        return dict(gains=dict(gains, ax_cmd_shape=1))

    def save(vector, record):
        record["settings"].update(seed=seed)
        data = dict(record, **run_settings(vector), multipliers=np.exp(vector).tolist())
        (OUT / "linear.json").write_text(json.dumps(data, indent=2, allow_nan=False))

    best, _ = search(np.zeros(len(nominal)), run_settings, np.random.default_rng(seed), save,
                     iterations, workers, batch, directions, top, sigma, step, check, baseline="lqr")
    return best


def main():
    parser = argparse.ArgumentParser(description=__doc__, argument_default=argparse.SUPPRESS)
    for name in ("iterations", "workers", "seed"):
        parser.add_argument("--" + name, type=int)
    tune(**vars(parser.parse_args()))


if __name__ == "__main__":
    main()
