# Bring-up

One block at a time. If a later step fails, the cart still balances with the parts from step 1.
None of this has been done yet; the board has not been built.

## Before anything is plugged in

1. Cut the MD220A power. Check for shorts with a meter: 5V to GND, 3V3 to GND, 5V to 3V3, and the Blue Pill 3.3 pin to 3V3.
   The last pair are separate supplies and must not be connected.
2. Never run the breadboard firmware on this board. It drives PB6 low as the OLED ground, and PB6 is now the IMU interrupt.

## Step 1: balance with the modules I already have

Solder: J7 (bottom side), the Blue Pill sockets, J1 to J4, J15, JP1, R1, R4, R5, D1, C1 to C4, C6, R6, R7, D2, D3.

Leave out: flash, CAN, current sensing, LSM6DSO sockets. The motor cables go straight to the MD220A, as today.

1. Fit the board without modules, switch on, measure 5 V and 3.3 V at J1, J2, J3 and J4.
2. Set JP1 to GY. Plug in the Blue Pill and the GY-521, then the rest.
3. Flash the firmware with the changes listed below. Wheels off the ground for the first run.
4. Check with the probe on J14 that the control interrupt runs at about 200 Hz.

## Step 2: battery voltage

Solder R3 and C5. The divider on the MD220A is not documented: measure the battery and the ADC pin together at two voltages and
take the ratio from that. Check with a meter that the pin stays under 3.3 V on a full battery before R3 is fitted.

## Step 3: flash

Solder U2, C7, R8 to R12. Read the JEDEC ID first. The PC13 LED lights while the chip is selected,
so the heartbeat blink has to go before the flash is fitted.

## Step 4: CAN

Solder U3, C8, R13, D4, J8, J9, R14, JP2. Start in loopback mode, then add a second node.
JP2 is fitted on the two end nodes only.

## Step 5: motor current

Solder one channel first (U4, R15, C9, R16, C10, J10, J11).

1. XH cables are sold in two versions, and the wrong one swaps 5V and GND on the encoder. With the power off, use a meter to check
   GND, 5V and both motor wires from the MD220A port to the motor plug. Only then connect the motor.
2. With the motor stopped the ADC should read about half scale. Store that reading as zero.
3. Compare against a meter in series with the motor at two or three currents.

## Step 6: LSM6DSO over SPI

Fit J5, J6, R2. Read WHO_AM_I, then move JP1 to LSM once the driver works.

## Firmware changes

| What | Now | On this board |
|---|---|---|
| IMU interrupt | PA5, EXTI line 5 | PB6, EXTI line 6, same EXTI9_5 handler |
| OLED | PB8 and PB9, powered from PB6 and PB7 | PC14 (SCL), PC15 (SDA), open drain, 2 MHz; remove the PB6 and PB7 outputs |
| Timing probe | PA0 | PB7 |
| Heartbeat LED | PC13 | remove before the flash is fitted |

The first two are enough to balance.

## USB only, battery off

The Blue Pill runs but the modules have no supply, so any pin driven high feeds current into an unpowered chip.
The flash allows VCC + 0.4 V on its inputs, so SPI and CAN must stay unconfigured until PA0 reads a battery.
The chip select pull-ups go to the MD220A 3V3 for the same reason.
