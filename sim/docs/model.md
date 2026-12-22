# Planar equations

## Coordinates and signs

I choose positive travel along the ground in the direction of positive motor PWM. I call
that forward. This is a wiring hypothesis to check on the cart. Gravity points down.
I use \(s=r\phi\) for axle travel, with absolute wheel angle \(\phi\)
increasing forward. The body leans forward through \(\theta\) from upward vertical.
Both positive rotations are clockwise when forward is to the right. Angles in the
integrator are radians. The state is \((\phi,\dot\phi,\theta,\dot\theta)\).

| Quantity | Forward convention |
| --- | --- |
| Both motor inputs | positive PWM produces positive wheel torque at rest and negative body torque |
| DMP pitch and gyro | \(-100\theta\) in hundredths after converting to degrees, and \(-\dot\theta/0.061\) after converting to deg/s |
| Shaft motion | \(w=\dot\phi-\dot\theta\), motor speed \(Nw\) relative to the housing |
| Raw timers | A gets minus and B gets plus the increment of \((\phi-\theta)2496/(2\pi)\) |
| Firmware wheel signals | left = A times WHEEL_SCALE, right = minus B times WHEEL_SCALE. Both read negative for forward shaft motion |
| External input | I apply a forward force at the axle and a forward pitch moment on the upright body |

At rest a forward lean therefore gives a positive angle-loop PWM. A positive wheel
speed in world coordinates with fixed pitch gives negative readings on both channels.
The PI output then adds forward PWM with the shipped velocity sign of -1. That
accelerates the base under the body to pitch it back. The code comments also
describe a brake test. I would check raw A and B against the side-test steps
before inferring a wiring direction from that description. Closed-loop correlations
alone cannot establish the open-loop sign.

## Mass and virtual work

Let \(M\) be total mass and \(m=M-m_w\) the body mass excluding both wheels.
I put wheel mass at the axle for translation. \(J\) is the spin inertia of the
wheel pair on the absolute wheel coordinate. The two motor rotors turn \(N\) times
faster than the shaft, and they turn relative to the body, so their reflected
inertia \(J_m\) (both rotors, times \(N^2\)) belongs to the relative coordinate
\(\phi-\theta\). \(I\) is body inertia about its own
centre of mass. On level ground I put it at \((r\phi+l\sin\theta,l\cos\theta)\) relative to
the origin at initial axle height. I assume identical drives, rigid rolling
without slip, no yaw and no suspension. I switch body contact off by default.

Squaring the centre velocity, adding wheel translation and both rotations, and adding
\(\tfrac12 J_m(\dot\phi-\dot\theta)^2\) for the rotors gives

\[
 T=\tfrac12 A\dot\phi^2+B\dot\phi\dot\theta+\tfrac12 D\dot\theta^2,
 \quad V=mgl\cos\theta,
\]
\[
 A=Mr^2+J+J_m,\quad B=mlr\cos\theta-J_m,\quad D=I+ml^2+J_m .
\]

The rotor term takes from the coupling \(B\): the more of the wheel-side inertia is
rotor, the less a wheel acceleration tips the body.

The pair drive torque \(\tau\) does work on relative rotation. A horizontal
push \(F\) acts at distance \(h\) along the body, so

\[
 \delta W=\tau(\delta\phi-\delta\theta)
           +F(r\delta\phi+h\cos\theta\,\delta\theta).
\]

Applying \(d(\partial T/\partial\dot q)/dt-\partial T/\partial q+
\partial V/\partial q=Q_q\), the pitch cross terms cancel. The wheel
equation retains \(\dot B\dot\theta\). Moving it to the right gives

\[
 \begin{bmatrix} A&B\\B&D\end{bmatrix}
 \begin{bmatrix}\ddot\phi\\\ddot\theta\end{bmatrix}
 =\begin{bmatrix}
 \tau+rF+mlr\sin\theta\,\dot\theta^2\\
 -\tau+mgl\sin\theta+Fh\cos\theta
 \end{bmatrix}.
\]

