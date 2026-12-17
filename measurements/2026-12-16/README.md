# Loop timing, 16 December 2026

Firmware: the `XTARK_ROBOT_TIMING` build (balance gains unchanged, `AX_TIMING_PROBE=1`), STM32F103 at 72 MHz.
This was before the time-base fix, so the wheel-speed columns in `*_plot.csv` read half the true speed.
The cart was lying on its side with the wheels spinning freely, so the loops were running but it was not balancing.
Before each run I pressed RESET with the debugger idle, because a Keil debug session leaves the cycle counter off.

| Files | What | Made with |
|---|---|---|
| `timing_run1.csv`, `timing_run1_plot.csv` | 5 minutes, 59,939 ISR runs, period and duration in CPU cycles, plus the 6-channel telemetry | `tools/timing_capture.py` |
| `timing_run1_summary.json`, `timing_run1_*.png` | statistics and plots for run 1 | `tools/timing_report.py` |
| `timing_run2.csv`, `timing_run2_*` | 170 s, 33,962 ISR runs, recorded during the logic-analyzer capture | same tools |
| `la_run1/la_000.sr` … `la_099.sr` | 100 ADALM2000 buffers, 0.42 s each at 10 MS/s. D0 = PA5 (IMU INT), D1 = PA0 (ISR probe). They open in PulseView. | `tools/m2k_capture.py` |
| `la_run1/summary.json`, `la_run1/values.npz` | interrupt period, interrupt-to-ISR latency and PA0 pulse width across all buffers | `tools/m2k_capture.py --analyze-only` |
| `la_run1_crosscheck.png` | latency histogram, and PA0 pulse width next to the DWT duration from run 2 | drawn from `values.npz` and `timing_run2.csv` |

To get the same numbers again from the repository root:

```
python tools/timing_report.py measurements/2026-12-16/timing_run1.csv --out-prefix run1
python tools/m2k_capture.py measurements/2026-12-16/la_run1 --analyze-only
```

Durations come in two groups because the IMU interrupt fires at 200 Hz while its DMP has a new sample only every other time:
about 317 µs when there is nothing new to read, and 2,379 to 2,422 µs when the ISR reads and converts a sample.
The long group sat near 2,383 µs in run 1 and near 2,419 µs in run 2. I had moved the cart in between and have not
yet checked what causes the shift.
