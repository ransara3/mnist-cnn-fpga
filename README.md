# MNIST CNN on FPGA with RISC-V Acceleration

Handwritten digit recognition on a Terasic **DE2-115**, combining a PicoRV32 RISC-V processor, a custom fixed-point CNN accelerator, and a Python desktop interface. Run the same trained network in CPU software and FPGA hardware, compare predictions and compute cycles, and display the result on the board.

**Project author:** [ransara3](https://github.com/ransara3)

The current target is **DE2-115 (Cyclone IV E EP4CE115F29C7)** at **50 MHz**. The original DE0-Nano project and its archived bitstream are also included; each board requires its own FPGA configuration.

## Features

- CPU software, CPU-controlled CNN acceleration, and comparison modes.
- Single-digit photo input with preview, manual cropping, background cleanup, centring, and slant correction.
- Multi-digit recognition for a horizontal line of up to 20 separated handwritten digits, preserving leading zeros.
- Desktop controls and physical board buttons for running inference.
- Prediction on HEX0, status LEDs, and a GUI dashboard for cycle counts and compute time.
- Shared model parameters across Python reference code, C firmware, and Verilog hardware.
- Golden test vectors, Python tests, RTL testbenches, and saved build/hardware evidence.

## System architecture

```mermaid
flowchart LR
    A[Photo or MNIST image] --> B[Python preprocessing]
    B --> C[28 × 28 grayscale pixels]
    C -->|USB-Blaster / JTAG UART| D[PicoRV32 firmware]
    D --> E[C software CNN]
    D --> F[Verilog CNN accelerator]
    E --> G[Prediction and cycle counts]
    F --> G
    G --> H[Python GUI / CLI]
    G --> I[HEX0 and status LEDs]
```

The CPU performs the full fixed-point network in software mode. In accelerated mode, it transfers pixels to the accelerator, starts inference, and collects the result. Both paths use the same quantized model.

### CNN model

| Stage | Output shape |
|---|---|
| Grayscale input | 1 × 28 × 28 |
| 5 × 5 convolution, 3 channels | 3 × 24 × 24 |
| 2 × 2 max pooling + ReLU | 3 × 12 × 12 |
| 5 × 5 convolution, 3 channels | 3 × 8 × 8 |
| 2 × 2 max pooling + ReLU | 3 × 4 × 4 |
| Flatten + fully connected | 10 class scores |

The network has **796 trainable parameters**. The fixed-point reference checks 40-bit accumulator bounds; convolution results use an arithmetic shift by eight and saturation to signed 16-bit values. Classification selects the largest of ten raw scores.

## Requirements

- Terasic DE2-115, its power supply, and USB-Blaster connection.
- Python 3.12 is the recorded runtime baseline, with Tkinter for the GUIs.
- Runtime packages in [requirements.txt](requirements.txt): Pillow and intel-jtag-uart.
- Intel Quartus Lite with Cyclone IV E support, Platform Designer/Qsys, and USB-Blaster drivers. The recorded DE2-115 build used Quartus Lite 24.1.
- Optional development tools: a compatible RISC-V bare-metal GCC toolchain, a host C compiler, and ModelSim/Questa for RTL simulation.

Training dependencies are separate in [requirements-training-original.txt](requirements-training-original.txt). PyTorch and NumPy are unnecessary for normal FPGA inference.

## Quick start: DE2-115

Run commands from the repository root. The examples below use Linux.

### 1. Set up Python

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

On Windows, create the environment with `py -3.12 -m venv .venv` and use `.venv\Scripts\python.exe` wherever the examples use `.venv/bin/python`. Install Tkinter through your Python or operating-system distribution if it is unavailable.

### 2. Build the FPGA configuration

```bash
.venv/bin/python build_de2_115.py
```

A fresh clone requires this build: DE2-115 compilation outputs are excluded from Git. The checked-in firmware HEX/MIF images and exported model parameters are available for building without retraining or rebuilding firmware.

The builder generates the JTAG IP, compiles the design, checks fitted pins and reported timing, and creates:

```text
output_files/de2_115_riscv/de2_115_riscv_cnn.sof
output_files/de2_115_riscv/de2_115_riscv_cnn.build.json
```

If Quartus is not found automatically, pass its installation directory:

```bash
.venv/bin/python build_de2_115.py --quartus-root /path/to/quartus
```

Programming and CLI inference also accept `--quartus-root`. Alternatively, set `QUARTUS_ROOTDIR` for your shell.

### 3. Connect and program

Power the board, connect USB-Blaster, set RUN/PROG to **RUN**, and use the default **JP7 = 2.5 V (pins 5–6)** setting. Inspect jumpers with board power off. Keep one board connected and close other JTAG UART clients.

```bash
.venv/bin/python program_fpga.py --list
.venv/bin/python program_fpga.py --board de2-115
```

The helper checks the detected device and bitstream checksum against the build record. Configuration is volatile: program again after power-off. See the [DE2-115 guide](docs/DE2_115.md) for driver, pin, and toolchain details.

### 4. Recognize a digit

```bash
.venv/bin/python gui_fpga.py
```

Choose an image, inspect or crop the photo, check the processed 28 × 28 preview, and click **Upload to FPGA**. Run CPU, accelerator, or both from the GUI or board:

| Board control | Action |
|---|---|
| KEY0 | CPU software inference |
| KEY1 | CPU-controlled accelerator inference |
| KEY2 | CPU followed by accelerator |
| HEX0 | Latest completed prediction |
| LEDG[3:0] | Prediction in binary |
| LEDG[4] / LEDG[5] | Result complete / image received |
| LEDG[6] / LEDG[7] | CPU trap / bus fault |
| LEDG[8] | Configuration loaded |

The GUI reports each path separately. The current design uses HEX0; LCD support has been removed. Full photo preparation and controls are in the [GUI guide](docs/GUI_GUIDE.md).

### 5. Recognize a multi-digit number

After programming, close the single-digit GUI and run:

```bash
.venv/bin/python gui_number.py
```

Choose a tightly cropped photo of one horizontal line of separated digits. Check that each blue box contains one complete digit, then click **Recognize on FPGA**. The host segments the image and sends each digit to the existing FPGA CNN sequentially; leading zeros are retained.

This interface supports up to 20 separated digits. Touching or cursive digits, multiple lines, signs, decimal points, and words are outside its current scope. HEX0 displays the last classified digit. Reports and transmitted images are saved under `outputs/number_<timestamp>/`. Avoid board-key presses during a sequence.

### CLI alternative

Close the GUIs before opening another JTAG UART client.

```bash
.venv/bin/python demo_riscv.py --image vectors/digit_7/image.png --mode compare
.venv/bin/python demo_riscv.py --image vectors/digit_2/image.png --mode cpu
.venv/bin/python demo_riscv.py --image inputs/my_digit.png --invert --mode accel
```

Use `--invert` for a dark digit on a light background. The CLI resizes the whole image; crop and centre custom images beforehand. Inspect `outputs/last_input_riscv.png` and `outputs/riscv_comparison.json` after a run.

## Recorded results

These are saved project measurements, not checks rerun whenever the repository is cloned.

| Measurement | Recorded result | Evidence |
|---|---|---|
| Floating-point MNIST test accuracy | 95.35% | [Training metrics](outputs/metrics.json) |
| Fixed-point MNIST test accuracy | 95.41% on 10,000 images | [Fixed-point metrics](outputs/fixed_metrics.json) |
| Float/fixed prediction agreement | 99.78% | [Fixed-point metrics](outputs/fixed_metrics.json) |
| DE2-115 logic elements | 4,061 / 114,480 | [Current build validation](docs/NO_LCD_VALIDATION.md) |
| DE2-115 memory bits | 323,152 / 3,981,312 | [Current build validation](docs/NO_LCD_VALIDATION.md) |
| Prepared handwriting photos | 9 / 9 correct in both hardware paths | [Physical-board results](reports/no_lcd_photo/hardware_photos.json) |

The nine handwriting photos were used while developing preprocessing, so that result is not an independent accuracy evaluation. The supplied MNIST label-3 vector is classified as 5 by the model even when CPU and accelerator implementations agree.

An [archived DE0-Nano hardware comparison](reports/last_hardware_comparison.json) records CPU inference at **112.156 ms**, CPU-controlled acceleration at **3.101 ms**, and the accelerator core at **2.535 ms**, giving **36.165× compute speedup** over the FPGA RISC-V CPU for that input. This excludes host preprocessing and JTAG transfer and is not end-to-end speedup or a comparison with optimized laptop inference.

## Verification and development

Run the existing host tests without an FPGA:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

The crop-dialog test requires a graphical display. Run the portable C reference check from the project root:

```bash
gcc -O2 -std=c11 firmware/cnn_sw.c firmware/verify_cnn_sw.c -o /tmp/verify_cnn_sw
/tmp/verify_cnn_sw
```

The C check compares **31,940 values across ten images**. RTL testbenches and ModelSim scripts are in [sim/](sim/), including full CPU/SoC and GUI-protocol checks. For example, from the ModelSim transcript with the repository as its working directory:

```tcl
do sim/run_riscv_cnn.do
```

After editing CPU firmware, rebuild it before compiling the FPGA:

```bash
.venv/bin/python build_firmware.py
.venv/bin/python build_de2_115.py
```

The firmware builder needs a compatible `riscv64-unknown-elf-` toolchain (or `--toolchain-prefix`). On Windows it invokes the toolchain through WSL. Reprogram the resulting SOF to apply changes. Retraining additionally requires coordinated parameter export, C header updates, reference checks, and an FPGA rebuild; those steps are not fully automated.

`PACKAGE_MANIFEST.json` and `verify_package.py` preserve the original DE0-Nano package baseline. Intentional changes since that snapshot will produce checksum differences; this manifest does not certify the current DE2-115 source tree.

## Repository layout

| Path | Contents |
|---|---|
| [rtl/](rtl/) | CNN datapath, PicoRV32 SoC, board wrappers, and button debounce |
| [firmware/](firmware/) | CPU C/assembly, linker script, parameters, and FPGA memory initialization |
| [exports/](exports/) | Exported fixed-point model parameters |
| [sim/](sim/) | RTL testbenches and simulator scripts |
| [tests/](tests/) | Host protocol, image preparation, board selection, and GUI tests |
| [vectors/](vectors/) | Ten supplied digit images and golden layer values |
| [handwritten_digits/](handwritten_digits/) | Handwriting examples used during preprocessing development |
| [ip_de2_115/](ip_de2_115/) / [ip_de0/](ip_de0/) | Board-specific JTAG IP |
| [bitstreams/](bitstreams/) | Archived DE0-Nano SOF |
| [outputs/](outputs/) | Trained checkpoint and saved training metrics; runtime outputs are ignored |
| [reports/](reports/) | Recorded build, simulation, and hardware evidence |
| [docs/](docs/) | Board setup, GUI instructions, and validation details |
| `model.py`, `train.py`, `export_params.py`, `fixed_model.py`, `verify_fixed.py` | Training, export, and fixed-point reference tools |

Local virtual environments, Quartus build caches, backups, and temporary results are excluded from version control. Existing reports for older configurations are retained as historical evidence.

## DE0-Nano reference

The original DE0-Nano target is **EP4CE22F17C6**. Its supplied SOF can be programmed with `program_fpga.py --board de0-nano`; it must not be loaded onto a DE2-115. See the [legacy DE0-Nano guide](docs/DE0_NANO_LEGACY.md) for its Windows workflow and the archived bitstream's LED pin-assignment limitation.

## Troubleshooting

| Symptom | Check |
|---|---|
| Quartus tools not found | Set `QUARTUS_ROOTDIR` or pass `--quartus-root`. |
| No JTAG device | Check power, USB cable, USB-Blaster drivers, and Linux USB permissions; run `program_fpga.py --list`. |
| Missing DE2-115 SOF or build record | Run `build_de2_115.py` successfully first. |
| Timeout or interrupted transfer | Close competing JTAG clients, reprogram, and retry. |
| Incorrect custom-digit result | Inspect the 28 × 28 preview; adjust crop, polarity, cleanup, and centring. |
| Multi-digit segmentation is wrong | Use separated digits and a tighter crop; inspect every proposed box. |
| CPU and accelerator disagree | Preserve the transmitted image and result JSON for investigation. |

## Author and acknowledgments

Project maintained by **[ransara3](https://github.com/ransara3)**.

The PicoRV32 processor is third-party code by Claire Xenia Wolf; its copyright and permission notice remain in [rtl/cpu/picorv32.v](rtl/cpu/picorv32.v). Intel-generated IP retains its original notices. Third-party components remain subject to their respective terms.
