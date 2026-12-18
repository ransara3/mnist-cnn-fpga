# DE2-115 CLI baseline validation — 17 December 2026

This records the pre-GUI baseline. Current GUI/button/display work is described
in [GUI_GUIDE.md](GUI_GUIDE.md), with new evidence under `reports/de2_115_gui/`.


## Compilation and board configuration

- Quartus Lite 24.1std.0, build 1077, on this Linux laptop.
- Target EP4CE115F29C7; top-level `de2_115_riscv_cnn_top`; clock 50 MHz.
- Final compilation succeeded; all 17 fitted pins and their I/O standards
  matched the expected board mapping.
- Logic: 3,965 / 114,480 elements (about 3.5%). Memory: 323,152 / 3,981,312
  bits (about 8.1%). Embedded 9-bit multiplier elements: 14 / 532.
- Worst reported CLOCK_50 setup slack: +6.323 ns. All reported setup, hold,
  recovery, removal and pulse-width slacks are positive; minimum +0.088 ns.
- SOF SHA-256: `0b88f2f933a8a2d8e7261f39e48f295f7ded2bcd0eb7e5f4c9f01dcb8f7befb3`.
- Quartus Programmer successfully configured device 1 through USB-Blaster.

The final compiler reports 130 warnings. These include three critical warnings
about padding bias ROM depths from 3 to 4 and 10 to 16 words. The extra words
are zero-filled; active layer indices use only the original 3/10 entries.
Other warnings include unused CPU/IP signals, bounded address truncation,
ROM write ports, and the intentionally constant configuration-loaded LED.
There are no ignored board pin assignments in the final build.

TimeQuest reports no unconstrained clocks. The unconstrained external ports
are reserved JTAG TDI/TMS/TDO signals; this is not a claim that external JTAG
timing was fully constrained. LED/display outputs are intentionally excluded
from external capture timing. CPU/accelerator internal timing is checked.

## Functional checks

- C reference: 10 images, 31,940 matching input/intermediate/score values.
- CPU/SoC RTL simulation: firmware boots; CPU and accelerator both predict 7;
  all ten scores match on each path; UART wait states/checksums exercised.
- Display simulation: digits 0–9 use the expected active-low segments;
  incomplete and invalid results blank the display.
- Python regression checks cover target selection, shared JTAG device labels,
  wrong-device rejection, listing without programming and fitted pin/voltage
  validation. The archived DE0-Nano SOF still matches its original checksum.

## Physical board measurements

The first DE2-115 test with `vectors/digit_7/image.png` predicted **7** on both
execution paths:

| Path | Cycles | Time at 50 MHz |
|---|---:|---:|
| CPU software | 5,621,405 | 112.4281 ms |
| CPU-controlled acceleration | 155,061 | 3.10122 ms |
| Accelerator core | 126,760 | 2.5352 ms |

Compute ratio: **36.2529x**. Full JTAG transactions were approximately 2.75 s
and 2.61 s respectively, so this ratio does not describe end-to-end latency.
The saved measurement is `reports/de2_115/digit_7_comparison.json`.

The ten-vector physical regression **passed on all ten images** and is recorded in
`reports/de2_115/hardware_vectors.json`. It checks CPU/accelerator predictions
against the expected fixed-point model prediction and validates input
checksums. Internal scores are not exposed by the current hardware UART
protocol, so physical-board tests do not compare those scores directly.
The label-3 sample is expected to predict 5: implementation agreement does
not imply that the model classified the image correctly. These ten samples
are a functional regression, not a new full-dataset accuracy measurement.

The decoder is simulation-tested and pin mapping is verified from the fitter;
the user must visually check the actual LEDs/display to confirm board-level
indication. The DE2-115 design uses JP7's default 2.5 V setting.

## Reproduction and integrity

Use `START_HERE.md` and `docs/DE2_115.md` for build/program/prediction commands.
Full build/pin/timing evidence and simulation output are in `reports/de2_115/`.
The original DE0-Nano project, RTL arithmetic, CPU firmware and parameters
remain available. The original package manifest is retained as a baseline:
six edited files are expected to differ (`README.md`, `START_HERE.md`,
`build_firmware.py`, `demo_riscv.py`, `program_fpga.py`, `quartus_runtime.py`).
New port files and generated results are outside that original manifest.

Linux USB access was configured with a rule limited to the connected
`09fb:6001` USB-Blaster, group `plugdev`, mode `0660`. No configuration flash
was written; the FPGA was configured using the volatile SOF path.
