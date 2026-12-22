#pragma once

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

typedef struct {
    double mass, wheels, height, inertia, spin, radius, gravity;
    double battery, drop, resistance, gear, k, efficiency, viscous, coulomb, stick;
    double fresh_delay, held_delay, latency, tilt_bias, gyro_bias, tilt_noise, gyro_noise;
    double substeps, force, lever, duration, onset, encoder_noise, breakaway, rotor;
    double slope, ripple, wavelength, bump, bump_at, bump_length, reach, rise, scrape;
} params_t;

typedef struct { double phi, omega, theta, rate; } state_t;

typedef struct {
    params_t p;
    state_t x;
    int side;
} plant_t;

API double plant_slope(const params_t *p, double s);
API void plant_grip(const plant_t *cart, double pwm, double force, double *traction, double *normal);

/* Advance a constant input segment. PWM is the mean of both channels. */
API void plant_step(plant_t *plant, double dt, int steps, double pwm, double force);
