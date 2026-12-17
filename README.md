# BalanceBot

A two-wheel robot that balances on its own and drives over Bluetooth.

| Balancing and taking a push | Status screen |
|:---:|:---:|
| <img src="STM32/images/stm32_balancing.gif" height="320" alt="BalanceBot balancing while a finger pushes it"> | <img src="STM32/images/stm32_oled.jpg" height="320" alt="BalanceBot OLED showing tilt, gains and the loaded-config flag"> |

I built this on a TARKBOT R3T chassis. I designed the balance control: an angle loop, a speed loop and a turn loop that run inside the IMU's interrupt, 200 times a second (measured below). I also moved it onto an STM32F103 "Blue Pill" with hand-wired modules, wrote new motor and Bluetooth drivers for it, and got the cart to stand up and stay up.

## Timing, measured on the cart

| Bench setup, Scopy showing the live signals | Probe wires on the Blue Pill |
|:---:|:---:|
| <img src="STM32/images/timing_bench.gif" height="280" alt="Laptop running Scopy with live logic-analyzer traces from the robot, which is wired to an ADALM2000 and an ST-Link"> | <img src="STM32/images/probe_wiring.jpg" height="280" alt="Blue Pill with jumper wires on A0, A5 and the SWD header"> |

The config said 100 Hz, but I had never checked what the loop actually does, so I timed the balance interrupt two ways. A timing build reads the Cortex-M3 cycle counter (DWT) at the start and end of the ISR and streams both numbers over the UART. The same build drives PA0 high while the ISR runs, and an ADALM2000 logic analyzer watches PA0 next to the IMU's interrupt line. The two methods agree to within 0.2 µs.

| What | Wheels off the floor | Balancing, being pushed | How |
|---|---|---|---|
| ISR rate | 199.8 Hz (every 5.005 ms) | 199.8 Hz | DWT |
| ISR execution time | 0.32 ms without a new IMU sample, up to 2.42 ms with one | 0.31 to 0.34 ms, up to 2.34 ms | DWT, checked against the PA0 pulse width |
| Worst case share of the 5 ms period | 48% | 47% | DWT |
| IMU interrupt to ISR start | 1.4 to 5.0 µs, 99.9% under 2 µs | not measured | logic analyzer |
| Period jitter | std 36 µs, worst +223 / −216 µs | std 36 µs, worst ±0.25 ms | DWT |
| CPU time in the ISR | 27% | 26% | DWT |
| Interrupts recorded | 93,901 (8,347 on the analyzer) | 46,807 | |

Three things I didn't expect:

- The IMU's DMP produces a new attitude 100 times a second, but its interrupt fires 200 times a second. Every other ISR finds no new sample and runs the three loops on the previous angle. That is where the two execution times come from, and the "100 Hz" was the sensor's output rate, not the loop rate.
- The large period outliers, a few per second, are already on the IMU's interrupt line. The MCU adds only microseconds of latency, so this jitter is in the sensor's interrupt timing, not something FreeRTOS or the other interrupts add.
- The speed loop was written for a 10 ms step. With the real 5 ms step, the wheel speed it computed, and the telemetry, came out at half the true value, and the remote-drive target moved twice as fast as commanded. I now take the step from the measured rate (`PID_RATE 200`), halved the speed gain, and convert gains saved in flash the old way, so the balance loops give exactly the same output as before. The push test below ran on this firmware.

<img src="STM32/images/scopy_isr_12ms.png" width="860" alt="Scopy capture: IMU interrupt every 5 ms, PA0 high for 2.4 ms then 0.32 ms, alternating">

<img src="STM32/images/scopy_latency.png" width="860" alt="Scopy capture at 100 MS/s: PA0 goes high 1.5 microseconds after the IMU interrupt falls">

### Push test

<p align="center"><img src="STM32/images/push_response.png" width="620" alt="Eleven pushes overlaid: tilt jumps 7 to 11 degrees and the cart stops swinging within about a second; wheel speed spikes and returns to zero"></p>

With the cart balancing on the floor I pushed it about 20 times. Eleven of the pushes started from a still cart, so the script can line them up: the tilt went 7 to 11° from where it was resting (median 9.9°), and the cart stopped swinging after a median of 1.0 s, the slowest after 2.3 s. "Stopped swinging" means the tilt stayed inside a 2° band for half a second. The cart often ends at a slightly different lean, because the speed loop is still pulling it back to where it started.

The wheels-off-the-floor runs are from 16 December 2026 and the balancing run from 17 December. Raw captures, the scripts and how to rerun them are in [measurements/2026-12-16](measurements/2026-12-16/README.md) and [measurements/2026-12-17](measurements/2026-12-17/README.md).

## Drivers I wrote

XTARK's firmware ran on their own controller board, which has the motor driver built in. I rebuilt the cart around a plain Blue Pill and a separate TB6612 board, so I wrote the hardware drivers myself:

| Part | Peripheral and pins | What the driver does |
|---|---|---|
| Motors (TB6612 on the MD220A board) | TIM1 CH1 / CH4 on PA8 / PA11, direction PB12 to PB15, standby PA4 | 20 kHz PWM (72 MHz / 3600) with 3,600 steps each way. The sign of the command sets the direction pins. The compare registers are preloaded, so a new duty takes effect at the next PWM period. |
| Wheel encoders | TIM2 on PA15 / PB3, TIM3 on PB4 / PB5 | Hardware quadrature counting on both edges with an input filter, read and cleared in every control interrupt. The encoders run at 5 V and the default timer pins aren't 5 V tolerant, so I remapped both timers onto JTAG pins (keeping SWD) that are. 2,496 counts per wheel turn, so one count per 5 ms step is 16.6 mm/s. |
| Motor output | inside the balance ISR | Angle + speed ∓ turn per wheel in 32-bit, a dead-zone offset (about 120 counts, tuned live) on every non-zero command, then a clamp to ±3,600. |
| Bluetooth (HC-05) | USART2 on PA2 / PA3, 9600 baud | The RX interrupt puts bytes into a 16-byte ring buffer, and a 20 ms task reads single-character commands: drive, switch loops on and off, pick a gain and step it, save. |
| Ultrasonic (HC-SR04) | trigger PB0, echo PA12 | Times the echo with the DWT cycle counter about 20 times a second. Forward driving is blocked under 20 cm. |
| Settings in flash | last 1 KB page, 0x0800FC00 | Gains, dead zone and speed-loop sign, with the valid marker written last and a read-back after every save. The OLED shows `S` or `X`. |
| Telemetry | USART1 on PA9, 230400 baud | Six channels about every 20 ms (tilt, tilt rate, both wheel speeds, speed and turn loop outputs), plus the `TP` timing lines in the timing build. |

<img src="STM32/images/schematic_stm32.png" width="860" alt="Connection schematic: Blue Pill pins wired to the MPU-6050, HC-05, HC-SR04, TB6612, encoders and OLED, with power from the MD220A board">

## Problems I ran into

When I pushed the cart, it sped up instead of braking. The telemetry showed the speed loop adding to the push instead of fighting it, so its sign was wrong for this cart's motors. I added a setting that flips the sign live and saves it, and put a short brake test into the [tuning guide](STM32/TUNING.en.md) so the sign gets checked before the speed loop is tuned.

Even with good gains the cart kept rocking slowly back and forth, and no PD gain fixed it. The motors don't turn until the PWM gets past a certain level, so the small corrections did nothing. I added dead-zone compensation, tuned live to about 120 counts, and the wobble went away.

Cold starts from the battery sometimes failed. The IMU was initialized before it had finished powering up, so the DMP never loaded and the balance interrupt never fired. A reset fixed it, because by then the power was already up. The firmware now waits 1.5 s at boot and retries the IMU setup up to 10 times.

## CC3200 version

| Balancing | Status screen |
|:---:|:---:|
| <img src="CC3200/images/cc3200_balancing.gif" height="300" alt="CC3200 cart balancing"> | <img src="CC3200/images/cc3200_oled.gif" height="300" alt="CC3200 OLED status"> |

The second build runs on a TI CC3200 and started as my final project for an embedded systems course in Spring 2026. It's bare-metal C: an adapted Kalman filter for tilt, an angle PD loop, a power-on self-test and I2C bus recovery. When the cart falls past 35 degrees it stops the motors and posts one alert to an AWS IoT Thing Shadow over TLS. That firmware now has its own repository with unit tests and CI: [cc3200-balancing-cart](https://github.com/ChenSiyun1234/cc3200-balancing-cart).

## Apps

I also wrote three small apps around the robot. There's an Android remote in Kotlin that talks classic Bluetooth, a desktop remote in Python, and a web dashboard that reads telemetry from a small Python API. The API has a 20 Hz simulator, so I could work on the dashboard without the robot on the desk.

| Android remote driving the cart | Dashboard on a phone |
|:---:|:---:|
| <img src="android-app/docs/control_demo.gif" height="380" alt="Android app driving the robot over Bluetooth"> | <img src="companion-app/docs/screenshots/Website_onphone/01-dashboard.png" height="380" alt="Web telemetry dashboard with simulator data"> |

## Build it

- STM32: open `STM32/Project/xproject.uvprojx` in Keil µVision 5, build, and flash over SWD. Wiring is in [STM32/WIRING.en.md](STM32/WIRING.en.md) and tuning steps are in [STM32/TUNING.en.md](STM32/TUNING.en.md).
- CC3200: see [CC3200/README.md](CC3200/README.md) or the standalone repository.
- Apps: each one has its own README: [Android](android-app/README.md), [web dashboard and API](companion-app/README.md), [desktop](desktop-controller/README.md).

The parts list is in [hardware/BOM.en.md](hardware/BOM.en.md). The control loop diagram, the hardware table and the repository layout are in [docs/details.md](docs/details.md).

## Credits

- XTARK, maker of the TARKBOT R3T: the starting gains, the FreeRTOS task setup and the files marked "adapted from XTARK OpenCTR".
- The embedded systems course: the CC3200 Wi-Fi and TLS code (`CC3200/src/network_utils.c/.h`) comes from the course's `aws-rest-api-ssl-demo` lab project, which builds on TI's SimpleLink SSL example. The OLED graphics are Adafruit GFX as ported for the course.
- Kristian Lauszus (TKJ Electronics): the Kalman filter math in `CC3200/src/kalman.c` follows his KalmanFilter library (GPL-2.0).
- FreeRTOS, ST's StdPeriph library, InvenSense's motion driver and TI's CC3200 SDK.

My own code is under the MIT license in `LICENSE`. XTARK's files and the other third-party code keep their owners' terms.
