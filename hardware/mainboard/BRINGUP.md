# Bring-up

One block at a time. If a later step fails, the cart still balances with the parts from step 1.
These are the bring-up steps for Rev A, ordered on 2026-12-20. I write the result under each step as I do it.

## Before anything is plugged in

1. Cut the MD220A power. Check for shorts with a meter: 5V to GND, 3V3 to GND, 5V to 3V3, and the Blue Pill 3.3 pin to 3V3.
   The last pair are separate supplies and must not be connected.
2. Never run the breadboard firmware on this board. It drives PB6 and PB7 as the OLED supply, and those pins now carry the second encoder.

## Mounting

The small parts are on the back and everything that plugs in is on the front. Solder the back first, while the board still lies flat.

Four metal M3x15 standoffs on the driver's own holes. One M3x16 screw with a spring washer comes up through the lower deck and the
driver into each standoff, one M3x6 screw goes in from above, so deck, driver and board are clamped together. The pins carry no load. Solder J7 and J18 last: plug the long-tail sockets onto the yellow and the red header of the driver, lower
the board over the tails, tighten the screws in the loose holes, then solder. Cut the J18 tails to 2 mm to clear the USB plug.
Leave the J7 tails as they are: they stand 5 mm out of the front and make a row of probe pins. Soldering them last lets the header set
the position, not my measurements.
Keep every joint under the board shorter than 2 mm; the tallest part on the driver is 11 mm high and the gap is 15 mm.

Parts as bought (`Bought as` in BOM.csv):

- The sockets and pin headers come as 1x40 strips. Cut a socket through the hole next to the last one I need, then file the end flat:
  J16 and J1 stand end to end with 1.5 mm between them.
- J14 is two rows of six. Plug both into a socket so they stay parallel while soldering.
- Both power LEDs are red. The one at the 3V3 label is D3, the one at 5V is D2.
- The current shunts are 1 W parts. The driver peaks at 3.2 A, which is 0.26 W in 25 mΩ. Check the reading against a meter (step 5).

The front of the board carries names only; the reference numbers used below are in the schematic and on the fabrication layer:

| On the board | Reference | On the board | Reference |
|---|---|---|---|
| GY-521 | J1 | DRV A, MOT A | J10, J11 |
| HC-05 | J2 | DRV B, MOT B | J12, J13 |
| HC-SR04 | J3 | LOGIC TEST | J14 |
| OLED | J4 | G TX | J15 |
| ICM42688 | J5 | W25Q64 | J16 |
| row E2A to PWMA | J7 | TEST | J17 |
| CAN, front and rear one | J8, J9 | GY / ICM bridge, 120R jumper | JP1, JP2 |

View Rev A from above with the HC-SR04 facing the front, at the bottom of the drawing.
Tighten the front right screw before fitting the HC-05. Its existing angled pins plug into the single vertical row at J2.
The OLED stands at the rear with the glass facing out. Plug it into the upper row of J4. The lower row is unused.
The ICM42688 stands behind the GY-521. JP1 selects which interrupt reaches the Blue Pill.
Both CAN sockets are on the left and wired in parallel. SWD is on the left and USB on the right.
The W25Q64 fits between the Blue Pill and J4. The nominal edge gaps from the Blue Pill to the W25Q64 and GY-521 are
0.75 mm and 0.95 mm respectively. The W25Q64 clears the GY-521 by 0.79 mm. The upright ICM42688 clears it by 0.75 mm.
The JP2 cap (2.60 mm wide, 11 mm high) clears the sonar board by 0.85 mm. A 2.60 mm wide, 17 mm high Dupont housing
on J17 leaves 1.16 mm to the front of the Blue Pill. These figures use the nominal module outlines.

## Step 1: balance with the modules I already have

Solder: J7 and J18 (bottom side), the Blue Pill sockets, J1 to J4, J14, J15, J17, R1, D1, C1 to C4, C6, R6, R7, D2, D3.

Leave out: flash, CAN, current sensing, the second IMU socket. The motor cables go straight to the MD220A, as today.

