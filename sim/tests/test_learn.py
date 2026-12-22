import json
import math
import sys

import numpy as np
import pytest

from balancesim import ensemble, tasks, train, tune
from balancesim.getup import lift, skid, stand
from balancesim.lqr import design
from balancesim.sim import DEFAULT, DT, SPEC, Params, Plant, State, run


@pytest.mark.parametrize("degrees", [20, 35])
def test_i_touch_the_floor_at_the_chosen_lean_and_keep_weight_on_the_wheels(degrees):
    lean = math.radians(degrees)
    p = Params(**skid({}, lean))
    touch = math.atan2(p.rise, p.reach) + math.asin(p.radius/math.hypot(p.reach, p.rise))
    assert touch == pytest.approx(lean, abs=math.radians(0.5))
    cart = Plant(p, State(theta=lean))
    cart.step(400)
    assert abs(cart.x.rate) < 1e-5
    assert 0 < cart.grip()[1] < p.mass*p.gravity


def test_i_lift_from_a_shallow_skid_within_grip():
    assert lift({}, math.radians(30), 0.8) is not None
    assert lift({}, math.radians(75), 1.) is None


def test_i_stand_with_the_nominal_gains():
    result = stand({}, math.radians(20), design())
    assert result["stood"] and result["grip"] < 0.8


@pytest.mark.parametrize("scenario", ["push", "drive"])
def test_i_get_the_linear_trace_with_zero_weights(scenario):
    gains = dict(design(), ax_cmd_shape=1)
    linear = run(scenario, gains=gains)
    np.testing.assert_array_equal(run(scenario, gains=gains, policy=np.zeros(72)), linear)


def test_i_mirror_the_correction_on_the_other_skid():
    lean = math.radians(20)
    p = skid({}, lean)
    policy = np.random.default_rng(1).normal(0, 0.05, 72)
    gains = design()
    a, b = [run(params=p, initial=State(theta=side*lean), steps=800, policy=policy, gains=gains)
            for side in (1, -1)]
    linear = run(params=p, initial=State(theta=lean), steps=800, gains=gains)
    assert np.any(a["pwm_l"] != linear["pwm_l"])
    for key in ("theta", "pwm_l", "pwm_r"):
        np.testing.assert_array_equal(a[key], -b[key])


def test_i_repeat_the_same_eleven_episodes():
    p = ensemble.plants(250, 7)[200]
    settings = dict(gains=dict(design(), ax_cmd_shape=1))
    value, records = tasks.cost(p, settings, np.random.default_rng(7))
    assert np.isfinite(value)
    assert (value, records) == tasks.cost(p, settings, np.random.default_rng(7))
    assert list(records) == ["get up", "push", "hard push", "bump", "low battery", "noisy rest",
                             "drive", "fast drive", "rough drive", "slope", "late push"]
    for name in ("push", "hard push", "bump", "low battery", "late push"):
        assert records[name]["travel_m"] > 0


def test_i_charge_for_the_farthest_travel_from_push_onset():
    gains = dict(design(), ax_cmd_shape=1)
    mild, _ = tasks.score("push", "push", dict(force=1), gains=gains)
    hard, cost = tasks.score("push", "push", dict(force=3), gains=gains)
    assert 0 < mild["travel_m"] < hard["travel_m"]
    phi = run("push", dict(force=3), gains=gains)["phi"][round(DEFAULT["onset"]/DT):]
    assert hard["travel_m"] == pytest.approx(max(abs(phi - phi[0]))*DEFAULT["radius"])
    assert cost == pytest.approx(hard["settle_s"] + hard["peak_deg"]/20 + 2*hard["travel_m"])


def test_i_add_ten_ms_to_the_push_within_the_latency_bound():
    limit = SPEC["latency"]["bounds"][1]
    for latency, expected in [(0.003, 0.013), (limit, limit)]:
        runs = dict(tasks.episodes(dict(latency=latency), np.random.default_rng(7)))
        assert runs["late push"]["params"]["latency"] == pytest.approx(expected)


def test_i_reload_the_best_policy_after_two_iterations(tmp_path, monkeypatch):
    monkeypatch.setattr(tune, "OUT", tmp_path)
    monkeypatch.setattr(train, "OUT", tmp_path)
    monkeypatch.setattr(tasks, "OUT", tmp_path)
    vector = tune.tune(iterations=2, directions=2, batch=1, workers=1)
    assert len(vector) == 6 and np.isfinite(vector).all()
    linear = tmp_path / "linear.json"
    tuned = json.loads(linear.read_text())
    np.testing.assert_allclose(tuned["multipliers"], np.exp(vector))
    assert tuned["gains"]["ax_cmd_shape"] == 1
    assert tuned["held_out"] <= tuned["lqr"]
    weights = train.train(iterations=2, directions=2, batch=1, workers=1, gains=tuned["gains"])
    assert len(weights) == 72
    assert np.any(weights[:60])
    policy = tmp_path / "policy.json"
    saved = json.loads(policy.read_text())
    assert saved["gains"] == tuned["gains"]
    assert saved["base"] == tuned["held_out"]
    np.testing.assert_array_equal(weights, saved["weights"])
    args = ["tasks", "--plants", "1", "--gains", str(linear), "--policy", str(policy)]
    monkeypatch.setattr(sys, "argv", args)
    tasks.main()
    results = json.loads((tmp_path / "tasks.json").read_text())["results"]
    base = "lqr" if saved["gains"] == dict(design(), ax_cmd_shape=1) else "tuned"
    assert list(results) == ["shipped", "lqr", "tuned", base + " + net"]
    settings = dict(gains=saved["gains"], policy=saved["weights"])
    _, records = tasks.cost(ensemble.plants(250, 7)[200], settings, np.random.default_rng(1))
    assert results[base + " + net"] == [records]


def test_i_use_lqr_for_a_policy_without_gains(tmp_path, monkeypatch):
    monkeypatch.setattr(tasks, "OUT", tmp_path)
    linear = tmp_path / "linear.json"
    linear.write_text(json.dumps(dict(gains=dict(ax_cmd_shape=1))))
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps(dict(weights=[0]*72)))
    args = ["tasks", "--plants", "1", "--gains", str(linear), "--policy", str(policy)]
    monkeypatch.setattr(sys, "argv", args)
    tasks.main()
    results = json.loads((tmp_path / "tasks.json").read_text())["results"]
    assert results["lqr + net"] == results["lqr"] != results["tuned"]


def test_i_cannot_leave_all_zero_weights(tmp_path, monkeypatch):
    # Opposite perturbations give the same output there, so every pair ties.
    monkeypatch.setattr(train, "OUT", tmp_path)
    weights = train.train(iterations=1, directions=2, batch=1, workers=1, random_hidden=False)
    np.testing.assert_array_equal(weights, np.zeros(72))
