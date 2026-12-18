import math

import pytest

from balancesim.sim import DT, Params, Plant, State


def passive(**kwargs):
    return Plant(Params(efficiency=0, viscous=0, coulomb=0, breakaway=0, rotor=3e-4), State(**kwargs))


def energy(cart):
    p, x = cart.p, cart.x
    ml = (p.mass-p.wheels)*p.height
    return (0.5*(p.mass*p.radius**2 + p.spin)*x.omega**2
            + ml*p.radius*math.cos(x.theta)*x.omega*x.rate
            + 0.5*(p.inertia + ml*p.height)*x.rate**2
            + 0.5*p.rotor*(x.omega - x.rate)**2
            + ml*p.gravity*math.cos(x.theta))


def test_energy():
    cart = passive(theta=0.4, omega=1.2, rate=-0.1)
    before = energy(cart)
    cart.step(1000)
    assert energy(cart) == pytest.approx(before, rel=1e-7)


def test_unstable_pole_with_free_axle():
    cart = passive(theta=1e-7)
    p = cart.p
    ml = (p.mass-p.wheels)*p.height
    wheel = p.mass*p.radius**2 + p.spin + p.rotor
    reduced = p.inertia + ml*p.height + p.rotor - (ml*p.radius - p.rotor)**2/wheel
    pole = math.sqrt(ml*p.gravity/reduced)
    x = cart.step(40)
    assert math.acosh(x.theta/1e-7)/(40*DT) == pytest.approx(pole, rel=1e-5)


def test_motor_table_and_breakaway():
    # MC130 p.5 gives shaft speed only. 10% is our engineering allowance.
    motor = Plant(Params(battery=6, drop=0), State(), 1)
    assert motor.step(200, 3600).omega*60/(2*math.pi) == pytest.approx(350, rel=0.10)
    cart = Plant(Params(), State(), 1)
    assert cart.step(100, 110).omega == 0
    assert cart.step(100, 130).omega > 0
