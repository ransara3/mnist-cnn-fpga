# Desktop GUI: photos, board buttons and one HEX result

Launch from the project folder:

```bash
.venv/bin/python gui_fpga.py
```

The current FPGA build uses **HEX0 only** for the latest completed prediction.
CPU and accelerator results/timings remain separate in the GUI. The LCD logic,
LCD commands and second digit output have been removed from the active design.

## Demonstration

1. Power the DE2-115, connect USB-Blaster, and keep JP7 at its default 2.5 V.
2. Click **Program FPGA** after power-off or when loading the new build. This
   loads the already compiled configuration and then connects. If it is already
   loaded, click **Connect**. These buttons do not rebuild source code.
3. Click **Choose image…**. The left preview shows the original photograph;
   the right preview shows the exact 28x28 pixels that will reach the FPGA.
4. For a photograph, leave **Centre digit**, **Clean shadows / paper lines**
   and **Straighten slant** enabled initially. They activate automatically for
   larger images. Supplied 28x28 MNIST images are preserved by default.
5. If the photo contains other writing, grid lines or multiple digits, click
   **Crop photo…** (or the original preview). Drag a rectangle around one whole
   digit, leaving a small border, then click **Use selected area**. The large
   crop window retains source-image coordinates. **Reset crop** restores the
   whole photograph for automatic processing.
6. Inspect the processed digit. Adjust **Ink cleanup** if background noise
   remains or faint strokes disappear. Lower values keep more faint ink;
   higher values suppress more background. Use **Stroke** to try a thicker or
   thinner version if necessary. Background polarity can be chosen explicitly
   if **Auto background** guesses incorrectly.
7. Click **Upload to FPGA**. It transfers 784 pixels and checks the checksum.
   Uploading stores the image without starting inference.
8. Press a board key, or the equivalent GUI run button:

   | Key | Action |
   |---|---|
   | KEY0 | CPU software CNN |
   | KEY1 | CPU-controlled accelerator |
   | KEY2 | CPU followed by accelerator on the same uploaded image |

9. Read the predicted digits, clock counts and timings in the GUI. **HEX0**
   shows whichever path completed most recently. In both mode, the final HEX0
   result is the accelerator prediction. The other digit displays stay off.

Keep the GUI connected during physical-key use. Keys are synchronized and
20 ms debounced; holding a key produces one event. Busy presses are discarded.
Changing the local preview does not replace the FPGA image until Upload is
clicked. The GUI identifies the stored image separately from the local preview.

## Why a photo needs preparation

The model was trained on centred 28x28 MNIST digits. Resizing a whole notebook
page can shrink the intended stroke almost to nothing while retaining shadows,
headings and other writing. The photo pipeline now:

- Uses image orientation/transparency correctly and detects light/dark polarity.
- Fades pale colored ruling and subtracts smooth background shading.
- Selects a central connected ink region, with a warning when multiple
  substantial regions are present. Manual cropping overrides the source area.
- Preserves aspect ratio, fits the digit into a central 20x20 region and
  centres its intensity mass in the 28x28 image.
- Optionally corrects horizontal slant from the ink's image moments.

The full-resolution photograph is shown separately because the actual CNN
input necessarily has only 28x28 pixels. Its enlargement uses the actual pixel
values; enlarging the preview does not add information to the model.

On the nine photos currently in `handwritten_digits/`, the previous whole-page
resize produced one correct filename label out of nine. The final preparation
produced nine out of nine, confirmed on **both physical FPGA execution paths**.
These same nine photos were used while developing the preprocessing; this is
not an independent accuracy evaluation or a guarantee for new handwriting.
The trained weights and CNN arithmetic are unchanged. New photos should still
be checked for lighting, crop, single-digit content and matching model input.

## Timing, status and saved results

- **Compute ms** comes from the measured FPGA clocks at 50 MHz.
- Accelerated compute includes CPU pixel-copy/control overhead.
- **Core ms** excludes that overhead and measures the CNN circuit itself.
- **Compute speedup** divides CPU clocks by CPU-controlled accelerator clocks.
- Upload duration includes the host/JTAG transfer, about 2.6 seconds here.
  Compute intervals exclude upload and result transfer.

LEDG[3:0] shows the latest digit in binary; LEDG[4] indicates completion;
LEDG[5] indicates a received image; LEDG[6:7] are trap/bus-fault flags;
LEDG[8] indicates configuration loaded. HEX0 is blank before a completed result.
The unchanged pin references are documented in `docs/DE2_115.md`.

Each completed run updates `outputs/gui_results.json`. **Save result JSON…**
preserves a copy. Timestamped `outputs/gui_input_*.png` files retain the exact
uploaded image. Reports include source/crop, cleanup/slant settings, image
checksum/generation, trigger source, run IDs, predictions and timing scope.
Separate-mode measurements can be compared when they use the same stored image.
No class confidence or probability is invented from the raw model scores.

Close or disconnect the GUI before using another JTAG UART client or
`demo_riscv.py`. Reprogram after power-off or an interrupted transfer.

## Rebuilding and tests

```bash
python3 build_firmware.py
python3 build_de2_115.py
.venv/bin/python program_fpga.py --board de2-115
.venv/bin/python -m unittest discover -s tests -v
```

Firmware/FPGA rebuilds are necessary for hardware/C changes. Photo preprocessing
and GUI changes take effect when the GUI is restarted. Firmware protocol v3
retains the upload/run event format and existing CLI commands, without LCD
commands. Runtime dependencies remain Pillow, intel-jtag-uart and Tkinter.

The prior LCD version was archived in `backups/pre_no_lcd/`. Historical reports
remain under `reports/de2_115_gui/`; current evidence and before/after photo
comparisons are under `reports/no_lcd_photo/`. See
[NO_LCD_VALIDATION.md](NO_LCD_VALIDATION.md) for the current validation scope.
