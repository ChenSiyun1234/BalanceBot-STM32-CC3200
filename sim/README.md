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
It produces the plant and two controller libraries in out/build. I use
`python -m pytest -q` for regression tests and `python -m balancesim.sim`
for throughput. The plots and fitted values go into ignored out/.

I use `balancesim.sim.run("push")` for an interrupt-by-interrupt array.
The other scenarios are rest, motor and prbs. I can override individual
values with a dictionary as the second argument. I use `Plant(Params())`
and its `step(n, pwm)` for independent plants. Only one firmware run can
be active in a process. Reset unloads the controller so its static state
starts clean. I keep AX_IMU_BUS at zero. New driver stubs go next to
AX_MPU6050_DMP_GetData in shim/controller.c.

I use `run("drive")` to balance at rest, drive and stop, or pass my own
`schedule` of arrival times and velocity targets. I run `python -m balancesim.response`
to print the response and plot speed, tilt and PWM in `out/response.png`.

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

I keep the pre-trigger data and record one complete test per boot. During the
three-second side wait the controller can already spin the wheels. I check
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
