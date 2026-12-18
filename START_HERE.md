# GUI demonstration

Run `.venv/bin/python gui_fpga.py` for image upload, board-button control,
CPU/accelerator results and timings. Photo cropping, cleanup, centring and slant correction are included. See [docs/GUI_GUIDE.md](docs/GUI_GUIDE.md).
KEY0 runs CPU, KEY1 runs acceleration, KEY2 runs both after uploading an image.
HEX0 shows the latest completed prediction; the other digit displays stay off.

The current sources include GUI firmware and photo preprocessing; LCD support is removed. Existing CLI commands
remain supported. Use `python3 build_firmware.py` before an FPGA rebuild if you
change firmware sources.

---

# Start here: DE2-115 demonstration

Target: Terasic DE2-115, EP4CE115F29C7. Run these commands from this folder on Linux.
Quartus Lite 24.1 with Cyclone IV support is installed on this laptop.

## Setup and build

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python build_de2_115.py
```

The builder creates a new DE2-115 SOF under `output_files/de2_115_riscv/`.
If a successful build already exists, skip rebuilding to run more images.

## Connect and run

Power the board with its normal supply, connect its USB-Blaster port and set
RUN/PROG to RUN. Use default JP7 = 2.5 V (pins 5–6); inspect jumpers with power off.
Keep one board connected and close other JTAG UART clients.

```bash
.venv/bin/python program_fpga.py --list
.venv/bin/python program_fpga.py --board de2-115
.venv/bin/python demo_riscv.py --image vectors/digit_7/image.png --mode compare
.venv/bin/python demo_riscv.py --image vectors/digit_2/image.png --mode compare
```

HEX0 shows the prediction; LEDG[8] indicates configuration loaded. Reprogram
after power-off, or to reset an interrupted upload. Programming uses volatile
configuration, not flash.

For your own cropped, centred light digit on a dark background:

```bash
.venv/bin/python demo_riscv.py --image inputs/my_digit.png --mode compare
```

Add `--invert` for a dark digit on white. Inspect the transmitted image in
`outputs/last_input_riscv.png` and results in `outputs/riscv_comparison.json`.

See [docs/DE2_115.md](docs/DE2_115.md) for paths, display flags, validation,
Windows use and improvement options. The old `bitstreams/de0_riscv_cnn.sof`
is for DE0-Nano only; it cannot be used on DE2-115.