The determinant is \(AD-B^2>0\). With no drive, friction or push, \(T+V\)
is conserved. Eliminating axle acceleration near upright gives the growing
pole \(\sqrt{mgl/(D-B^2/A)}\) with \(B\) taken at \(\theta=0\). With the body supported on its side
I instead hold pitch and translation fixed, set roll to 90 degrees for the
firmware and integrate \((J+J_m)\ddot\phi=\tau\).

## Slope and uneven ground

I add the angle of the surface profile to a constant uphill angle. I use
\(L\) for `wavelength`, \(b\) for `bump`, \(s_0\) for `bump_at` and
\(L_b\) for `bump_length`. I differentiate the sinusoid and the raised cosine
\(b[1-\cos(2\pi(s-s_0)/L_b)]/2\) to get

\[
 h'(s)=\mathrm{ripple}\,\frac{2\pi}{L}\cos(2\pi s/L)
 +\begin{cases}
 (b\pi/L_b)\sin(2\pi(s-s_0)/L_b)&s_0\le s\le s_0+L_b,\\
 0&\text{elsewhere},
 \end{cases}
 \qquad \alpha=\mathrm{slope}+\arctan h'(s).
\]

I take the tangent at the axle for both wheels and both body points. I ignore
curvature, so I hold \(\alpha\) fixed when taking time derivatives and update it
at each integration stage. I keep the IMU angle \(\theta\) relative to vertical.
I use \(\beta=\theta+\alpha\) for lean from the ground normal.

In forward and upward world coordinates I add the axle velocity
\(r\dot\phi(\cos\alpha,\sin\alpha)\) to the body centre's velocity relative to
the axle, \(l\dot\theta(\cos\theta,-\sin\theta)\). Their dot product gives the
cross term in \(T\), so I use \(B=mlr\cos\beta-J_m\) and keep \(A,D\).
On a ramp I use \(V=mgl\cos\theta+Mgr\phi\sin\alpha\). Substituting in the
two equations above gives

\[
 A\ddot\phi+B\ddot\theta=\tau+rF-Mgr\sin\alpha+mlr\sin\beta\,\dot\theta^2,
 \qquad
 B\ddot\phi+D\ddot\theta=-\tau+mgl\sin\theta+Fh\cos\theta .
\]

I keep the push as a force \(F\) along the ground at the axle plus the same
pitch moment \(Fh\cos\theta\) as on level ground. For a single horizontal push
on a ramp I would have to project the force onto the tangent and normal.
With no push or body contact I get \(\tau=Mgr\sin\alpha=mgl\sin\theta\)
at rest. I ignore terrain and contact in the supported side test.

| Parameter | Default | Unit | Bounds | How I use it |
| --- | ---: | --- | --- | --- |
| `slope` | 0 | rad | -0.35 to 0.35 | I tilt the ground uphill for positive angles. |
| `ripple` | 0 | m | 0 to 0.01 | I set the sinusoid's amplitude. |
| `wavelength` | 0.2 | m | 0.02 to 2 | I repeat the sinusoid over this distance. |
| `bump` | 0 | m | 0 to 0.02 | I set the peak height of one raised cosine. |
| `bump_at` | 0.3 | m | -5 to 5 | I start the bump here. |
| `bump_length` | 0.05 | m | 0.01 to 1 | I end the bump this far from its start. |
| `reach` | 0 | m | 0 to 0.12 | I place points this far ahead of and behind the body axis. Zero disables contact. |
| `rise` | 0.01 | m | -0.03 to 0.15 | I place both points this far along the body axis from the axle. |
| `scrape` | 0.3 | 1 | 0 to 1.5 | I multiply the body support force by this friction coefficient. |

## Body contact

