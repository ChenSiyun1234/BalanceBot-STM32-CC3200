# Balance cart simulation

I run the cart's C control step against a planar rolling pendulum. I have
timing measurements and a slow push recording. I have only fitted synthetic
captures so far. The [equations and signs](docs/model.md) describe the assumptions.

From this directory, with the four packages in the simulation workflow installed, I run

```sh
python -m balancesim.build
python -m balancesim.fit --synthetic
python -m balancesim.validate
```

The build uses CC, then gcc or cc, then the installed Python compiler package.
It produces the plant and three controller libraries in out/build. I use
`python -m pytest -q` for regression tests and `python -m balancesim.sim`
for throughput. The plots and fitted values go into ignored out/.

I use `balancesim.sim.run("push")` for an interrupt-by-interrupt array.
The other scenarios are rest, motor and prbs. I can override individual
values with a dictionary as the second argument. I use `Plant(Params())`
and its `step(n, pwm)` for independent plants. Only one firmware run can
be active in a process. Reset unloads the controller so its static state
starts clean. I keep AX_IMU_BUS at zero. New driver stubs go next to
AX_MPU6050_DMP_GetData in shim/controller.c.

I set `slope` in radians and use `ripple` or `bump` to vary the grade along the path.
I use `run("push", dict(force=10, reach=0.04, rise=0.08))` to let the body land on the floor.
I check `normal` is positive before comparing `abs(traction)/normal` with tyre friction.

I use `run("drive")` to balance at rest, drive and stop, or pass my own
`schedule` of arrival times and velocity targets. I run `python -m balancesim.response`
to print the response and plot speed, tilt and PWM in `out/response.png`.

I run `python -m balancesim.ensemble` to compare [drive command shaping](docs/drive.md)
across plants selected by push recovery. I use `run("drive", module="stock")`
for the compiled-out path and `run("drive", gains={"ax_cmd_shape": 1})` to
follow the shaped reference in `ref` (mm/s, firmware sign).

I use `python -m balancesim.lqr` to [design the four gains and feed-forward](docs/control.md).
I run `python -m balancesim.compare` to compare the shipped gains, LQR and
two candidate reaching laws on the same plants.

I use `python -m balancesim.getup` to check how far I can lean on a skid
and still stand within grip. I [tune the linear law and train a correction](docs/learn.md)
on eleven tasks. I compare both with the shipped gains and nominal LQR.

I guessed the loaded mass, wheel mass, mass distribution, inertias (the rotors'
reflected inertia is still zero), rolling
radius, charged battery voltage, drive losses, motor constants, IMU latency,
sensor errors and push. I chose a charged 8.2 V pack to get stable runs.
At nominal 7.4 V the same model falls during the PRBS. I use the measured
ISR durations as write-delay estimates. See [initial.json](params/initial.json)
for units, sources and bounds. The 27 Hz pushes show a faster recovery than
my simulated pulse. I will set tighter response limits after fitting real runs
and recording a repeatable disturbance.

## Cart captures

For a drive run I flash the board's sysid build and clear several metres of
level floor in both directions. I start recording USART1 at 230400 baud
before power-up. Once the cart is balancing with the velocity loop on, I
send G over Bluetooth before the ten-second PRBS wait expires. It drives
forward, stops, reverses and stops for three seconds each. I keep recording
until it settles. S cancels the run, and I can send G again once it ends.

From here I use the following commands, replacing COM5 with my port.
I add `--params out/fit.json` to the second command to overlay a replay in
`out/response.png`. I use `run("sysid_drive")` for the same G request in simulation.

```sh
python ../tools/timing_capture.py COM5 --baud 230400 --seconds 30 --out run.csv
python -m balancesim.response --capture run_sysid.csv
```

For the motor and PRBS runs I keep the pre-trigger data and record one
complete test per boot. During the three-second side wait the controller
can already spin the wheels. I check
the gains, midpoint, voltage and raw signs for each run. With both captures
I run

```sh
python -m balancesim.signs motor_sysid.csv
python -m balancesim.signs balance_sysid.csv
python -m balancesim.fit motor_sysid.csv balance_sysid.csv
python -m balancesim.validate --prbs balance_sysid.csv --params out/fit.json
```

I can pass a flat JSON file of measured overrides with `--params` to fit.
I use complete, gap-free excitation windows with alternating fresh flags
during balance. The synthetic equivalents for the last command are
`out/synthetic_prbs_sysid.csv` and `out/synthetic_fit.json`.
