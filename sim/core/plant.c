#include "plant.h"
#include <math.h>
#include <stddef.h>

double plant_slope(const params_t *p, double s)
{
    const double pi = 3.14159265358979323846;
    double grade = 0;
    if (p->ripple) {
        double wave = 2*pi/p->wavelength;
        grade = p->ripple*wave*cos(wave*s);
    }
    if (p->bump && s >= p->bump_at && s <= p->bump_at + p->bump_length)
        grade += p->bump*pi/p->bump_length*sin(2*pi*(s-p->bump_at)/p->bump_length);
    return p->slope + atan(grade);
}

static state_t derivative(const plant_t *cart, state_t x, double pwm, double force, double h,
                          double *traction, double *normal)
{
    const params_t *p = &cart->p;
    double r = p->radius, m = p->mass - p->wheels, l = p->height;
    double s = sin(x.theta), c = cos(x.theta);
    double alpha = 0, sb = s, cb = c, uphill = 0;
    if (!cart->side && (p->slope || p->ripple || p->bump)) {
        alpha = plant_slope(p, r*x.phi);
        sb = sin(x.theta + alpha);
        cb = cos(x.theta + alpha);
        uphill = p->mass*p->gravity*sin(alpha);
    }
    /* The rotors turn with the shaft, so their reflected inertia sits on the relative
       coordinate (omega - rate): it adds to both diagonal terms and takes from the coupling. */
    double a = p->mass*r*r + p->spin + p->rotor, b = m*l*r*cb - p->rotor;
    double d = p->inertia + m*l*l + p->rotor;
    double f = r*(force + m*l*sb*x.rate*x.rate) - r*uphill;
    double g = m*l*p->gravity*s + force*p->lever*c;

    double sliding = 0, support = 0;
    if (!cart->side && p->reach) {
        double k = p->mass*p->gravity/0.001;
        for (int i = 0; i < 2; ++i) {
            double offset = i ? -p->reach : p->reach;
            double dx = p->rise*cb - offset*sb;
            double y = r + dx;
            if (y >= 0) continue;
            double dy = -p->rise*sb - offset*cb;
            double v = r*x.omega + dx*x.rate;
            double n = fmax(0, -k*y - 2*sqrt(k*p->mass)*dy*x.rate);
            double drag = -p->scrape*n*fmax(-1, fmin(1, v/0.01));
            sliding += drag;
            support += n;
            f += r*drag;
            g += n*dy + drag*dx;
        }
    }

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
    state_t v = {x.omega, free_w + gain_w*torque, x.rate, free_q - gain_q*torque};
    if (traction) {
        *traction = p->mass*r*v.omega + m*l*(cb*v.rate - sb*x.rate*x.rate) + uphill - force - sliding;
        *normal = p->mass*p->gravity*cos(alpha) - support - m*l*(sb*v.rate + cb*x.rate*x.rate);
    }
    return v;
}

void plant_grip(const plant_t *cart, double pwm, double force, double *traction, double *normal)
{
    if (cart->side) {
        *traction = *normal = 0;
        return;
    }
    derivative(cart, cart->x, pwm, force, 0.005/cart->p.substeps, traction, normal);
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
        state_t a = derivative(cart, x, pwm, force, h, NULL, NULL);
        state_t b = derivative(cart, add(x,a,h/2), pwm, force, h, NULL, NULL);
        state_t c = derivative(cart, add(x,b,h/2), pwm, force, h, NULL, NULL);
        state_t d = derivative(cart, add(x,c,h), pwm, force, h, NULL, NULL);
        cart->x = add(add(add(add(x,a,h/6),b,h/3),c,h/3),d,h/6);
    }
}
