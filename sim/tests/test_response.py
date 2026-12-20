import numpy as np
import pytest

from balancesim.logs import read, write
from balancesim.response import capture, metrics, replay, responses, speeds
from balancesim.sim import DEFAULT, DRIVE, DT, TRACE, run


def step(speed, tail=0):
    # One second at rest, two driving and one stopped. Positive vx rolls toward -x.
    x = np.zeros(800, dtype=TRACE)
    x["flags"] = 2
    x["omega"][200:600] = speed
    x["omega"][600:] = tail
    x["omega"] /= -1000*DEFAULT["radius"]
    x["phi"][1:] = np.cumsum(x["omega"][:-1])*DT
    return metrics(x, 100, 1, 3)


def test_first_order():
    tau = 0.4
    m = step(100*(1-np.exp(-np.arange(400)*DT/tau)))
    for pct in (10, 63, 90):
        assert m[f"t{pct}_s"] == pytest.approx(-tau*np.log(1-pct/100), abs=DT)
    assert m["overshoot_pct"] == 0
    assert m["hold_s"] == pytest.approx(-tau*np.log(0.2), abs=DT)


def test_delay_and_missing_response():
    m = step(np.where(np.arange(400) < 40, 0, 100))
    assert m["t10_s"] == m["t63_s"] == m["t90_s"] == pytest.approx(0.2)
    assert m["back_mm"] == m["error_mm_s"] == 0
    assert m["hold_s"] == pytest.approx(0.2)
    m = step(0)
    assert m["t10_s"] is m["t63_s"] is m["t90_s"] is m["hold_s"] is None
    assert m["error_mm_s"] == 100


def test_rollback_and_stop():
    v = np.full(400, 90)
    v[:3], v[3:23], v[23] = 0, -50, 125
    tail = np.zeros(200)
    tail[:20], tail[30:40] = 100, -10
    m = step(v, tail)
    assert m["back_mm"] == pytest.approx(5)
    assert m["back_s"] == pytest.approx(0.1)
    assert m["overshoot_pct"] == pytest.approx(25)
    assert m["error_mm_s"] == pytest.approx(10)
    assert m["stop_s"] == pytest.approx(0.2)
    assert m["stop_mm"] == pytest.approx(10.5)
    assert step(100, 20)["stop_s"] is None


def test_drive():
    x = run("drive")
    m = metrics(x)
    assert not m["fell"] and not m["disarmed"]
    assert m["t90_s"] is not None
    axle, wheel = speeds(x)
    assert axle[204:1204].mean() < 0 < wheel[204:1204].mean()
    np.testing.assert_array_equal(x["vx"], np.where((x["seq"] >= 204) & (x["seq"] < 1204), 250, 0))
    assert x["velocity_out"][204] != 0
    zero = run("drive", schedule=[(DRIVE[0][0], 0, 0)])
    np.testing.assert_array_equal(zero, run("rest", steps=len(zero)))


def test_task_ticks():
    schedule = [(0.006, -250, 60), (0.04, 0, 0)]
    for period, first in [(4, 4), (1, 2)]:
        x = run("drive", steps=10, schedule=schedule, command_period=period)
        assert np.flatnonzero(x["velocity_out"])[0] == first
        assert list(x["vx"]) == [0]*first + [-250]*(8-first) + [0]*2
        assert list(x["vw"]) == [0]*first + [60]*(8-first) + [0]*2


def test_failed_stop():
    x = run("drive")
    x["theta"][-2] = np.pi/3
    x["flags"][-1] = 0
    m = metrics(x)
    assert m["fell"] and m["disarmed"]
    assert m["stop_s"] is m["stop_mm"] is None


def test_gains():
    x = run("drive", gains={"ax_velocity_ki": 0})
    assert not x["pwm_l"].any()
    assert run("drive")["pwm_l"].any()
    with pytest.raises(ValueError, match="Unknown gain"):
        run("drive", gains={"ax_velocity": 42})


def test_capture_round_trip(tmp_path):
    path = tmp_path / "drive_sysid.csv"
    plant = run("drive")
    write(path, plant)
    rows = capture(path)
    radius_mm = DEFAULT["radius"]*1000
    np.testing.assert_allclose(rows["phi"]*radius_mm, plant["phi"]*radius_mm, atol=0.2)
    assert np.sqrt(np.mean(((rows["omega"]-plant["omega"])*radius_mm)**2)) < 5
    # Use when the command took effect, not when it arrived at the task.
    expected = metrics(plant, start=204*DT, stop=1204*DT)
    [(i, actual)] = responses(rows)
    assert i == 204
    for name, value in expected.items():
        if value is None or isinstance(value, bool):
            assert actual[name] is value
        else:
            tolerance = 3*DT if name in ("t10_s", "t63_s", "t90_s", "back_s", "hold_s", "stop_s") else 1.
            assert actual[name] == pytest.approx(value, abs=tolerance)


def test_capture_schedule(tmp_path):
    path = tmp_path / "run_sysid.csv"
    rows = run("sysid_drive")
    write(path, rows)
    assert list(dict(responses(capture(path)))) == [200, 1400]
    phone = run("drive", schedule=[(1.005, -250, 60), (2.015, 250, 0), (3, 0, 0)], command_period=1)
    phone["seq"] += 65000
    write(path, phone)
    data = capture(path)
    steps = dict(responses(data))
    assert list(steps) == [201, 403] and steps[201]["stop_s"] is None
    sim = replay(data, {})
    for key in ("vx", "vw", "pwm_l", "pwm_r"):
        np.testing.assert_array_equal(sim[key], phone[key])
    write(path, phone[[0, 2]])
    with pytest.raises(ValueError, match="contiguous"):
        capture(path)


def test_legacy_capture(tmp_path):
    path = tmp_path / "old.csv"
    path.write_text("t_host,seq,tilt,gyro,enc_a,enc_b,pwm_l,pwm_r,flags\n0,7,0,0,0,0,0,0,3\n")
    rows = read(path)
    assert rows["vx"][0] == rows["vw"][0] == 0
