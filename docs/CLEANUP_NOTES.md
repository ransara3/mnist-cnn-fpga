# Cleanup and validation notes

This is a cleaned, relocatable copy of your uploaded project, not a newly
optimized CNN architecture. Source input: MNIST_CNN_RISCV - Copy.zip.

## Preserved

- Original deployed SOF, byte-identical, SHA-256:
  `524de2c9d23db7865ca4220e03126633a82fe58a66e75d60a8a6db1fb7be92e3`.
- Active CPU/CNN RTL, PicoRV32 license, CPU firmware sources and memory images.
- Trained checkpoint/parameters, metrics, all ten golden-vector sets, custom image.
- Generated DE0-Nano JTAG HDL and every retained QIP file dependency.
- Original fitter/timing/pin reports and uploaded hardware comparison evidence.

## Removed

- Quartus db/ and incremental_db/, work/ and waveform caches, __pycache__.
- GUI workspace/settings caches, old backups, old preparation/install scripts.
- Obsolete accelerator-only/echo board tops and DE2-115 project/IP files.
- Native host executable and intermediate CPU object file.
- Redundant generated HTML/GUI-symbol reports and older unrelated benchmark files.
- Old requirements list is retained only as requirements-training-original.txt;
  runtime requirements now contain Pillow and intel-jtag-uart.

The selection removed 363 original archive files and retained
176 original files before adding the new runtime helpers/docs.
No virtual environment was included in the input ZIP; none is distributed here.

## Deliberate software/configuration changes

1. Added program_fpga.py: invokes the installed Quartus programmer, detects
   cable/device, checks the SOF hash and programs device 1 on the selected cable.
2. Extracted the existing binary-safe JTAGClient into jtag_client.py.
3. demo_riscv.py now imports that transport and uses shared Quartus path discovery
   with an optional --quartus-root. Image processing, protocol, modes and timing
   calculations are unchanged.
4. Added build_firmware.py for optional portable firmware/MIF rebuilds, and
   verify_package.py for original-file integrity checks.
5. Corrected SOURCE QSF LED assignment names. Your actual supplied .pin report
   showed auto-assigned pins rather than the on-board LED pins. The supplied SOF
   is kept unchanged, so physical LED display needs a corrected-source rebuild.
   See README section 7. No CPU firmware or RTL arithmetic was altered.

## Validation scope

- ZIP extraction paths and CRCs are checked.
- The SOF is byte-identical to the uploaded one; it was not regenerated here.
- Generated firmware byte-bank MIFs reconstruct the CPU HEX contents exactly.
- Source/QIP dependencies are checked for retained relative paths.
- The C CNN is checked against the supplied golden vectors on a host compiler.
- Host image-transfer/mode handling is tested with a mock binary UART link.
- Programming wrapper invocation/device selection is tested using fake CLI tools;
  no physical FPGA was connected or programmed while packaging.
- The original hardware evidence and reports remain separately identified.

A new Quartus compilation of the corrected-pin QSF has not been run here.
The ready-to-program path always uses your original validated SOF. After any
future firmware/source change, rebuild/validate and program the new output SOF
explicitly instead of confusing it with the original under bitstreams/.