1. Fit the board without modules, switch on, measure 5 V and 3.3 V at J1, J2, J3 and J4.
2. Leave JP1 alone: it comes bridged to the GY-521 interrupt. Plug in the Blue Pill and the GY-521, then the rest.
3. Flash the Rev A build with the four part switches off: `-DAX_BOARD=1` with CMake, or the Keil target `XTARK_ROBOT_REVA`.
   Wheels off the ground for the first run. What this build changes is listed under Firmware below.
4. Tilt the cart by hand and check that the pitch angle and the pitch rate move in the same direction.
5. Set the balance point again: hold the cart where it balances, send `M`, then `W` to store it. The GY-521 is turned half a turn
   and sits in a new place, so the value stored on the breadboard does not apply.
6. Flash `XTARK_ROBOT_REVA_TIMING` and check with the probe on J14 pin 1 that the control interrupt runs at about 200 Hz.

## Step 2: battery voltage

Solder R3 and C5. The MD220A divides the battery by 11 (100k over 10k, from its schematic), so 8.4 V reads 0.76 V at PA0.
The Rev A build reads PA0 about once a second and shows the voltage on the OLED. Compare one reading with a meter.

## Step 3: flash

Solder J16, R8, R11 and R12, then plug in the W25Q64 module. Its header is DI, CLK, GND, DO, CS, VCC; check the names on the module
against the board before switching on. The PC13 LED lights while the chip is selected; the Rev A build no longer blinks it.

Build with `-DAX_USE_FLASH=1`.

1. With the battery on, PC13 and PA10 idle high.
2. Once PA0 reads a battery the firmware asks the chip for its JEDEC ID (a W25Q64 answers EF 40 17), then scans the sector headers
   for the end of the last recording. SPI runs in mode 3 at 9 MHz.
3. From then on every control step is stored as a 20-byte sample. Send `K` to read the log back on USART1 at 230400 baud:
   `FS <session>` where a recording starts, the samples as `SL` lines, then `FE <records> <dropped>`. It sends 150 records a second.
   `python tools/timing_capture.py COMx --seconds 60 --out run.csv` writes them to `run_sysid.csv`.
4. `X` erases the log. Recording starts again when the erase is done.

## Step 4: CAN

Solder U3, C8, R13, D4, J8, J9, R14, JP2. JP2 is fitted on the two end nodes only: with the power off and both ends
terminated, H to L measures about 60 Ω.

Build with `-DAX_USE_CAN=1`. The bus runs at 500 kbit/s and the messages are in `STM32/Driver/ax_can/balancebot.dbc`.

1. Alone on the bus nothing acknowledges a frame. The driver does not retry; it drops the frame and counts it, so the cart is not
   held up. For a test without a second node, `AX_CAN_Init(1)` selects silent loopback.
2. With a second node: 0x200 Motion and 0x201 Motors every 20 ms, 0x202 Power every 100 ms, 0x203 Heartbeat every second.
3. Send 0x100 Drive frames with the rolling counter advancing. 200 ms after the last one the targets set over CAN go back to zero.
   A Bluetooth drive command takes that axis back from CAN.

## Step 5: motor current

Solder one channel first (U4, R15, C9, R16, C10, J10, J11).

1. XH cables are sold in two versions, and the wrong one swaps 5V and GND on the encoder. The right one is sold as 双头反向
   (opposite-side plugs): it joins pin 1 to pin 1, and the motor manual names it too. With the power off, use a meter to check
   GND, 5V and both motor wires from the MD220A port to the motor plug. Only then connect the motor.
2. With the motor stopped the ADC should read about half scale. Store that reading as zero.
3. Compare against a meter in series with the motor at two or three currents.
4. The reading rises when current leaves AO1 or BO1. Both driver ports have the same pin order in the MD220A manual and schematic,
   although the board is printed with BO1 and BO2 the other way round. Turn each wheel the same way and check that the signs agree.

Build with `-DAX_USE_CURRENT=1`. The firmware takes the zero itself at start, with the motors off, and does not arm until it has it.
The readings are `ax_current_ma_a`, `ax_current_ma_b` and `ax_current_flags` (1 valid, 2 over-current on A, 4 on B: more than 3 A
for 0.1 s), in the debugger and in CAN frame 0x202. They are reported only. Trim against the meter with
`AX_CURRENT_TRIM_A_PER_MILLE` and `AX_CURRENT_TRIM_B_PER_MILLE` in `ax_current.h`.

