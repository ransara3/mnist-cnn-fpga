# Historical GUI/LCD validation

This document describes the superseded LCD/two-digit build. The LCD logic has
since been removed. Current evidence is in `reports/no_lcd_photo/` and
[NO_LCD_VALIDATION.md](NO_LCD_VALIDATION.md).

---

# GUI and physical-board validation

## Completed checks

- GUI firmware compiled with the locally installed compatible RISC-V GCC
  toolchain, including the existing RV32IM CNN and fixed-point parameters.
- Quartus Lite 24.1 full compilation succeeded. All **39 fitted pins and
  I/O standards** match the board mapping; reported timing slacks are positive.
- Resource use: 5,083 / 114,480 logic elements, 323,152 / 3,981,312 memory bits,
  and 14 / 532 embedded 9-bit multiplier elements.
- 16 Python regression tests passed, covering device/bitstream selection,
  pin checks, image preparation, fragmented protocol traffic, upload-only,
  event CRC, stale image rejection, result timing and LCD text readback.
- Control RTL simulation passed: all three keys debounce, a held key does not
  repeat, and LCD initialization/data/row addressing/enable timing are correct.
- Full firmware/SoC simulation passed: protocol version, no-image rejection,
  upload without inference, physical-button events, CPU/accelerator results,
  CRC, input checksum, all ten CPU scores, LCD text and busy-key discard.
- The actual Tk GUI was opened, connected to the physical DE2-115, and used to
  upload images and collect CPU/accelerator results through its worker thread.
- The user exercised KEY0, KEY1 and KEY2. Their start events were recorded with
  the physical-board trigger marker; CPU and accelerator predictions agreed.
- The user confirmed independent HEX0/HEX1 digit outputs on the updated build.

For digit 7, the new GUI firmware measured:

| Path | Clocks | Compute time |
|---|---:|---:|
| CPU software | 5,609,425 | 112.1885 ms |
| CPU-controlled acceleration | 155,077 | 3.10154 ms |
| Accelerator core alone | 126,760 | 2.5352 ms |

Compute speedup: 36.17x. The host image upload took about 2.6 seconds.
Digit 9 was also uploaded and both paths returned 9. These functional samples
do not establish full-dataset recognition accuracy.

## Text LCD limitation

The user reported that the physical text LCD is completely blank, including
after switching to the conservative 8-bit recovery/initialization sequence.
Actual FPGA MMIO text readback returned `CPU 7 112.18ms` and `ACC 7 3.10ms`.
Pin/voltage checks and the LCD signal simulation pass. This confirms text
generation and the designed signal behavior, **not physical LCD operation**.
The physical LCD must not be claimed as working until the user confirms it.
The user then performed a cold power cycle and the configuration was reloaded.
Both inference paths and LCD text readback passed again, but the user confirmed
that the physical text LCD was still completely blank. Further diagnosis needs
comparison with a known working LCD design and/or physical power/connection
checks; this evidence alone does not establish which component is at fault.
HEX0/HEX1 and the GUI provide the verified prediction outputs.

## Evidence

`reports/de2_115_gui/` contains compiler/programming logs, fitted pin/timing
reports, host test output, control/SoC simulation output, actual GUI event
measurements, a window screenshot and LCD text readback. Hardware reports
record the bitstream hash where applicable. The `*_initial*` evidence describes
an earlier GUI build; use the current build record and final GUI event report
to identify the tested SOF. The pre-GUI CLI baseline remains separately saved
under `backups/pre_gui/` and `reports/de2_115/`.
