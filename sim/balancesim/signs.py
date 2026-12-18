"""Observed correlations. Feedback and external forces can change their signs."""
import argparse
import numpy as np

from .logs import read


def report(path):
    r = read(path)
    flags = r["flags"].astype(int)
    on = (flags & 2) != 0
    adjacent = np.diff(r["seq"]) % 65536 == 1

    def relation(label, x, y, mask):
        x, y = x[mask], y[mask]
        value = np.corrcoef(x, y)[0, 1] if x.size and x.std() and y.std() else np.nan
        print(f"{label}: r={value:+.3f} n={len(x)}")

    pwm = (r["pwm_l"] + r["pwm_r"])/2
    relation("tilt vs mean PWM", r["tilt"], pwm, on & ((flags & 8) == 0))
    for side, enc in (("l", "a"), ("r", "b")):
        relation(f"pwm_{side} vs next raw enc_{enc}", r["pwm_"+side][:-1], r["enc_"+enc][1:],
                 adjacent & on[:-1] & on[1:])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log")
    report(parser.parse_args().log)
