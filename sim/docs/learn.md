# Learning a correction to the linear law

I rank designs in simulation in three steps.

1. I [design the linear law](control.md) with LQR on the nominal plant.
2. I tune its four feedback gains and two feed-forward values on the
   eleven tasks below. I save the best law in `out/linear.json`.
3. I hold those six values fixed and train a network to correct the PWM.
   I save the weights and the gains they go with in `out/policy.json`.

The network can improve on nominal LQR just by changing the effective
gains. I give the linear law the same task cost to optimise first. Then
I compare the network with that tuned law to see what the correction adds.

From `sim/` I run

```sh
python -m balancesim.build
python -m balancesim.lqr
python -m balancesim.tune --iterations 120 --seed 1
python -m balancesim.train --iterations 200 --gains out/linear.json
python -m balancesim.tasks --gains out/linear.json --policy out/policy.json
python -m balancesim.tasks --gains out/linear.json --policy out/policy.json --seed 11 --plants 100
```

I can pass any JSON file with a `gains` object to `train --gains`. If I
omit it, I train on nominal LQR. In `tasks` I use `--gains` for the
separate `tuned` row. I always score the network on its own saved gains,
using nominal LQR if the policy has none. I keep the latest comparison
in `out/tasks.json`.

## Lifting from a skid

I run `python -m balancesim.getup --plants 250 --seed 7` to save the
lift attempts and stand rates in `out/getup.json`.

I need wheel torque to oppose the body's gravity moment. At rest on level
ground I can get at most $\mu Mgr$ from tyre grip. With total mass $M$,
body mass $m$, wheel radius $r$ and centre height $l$ above the axle I need

$$
mgl\sin\theta \le \mu Mgr, \qquad \sin\theta \le \frac{\mu Mr}{ml}.
$$

At 90 degrees I have the largest gravity moment and no vertical lever arm
for horizontal acceleration of the axle. A skid stops the fall earlier,
where I can accelerate the base under the body. I choose first touch at
lean $\theta$ and place the foot at $x_c=\mathrm{out}\,l\sin\theta$.
I use $\mathrm{reach}=x_c\cos\theta+r\sin\theta$ and
$\mathrm{rise}=x_c\sin\theta-r\cos\theta$.

I let the plain plant settle for half a second. I try six constant PWM
levels, each with and without short reverse starts, and check [wheel
grip](model.md#wheel-grip) every 5 ms. I print the fastest time to
within 10 degrees including the reverse run. A dash means none of those
attempts worked within 1.5 s.

For the closed loop I start at first touch with zero speed and let the
firmware balance for 4 s. I count a stand if I stay armed and within
5 degrees throughout the last half second. I record the first entry
within 5 degrees separately. I use 1.5 for `out` in both tables.

## What I add to the PWM

I use the normal simulation module with `run(..., policy=weights)`. After
each armed control step I take the integer sum $u_L$ of the angle and
velocity outputs. In firmware signs my five inputs are midpoint-relative
tilt in degrees divided by 30, gyro rate in degrees/s divided by 300,
mean wheel speed in m/s, $u_L/3600$ and the previous correction divided
by 3600. I store 12 rows of five weights followed by 12 output weights.

$$
h=\tanh(W_1 x), \qquad \delta=3600\tanh(w_2^T h).
$$

I add $\delta$ to $u_L$, apply the dead-zone offset, clamp to +/-3600
and send the same PWM to both motors. I clear the correction on disarm.
I omit biases so reversing every input reverses the correction.

## How I score a plant

I enable command shaping for every design and use the [same response
metrics](control.md#scoring) throughout. I average eleven costs with equal
weight. I add 10 once for a lean past 45 degrees, disarm after 1 s or
a missed stand. On get-up and drive runs I add 5 if the peak ratio
of absolute traction to wheel load exceeds 0.8 or load reaches 0.05 N
or less. I check the first 2 s for get-up and the whole trace for drives.
I report low load as infinite grip demand (`null` with `over_grip` in JSON).

- I draw a lean from 15 to 42 degrees and `out` from 1.3 to 2.0 uniformly,
  redrawing the foot if it exceeds the reach bound. I charge twice the
  axle travel range in metres plus half the time in seconds to stay
  within 3 degrees. I charge the full 4 s if I never settle.
- I use the scaled push, 2.5 times that force for a hard push and four
  times at zero lever for an axle bump. I clip to the model force bounds.
  I add settling seconds (4 if unsettled) and peak degrees divided by
  20. At 6.4 V I use the original push and omit the peak angle term.
  For `late push` I add 10 ms to the plant's sensor latency, clip it to
  the model bounds and score the original push again.
  In all five cases I add twice the greatest distance in metres from
  the axle position at push onset through the end of the run. This
  charges for rolling away even if I keep the lean small.
- I score the last 3 s of a 5 s noisy rest. I add the tilt span in
  degrees to the RMS change in PWM divided by 200.
- I drive for 5 s and stop. I charge half the seconds to hold speed
  within 20%, or 2.5 if I never hold it. At 250 mm/s I add overshoot
  percent divided by 100 and stop distance in mm divided by 300.
  At 700 mm/s I add peak tilt in degrees divided by 10 instead.
- I repeat 250 mm/s over 2 mm ripple of wavelength 150 mm and an 8 mm
  bump 60 mm long. I enter it after 400 mm along negative plant travel.
  I charge peak tilt divided by 10 plus 2.5 if I never hold speed.
- I stand for 5 s on a uniform draw between -0.09 and 0.09 rad.
  Over the last 2 s I charge ten times the axle travel range in metres
  plus the tilt span in degrees.

I print shares for flags, means for costs and medians for available
measurements. I omit unavailable peak, rest and drive terms after a
failure and keep the failure, settling, missed hold and grip penalties.

## How I search

I use the first 200 of the [250 plants](drive.md#which-plants-i-keep)
from seed 7 for both searches. I check each against its starting law on
the last 50 with fixed episode seeds 1 through 50. I use those checks
to select both checkpoints, so I treat these plants as a validation set.
I use another seed for an independent comparison.

For the linear law I start with six zeros. I exponentiate each number
and multiply the corresponding LQR value, in order `ax_balance_kp`,
`ax_balance_kd`, `ax_velocity_kp`, `ax_velocity_ki`, `ax_ff_vel` and
`ax_ff_accel`. I round each gain and clip it to 0 through 32767.

For the network I draw the first 60 weights with standard deviation
$\sigma$ and keep the 12 output weights zero, so I start with exactly
linear PWM. All 72 at zero
would stay there. Negating both layers leaves the output unchanged, so
opposite perturbations always tie and the update is zero. `--zero-start`
shows that.

Each iteration I draw standard Gaussian directions $d_j$ and try both
perturbations $\pm\sigma d_j$ on the same six plants with
the same episode seeds. I rank pairs by the lower cost in each pair.
For the linear law I keep $k=4$ of 8 directions with $\sigma=0.08$
and step $a=0.04$. For the network I keep $k=8$ of 24 directions with
$\sigma=0.05$ and $a=0.02$. With $s$ the standard deviation of all
$2k$ kept costs I add

$$
\frac{a}{ks}\sum_{j\ \mathrm{kept}}(c_j^- - c_j^+)d_j.
$$

I skip the update when $s=0$. Every 10 iterations and at the end I
print the updated cost on that batch and the validation costs. I keep
the starting law if no check improves on it. I use one firmware run
at a time in each worker and pass `--workers 1` to run in one process.