I rotate each point \((a_i,H)=(\pm\mathrm{reach},\mathrm{rise})\) into the
ground frame and differentiate its position to find its velocity.

\[
 \begin{aligned}
 y_i &= r+H\cos\beta-a_i\sin\beta, & y_{i,\theta}&=-H\sin\beta-a_i\cos\beta,\\
 x_i &= s+H\sin\beta+a_i\cos\beta, & x_{i,\theta}&=H\cos\beta-a_i\sin\beta,\\
 \dot y_i &= y_{i,\theta}\dot\theta, &
 \dot x_i &= r\dot\phi+x_{i,\theta}\dot\theta .
 \end{aligned}
\]

I use a penalty spring that compresses 1 mm under the cart's weight and a
damper that opposes motion into the floor. I limit sliding friction linearly
below 10 mm/s. In SI units I use

\[
 k_c=Mg/0.001,\quad c_c=2\sqrt{k_c M},\qquad
 N_i=\begin{cases}\max(0,-k_c y_i-c_c\dot y_i)&y_i<0,\\0&y_i\ge0,\end{cases}
 \quad F_i=-\mathrm{scrape}\,N_i\,\mathrm{clamp}(\dot x_i/0.01,-1,1).
\]

From the work \(N_i\delta y_i+F_i\delta x_i\) I add
\(r\sum_i F_i\) to the wheel row and
\(\sum_i(N_i y_{i,\theta}+F_i x_{i,\theta})\) to the body row.
I include \(\tfrac12 k_c\sum_i\min(0,y_i)^2\) in the mechanical energy.

I distinguish first touch (\(y_i=0\)) from rest under load. On level ground
with 40 mm reach and 10 mm rise I get first touch at 67.20 degrees. Balancing
\(mgl\sin\theta\) against \(-N_i y_{i,\theta}\) takes 75.81 degrees and
requires a negative wheel load. A sufficiently fast fall can carry the point
through the floor. I use 80 mm rise with the same reach for the fall example,
which settles at 85.64 degrees with positive wheel load. During the 10 N
push example I see negative wheel load during the fall, so I use that run
to check contact and cutoff only.

## Wheel grip

I project the acceleration of the whole cart onto the tangent and normal,
subtract gravity, the push and body contact, and obtain the forces I need at
the two wheels together, in newtons.

\[
 \begin{aligned}
 \mathrm{traction} &= Mr\ddot\phi+ml(\cos\beta\,\ddot\theta-\sin\beta\,\dot\theta^2)
                       +Mg\sin\alpha-F-\sum_i F_i,\\
 \mathrm{normal} &= Mg\cos\alpha-\sum_i N_i
                    -ml(\sin\beta\,\ddot\theta+\cos\beta\,\dot\theta^2).
 \end{aligned}
\]

I sample both forces at interrupt entry with the PWM already in effect and
the push for that interrupt. I use the nominal integration substep for shaft
friction in this calculation. I record zero for both in the supported side test.
I assume rolling without slip throughout. For positive `normal` I compare
`abs(traction)/normal`, the minimum friction coefficient I need, with the
available grip. I reject a manoeuvre if this exceeds the tyre coefficient or
`normal` reaches zero or goes negative. I model neither slip nor wheel lift.

## Motor and friction

I average left and right commands into duty \(u=(p_L+p_R)/(2\cdot3600)\).
For each drive I neglect inductance, use a duty-scaled voltage drop and apply
one effective efficiency to all torque, including electrical braking at zero duty.

\[
 i=\frac{u(V_b-V_d)-kNw}{R},\qquad
 \tau_0=2(\eta Nk i-bw),\qquad
 \tau=\tau_0-2f_c\,\mathrm{sign}(w).
\]

The final expression is for sliding. For \(|w|<w_s\), let \(H\) be the mass
matrix, \(e=(1,-1)^T\), \(a_0\) the acceleration with zero shaft torque,
and \(\Delta\) the integration substep. Relative acceleration is
\(e^Ta_0+(e^TH^{-1}e)\tau\). I request pair friction

