# BalanceBot

[![STM32 firmware](https://github.com/ChenSiyun1234/BalanceBot-STM32-CC3200/actions/workflows/firmware.yml/badge.svg)](https://github.com/ChenSiyun1234/BalanceBot-STM32-CC3200/actions/workflows/firmware.yml)

A two-wheel robot that balances on its own and drives over Bluetooth. I built it on a TARKBOT R3T chassis, moved it onto an STM32F103 "Blue Pill" with hand-wired modules, and wrote the balance control and the drivers for it. Then I measured the control loop on the cart.

<p align="center">
  <img src="STM32/images/stm32_balancing.gif" height="340" alt="BalanceBot balancing while a finger pushes it">
  &nbsp;&nbsp;
  <img src="STM32/images/timing_bench.gif" height="340" alt="The robot on the bench, wired to an ADALM2000 and an ST-Link, with Scopy on the laptop showing live logic-analyzer traces">
</p>
<p align="center"><sub>Balancing and taking a push. On the bench, with a logic analyzer on the control interrupt.</sub></p>

<div align="center">

| 199.8 Hz | 2.4 ms | 1.4 to 5.0 µs | 1.0 s |
|:---:|:---:|:---:|:---:|
| control loop rate | longest run of the control interrupt | IMU interrupt to code running | median time to settle after a 7 to 11° push |

</div>

## What I did

- **Balance control.** An angle loop, a speed loop and a turn loop run in the IMU's interrupt, 200 times a second.
- **Motor and encoder drivers.** TB6612 motors on 20 kHz PWM from TIM1. Wheel encoders counted in hardware by TIM2 and TIM3, moved onto 5 V tolerant pins so the 5 V encoder signals wire straight in.
- **Tuning from a phone.** HC-05 Bluetooth commands drive the cart and change gains live; the gains save to flash and are read back to confirm.
- **Telemetry and safety.** A six-channel plot over the UART, motor cut-off past 45°, and an ultrasonic stop under 20 cm.
- **Measured the loop on the hardware**, and fixed what the measurement turned up ([next section](#measured-on-the-cart)).
- **Two builds.** Keil for flashing, and GCC with CMake so CI compiles the firmware on every push.

## Measured on the cart

A timing build reads the Cortex-M3 cycle counter at the start and end of the balance interrupt and drives PA0 high while it runs. I logged the counter over the UART and watched PA0 and the IMU's interrupt line on an ADALM2000. The two agree to within 0.2 µs.

<div align="center">

| | Wheels off the floor | Balancing, being pushed |
|---|---|---|
| Control interrupt rate | 199.8 Hz | 199.8 Hz |
| Longest run of the interrupt | 2.42 ms, 48% of the 5 ms period | 2.34 ms, 47% |
| IMU interrupt to code running | 1.4 to 5.0 µs | not measured |
| Period jitter (std) | 36 µs | 36 µs |

<sub>Cycle counter: 93,901 and 46,807 interrupts. Logic analyzer: 8,347 interrupts.</sub>

</div>

<img src="STM32/images/scopy_isr_12ms.png" width="860" alt="Scopy capture: IMU interrupt every 5 ms, PA0 high for 2.4 ms then 0.32 ms, alternating">

<img src="STM32/images/scopy_latency.png" width="860" alt="Scopy capture at 100 MS/s: PA0 goes high 1.5 microseconds after the IMU interrupt falls">

What I found:

- **The "100 Hz" in the config was the IMU's output rate.** Its interrupt fires every 5 ms and only every other one brings a new angle, which is why the interrupt takes either 0.3 ms or 2.4 ms.
- **The period jitter comes from the sensor.** The few large outliers are already on the IMU's interrupt line; the MCU adds only microseconds.
- **The speed loop assumed a 10 ms step,** so it read wheel speed at half the real value. I switched it to the measured 5 ms step and rescaled the gain so the balance loops behave exactly as before. The push test below ran on this firmware.

### Push test

<p align="center"><img src="STM32/images/push_response.png" width="620" alt="Eleven pushes overlaid: tilt jumps 7 to 11 degrees and the cart stops swinging within about a second; wheel speed spikes and returns to zero"></p>

I pushed the balancing cart about 20 times. Over the 11 pushes that started from standstill, it was knocked 7 to 11° off balance and stopped swinging after 1.0 s (median), 2.3 s at most.

Raw captures and the scripts that turn them into these numbers are in [measurements](measurements), one folder per day.

## Hardware

<p align="center"><img src="STM32/images/wiring_boards.png" width="640" alt="Wiring of the STM32 build: a Blue Pill connected to the XTARK MD220A TB6612 driver board, two encoder motors, an MPU-6050, an HC-05, an HC-SR04 and an OLED"></p>

<p align="center"><sub>Drawn to scale. The XTARK MD220A board takes the battery and powers everything; the badges show which rail each module uses, and those power wires are left out.</sub></p>

<p align="center"><img src="STM32/images/probe_wiring.jpg" height="250" alt="Blue Pill on the cart with jumper wires on A0, A5 and the SWD header">&nbsp;&nbsp;<img src="STM32/images/stm32_oled.jpg" height="250" alt="BalanceBot OLED showing tilt, gains and the loaded-config flag"></p>

<p align="center"><sub>On the real cart: the probe wires for the timing measurement, and the status screen.</sub></p>

Pin-by-pin wiring is in [STM32/WIRING.en.md](STM32/WIRING.en.md) and the parts list in [hardware/BOM.en.md](hardware/BOM.en.md).

<p align="center"><img src="hardware/mainboard/images/top.png" width="420" alt="KiCad render of the Rev A main board: sockets for the Blue Pill and the modules, motor and CAN connectors, two test headers"></p>

<p align="center"><sub>Next: a four-layer main board that plugs onto the driver board in place of the jumper wires and adds flash logging, CAN, motor current sensing and a second IMU. Ordered 2026-12-20. The design is in <a href="hardware/mainboard">hardware/mainboard</a>; CI boots its firmware in an emulator and checks every pin against the board (<a href="emu">emu</a>).</sub></p>

## Problems I ran into

When I pushed the cart, it sped up instead of braking. The telemetry showed the speed loop adding to the push instead of fighting it, so its sign was wrong for this cart's motors. I added a setting that flips the sign live and saves it, and put a short brake test into the [tuning guide](STM32/TUNING.en.md) so the sign gets checked before the speed loop is tuned.

Even with good gains the cart kept rocking slowly back and forth, and no PD gain fixed it. The motors don't turn until the PWM gets past a certain level, so the small corrections did nothing. I added dead-zone compensation, tuned live to about 120 counts, and the wobble went away.

Cold starts from the battery sometimes failed. The IMU was initialized before it had finished powering up, so the DMP never loaded and the balance interrupt never fired. A reset fixed it, because by then the power was already up. The firmware now waits 1.5 s at boot and retries the IMU setup up to 10 times.

## CC3200 version

<p align="center">
  <img src="CC3200/images/cc3200_balancing.gif" height="300" alt="CC3200 cart balancing">
  &nbsp;&nbsp;
  <img src="CC3200/images/cc3200_oled.gif" height="300" alt="CC3200 OLED status">
</p>

The second build runs on a TI CC3200 and started as my final project for an embedded systems course in Spring 2026. It's bare-metal C: an adapted Kalman filter for tilt, an angle PD loop, a power-on self-test and I2C bus recovery. When the cart falls past 35 degrees it stops the motors and posts one alert to an AWS IoT Thing Shadow over TLS. That firmware now has its own repository with unit tests and CI: [cc3200-balancing-cart](https://github.com/ChenSiyun1234/cc3200-balancing-cart).

## Apps

I also wrote three small apps around the robot. There's an Android remote in Kotlin that talks classic Bluetooth, a desktop remote in Python, and a web dashboard that reads telemetry from a small Python API. The API has a 20 Hz simulator, so I could work on the dashboard without the robot on the desk.

<p align="center">
  <img src="android-app/docs/control_demo.gif" height="380" alt="Android app driving the robot over Bluetooth">
  &nbsp;&nbsp;
  <img src="companion-app/docs/screenshots/Website_onphone/01-dashboard.png" height="380" alt="Web telemetry dashboard with simulator data">
</p>
<p align="center"><sub>The Android remote driving the cart, and the dashboard on a phone.</sub></p>

## Build it

- STM32, Keil: open `STM32/Project/xproject.uvprojx` in Keil µVision 5, build, and flash over SWD.
- STM32, GCC: `cmake -S STM32 -B build -G Ninja -DCMAKE_TOOLCHAIN_FILE=cmake/arm-none-eabi.cmake`, then `cmake --build build`. CI runs this build and the script tests on every push. So far I have only flashed the Keil images.
- CC3200: see [CC3200/README.md](CC3200/README.md) or the standalone repository.
- Apps: each one has its own README: [Android](android-app/README.md), [web dashboard and API](companion-app/README.md), [desktop](desktop-controller/README.md).

Tuning steps are in [STM32/TUNING.en.md](STM32/TUNING.en.md). The control loop diagram, the hardware table and the repository layout are in [docs/details.md](docs/details.md).

## Credits

- XTARK, maker of the TARKBOT R3T: the starting gains, the FreeRTOS task setup and the files marked "adapted from XTARK OpenCTR".
- The embedded systems course: the CC3200 Wi-Fi and TLS code (`CC3200/src/network_utils.c/.h`) comes from the course's `aws-rest-api-ssl-demo` lab project, which builds on TI's SimpleLink SSL example. The OLED graphics are Adafruit GFX as ported for the course.
- Kristian Lauszus (TKJ Electronics): the Kalman filter math in `CC3200/src/kalman.c` follows his KalmanFilter library (GPL-2.0).
- FreeRTOS, ST's StdPeriph library, InvenSense's motion driver and TI's CC3200 SDK.

My own code is under the MIT license in `LICENSE`. XTARK's files and the other third-party code keep their owners' terms.
