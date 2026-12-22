#include "sil.h"
#ifdef _WIN32
#include <windows.h>
#define open_module(path) LoadLibraryA(path)
#define close_module FreeLibrary
#define symbol GetProcAddress
#else
#include <dlfcn.h>
#define open_module(path) dlopen(path, RTLD_NOW | RTLD_LOCAL)
#define close_module dlclose
#define symbol dlsym
#endif
#include "ax_robot.h"

#define HISTORY 8
#define DT (1.0 / PID_RATE)
#define RAD (3.14159265358979323846 / 180)
typedef void (*controller_t)(trace_t *, int);

struct sim {
    void *module;
    controller_t control;
    plant_t cart;
    state_t history[HISTORY];
    uint32_t rng, tick;
    double pwm, phase_a, phase_b;
    int polarity, first_fresh;
};

sim_t *sim_create(void) { return calloc(1, sizeof(sim_t)); }
void sim_set(sim_t *s, const params_t *p) { s->cart.p = *p; }

void sim_destroy(sim_t *s)
{
    if (s->module) close_module(s->module);
    free(s);
}

void *sim_module(sim_t *s) { return s->module; }

int sim_reset(sim_t *s, const char *module, state_t initial, int side, int polarity, int first_fresh, uint32_t seed)
{
    /* Power cycle even the function-local integrators and one-shot signal generator. */
    if (s->module) close_module(s->module);
    s->module = open_module(module);
    if (!s->module) return -1;
    s->control = (controller_t)symbol(s->module, "control");
    if (!s->control) return -1;
    s->cart.x = initial;
    s->cart.side = side;
    s->rng = seed;
    s->polarity = polarity;
    s->first_fresh = first_fresh;
    s->tick = 0;
    s->pwm = s->phase_a = s->phase_b = 0;
    for (int i = 0; i < HISTORY; ++i) s->history[i] = initial;
    return 0;
}

static double noise(sim_t *s)
{
    s->rng = 1664525u*s->rng + 1013904223u;
    return (s->rng/4294967296.0 - 0.5)*sqrt(12);
}

static int16_t counts(double v) { return (int16_t)round(fmax(-32768, fmin(32767, v))); }

static void sensors(sim_t *s, trace_t *row)
{
    params_t *p = &s->cart.p;
    unsigned i = s->tick;
    s->history[i % HISTORY] = row->state;
    if (row->flags & 1) {
        double lag = p->latency / DT;
        unsigned j = i - (unsigned)lag;
        double t = lag - (unsigned)lag;
        state_t a = s->history[j % HISTORY], b = s->history[(j-1) % HISTORY];
        double angle = a.theta + t*(b.theta - a.theta);
        double rate = a.rate + t*(b.rate - a.rate);
        row->tilt = counts((-angle/RAD + p->tilt_bias + p->tilt_noise*noise(s))*100);
        row->gyro = counts((-rate/RAD + p->gyro_bias + p->gyro_noise*noise(s))/0.061);
    }
    row->enc_a = counts(s->phase_a + p->encoder_noise*noise(s));
    row->enc_b = counts(s->phase_b + p->encoder_noise*noise(s));
    s->phase_a -= row->enc_a;
    s->phase_b -= row->enc_b;
}

static void advance(plant_t *cart, int fresh, double old, double pwm, double force)
{
    params_t *p = &cart->p;
    double delay = fresh ? p->fresh_delay : p->held_delay;
    double h = DT/p->substeps;
    if (delay > 0) plant_step(cart, delay, (int)ceil(delay/h), old, force);
    plant_step(cart, DT-delay, (int)ceil((DT-delay)/h), pwm, force);
}

/* Replay measured side-test inputs without rounding intermediate positions. */
void sim_motor(const params_t *p, int n, const double *pwm, const double *fresh, double *phase)
{
    plant_t cart = {.p = *p, .side = 1};
    for (int i = 0; i < n; ++i) {
        phase[i] = cart.x.phi*WHEEL_RESOLUTION/(360*RAD);
        advance(&cart, (int)fresh[i], i ? pwm[i-1] : 0, pwm[i], 0);
    }
}

void sim_step(sim_t *s, int n, trace_t *out)
{
    params_t *p = &s->cart.p;
    for (int k = 0; k < n; ++k, ++s->tick) {
        int fresh = s->first_fresh ^ (s->tick & 1);
        trace_t row = {.seq = (uint16_t)s->tick, .flags = fresh, .state = s->cart.x};
        double time = s->tick*DT;
        double force = time >= p->onset && time < p->onset+p->duration ? p->force : 0;
        if (out) plant_grip(&s->cart, s->pwm, force, &row.traction, &row.normal);
        sensors(s, &row);
        s->control(&row, s->cart.side);
        if (out) out[k] = row;

        double pwm = s->polarity*(row.pwm_l + row.pwm_r)*0.5;
        advance(&s->cart, fresh, s->pwm, pwm, force);
        s->pwm = pwm;
        state_t x = s->cart.x;
        double travel = ((x.phi-row.state.phi) - (x.theta-row.state.theta))*WHEEL_RESOLUTION/(360*RAD);
        s->phase_a -= travel;
        s->phase_b += travel;
    }
}

void sim_plain(plant_t *cart, int n, double pwm)
{
    for (int i = 0; i < n; ++i)
        plant_step(cart, DT, (int)cart->p.substeps, pwm, 0);
}
