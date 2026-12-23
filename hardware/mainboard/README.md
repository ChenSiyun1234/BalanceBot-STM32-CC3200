# Main board, Rev A

A four-layer board that replaces the breadboard and its jumper wires. It sits on the cart's MD220A driver board, held by that board's two pin headers and four screws, and the modules I already had plug into it from above.

**Ordered on 2026-12-20.** The firmware for it builds in CI with `-DAX_BOARD=1`. CI also boots that firmware on an emulated board and checks what it does to every pin against the net list here ([emu](../../emu)).

<p align="center"><img src="images/top.png" width="420" alt="Front of the board: sockets for the Blue Pill, the display, the two IMUs, the flash module, Bluetooth and the ultrasonic sensor, motor and CAN connectors, two test headers">&nbsp;&nbsp;<img src="images/bottom.png" width="420" alt="Back of the board: the two current sense amplifiers with their shunts, the CAN transceiver, filters, and the sockets that plug onto the driver board"></p>

<p align="center"><sub>KiCad renders. Everything that plugs in is on the front, the small parts are on the back.</sub></p>

## What it adds

| Part | Pins | For |
|---|---|---|
| W25Q64 flash module | SPI1, chip select PC13 | recording every control step on the cart |
| SN65HVD230 CAN transceiver, two sockets, 120 Ω jumper | PB8, PB9 | state out and drive commands in |
| Two INA240A1 with 25 mΩ shunts in the motor leads | PA1, PB1 | motor current |
| ICM-42688-P module | SPI1, chip select PA10 | a second IMU, read over SPI |
| Battery voltage from the driver's divider | PA0 | display and CAN |
| Two test headers and the driver signals on long pins | | timing probe, SPI, I²C, CAN, PWM, encoders |

To make room, encoder 2 moved to PB6/PB7, the IMU interrupt to PB5, the display to PC14/PC15 and the timing probe to PB4. Encoder 2 had to leave PB5 anyway: that pin is not 5 V tolerant and the encoder signal is 5 V.

## The board

- 82 × 70 mm, 1.6 mm, four layers: signals outside, a solid ground plane on layer 2, 5 V and 3.3 V on layer 3. No copper areas on the outer faces.
- KiCad 10 project `mainboard.kicad_pro`. The schematic is also here as [schematic.pdf](schematic.pdf); [SCHEMATIC.md](SCHEMATIC.md) says what each page is for (in Chinese).
- `scripts/contract.py` lists every part and net. `check_netlist.py` compares the schematic's netlist with it and with the firmware's pin table; `check_layout.py` checks the finished board against the mechanical data in `geometry.py`.
- [BOM.csv](BOM.csv) is the parts list, [FAB.md](FAB.md) the fab notes (in Chinese), and `fab/` holds the package exactly as it was ordered.
- [BRINGUP.md](BRINGUP.md): what to solder and check, one block at a time, and which firmware switch goes with each block.
