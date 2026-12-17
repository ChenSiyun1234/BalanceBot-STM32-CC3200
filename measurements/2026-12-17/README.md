# Push test and timing while balancing, 17 December 2026

Firmware: the `XTARK_ROBOT_TIMING` build with the 200 Hz time-base fix (`PID_RATE 200`, speed gain halved,
gains saved in flash converted on load). Only the UART adapter was connected; the probe and analyzer wires were off.
I pressed RESET with the cart held upright, let go, and pushed it on the floor about 20 times.

| Files | What | Made with |
|---|---|---|
| `push_run2.csv` | 240 s of ISR period and duration in CPU cycles, 46,871 rows. The first 5.8 s are the boot after RESET (10 ms interrupts before the DMP starts, then a pause while its firmware loads), so the statistics in the top-level README start after that. 35 samples were dropped when the print buffer was full. | `tools/timing_capture.py` |
| `push_run2_plot.csv` | the 6-channel telemetry from the same run: tilt (0.01°), tilt rate, left and right wheel speed (mm/s), speed-loop and turn-loop output | `tools/timing_capture.py` |
| `push_run2_pushes.csv`, `push_run2_pushes.png` | the 11 pushes that started from a still cart, with peak tilt, overshoot and settling time | `tools/push_report.py` |
| `push_run2_summary.json`, `push_run2_*.png` | timing statistics and plots for the whole file, boot included | `tools/timing_report.py` |

To get the same numbers again from the repository root:

```
python tools/push_report.py measurements/2026-12-17/push_run2_plot.csv --out-prefix push_run2
python tools/timing_report.py measurements/2026-12-17/push_run2.csv --out-prefix push_run2
```

Wheel speeds in this run are true mm/s. In the 2026-12-16 telemetry they read half the true value, which is the
bug the time-base fix removed.