## Step 6: ICM-42688-P over SPI

J5 takes the 1x8 ICM42688 module. The pin order comes from the seller's drawings of board V1.1: VCC, GND, SCLK, MOSI, MISO, CS, INT1,
INT2. Mine is marked V1.2, so do these two checks before plugging it in.

- Compare the markings on the module with the eight signals above. Match VCC to the square pad at J5.
- Dry-fit the angled header on the component side before soldering. For Rev A, viewed from above with the sonar at the bottom,
  VCC is on the left and the upright module sits towards the rear of the socket (`standing left`).
  Reversing the pin order would put 3.3 V on INT2.

1. J5 pin 1 gets 3.3 V, although the module is sold for 3.3 to 5 V. The module appears to have its own small regulator, but with 3.3 V
   at the input no signal pin can rise above 3.3 V even if it does not. PB5 and the SPI pins of the Blue Pill do not accept 5 V.
   The chip runs from 1.71 V to 3.6 V. Measure its supply on the module once; its inputs allow only 0.5 V more than that.
2. The chip starts in SPI mode and 4-wire is the default. The driver uses mode 3, the same as the flash, at 562.5 kHz for now.
3. It reads WHO_AM_I at 0x75, which must return 0x47, sets INT1 to push-pull (INT_CONFIG, 0x14, bit 1) and clears INT_ASYNC_RESET
   (INT_CONFIG1, 0x64, bit 4). INT1 starts as open drain, active low, and there is no pull-up on this board. The datasheet says the
   second bit has to be cleared for INT1 to work properly.
4. This build takes its interrupt from the ICM: cut the GY side of JP1 and bridge the other side with solder. Expect a low pulse on
   INT (J14 pin 3) every 5 ms.
5. Build with `-DAX_USE_ICM42688=1`. The ICM then replaces the GY-521 in the control loop. `AX_ICM42688_MOUNT` in `ax_icm42688.h`
   is still the identity matrix: find the real one as its comment says (nose up, left axle end up, upright) and check the signs of
   pitch and rate before the motors get power. The 0.5 s time constant of the tilt filter is a first guess as well.
6. With this switch on the cart starts disarmed. Stand it upright and nudge a wheel. If the sensor stops answering for 0.1 s the
   motors are switched off.

Datasheet DS-000347 rev 1.8: supply p. 13, SPI timing p. 16, SPI modes p. 65, maximum input voltage p. 19, INT_CONFIG p. 66, INT_CONFIG1 p. 86, WHO_AM_I p. 89,
start-up mode p. 58, 4-wire default p. 94.

## Where to measure what

Read the top side with the sonar at the bottom. The J14 legend follows the two physical rows. The square pad at the
lower left is PB4 (pin 1). J17 is the single row marked TEST. The lines over its pins split them into 3, 3 and 4, and the names stand at its right end in the same
three groups, left to right: G IA IB, G SCL SDA, G CTX RST 3V3.
G means ground. J17 pin 10 is the Blue Pill's 3V3 reference. J7 pin 8 is the driver's separate 3V3 rail.

| Experiment | Labels on the board | Where |
|---|---|---|
| Control loop period, jitter, run time | PB4 (timing probe), INT (selected IMU interrupt) | J14 pins 1, 3 |
| SPI flash and ICM42688, 1 kHz sampling | SCK, MOSI, MISO, FLASH CS, IMU CS, INT | J14 pins 5, 7, 9, 11, 2, 3 |
| Software, interrupt and DMA I2C compared | SCL, SDA, PB4 | J17 pins 5, 6 and J14 pin 1 |
| IMU fault injection | Short SDA to G | J17 pins 6 and 7 |
| Motor current, current loop step response | IA, IB, 3V3 reference | J17 pins 2, 3, 10 |
| Motor step response, system identification | PWMA, PWMB, AIN1, AIN2, BIN1, BIN2, BAT (divided battery voltage) | J7 tails 16, 10, 14, 15, 12, 11, 5 |
| Time from fall detection to shutdown | STBY, PWMA, PWMB, PB4 | J7 tails 13, 16, 10 and J14 pin 1 |
| Command to motor delay over CAN | CTX (CAN transmit), CAN RX, PWMA or PWMB | J17 pin 8, J14 pin 4 and J7 tail 16 or 10 |
| CAN bus levels, second node | H, L with G at either end | J8 or J9 pins 2, 3 |
| Encoder feedback or external simulation | E2A, E2B, E1A, E1B | J7 tails 1–4. Unplug the driver for simulation |
| Reset and start-up behaviour | RST (active low) | J17 pin 9 |
| Log output | G, TX | J15 pins 1, 2 |

