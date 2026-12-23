# Rev A firmware on an emulated board

I boot the unmodified Rev A firmware in [Renode](https://renode.io) and record every register write.
From that record I work out what the firmware did to each pin, then compare it with three things:

- the board: which net each Blue Pill pin is wired to, from `hardware/mainboard/scripts`;
- ST's pin data: which signals a pin can carry, and the remap each one needs;
- what each net needs from its pin, a table in `pins.py` written from the board side.

The firmware is not changed for this. The same ELF goes on the board.

## Running it

Python 3.12, CMake, Ninja, the Arm bare-metal GCC toolchain and Renode 1.17.1.
Renode is found on PATH or through the `RENODE` variable. Run from the repository root:

```sh
python emu/run.py --case all --out emu/out/all     # build, boot, write report.json
python emu/pins.py emu/out/all/report.json         # exit 1 on any mismatch
python -m pytest -q -rs emu/tests
```

| Case | Build |
|---|---|
| `bus0`, `bus1`, `bus2` | default Rev A build, one per way of reading the MPU-6050 |
| `timing`, `sysid` | the timing and the identification target |
| `flash`, `can`, `current`, `icm42688` | one part switch on |
| `three` | flash, CAN and current, still on the MPU-6050 |
| `all` | all four switches |
| `usb` | the `all` build with the battery off: the modules have no supply, so none of their pins may be driven |
| `link` | the identification target with all four switches, and a Bluetooth module set to 115200 baud |
| `module` | the identification target started with the button of the Bluetooth module held |

`--elf` reuses an ELF built elsewhere, `--seconds` sets the virtual time, `--volts` sets the voltage at PA0, PA1 and PB1
(default: a 7.4 V battery behind the divider, and half the supply on both current channels).
The raw writes, the Renode script and log, and the USART1 output stay beside the report.

## What is checked

- Every pin the firmware drives is one the board expects it to drive, in the right mode. The report keeps the history
  of each pin, not only its last state: a driver that fails puts its pins back to inputs.
- Each alternate function exists on that pin in ST's data, with the remap the firmware has set at that moment.
- 5 V signals only reach 5 V tolerant pins (DS5319 table 5).
- A peripheral's clock is on before its first register write.
- ADC channels, the EXTI line and its port, interrupt priorities, the DMA request mapping (RM0008), PWM frequency,
  encoder mode, baud rates.
- Each driver got as far as working: the scheduler runs, the flash log records, CAN frames leave, the current zero is
  taken through the DMA interrupt, the ICM-42688 delivers samples to the balance interrupt.
- The Bluetooth conversation in `talk.py`. Requests are built and answers read with `tools/cart_link.py`. `sysid` lists
  and sets parameters at 9600 baud, with a damaged request, a value out of range and a letter in between. In `link` the
  cart starts at the wrong rate and has to find the module's, sends every control step without a gap, then reads the
  same steps back from the flash. `module` changes the module's rate. All other builds have to stay silent.

`tests/test_pins.py` breaks one expectation at a time and checks that the mismatch is reported.

## What the models do

`models/RevA.cs` adds what Renode's STM32F103 platform lacks: the clock controller (oscillators ready at once),
the DWT cycle counter on virtual time, ADC1 with single conversions and the scanned circular DMA mode, SPI1 with
two devices behind GPIO chip selects, and CAN1 as far as initialisation and transmission.

- W25Q64: JEDEC ID, read, page program, sector erase, write enable, busy time. Empty at every boot.
- ICM-42688-P: the registers the driver uses, 200 Hz data-ready pulses on INT1, a cart standing still and level.
- HC-05: one byte per character time at the module's own rate, framing errors when the cart uses another rate, and the
  three AT commands the firmware uses. DMA1 channel 7 counts down at the baud rate.
- MPU-6050: no model. The firmware retries its initialisation and carries on, so the default builds are checked for
  pins and peripherals only. The bus 2 build programs DMA1 channel 5 once the sensor has answered, which does not
  happen here.
- Not modelled: supply sequencing, CAN reception and bus errors, analogue effects, the motors.

The first 1.45 s of the boot delay run at a low instruction rate to save time. Timing is approximate throughout.
Renode fetches the SVD file of the stock platform on first use.

## ST data

`stm32f103c8_pins.json` comes from `python emu/extract.py XML_DIRECTORY`, with `STM32F103C(8-B)Tx.xml` (saved as
`STM32F103C8-BTx.xml`) and `GPIO-STM32F103x8_gpio_v1_0_Modes.xml` from
[STM32_open_pin_data at 45c04599](https://github.com/STMicroelectronics/STM32_open_pin_data/tree/45c04599e2e0a788c5ed9b6218dc5a28a36041f7).
ST publishes that data under the BSD 3-Clause licence, reproduced in `LICENSE-ST`.
