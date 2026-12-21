# Shaping a drive command

## Why the speed swings

I take positive travel here along positive firmware `vx`, opposite to the
[plant's x axis](model.md). I call the filtered encoder speed $v_f$ and its
integral $x$. With the shipped gains, the velocity output before the sign
flip is

$$
u_v = K_p v_f - K_i (x_{ref}-x), \qquad
x_{ref} = \int v_{ref}\,dt .
$$

With shaping off, $v_{ref}$ jumps to the command. Only the integral sees
that jump. The position target moves away at full speed while the cart
still needs to lean into the acceleration.

I treat the angle loop as fast and ignore filtering delay, friction offsets
and saturation for the slow motion. For positive travel, the motors need
roughly $-k_v v_f$ PWM at constant speed. The sign flip turns the proportional
term into $-K_p v_f$, so only the difference $K_p-k_v$ contributes damping.
I group the PWM needed to lean and accelerate into a positive coefficient
$A$ and write the slow approximation as

$$
A\ddot x + (K_p-k_v)\dot x + K_i x
= K_i x_{ref} + F_a a_{ref} + F_v v_{ref}.
$$

I get $\omega_n^2=K_i/A$ and $\zeta=(K_p-k_v)/(2\sqrt{A K_i})$.
A small positive margin above $k_v$ leaves a lightly damped mode.
This approximation omits the fast dynamics that limit how far I can
raise $K_p$. I keep both feedback gains fixed.

## What I change

I clamp the command to +/-700 mm/s and slew it at 500 mm/s². Every 5 ms
I divide the gap between the ramp and the reference by 60 ms to get
$a_{ref}$, then integrate it once to update $v_{ref}$. I use that speed
in the position integral. Before the sign flip I subtract the combined
feed-forward, limited to +/-3000 PWM counts. The acceleration term starts
the lean early. The speed term can supply the damping term at the requested
speed. Neither term changes the feedback poles in the slow model.

I use `Q` in a logging build to toggle both changes together. I start with
shaping off and keep the ramp and reference at the command while armed
so I can switch on at speed. I clear both on disarm. A stop command also
passes through the ramp. During an obstacle-avoidance manoeuvre the command
goes in unshaped, because the brake and reverse times of that state machine
were set for the plain response. I keep auto-midpoint frozen until the reference
reaches zero. I read bit 32 of each `SL` record for the switch state.
The five settings stay in RAM.

## Motor slope

I set steady shaft speed $w=v/r$ and balance motor torque against viscous
drag, $\eta N k i=bw$. Substituting into the [motor voltage equation](model.md#motor-and-friction)
gives the PWM slope in counts per m/s,

$$
k_v=\frac{3600}{r(V_b-V_d)}
\left(kN+\frac{R b}{\eta N k}\right).
$$

I check the slope between two positive steady speeds on the supported
plant so the constant Coulomb friction offset cancels.

## Which plants I keep

I start with [initial.json](../params/initial.json). I multiply each mass,
body height, body and wheel inertia, resistance, motor constant, viscous
drag, Coulomb friction and breakaway torque by an independent log-uniform
factor from 1/1.5 to 1.5. I clip each value to its bounds and keep breakaway
at least as large as Coulomb friction.

I draw efficiency from 0.6 to 0.95, battery voltage from 7 to 8.4 V,
driver drop from 0 to 0.6 V, sensor latency from 0 to 8 ms and reflected
rotor inertia from 0 to 0.0006 kg m², all uniformly. I fix gyro, tilt and
encoder noise at 0.3 deg/s, 0.02 deg and 0.35 count RMS.

I use [the push report](../../tools/push_report.py) to find events in
[the push recording](../../measurements/2026-12-17/push_run2_plot.csv).
I simulate a 1 N push and scale the force by the ratio of the recording's
median peak to the simulated peak. I discard forces outside the model
bounds. On both runs I reject falls, disarms after the first second and
tilt swings over 2 degrees peak to peak in the second before the push.

I keep the scaled run if its peak is 7 to 12 degrees and its settling time
falls between the 10th and 90th percentiles of the recorded pushes. I time
settling from the first 2 degree crossing until tilt stays in a 2 degree
wide band for half a second. I cap the draws at 40 times the requested
count and cache the accepted plants and forces by count and seed in `out/`.

## Running the comparison

From `sim/` I run

```sh
python -m balancesim.build
python -m balancesim.ensemble --plants 250 --seed 7 --vx 250
```

I compare the shipped law, default shaping and shaping with $F_v=K_p-k_v$
rounded per plant. I count failures and holds across all plants. A failure
means a fall or disarm. A hold means the speed entered the 20% band and
stayed there until the stop. I compute each median and 90th percentile
from runs that returned that metric. I save the individual scores and
summary in `out/ensemble.json` and the sorted curves in `out/ensemble.png`.

I use these numbers to rank designs in simulation. They are not measurements of the cart.
