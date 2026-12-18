#include "plant.h"
#include <math.h>

static state_t derivative(const plant_t *cart, state_t x, double pwm, double force, double h)
{
    const params_t *p = &cart->p;
    double r = p->radius, m = p->mass - p->wheels, l = p->height;
    double s = sin(x.theta), c = cos(x.theta);
    /* The rotors turn with the shaft, so their reflected inertia sits on the relative
       coordinate (omega - rate): it adds to both diagonal terms and takes from the coupling. */
    double a = p->mass*r*r + p->spin + p->rotor, b = m*l*r*c - p->rotor;
    double d = p->inertia + m*l*l + p->rotor;
    double f = r*(force + m*l*s*x.rate*x.rate);
    double g = m*l*p->gravity*s + force*p->lever*c;

    double w = x.omega - x.rate;
    double voltage = pwm/3600 * (p->battery - p->drop);
    double current = (voltage - p->k*p->gear*w) / p->resistance;
    double torque = 2*(p->efficiency*p->gear*p->k*current - p->viscous*w);
    double limit = 2*p->coulomb;
    if (cart->side) {
        a = p->spin + p->rotor;
        b = f = g = 0;
        d = 1;
    }
    double det = a*d - b*b;
    double free_w = (d*f - b*g)/det, free_q = (a*g - b*f)/det;
    double gain_w = (d+b)/det, gain_q = cart->side ? 0 : (a+b)/det;
    if (fabs(w) < p->stick) {
        /* Friction needed to arrest relative motion over this substep. */
        double needed = torque + (free_w - free_q + w/h)/(gain_w + gain_q);
        torque -= fabs(needed) <= 2*p->breakaway ? needed : copysign(limit, needed);
    } else {
        torque -= copysign(limit, w);
    }
    return (state_t){x.omega, free_w + gain_w*torque, x.rate, free_q - gain_q*torque};
}

static state_t add(state_t x, state_t v, double h)
{
    return (state_t){x.phi+h*v.phi, x.omega+h*v.omega, x.theta+h*v.theta, x.rate+h*v.rate};
}

void plant_step(plant_t *cart, double dt, int steps, double pwm, double force)
{
    double h = dt/steps;
    for (int i = 0; i < steps; ++i) {
        state_t x = cart->x;
        state_t a = derivative(cart, x, pwm, force, h);
        state_t b = derivative(cart, add(x,a,h/2), pwm, force, h);
        state_t c = derivative(cart, add(x,b,h/2), pwm, force, h);
        state_t d = derivative(cart, add(x,c,h), pwm, force, h);
        cart->x = add(add(add(add(x,a,h/6),b,h/3),c,h/3),d,h/6);
    }
}
