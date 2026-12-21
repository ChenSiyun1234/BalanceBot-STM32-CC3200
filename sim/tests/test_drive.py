import numpy as np
import pytest

from balancesim.ensemble import kv, plants, score, summary
from balancesim.response import metrics
from balancesim.sim import DRIVE, DT, Params, Plant, State, run

SHAPED = {"ax_cmd_shape": 1}


@pytest.mark.parametrize("scenario", ["rest", "push", "drive"])
def test_i_get_the_stock_trace_with_shaping_off(scenario):
    stock = run(scenario, module="stock")
    off = run(scenario, module="normal", gains={"ax_cmd_shape": 0})
    assert not stock["ref"].any()
    for field in stock.dtype.names:
        if field != "ref":
            np.testing.assert_array_equal(stock[field], off[field])


def test_i_limit_the_reference_in_both_directions():
    rows = run("drive", gains=SHAPED)
    start, stop = np.flatnonzero(np.diff(rows["vx"])) + 1
    ref = rows["ref"]
    assert not ref[:start].any()
    assert np.all((0 <= ref) & (ref <= 250))
    assert np.all(np.diff(ref[:stop]) >= 0)
    assert np.all(np.diff(ref[stop-1:]) <= 0)
    # I check two ticks together because 2.5 mm/s rounds to 2 or 3 in the trace.
    assert np.max(abs(np.diff(ref))) <= np.ceil(500*DT)
    assert np.max(abs(ref[2:] - ref[:-2])) <= 500*2*DT
    ticks = round((250/500 + 6*0.060)/DT)
    assert ref[start+ticks-1] >= 0.99*250
    assert ref[stop+ticks-1] <= 0.01*250
    assert ref[-1] == 0


def test_i_clear_the_reference_on_disarm():
    rows = run("drive", gains=dict(SHAPED, ax_cmd_accel=0), schedule=[(0, "F")],
               steps=10, initial=State(theta=0.9))
    assert rows["ref"][0] > 0
    assert np.all((rows["flags"][1:] & 2) == 0)
    assert np.all(rows["vx"] == 250)
    assert not rows["ref"][1:].any()


def test_i_leave_the_command_plain_during_avoidance():
    # O marks a manoeuvre as running in the shim. Commands then reach the loop unshaped.
    rows = run("drive", gains=SHAPED, steps=1000,
               schedule=[(1, 250, 0), (1.2, "O"), (3, 0, 0), (4, "O")])
    ref = rows["ref"]
    assert 0 < ref[239] < 250
    assert np.all(ref[241:600] == 250)
    assert not ref[601:].any()


def test_i_clamp_tau_and_feed_forward_without_a_ramp():
    gains = dict(SHAPED, ax_cmd_accel=0, ax_cmd_tau_ms=-1, ax_ff_accel=3000)
    rows = run("drive", schedule=[(0, "F")], gains=gains, steps=1)
    assert rows["ref"][0] == 125
    assert rows["velocity_out"][0] == 3000


def test_i_reduce_overshoot_and_stopping_distance():
    shipped = metrics(run("drive"))
    shaped = metrics(run("drive", gains=SHAPED))
    for key in ("overshoot_pct", "stop_mm"):
        assert shaped[key] < shipped[key]


def test_i_reduce_peak_tilt_at_full_speed():
    schedule = [(DRIVE[0][0], 700, 0), DRIVE[1]]
    shipped = run("drive", schedule=schedule)
    shaped = run("drive", schedule=schedule, gains=SHAPED)
    result = metrics(shaped, 700)
    assert not result["fell"] and not result["disarmed"]
    # I stop at the first disarm because the model has no ground impact.
    end = np.flatnonzero((shipped["flags"] & 2) == 0)
    peak = abs(shipped["theta"][:end[0] if end.size else None]).max()
    assert abs(shaped["theta"]).max() < peak


def test_i_reduce_median_overshoot_across_plants(tmp_path, monkeypatch):
    monkeypatch.setattr("balancesim.ensemble.OUT", tmp_path)
    sample = plants(8, seed=7)
    assert len(sample) == 8
    shipped = summary(score(sample, {}))
    shaped = summary(score(sample, SHAPED))
    assert shaped["overshoot_pct"][0] < shipped["overshoot_pct"][0]


def test_i_recover_kv_from_two_steady_speeds():
    motor = Plant(Params(), State(), 1)
    slow = motor.step(400, 1000).omega
    fast = motor.step(400, 3000).omega
    assert kv({}) == pytest.approx(2000/((fast-slow)*motor.p.radius), rel=0.10)


def test_i_log_each_switch_during_a_drive():
    rows = run("sysid_drive", schedule=[(1, "G"), (2, "Q"), (6, "Q")])
    active = (rows["seq"] >= 400) & (rows["seq"] < 1200)
    np.testing.assert_array_equal((rows["flags"] & 32) != 0, active)
    assert rows["ref"][400] == 250
    assert 0 < rows["ref"][810] < 250
    assert not rows["ref"][1200]