Two limits. Only one pin is free for a timing probe; with the display unplugged PC14 and PC15 at J4 can serve as two slow ones.
USART1 receive is not available, its pin selects the ICM42688. For a two-way serial link unplug the HC-05 and use USART2 at J2.

## Firmware

`-DAX_BOARD=1` selects this board (Keil: the targets `XTARK_ROBOT_REVA` and `XTARK_ROBOT_REVA_TIMING`). The four parts the board adds
stay off until their switch is set, so each step above can be tried on its own. With Keil the switches are the defaults in
`STM32/Robot/ax_board.h`.

| Switch | Turns on |
|---|---|
| `AX_USE_FLASH` | the W25Q64 recorder and the commands `K` and `X` |
| `AX_USE_CAN` | CAN at 500 kbit/s |
| `AX_USE_CURRENT` | the two motor current readings |
| `AX_USE_ICM42688` | the ICM-42688-P in place of the GY-521 |

What `AX_BOARD=1` itself changes:

| What | Breadboard | This board |
|---|---|---|
| Encoder 2 | PB4 and PB5, TIM3 with partial remap | PB6 and PB7, TIM4 without remap |
| IMU interrupt | PA5, EXTI line 5 | PB5, still EXTI line 5, port B |
| OLED | PB8 and PB9, powered from PB6 and PB7 | PC14 (SCL), PC15 (SDA), open drain, 2 MHz; PB6 and PB7 are no longer outputs |
| Timing probe | PA0 | PB4 |
| IMU direction | body of the GY-521 towards the front | body towards the rear, half a turn. The DMP setup stays as it is; roll, pitch and the X and Y rates and accelerations are negated after conversion |
| OLED image | normal | turned by 180 degrees, the display stands on its pins |
| Battery voltage | not read | PA0, times 11, shown on the OLED |
| Heartbeat LED | PC13 | not driven; PC13 selects the flash |
| USART1 | both directions | transmit only; PA10 selects the ICM42688 |

Encoder 2 moved because PB5 is not 5 V tolerant (DS5319, table 5) and the encoder signal is 5 V.

## Levels on the motor driver pins

The TB6612 on the MD220A runs from 5 V and asks for 3.5 V on its inputs (0.7 x VCC in the datasheet). The Blue Pill gives 3.3 V.
The cart has always run this way, on typical values rather than guaranteed ones. If a motor ever fails to start, look here first.
STBY also has a 10k pull-up to 5 V on the MD220A and PA4 is not 5 V tolerant. The resistor keeps the current under 0.2 mA, well
below the 5 mA the pin allows, so it is safe as it is.

## USB only, battery off

The Blue Pill runs but the modules have no supply, so any pin driven high feeds current into an unpowered chip.
The flash allows VCC + 0.4 V on its inputs, so SPI and CAN must stay unconfigured until PA0 reads a battery.
The firmware waits for more than 5 V at the battery before it sets up SPI or CAN, and lets the pins float again when the battery goes.
The chip select pull-ups go to the MD220A 3V3 for the same reason.
The `usb` case in [emu](../../emu) boots the build with every part switched on and no battery, and checks that none of those pins is driven.

Two things it does not cover:

- The Blue Pill has its own LED on PC13, through a resistor from its 3.3 V. PC13 is the flash select on this board, so on USB alone
  the select line is tied to the Blue Pill's supply through that LED even while the firmware leaves the pin as an input.
  With the battery on, the LED lights whenever the flash is selected.
- The motor driver pins and the bit-banged MPU-6050 bus are driven push-pull whatever the battery does, as on the breadboard.
  Flash and debug with the battery switched on.
