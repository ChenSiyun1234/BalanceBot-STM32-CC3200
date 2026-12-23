# Self-Balancing Cart — STM32 Firmware

Self-balancing two-wheel robot on a generic **STM32F103C8T6 "Blue Pill"** with hand-wired discrete modules (MPU-6050 IMU, TB6612 motor/power board, dual encoders, HC-05 Bluetooth, HC-SR04 ultrasonic, SSD1306 OLED).

I designed the balance control. The cascaded loop runs in the **MPU-6050 interrupt** on the on-chip **DMP** output, so the cart stays upright independent of the RTOS scheduler. I measured the interrupt at 199.8 Hz; the DMP delivers a new attitude on every other one, 100 times a second ([measurements](../README.md#measured-on-the-cart)). The firmware runs on the Blue Pill with the hardware connections listed below. Around the control loop I wrote the TB6612 motor driver and the Bluetooth command set. I also rewrote the flash save and fixed the problems listed under [Engineering notes](#engineering-notes).

| | |
|---|---|
| **MCU** | STM32F103C8T6 (Cortex-M3, 72 MHz, 64 KB flash / 20 KB RAM) |
| **Toolchain** | Keil MDK µVision 5.43a · Arm Compiler 6 |
| **Library / RTOS** | STM32F10x StdPeriph + FreeRTOS V9 (heap_4, 8 KB heap) |
| **Status** | Running on hardware — balancing, remote drive, live tuning & flash config verified |

---

## Demo

| Self-balancing + Bluetooth remote | OLED telemetry |
|:---:|:---:|
| <img src="images/stm32_balancing.gif" width="240" alt="STM32 cart self-balancing"> | <img src="images/stm32_oled.jpg" width="320" alt="STM32 OLED status display"> |

---

## Features

- **Cascaded balance control** — inner **angle PD** (tilt + gyro) + outer **velocity PI** (encoders) + **turn PD** (yaw rate), summed into the motor command inside `EXTI9_5_IRQHandler` (`Robot/ax_balance.c`) on every IMU interrupt, measured at 199.8 Hz. I set the IMU axis and motor signs for this cart and tuned the gains by hand: `Kp 950 / Kd 50`, `vKp 2300 / vKi 4400`.
- **Motor dead-zone compensation** — my addition. It adds the wheels' minimum-turn PWM to every non-zero command so small corrections actually move the cart, eliminating the static-friction **limit-cycle wobble** that no Kp/Kd value can remove.
- **Live PID tuning over Bluetooth** — the Bluetooth interface accepts single-character commands. Select a gain (`1`–`5`) and step it with `+`/`-`; flip the velocity sign live (`Y`). A 6-channel plot streams on USART1. No recompile.
- **Two-way Bluetooth link** — in the identification build, or any build with `AX_BT_LINK=1`, the cart also answers. `tools/cart_link.py` shows tilt, wheel speeds and PWM live, reads and sets every tuning value by name, and records all 200 control steps a second as CSV, with no cable on the cart. Each message carries a CRC, and DMA does the sending, so the balance loop never waits for it. In CI the tool's requests run against this firmware on an [emulated board](../emu/README.md).
- **Flash-persisted config** — Configuration is stored in internal flash. `W` saves the gains, dead zone, midpoint and velocity sign to the last flash page, with the valid marker written last. A **read-back check** shows `S` (saved) or `X` (failed) on the OLED, and `L` when a saved config loaded at boot. The midpoint always boots at 0, so a stale saved value can't break startup. `Z` erases.
- **Bluetooth remote** — HC-05 SPP, single-character commands; drive `F/B/L/R/S` only set `vx`/`vw` targets while the balance loop keeps the cart upright. `L`/`R` steer through the turn loop, which `T` switches on.
- **Ultrasonic obstacle avoidance** — my HC-SR04 driver times the echo with the DWT cycle counter, and the sensor is read about 20 times a second. Forward drive is always blocked under 20 cm. `O` enables a **scan-and-turn state machine** (`Robot/ax_avoid.c`): under 25 cm it stops the cart and commands an in-place turn to sweep the fixed sensor ±60°, then turns toward the clearest heading. It steers through the turn loop, which is off by default (`T` switches it on), and only sets the drive targets.
- **Self-recovery & safety** — fall protection cuts the motors past ±45°, and `Balance_PutDown()` re-arms when the cart is set upright and nudged; both measure from the balance midpoint. The velocity integral is clamped. Output caps on each loop and an int32 PWM mix guard against runaway and overflow.
- **OLED telemetry** — SSD1306, two views (`D` toggles): **RUN** (avoidance state / distance / drive targets / angle) and **TUNE** (live gains).

---

## Bluetooth command set

HC-05 on **USART2 @ 9600** (transparent SPP). Send single characters from any BT serial app (*Serial Bluetooth Terminal* on Android works well — map each letter to a macro button). Parsed in `Robot/ax_control.c`.

| Group | Keys |
|-------|------|
| **Drive** | `F` fwd · `B` back · `L`/`R` turn · `S` stop · `O` toggle avoidance |
| **Drive shaping** | `Q` toggle command shaping + feed-forward (logging builds only, off at boot) |
| **Loops/view** | `V` velocity loop · `T` turn loop · `Y` flip velocity sign · `C` auto-midpoint · `D` OLED RUN/TUNE view |
| **Tune** | `1`–`5` select Kp / Kd / vKp / vKi / dead-zone · `+`/`-` step · `M` capture midpoint |
| **Save** | `W` save all to flash (verified) · `Z` erase saved config |

From a PC, `python tools/cart_link.py watch` shows the values and takes them by name (`vKp=2400`): [section 3.6 of the tuning guide](TUNING.en.md#36-watch-tune-and-record-from-a-pc-over-bluetooth).

Full tuning procedure: **[TUNING.en.md](TUNING.en.md)** (English) · **[TUNING.md](TUNING.md)** (中文).

---

## Wiring

<img src="images/wiring_boards.png" width="860" alt="Wiring of the STM32 build: Blue Pill, XTARK MD220A driver board, encoder motors, MPU-6050, HC-05, HC-SR04 and OLED">

<sub>↑ how the boards connect · also: the [pin-level schematic](images/schematic_stm32.png) and a [pin-out card](images/pinout_stm32.png) of every Blue Pill header pin.</sub>

**Key signals** — summary only; wire from the full guide **[WIRING.en.md](WIRING.en.md)** (English) · **[WIRING.md](WIRING.md)** (中文), which has the full table, power-rail plan, and 5 V-tolerance cautions:

| Function | Peripheral | STM32 pin(s) |
|----------|-----------|--------------|
| Motor PWM A / B | TIM1_CH1 / CH4 | PA8 / PA11 |
| Motor dir + STBY | GPIO | AIN/BIN PB12–PB15, STBY PA4 |
| Encoders L / R | TIM2 / TIM3 (remap) | PA15·PB3 / PB4·PB5 |
| MPU-6050 | soft-I²C + INT | SCL PB10, SDA PB11, **INT PA5** |
| OLED (SSD1306) | soft-I²C | SCL PB8, SDA PB9 |
| HC-SR04 | GPIO (DWT timing) | TRIG PB0, ECHO PA12 |
| HC-05 | USART2 | PA2 / PA3 |
| Heartbeat LED | GPIO | PC13 |

**Notable**: TIM2/TIM3 are remapped onto **5 V-tolerant** pins (the default PA0/1/6/7 are not), letting the TB6612 board's 5 V Hall signals wire straight to the 3.3 V MCU. JTAG is disabled (SWD kept) to free those pins.

---

## Build & flash

1. I open `Project/xproject.uvprojx` in **Keil MDK 5.43a** with **Arm Compiler 6** and the `Keil.STM32F1xx_DFP` 2.4.1 pack (device `STM32F103CB`).
2. I select `XTARK_ROBOT` for a regular build, `XTARK_ROBOT_TIMING` to enable `AX_TIMING_PROBE=1`, or `XTARK_ROBOT_SYSID` for the Bluetooth link, the recording and the test signals, then build with **F7**. Both targets use `USE_STDPERIPH_DRIVER`, `STM32F10X_MD` and `startup_stm32f10x_md.s`.
3. I flash over **SWD** (PA13/PA14) with ST-Link or CMSIS-DAP. If programming fails on long wires, I lower the SWD clock to about 1 MHz. After flashing with my ST-Link V2 the board stays silent until I press RESET once.

The images are about 36 KB, so the 32 KB MDK Lite edition cannot link them. I use the free MDK Community license, which has no size limit.

### Build with GCC

I use arm-none-eabi-gcc, CMake and Ninja on PATH. From the repo root:

- `cmake -S STM32 -B build -G Ninja "-DCMAKE_TOOLCHAIN_FILE=cmake/arm-none-eabi.cmake"`
- `cmake --build build`

That builds the same three targets as the Keil project (`balancebot`, `balancebot_timing`, `balancebot_sysid`) as ELF, BIN and HEX in `build/`. I run this build in CI on every push; so far I have only flashed the Keil images, so the GCC ones are compile- and link-checked, not run on the cart.

For the regular build with the Bluetooth link in it and no test signals, I add `-DAX_BT_LINK=1`. `-DAX_BT_BAUD=115200` is for a module that already runs at that rate.

### Measuring loop timing

The `XTARK_ROBOT_TIMING` target sets `AX_TIMING_PROBE=1` (see `Robot/ax_timing.h`). The balance ISR then drives **PA0** high while it runs and reads the DWT cycle counter at its start and end. `Control_Task` prints the two numbers on USART1 at 230400 baud as `TP <period_cycles> <duration_cycles>`; divide by 72 for µs. `TD <n>` counts samples dropped when the buffer was full. The regular target builds none of this.

- **Cycle counter:** `python tools/timing_capture.py COM3 --seconds 300 --out run.csv`, then `python tools/timing_report.py run.csv --out-prefix run`.
- **Push test:** with the cart balancing, record with `timing_capture.py` while pushing it, then `python tools/push_report.py run_plot.csv --out-prefix push` finds the pushes that start from a still cart and reports peak tilt and settling time.
- **Logic analyzer:** ADALM2000 DIO0 on PA5 (IMU INT), DIO1 on PA0, grounds joined. `python tools/m2k_capture.py out_dir --count 100` reads 100 buffers of 0.42 s at 10 MS/s with the `iio_readdev` tool that comes with Scopy, saves each one as a PulseView `.sr` file, and prints the interrupt period, the interrupt-to-ISR latency and the PA0 pulse width. `tools/la_report.py` reads a single PulseView `.sr` or Scopy CSV capture.

After a debug session, Keil leaves the DWT counter switched off and every line reads `TP 0 0`. Press RESET with the debugger idle before measuring.

The results are in the [top-level README](../README.md#measured-on-the-cart) and the raw data in [measurements/2026-12-16](../measurements/2026-12-16/README.md).

---

## Engineering notes

A few problems I found on this cart and fixed in firmware:

- **Velocity-loop positive feedback** — a pushed cart sped up in the push direction instead of braking. The 6-channel plot showed a sign error in the velocity loop. I added a runtime **sign toggle** (`Y`, saved by `W`) so the braking direction is set in one keypress instead of guess-and-reflash.
- **Dead-zone limit cycle** — a slow wobble that no Kp/Kd could remove; root cause was the motor dead-band. Fixed with **dead-zone compensation** on the final PWM (tunable, default 120).
- **int16 PWM overflow** — at large tilt the `angle + velocity + turn` mix could wrap and spike the motors full-reverse; hardened by computing the mix in **int32** and clamping to the rail.
- **Silent flash-save failures** — added a **read-back check** after every save. It reads back the valid marker and the first gain, and the OLED shows `X` when the write did not stick.
- **Cold-boot reliability** — the MPU/DMP needs the 3.3 V rail settled first. `main()` now waits 1.5 s before the IMU init, and the DMP init retries `mpu_init()` up to 10 times, 100 ms apart. The motors stay disabled until the DMP runs.

The split: the balance loop runs in the IMU interrupt (`ax_balance.c`), and FreeRTOS tasks (`ax_task.c`) do the slower work. The 6-channel plot and the two OLED views in those tasks are mine. All gains live in `Robot/ax_robot.c`.

---

*Sibling build: the [CC3200 version](../CC3200/README.md) is my EEC 172 final project. It balances with an angle PD loop on a Kalman tilt estimate and posts Wi-Fi alerts to AWS IoT.*
