import math

import numpy as np
import pytest
from scipy.integrate import trapezoid

from balancesim.sim import DT, Params, Plant, State, run


def touch(p):
    return math.atan2(p.rise, p.reach) + math.asin(p.radius/math.hypot(p.reach, p.rise))


def energy(cart):
    p, x = cart.p, cart.x
    ml = (p.mass-p.wheels)*p.height
    beta = x.theta + p.slope
    y = p.radius + p.rise*math.cos(beta) - p.reach*abs(math.sin(beta))
    return (0.5*(p.mass*p.radius**2 + p.spin)*x.omega**2
            + ml*p.radius*math.cos(beta)*x.omega*x.rate
            + 0.5*(p.inertia + ml*p.height)*x.rate**2
            + 0.5*p.rotor*(x.omega - x.rate)**2
            + ml*p.gravity*math.cos(x.theta)
            + p.mass*p.gravity*(p.radius*x.phi*math.sin(p.slope) + 0.5*min(0, y)**2/0.001))


def coast(cart):
    before = energy(cart)
    for _ in range(400):
        cart.step()
        after = energy(cart)
        assert after <= before + 1e-12
        before = after
    assert abs(cart.x.omega) < 1e-5
    assert abs(cart.x.rate) < 1e-5


@pytest.mark.parametrize("scenario", ["rest", "push", "drive"])
def test_i_keep_the_same_trace_until_contact(scenario):
    np.testing.assert_array_equal(run(scenario, dict(reach=0.04)), run(scenario))


def test_i_ignore_the_ground_on_the_side_stand():
    rows = run("motor", dict(slope=0.1, ripple=0.005, bump=0.01, reach=0.04))
    np.testing.assert_array_equal(rows, run("motor"))
    assert not rows["traction"].any() and not rows["normal"].any()


def test_i_follow_the_ground_at_the_axle():
    assert Plant(Params()).slope(0) == 0
    assert Plant(Params(slope=-0.1)).slope(1) == -0.1
    p = Params(ripple=0.006, wavelength=0.15)
    cart = Plant(p)
    wave = 2*math.pi/p.wavelength
    for s in (-0.1, 0, 0.02, 0.075):
        assert cart.slope(s) == pytest.approx(math.atan(p.ripple*wave*math.cos(wave*s)))

    p = Params(bump=0.008, bump_at=-0.1, bump_length=0.12)
    cart = Plant(p)
    s = np.linspace(p.bump_at, p.bump_at + p.bump_length, 2001)
    angle = np.array([cart.slope(x) for x in s])
    assert cart.slope(s[0]-0.01) == cart.slope(s[-1]+0.01) == 0
    assert trapezoid(angle, s) == pytest.approx(0, abs=1e-12)
    assert trapezoid(np.tan(angle[:1001]), s[:1001]) == pytest.approx(p.bump, rel=1e-6)


def test_i_conserve_energy_on_a_ramp():
    p = Params(slope=0.1, efficiency=0, viscous=0, coulomb=0, breakaway=0, rotor=3e-4)
    cart = Plant(p, State(theta=0.4, omega=1.2, rate=-0.1))
    before = energy(cart)
    for _ in range(round(1/DT)):
        cart.step()
        assert energy(cart) == pytest.approx(before, rel=1e-6)


def test_i_hold_position_and_pull_uphill():
    p = Params(slope=0.087)
    rows = run(params=dict(slope=p.slope), steps=2000)
    assert np.all(rows["flags"] & 2)
    assert np.ptp(rows["phi"][-1000:])*p.radius < 0.04
    assert abs(rows["omega"][-1000:].mean())*p.radius < 0.005
    last = rows[-round(1/DT):]
    lean = math.asin(p.mass*p.radius*math.sin(p.slope)/((p.mass-p.wheels)*p.height))
    assert last["theta"].mean() == pytest.approx(lean, abs=math.radians(0.7))
    assert last["traction"].mean() == pytest.approx(p.mass*p.gravity*math.sin(p.slope), rel=0.15)


@pytest.mark.parametrize("side", [-1, 1])
def test_i_settle_on_either_side(side):
    p = Params(reach=0.04, rise=0.08)
    cart = Plant(p, State(theta=side*(touch(p)+0.02)))
    coast(cart)
    assert cart.x.theta == pytest.approx(side*touch(p), abs=math.radians(1.5))
    assert 0 < cart.grip()[1] < p.mass*p.gravity


def test_i_report_the_load_even_when_the_wheels_would_lift():
    p = Params(reach=0.04)
    cart = Plant(p, State(theta=touch(p)+0.02))
    x = cart.step(1000)
    arm = p.rise*math.sin(x.theta) + p.reach*math.cos(x.theta)
    support = (p.mass-p.wheels)*p.gravity*p.height*math.sin(x.theta)/arm
    assert cart.grip()[1] == pytest.approx(p.mass*p.gravity - support)
    assert cart.grip()[1] < 0


def test_i_lose_speed_to_scraping():
    def travel(scrape):
        p = Params(reach=0.04, rise=0.08, scrape=scrape)
        cart = Plant(p, State(theta=touch(p)))
        start = cart.step(400).phi
        distance = p.radius*(cart.step(200, 800).phi - start)
        coast(cart)
        return distance

    assert 0 < travel(0.6) < travel(0)


def test_i_sample_grip_before_the_pwm_write():
    p = Params()
    traction, normal = Plant(p).grip()
    assert traction == 0
    assert normal == pytest.approx(p.mass*p.gravity, rel=0.01)
    push = run("push", dict(onset=0), steps=1)
    assert push["traction"][0] != 0

    cart = Plant(p, State(theta=0.05))
    rows = run(initial=cart.x, steps=2)
    assert rows["pwm_l"][0] != 0
    for row, pwm in zip(rows, [0, rows["pwm_l"][0]]):
        cart.x = State(*(row[k] for k in ("phi", "omega", "theta", "rate")))
        assert (row["traction"], row["normal"]) == pytest.approx(cart.grip(pwm))


def test_i_land_after_the_firmware_cuts_power():
    params = dict(reach=0.04, rise=0.08, force=10)
    rows = run("push", params)
    last = rows[-200:]
    assert not (last["flags"] & 2).any()
    assert np.max(abs(rows["theta"])) < math.pi/2
    np.testing.assert_allclose(abs(last["theta"]), touch(Params(**params)), atol=math.radians(1.5))
    assert max(abs(last["omega"])) < 1e-5
    assert max(abs(last["rate"])) < 1e-5
