#pragma once
#include "plant.h"
#include <stdint.h>

typedef struct {
    uint16_t seq;
    int16_t tilt, gyro, enc_a, enc_b, pwm_l, pwm_r;
    uint16_t flags;
    double left, right; /* actual firmware velocities, m/s */
    state_t state;      /* at interrupt entry */
    double traction, normal;
    int16_t vx, vw, balance_out, velocity_out, ref;
} trace_t;

typedef struct sim sim_t;
API sim_t *sim_create(void);
API void sim_destroy(sim_t *s);
API void sim_set(sim_t *s, const params_t *p);
API void *sim_module(sim_t *s); /* borrowed until reset or destroy */
API int sim_reset(sim_t *s, const char *module, state_t initial, int side, int polarity, int first_fresh, uint32_t seed);
API void sim_step(sim_t *s, int n, trace_t *out); /* caller owns n records, NULL discards */
API void sim_plain(plant_t *cart, int n, double pwm);
API void sim_motor(const params_t *p, int n, const double *pwm, const double *fresh, double *phase);
