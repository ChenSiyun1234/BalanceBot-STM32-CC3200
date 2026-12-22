import _ctypes
import ctypes as C
import os

import numpy as np
import pytest
from scipy.signal import find_peaks

from balancesim import ensemble
from balancesim.compare import drive, failed, push
from balancesim.lqr import SHIPPED, design, dlqr, feed_forward, firmware, linear, modes, vector, weights
from balancesim.response import speeds
from balancesim.sim import BUILD, DRIVE, DT, EXT, run


def test_i_match_the_firmware_gains():
    module = C.CDLL(str(BUILD / ("normal" + EXT)))
    try:
        module.get_gain.argtypes = [C.c_char_p]
        assert {name: module.get_gain(name.encode()) for name in SHIPPED} == SHIPPED
    finally:
        (_ctypes.FreeLibrary if os.name == "nt" else _ctypes.dlclose)(module._handle)
    K = dlqr(*linear(), weights(), 10)
    np.testing.assert_allclose(vector(firmware(K)), K)


def test_i_predict_the_speed_swing_with_the_shipped_gains():
    wn, zeta = modes(*linear(), vector(SHIPPED))[0]
    assert -0.05 < zeta < 0.1
    period = 2*np.pi/(wn*np.sqrt(1-zeta**2))
    assert 2.0 < period < 2.7
    speed, _ = speeds(run("drive"))
    peaks, _ = find_peaks(-speed[:round(DRIVE[1][0]/DT)], prominence=40)
    assert len(peaks) >= 2
    assert (peaks[1] - peaks[0])*DT == pytest.approx(period, rel=0.2)


def test_i_recover_the_motor_slope_from_feed_forward():
    ff = feed_forward(*linear(), vector(SHIPPED))
    assert ff["ax_ff_vel"] == pytest.approx(2300 - ensemble.kv({}), rel=0.15)
    assert 300 < ff["ax_ff_accel"] < 1500   # leaning into 1 m/s^2 takes several hundred counts


def test_i_settle_sooner_and_hold_speed_on_the_nominal_plant():
    gains = dict(design(), ax_cmd_shape=1)
    assert all(0 < gains[name] <= 32767 for name in SHIPPED)
    shipped = push({}, gains={"ax_cmd_shape": 1})
    nominal = push({}, gains=gains)
    step = drive({}, 250, gains=gains)
    assert not (shipped["failed"] or nominal["failed"] or step["failed"])
    assert nominal["settle_s"] < shipped["settle_s"]
    assert step["hold_s"] < 1.5


def test_i_preserve_linear_pwm_and_balance_with_the_square_root_law():
    gains = dict(design(), ax_cmd_shape=1)
    kd = 0.1*gains["ax_balance_kd"]
    linear = run("push", gains=gains)
    off = run("push", gains=gains, law=(0, kd, 1, 1))
    np.testing.assert_array_equal(linear, off)
    added = run("push", gains=gains, law=(2, kd, 0, 0))
    for key in ("pwm_l", "pwm_r"):
        np.testing.assert_array_equal(added[key], linear[key])
    twisted = run("push", gains=gains, law=(1, kd, kd*np.sqrt(100), 0))
    assert not failed(twisted)
    assert np.any(twisted["pwm_l"] != linear["pwm_l"])


def test_i_recover_faster_and_stay_up_at_low_voltage(tmp_path, monkeypatch):
    monkeypatch.setattr(ensemble, "OUT", tmp_path)
    sample = ensemble.plants(8, 7)
    gains = dict(design(), ax_cmd_shape=1)
    shipped = [push(p, gains={"ax_cmd_shape": 1})["settle_s"] for p in sample]
    nominal = [push(p, gains=gains)["settle_s"] for p in sample]
    assert np.median(nominal) < np.median(shipped)
    assert not any(push(dict(p, battery=6.4), gains=gains)["failed"] for p in sample)
