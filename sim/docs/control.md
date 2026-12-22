# Designing and comparing balance laws

From `sim/` I run

```sh
python -m balancesim.build
python -m balancesim.lqr
python -m balancesim.compare --plants 250 --seed 7
```

I use these numbers to rank designs in simulation. They are not measurements
of the cart. I get the gains for the cart by designing on the identified model,
using `python -m balancesim.lqr --params out/fit.json --effort 10`.

## One feedback law

I use the [plant signs](model.md). Positive PWM drives forward. For straight
travel the turn loop contributes zero. I can write the sum of the angle PD
and velocity PI at zero reference and midpoint as one state feedback,

$$
u = 0.1 b_{Kp} (180/\pi)\theta + 0.1 b_{Kd} (180/\pi)\dot\theta
  + v_{Kp} r w + v_{Ki} r \psi = -Kz .
$$

I use $z=(\theta,\dot\theta,w,\psi)$ and the firmware radius $r=0.033$ m.
The IMU reads negative for forward lean and pitch rate. The encoders read
negative for forward shaft motion. The angle errors and the shipped velocity
sign turn these into positive PWM contributions.

| State | Unit | Firmware setting | Value from $K$ |
| --- | --- | --- | --- |
| Lean $\theta$ | rad | `ax_balance_kp` | $-K_\theta\pi/18$ |
| Pitch rate $\dot\theta$ | rad/s | `ax_balance_kd` | $-K_{\dot\theta}\pi/18$ |
| Shaft speed $w=\omega-\dot\theta$ | rad/s | `ax_velocity_kp` | $-K_w/r$ |
| Shaft angle $\psi=\phi-\theta$ | rad | `ax_velocity_ki` | $-K_\psi/r$ |

I use this equivalence for the linear design. In the full simulation the
firmware takes 40% of each new speed sample and 60% of the previous filtered
speed. It integrates filtered speed relative to the command. I keep that
filter, sampling and write delays, integer arithmetic, dead zone and limits
in every comparison.

## Discrete design

I perturb each state and the PWM in both directions about upright rest.
I convert shaft coordinates back to $\phi=\psi+\theta$ and
$\omega=w+\dot\theta$ before calling `Plant.step`. I hold PWM constant
for one 5 ms period with no push, Coulomb friction, breakaway or noise.
I keep viscous drag and motor braking. I convert back to shaft coordinates
and divide each difference by twice the perturbation to get the columns
of $A$ and $B$ in $z_{k+1}=Az_k+Bu_k$.

I use Bryson's rule with limits of 0.1 rad, 2 rad/s, 0.5 m/s and 0.1 m.
I divide the last two by $r$ to get shaft units. For each limit $L_i$
I set $Q_{ii}=(2000/L_i)^2$. I minimize the sum of $z^TQz+R u^2$
by solving the discrete Riccati equation. I use `--effort` for $R$.
I chose 10 because 1 drove some delayed plants too hard and 100 slowed
recovery. I round the settings to integers and print one row per pole
of $A-BK$ using the rounded gains. For a pole $p$ I use $s=\log(p)/0.005$,
$\omega_n=|s|$ and $\zeta=-\mathrm{Re}(s)/\omega_n$.

## Following the shaped command

I recover the continuous model from the held input with

$$
L = \frac{1}{0.005}\log\begin{bmatrix} A & B \\ 0 & 1 \end{bmatrix}.
$$

I set pitch rate to zero and solve the two rows for
$\ddot\theta=0$ and $\dot w=\alpha$. With $(w,\alpha)=(1,0)$ I get
lean and PWM $(\theta_w,u_w)$. With $(0,1)$ I get $(\theta_a,u_a)$.
I add back the feedback at those states, with zero position error,

$$
F_w=K_\theta\theta_w+K_w+u_w,\qquad F_a=K_\theta\theta_a+u_a.
$$

I set `ax_ff_vel` to $-F_w/r$ and `ax_ff_accel` to $-F_a/r$ because
positive [firmware commands](drive.md) request negative plant travel.
At steady speed I can check the first setting against $v_{Kp}-k_v$.

## Reaching laws

I use `run(..., law=(which, kd, k1, k2))` only in the normal simulation
module to compare designs. These candidate laws are absent from the firmware.
With law 0 I keep the firmware output. For laws 1 and 2 I take the sum
$u_L$ of `ax_balance_out` and `ax_velocity_out` after the control step.
I define $k_d=0.1 b_{Kd}$ in counts per degree per second and use the same
sliding variable $s=u_L/k_d$ for both laws.

While armed I add $0.005 k_2\,\mathrm{sign}(s)$ to $v$ and clamp it to
$\pm3000$. I clear $v$ on disarm and when I set the law. I use
$u_T=k_1\sqrt{|s|}\,\mathrm{sign}(s)+v$ for law 1 and $u_L+u_T$ for
law 2. I apply the firmware dead-zone offset to nonzero commands, limit
PWM to $\pm3600$ and send the same command to both motors.

I enable command shaping for every design. I keep the shipped defaults
for the first row. I design once on [initial.json](../params/initial.json)
for nominal LQR and use its gains and feed-forward for all three variants.

- For super-twisting I use law 1 with $k_1=k_d\sqrt{100}$ and $k_2=0$.
- For super-twisting with integral I use law 1 with $k_1=k_d\sqrt{30}$ and $k_2=3000$.
- For LQR plus super-twisting I use law 2 with $k_1=0.3 k_d\sqrt{10}$ and $k_2=0$.

For the per-plant LQR row I design separately on each accepted plant
and keep those settings through all its scenarios. I use this as an
upper bound on model knowledge. It need not win every metric.

## Scoring

I reuse the [push-selected plants](drive.md#which-plants-i-keep) in the
same order and start each run with the same sensor noise seed. I count
a failure if absolute lean exceeds 45 degrees or the controller is disarmed
after the first second.

- I apply each plant's pulse scaled to the recorded pushes. I multiply
  its force by 2.5 for the hard push and by 4 for the bump at the axle
  (zero lever). For the late and low-battery runs I use the original
  pulse with 10 ms extra sensor latency or a 6.4 V battery, respectively.
  I clip force and latency to the parameter bounds.
- I subtract the mean tilt in the half second before the pulse. I take
  the largest absolute deviation and time settling from the first
  excursion beyond 2 degrees until tilt stays within a 2 degree wide
  band for half a second. I score zero time if tilt never crosses and
  leave the time empty if the trace ends before settling.
- I run 5 s at rest and score the last 3 s. I repeat with RMS noise of
  1 deg/s on the gyro, 0.1 deg on tilt and 1 count on the encoders.
  I take peak-to-peak tilt, the RMS change between consecutive mean
  motor PWM samples and the RMS of the mean PWM itself.
- I request 250 or 700 mm/s at 1.005 s and stop at 6.005 s. I use
  `response.metrics` for overshoot, peak tilt relative to the starting
  lean, total distance after the stop and the time from command arrival
  until speed stays within 20% of target through the drive.

I count failures and holds over all plants. I exclude failed pushes and
rests from the other metrics and use each complete drive or stop window.
I report medians of available values and the 90th percentile of settling
time for the original and late pushes. I save individual scores and the
summary in `out/compare.json` and plot the comparison in `out/compare.png`.
