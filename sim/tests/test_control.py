import ctypes as C
import math

import numpy as np
import pytest

from balancesim.sim import BUILD, DT, EXT, State, run


def test_forward_encoder_round_trip():
    # A fixed shaft speed independent of the feedback command.
    w = 10*2*math.pi/(2496*DT)
    x = run("motor", dict(efficiency=0, viscous=0, coulomb=0, breakaway=0),
            initial=State(omega=w), steps=50)[1:]
    assert np.all(x["enc_a"] == -10) and np.all(x["enc_b"] == 10)
    for side in ("left", "right"):
        np.testing.assert_allclose(x[side], -w*0.033, rtol=3e-6)


def test_hold_delay_and_reset():
    p = dict(tilt_noise=0.015, gyro_noise=0.2)
    x = run("prbs", p)
    np.testing.assert_array_equal(x, run("prbs", p))
    np.testing.assert_array_equal(x["flags"] & 1, 1-np.arange(len(x)) % 2)
    for key in ("tilt", "gyro"):
        np.testing.assert_array_equal(x[key][1::2], x[key][::2])
    assert np.all(x["flags"][:2000] & 4 == 0)
    assert np.all(x["flags"][2000:] & 4)
    assert run("prbs")[2000]["pwm_l"] == -250
    motor = run("motor")
    assert np.all(motor["flags"][600:] & 8)
    assert motor[600]["pwm_l"] == 300 and motor[800]["pwm_l"] == -300
    faster = run("motor", dict(fresh_delay=0, held_delay=0))
    assert faster[601]["omega"] > motor[601]["omega"]
    assert faster[602]["phi"] > motor[602]["phi"]


def test_balance_and_motor_sign():
    rest = run(initial=State(theta=math.radians(1)), steps=4000)
    assert np.max(abs(rest["tilt"])) < 500
    x = run("push")
    assert np.all(x["flags"] & 2)
    assert 4 < np.max(abs(x["tilt"]))/100 < 20
    assert np.max(abs(x["tilt"][-200:])) < 250
    assert np.max(abs(x["left"][-200:])) < 0.15
    wrong = run("push", polarity=-1)
    assert np.any(abs(wrong["theta"]) > math.pi/4)
    assert np.any((wrong["flags"] & 2) == 0)


@pytest.mark.parametrize("angle", [-46, 46])
def test_fall_cut_on_next_step(angle):
    x = run(initial=State(theta=math.radians(angle)), steps=4)
    assert x[0]["pwm_l"] != 0
    assert np.all((x["flags"][1:] & 2) == 0)
    for key in ("pwm_l", "pwm_r"):
        assert np.all(x[key][1:] == 0)


def test_saved_units():
    # Release the test's module reference before the next simulated power cycle.
    import _ctypes
    import os
    module = C.CDLL(str(BUILD / ("normal" + EXT)))
    try:
        assert module.load_settings(0xB6C8, 4600) == 2300
        assert module.load_settings(0xB6C9, 4600) == 4600
    finally:
        (_ctypes.FreeLibrary if os.name == "nt" else _ctypes.dlclose)(module._handle)


def test_sysid_drive():
    x = run("sysid_drive")
    np.testing.assert_array_equal(np.flatnonzero(x["flags"] & 16), np.arange(200, 2600))
    np.testing.assert_array_equal(x["vx"][200:2600], np.repeat([250, 0, -250, 0], 600))
    assert not x["vx"][:200].any() and not x["vx"][2600:].any()
    assert not x["vw"].any() and not (x["flags"] & 4).any()
    assert x["velocity_out"][200] != 0
    again = run("sysid_drive", schedule=[(1, "G"), (2, "G"), (13, "G")])
    np.testing.assert_array_equal(again[:2600], x[:2600])
    assert again["vx"][2600] == 250


@pytest.mark.parametrize("stop", [(2, 0, 0), (2, "S"), (5, "S")])
def test_drive_cancel(stop):
    x = run("sysid_drive", schedule=[(1, "G"), stop])
    i = round(stop[0]/DT)
    assert x["flags"][i-1] & 16
    assert not (x["flags"][i:] & (16 | 4)).any()
    assert not x["vx"][i:].any()


def test_automatic_tests_on_request():
    x = run("prbs", steps=5000, schedule=[(12, "ax_sysid_test=0"), (14, "ax_sysid_test=1")])
    np.testing.assert_array_equal(np.flatnonzero(x["flags"] & 4),
                                  np.r_[np.arange(2000, 2400), np.arange(4800, 5000)])
    # A drive test keeps the test signal waiting, then the 10 s start over.
    x = run("sysid_drive", steps=4800, schedule=[(1, "G"), (2, "ax_sysid_test=1")])
    np.testing.assert_array_equal(np.flatnonzero(x["flags"] & 16), np.arange(200, 2600))
    np.testing.assert_array_equal(np.flatnonzero(x["flags"] & 4), np.arange(4600, 4800))


def test_drive_interlocks():
    motor = run("motor", schedule=[(4, "G")])
    assert not (motor["flags"] & 16).any()
    prbs = run("prbs", steps=14100, schedule=[(11, "G"), (70.3, "G")])
    assert np.all(prbs["flags"][2000:14000] & 4)
    assert not (prbs["flags"][:14060] & 16).any()
    assert prbs["flags"][14060] & 16
    fall = run("sysid_drive", polarity=-1, steps=400, schedule=[(1, "G"), (1.3, "G")])
    i = np.flatnonzero(abs(fall["tilt"]) > 4500)[0]
    assert fall["flags"][i-1] & 16
    assert not (fall["flags"][i:] & 16).any() and not fall["vx"][i:].any()
