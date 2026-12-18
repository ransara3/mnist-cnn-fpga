> Historical DE0-Nano deployment guide. Commands run from the repository root. The current DE2-115 workflow is in [the main README](../README.md).

# MNIST CNN on DE0-Nano: ready-to-program project

This package contains your supplied working CPU + CNN accelerator bitstream,
image-transfer program, custom input image, test vectors and rebuild sources.
The FPGA program, trained parameters and CPU firmware are unchanged.

Normal use is: **unzip -> connect DE0-Nano -> program -> predict**.
You do not need to open Quartus, run training, use WSL or compile anything for
normal predictions. Quartus Programmer and its USB-Blaster driver must already
be installed on the laptop. Your working installation is Quartus Lite 16.1.

All commands below are for **Windows PowerShell**. Run them from this folder.
Keep only the DE0-Nano connected; close `nios2-terminal` before prediction.

## 1. One-time Python setup after unzipping

Open PowerShell in the extracted `MNIST_CNN_DE0_READY` folder. For example:

```powershell
cd "C:\Users\Subodha\Desktop\MNIST_CNN_DE0_READY"

py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Use your actual extracted location in the `cd` command. Python 3.12 is the
version used in your working project. The environment is deliberately not
included: virtual environments are machine/path-dependent. The runtime needs
only Pillow and intel-jtag-uart; PyTorch and NumPy are not required here.
Using `.venv\Scripts\python.exe` directly avoids activation-policy issues.

## 2. Plug in and program the DE0-Nano

Connect the DE0-Nano's USB-Blaster port to the laptop and allow Windows to detect
it. Run this single command:

```powershell
.\.venv\Scripts\python.exe .\program_fpga.py --board de0-nano
```

The script lists the JTAG chain, checks for one EP4CE22-compatible device,
verifies the supplied SOF checksum, and calls Quartus Programmer. Wait for:

```text
FPGA PROGRAMMED. Leave it powered and run a prediction command.
```

The script programs `bitstreams/de0_riscv_cnn.sof`. It is byte-for-byte identical
to the SOF in your uploaded project; it includes the CPU firmware, CNN hardware,
trained parameters and JTAG interface. This loads volatile FPGA configuration,
not persistent flash. Re-run programming after unplugging or powering off.
There is no need to reprogram between images while the board remains powered.

List hardware without programming:

```powershell
.\.venv\Scripts\python.exe .\program_fpga.py --board de0-nano --list
```

The default Quartus location is `C:\intelFPGA_lite\16.1\quartus`. If different:

```powershell
.\.venv\Scripts\python.exe .\program_fpga.py --board de0-nano --quartus-root "D:\intelFPGA_lite\16.1\quartus"
```

Pass the same `--quartus-root` to prediction commands if needed. Alternatively,
set it once for this PowerShell session:

```powershell
$env:QUARTUS_ROOTDIR = "D:\intelFPGA_lite\16.1\quartus"
```

The exact Quartus command used internally is equivalent to:

```powershell
& "C:\intelFPGA_lite\16.1\quartus\bin64\quartus_pgm.exe" -c 1 -m jtag -o "p;bitstreams/de0_riscv_cnn.sof@1"
```

The helper is preferred because it checks the device and file checksum first.
Connect one board at a time: the current prediction client uses its default
JTAG UART selection. This SOF is for DE0-Nano, not DE2-115 or DE0-Nano-SoC.

## 3. Predict supplied MNIST images and compare execution time

Run CPU software followed by CPU-controlled acceleration on the same image:

```powershell
.\.venv\Scripts\python.exe .\demo_riscv.py --image vectors\digit_7\image.png --mode compare
```

Try another digit:

```powershell
.\.venv\Scripts\python.exe .\demo_riscv.py --image vectors\digit_2\image.png --mode compare
```

Run each mode separately:

```powershell
.\.venv\Scripts\python.exe .\demo_riscv.py --image vectors\digit_7\image.png --mode cpu
.\.venv\Scripts\python.exe .\demo_riscv.py --image vectors\digit_7\image.png --mode accel
```

The folder name is the true label, not a guarantee of a correct classification.
The supplied label-3 sample is predicted as 5 by this trained model in both paths.

## 4. Predict your own image from inputs

Your uploaded `inputs/my_digit.png` is included. To test it:

```powershell
.\.venv\Scripts\python.exe .\demo_riscv.py --image inputs\my_digit.png --mode compare
```

For a **dark digit on a white background**, add `--invert`:

```powershell
.\.venv\Scripts\python.exe .\demo_riscv.py --image inputs\my_digit.png --invert --mode compare
```

For a **light digit on a dark background**, omit `--invert`. Choose one clear,
centred digit, crop away unrelated content and leave a small border. The script
converts to grayscale and resizes the entire image to 28 x 28; it does not find
or crop a digit automatically. A model misclassification can occur even when
both hardware/software predictions agree.

Add another file (replace the source path with your actual image):

```powershell
Copy-Item "C:\Users\Subodha\Pictures\digit.png" ".\inputs\digit.png"
.\.venv\Scripts\python.exe .\demo_riscv.py --image inputs\digit.png --invert --mode compare
```

Paths with spaces must be quoted:

```powershell
.\.venv\Scripts\python.exe .\demo_riscv.py --image "inputs\my digit.png" --mode compare
```

Inspect the EXACT 28 x 28 image that was transmitted:

```powershell
Invoke-Item .\outputs\last_input_riscv.png
```

Predictions and timing results are saved to `outputs/riscv_comparison.json`.
Each run replaces that file. Preserve an individual result if desired:

```powershell
Copy-Item .\outputs\riscv_comparison.json .\outputs\result_digit7.json
```

## 5. Minimal commands for later demonstrations

After the one-time setup, use only these commands from this directory:

```powershell
.\.venv\Scripts\python.exe .\program_fpga.py --board de0-nano
.\.venv\Scripts\python.exe .\demo_riscv.py --image vectors\digit_7\image.png --mode compare
.\.venv\Scripts\python.exe .\demo_riscv.py --image inputs\my_digit.png --invert --mode compare
```

Skip the programming command if the correct design is still powered and loaded.
Omit `--invert` for custom files that already have a light digit on a dark field.

## 6. Understanding the results

Both execution paths use the same PicoRV32 CPU and the same trained model.
CPU mode runs the complete fixed-point CNN as CPU instructions. Accelerated
mode includes CPU pixel copying, register control and waiting for the CNN core.

For your digit-7 hardware test:

| Path | Cycles | Compute time at 50 MHz |
|---|---:|---:|
| RISC-V software | 5,621,405 | 112.4281 ms |
| CPU-controlled acceleration | 155,061 | 3.10122 ms |
| CNN core alone | 126,760 | 2.5352 ms |

Compute speedup was 36.253x over this FPGA RISC-V CPU. This is not a claim of
speedup over the laptop's optimized PyTorch execution. The several-second
`full transaction` measurement includes the slow JTAG upload/response protocol;
it must not be presented as the 36.253x result. CPU cycles can vary by image.

The last hardware comparison actually included in your uploaded files used
`inputs/my_digit.png`, predicted 4 in both modes and recorded 36.165x compute
speedup. It is preserved in `reports/last_hardware_comparison.json`, with the
transmitted input in `reports/last_transmitted_image.png`. The digit-7 values
above come from your confirmed build conversation and the simulation evidence.

## 7. Important LED/source note

Inspection of your supplied `.pin` and fitter reports showed that the original
SOF's eight LED outputs were automatically placed on other FPGA pins. This was
caused by escaped braces in the source QSF assignment names. Your JTAG prediction
and timing test still worked, but physical on-board LED indications should not
be relied on with this supplied SOF.

The package corrects the SOURCE QSF to assign LEDs to A15, A13, B13, A11, D1, F3,
B1 and L3, using 3.3-V LVTTL; CLOCK_50 remains R8. The supplied SOF is deliberately
NOT replaced or claimed to contain that pin correction. To obtain working LED
indications, rebuild the corrected source and program the new output SOF as
explained in section 9. Normal laptop predictions do not require this rebuild.

After a corrected-source rebuild, LEDs 0..3 show the binary digit, LED4 is
complete, LED5 is image received, LED6 is CPU trap and LED7 is bus fault.

## 8. Directory contents and integrity

- `bitstreams/`: your original working SOF; no compilation needed for deployment.
- `program_fpga.py`: checked Quartus command-line programming.
- `demo_riscv.py`, `jtag_client.py`, `quartus_runtime.py`: image demo and transport.
- `inputs/`: custom images. `vectors/`: ten test images and golden layer values.
- `rtl/`, `firmware/`, `exports/`: active hardware, CPU software and model data.
- `ip_de0/`: DE0-Nano Qsys source and generated HDL, with relative-path QIP.
- `sim/`: unit/full-system testbenches and ModelSim scripts.
- `outputs/`: trained checkpoint/metrics and newly generated prediction results.
- `reports/`: your original build reports and recorded hardware/simulation evidence.
- `docs/CLEANUP_NOTES.md`: exact cleanup, changed files and validation scope.
- `PACKAGE_MANIFEST.json`: sizes and SHA-256 hashes for original packaged files.

Optional verification before changing source or replacing supplied images:

```powershell
.\.venv\Scripts\python.exe .\verify_package.py
```

New custom images and new runtime outputs do not make this check fail. Editing
an original packaged file does change its checksum. Programming checks the SOF
checksum specifically, so adding/changing custom images does not block programming.

## 9. Optional: rebuild the FPGA design

Skip this section for routine demonstrations. It needs the full Quartus Lite
16.1 installation with Cyclone IV device support. Generated DE0 JTAG HDL is
included, so Qsys regeneration is normally unnecessary.

From PowerShell at the project root:

```powershell
& "C:\intelFPGA_lite\16.1\quartus\bin64\quartus_sh.exe" --flow compile de0_riscv_cnn
```

Or open `de0_riscv_cnn.qpf` in Quartus and select Start Compilation. Check the
new fitter report, clock constraints and setup/hold timing before using the
rebuilt design. The old `reports/original_build/` files describe the original
supplied bitstream, not a future corrected-pin rebuild.

Program the NEWLY REBUILT file explicitly:

```powershell
& "C:\intelFPGA_lite\16.1\quartus\bin64\quartus_pgm.exe" -c 1 -m jtag -o "p;output_files/de0_riscv/de0_riscv_cnn.sof@1"
```

This assumes one connected DE0-Nano at cable 1, device 1. `program_fpga.py` always
loads the original file under `bitstreams/`; it does not silently switch to a
newly rebuilt SOF. Keep those two programming choices distinct.

If generated JTAG HDL ever needs regeneration, open `ip_de0/jtag_link.qsys` in
Qsys, target EP4CE22F17C6 and generate Verilog synthesis into `ip_de0/jtag_link`.
Its QIP must remain at `ip_de0/jtag_link/synthesis/jtag_link.qip`.

## 10. Optional: rebuild CPU firmware or run simulation

The supplied SOF already contains the firmware. These commands are for editing
or verification work only and need your existing WSL RISC-V toolchain.

Rebuild CPU application, HEX and all four byte-bank MIF files in one command:

```powershell
.\.venv\Scripts\python.exe .\build_firmware.py
```

Then recompile Quartus and program its NEW output SOF (section 9). Building CPU
firmware alone does not change a running FPGA or the original supplied SOF.
The builder also refreshes the score-array address used by the CPU testbench.

Compile and run the C reference test on the laptop through WSL:

```powershell
wsl --exec gcc -O2 -std=c11 firmware/cnn_sw.c firmware/verify_cnn_sw.c -o firmware/verify_cnn_sw_host
wsl --exec ./firmware/verify_cnn_sw_host
```

Expected: 10 images and 31,940 matching values. This host test is distinct from
running the CPU in FPGA hardware.

In the MODELsim Transcript, change to this extracted project folder, then:

```tcl
cd {C:/Users/Subodha/Desktop/MNIST_CNN_DE0_READY}
do sim/run_riscv_cnn.do
```

This boots PicoRV32 RTL and tests CPU software plus acceleration using a
behavioural UART interface. Allow several minutes. Change the `cd` path to match
your extraction. To simulate another image after compiling:

```tcl
quit -sim
vsim -voptargs=+acc -gIMAGE_DIGIT=2 work.tb_riscv_cnn_soc
run -all
```

Short RAM check using the installed Intel simulation library:

```tcl
do sim/check_cpu_ram_m9k.do
```

Optional model-training Python sources are retained for reference; their archived
original environment is `requirements-training-original.txt`. They are not
runtime dependencies. Retraining replaces model parameters and requires a new
export, C parameter header, validation, firmware build and FPGA compilation.
Do not retrain merely to run a new input image.

## 11. Troubleshooting

| Symptom | Action |
|---|---|
| Quartus not found | Pass `--quartus-root` or set `QUARTUS_ROOTDIR` as shown above. |
| No USB-Blaster/JTAG chain | Check board power, USB cable and USB-Blaster driver. Use `program_fpga.py --list`. |
| More than one cable | Disconnect other boards for prediction. Programming alone supports `--cable 1` / the listed cable name. |
| Python cannot import PIL/intel_jtag_uart | Install requirements using the SAME `.venv\Scripts\python.exe` used for prediction. |
| Timeout waiting for K/c/h | Program the supplied CPU/CNN SOF; close nios2-terminal; use one connected board. |
| Checksum/prediction packet error | Reprogram, then retry; do not run competing UART clients. |
| A previous transfer was interrupted | Reprogram the SOF to reset the firmware's receive state. |
| Custom digit gives the wrong class | Inspect outputs/last_input_riscv.png; check inversion, crop and centring. |
| CPU and accelerator disagree | Preserve the transmitted image and JSON output; do not claim a successful comparison. |
| LEDs do not show the result | See section 7; supplied SOF had auto-assigned LED pins. |
| ModelSim cannot find a file | Set its working directory to the extracted project root before running .do. |

Keep the original uploaded ZIP as an archive. This cleaned package is intended
for DE0-Nano demonstration and further source work, not as a DE2-115 bitstream.
