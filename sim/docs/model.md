# Planar equations

## Coordinates and signs

I choose positive horizontal travel in the direction of positive motor PWM. I call
that forward. This is a wiring hypothesis to check on the cart. Gravity points down.
The ground is level. The axle is at \(x=r\phi\), with absolute wheel angle \(\phi\)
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
| External input | positive horizontal force at a point along the body above the axle |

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
centre of mass, which is at \((r\phi+l\sin\theta,l\cos\theta)\) relative to
the origin at initial axle height. I assume identical drives, rigid rolling
without slip, no yaw, no suspension and no ground impact. The trace after a
fall only tests the firmware cutoff.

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