\[
 f_*=\tau_0+\frac{e^Ta_0+w/\Delta}{e^TH^{-1}e}.
\]

When \(|f_*|\le 2f_s\) I subtract \(f_*\) to keep a stationary shaft stuck
or relax residual speed towards zero. Otherwise I subtract \(2f_c\)
with the sign of \(f_*\). For a supported wheel the corresponding mobility
is \(1/(J+J_m)\). This is a regularized stiction model. Convergence near breakaway
depends on substep size. At rest the predicted PWM threshold is
\(3600Rf_s/(\eta Nk(V_b-V_d))\), about 120 counts by construction.

The MC130 manual p.5 lists 6 V, 350 rpm shaft speed, 200 mA rated, 1.3 A
stall, 1.5 kgf cm rated torque, 48:1 and 13 lines with quadrature.
The current and torque labels cannot describe a single operating point at
350 rpm. That would require about 5.4 W mechanical from 1.2 W electrical.
I use stall current to estimate resistance and shaft speed as an approximate
free-run target. The table gives no load condition or speed tolerance.
I chose a 10% engineering check at 6 V on the motor terminals, with driver
drop removed. Neither a no-load current nor a stall torque was measured.

## Sampling

The interrupt period is 5 ms using PID_RATE, rounded from 199.8 Hz. I ignore
36 us RMS period jitter. At interrupt entry I sample delayed pitch and rate
by linear interpolation between interrupt states, extending the initial
state backwards. The history supports the JSON latency range through 30 ms.
Every other interrupt updates both readings with biases, seeded uniform
noise of the specified RMS and nearest-integer quantization. The other
interrupt leaves both firmware globals untouched. Yaw rate is zero.
Each timer keeps fractional phase after its integer read. Optional independent
phase jitter enters before rounding, including in the feedback loop.

The trace holds the entering state and the command issued in that period.
I split the period at the measured ISR duration proxy, 2.4 ms fresh or
0.3 ms held. RK4 advances each segment with the old then new input, dividing
each into equal steps no longer than 5 ms divided by substeps. The rectangular
force is sampled at interrupt boundaries. Fall protection runs after the write,
so a threshold crossing cuts the next command.

## What is identifiable

Free-wheel acceleration identifies drive, drag and friction divided by the
free-wheel inertia \(J_f=J+J_m\). In particular, the drive coefficient is proportional to
\(\eta Nk(V_b-V_d)/(RJ_f)\) and damping to \((\eta N^2k^2/R+b)/J_f\).
I fix \(J_f,N,k,R,V_b,V_d\) and estimate conditional efficiency and losses.
The side test only sees the sum \(J_f\). How it splits into wheel and rotor matters
upright, and I have not set it: `rotor` is zero in initial.json. With the other
guesses unchanged, the simulated push response gets worse as `rotor` grows and the
cart falls near 1e-3 kg m^2, so this value has to come from the cart's data.
I compare four-step encoder displacements, skipping 0.3 s of initial spin
history. The first seven step pairs supply moving samples. The positive
ramp estimates breakaway to one PWM count. I hold out the full-rail pair
and negative ramp.

For balance I fix mass, wheel properties, motor fit and timing. The dynamic
combinations are \(ml\) and \(I+ml^2\), so inferred height and centroidal
inertia depend on the mass assumption. I start from upright, simulate the
10 s firmware lead-in and align on the signal flag and fresh phase. The
first 40 s minimize the mean squared channel NRMSE. The last 20 s continue
from that state without correction. NRMSE is RMS error divided by observed
standard deviation within the scored interval. The reported one-at-a-time
5% changes use the nominal simulation as reference. They measure local
sensitivity, not statistical confidence. Unknown initial integral, battery sag,
midpoint, unequal drives and timing errors can all bias this fit.
