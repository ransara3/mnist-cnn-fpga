# Single-display build and photo preprocessing validation

## Hardware changes

The active firmware, SoC registers, board wrapper, pin assignments, host
protocol and GUI no longer contain LCD support. The LCD driver was removed
from `rtl/`. The second digit output was removed; **HEX0 shows the latest
completed prediction**. CPU/accelerator results and timings remain separate in
the GUI. KEY0/KEY1/KEY2 retain CPU/accelerator/both behavior.

The former LCD build is archived in `backups/pre_no_lcd/`. Historical LCD
reports are retained separately and do not describe the current configuration.

Quartus Lite 24.1 compilation succeeded for EP4CE115F29C7:

- All **20 active pins and their voltages** match the expected board mapping.
- 4,061 / 114,480 logic elements; 323,152 / 3,981,312 memory bits.
- Worst reported CLOCK_50 setup slack +6.279 ns; all reported timing slacks
  positive, with a minimum of +0.088 ns.
- Quartus Programmer successfully loaded the new SOF onto the physical board.
- The user confirmed that only HEX0 displays the prediction and other digit
  displays stay off.

## Photo changes and results

The original notebook photographs included colored grid lines, headings,
shadows and sometimes other digits. The former whole-image resize produced
very weak digit inputs. The new pipeline adds a full-resolution photo preview,
source-coordinate cropping, background cleanup, connected-region selection,
aspect-preserving scaling, intensity-mass centring and optional slant correction.

The nine current files `handwritten_digits/1.jpeg` through `9.jpeg` were checked:

| Pipeline | Matching filename labels |
|---|---:|
| Previous whole-photo resize | 1 / 9 |
| Cleanup and centring | 8 / 9 |
| Final cleanup, centring and slant correction | 9 / 9 |

The final nine prepared images were uploaded to the **physical DE2-115**.
Both CPU and accelerator returned the expected label on every image, including
the previously misclassified slanted 8. Model weights and CNN arithmetic were
not changed. These photos were inspected while developing preprocessing, so
this is **not an independent test-set accuracy result** or a claim that new
handwriting will always be classified correctly.

## Software and simulation checks

- 20 automated tests passed, including CRC/fragmented UART traffic, board/pin
  selection, manual cropping, blank-photo handling, background cleanup, slant
  correction and preservation of all ten supplied 28x28 MNIST inputs.
- The actual Tk crop dialog was exercised on this Linux display: it opens
  before acquiring focus, maps reversed rectangle drags to source coordinates
  and updates the processed input when Apply is clicked.
- Debounce RTL checks pass for all three keys, including short bounces,
  held-key behavior and release events.
- Full CPU/SoC simulation passes protocol v3, no-image rejection,
  upload-without-inference, button-triggered execution, CPU/accelerator result
  packets, input checksum, event CRC, all ten CPU scores and busy-key discard.
- The actual GUI was connected to the physical board, uploaded a user photo,
  ran both modes and displayed the returned results.

Current evidence is in `reports/no_lcd_photo/`: build/programming/timing/pin
reports, tests, simulation log, before/after prepared images, reference-model
comparison and final physical FPGA results. Files suffixed `before_deskew`
record the intermediate preprocessing version; `hardware_photos.json` and
`photo_preprocessing_comparison.json` describe the final pipeline. The build
record identifies the exact tested SOF by SHA-256.

The larger preview retains photo detail, while the FPGA preview intentionally
shows only the 28x28 pixels used for inference. Crop and inspect unfamiliar
images; photos with multiple digits or backgrounds unlike these samples may
still require manual adjustments or further model training.
