"""Optional: rebuild CPU firmware and refresh HEX, byte-bank MIFs and test symbols."""
from pathlib import Path
import argparse
import os
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
PREFIX = ["wsl", "--exec"] if os.name == "nt" else []
TOOL_PREFIX = "riscv64-unknown-elf-"


def run(args, capture=False):
    if args[0].startswith("riscv64-unknown-elf-"):
        args = [TOOL_PREFIX + args[0].removeprefix("riscv64-unknown-elf-"), *args[1:]]
    print("Running:", " ".join(PREFIX + args), flush=True)
    if capture:
        return subprocess.check_output(PREFIX + args, cwd=ROOT, text=True)
    subprocess.run(PREFIX + args, cwd=ROOT, check=True)


def main():
    global TOOL_PREFIX
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain-prefix", help="Path/prefix ending in riscv64-unknown-elf- or compatible")
    args = parser.parse_args()
    if args.toolchain_prefix:
        TOOL_PREFIX = args.toolchain_prefix
    elif os.name != "nt" and not shutil.which(TOOL_PREFIX + "gcc"):
        for candidate in sorted(Path.home().glob("*/gnu/riscv/lin/bin/riscv64-unknown-elf-gcc"), reverse=True):
            TOOL_PREFIX = str(candidate).removesuffix("gcc")
            break
    run(["riscv64-unknown-elf-gcc", "-march=rv32im", "-mabi=ilp32", "-Os",
         "-ffreestanding", "-fno-builtin", "-fno-common", "-fno-stack-protector",
         "-fno-pic", "-fno-pie", "-msmall-data-limit=0", "-mno-relax",
         "-ffunction-sections", "-fdata-sections", "-Wall", "-Wextra", "-Werror",
         "-nostdlib", "-nostartfiles", "-Wl,-T,firmware/linker_cpu.ld",
         "-Wl,-Map,firmware/cnn_cpu.map", "-Wl,--gc-sections", "-Wl,--build-id=none",
         "firmware/start_cpu.S", "firmware/main_cpu.c", "firmware/cnn_sw.c",
         "-lgcc", "-o", "firmware/cnn_cpu.elf"])
    run(["riscv64-unknown-elf-size", "firmware/cnn_cpu.elf"])
    run(["riscv64-unknown-elf-objcopy", "-O", "binary",
         "firmware/cnn_cpu.elf", "firmware/cnn_cpu.bin"])
    data = (ROOT / "firmware/cnn_cpu.bin").read_bytes()
    if len(data) > 32768:
        raise RuntimeError("CPU binary exceeds 32 KiB RAM")
    padded = data.ljust(32768, b"\x00")
    words = [int.from_bytes(padded[i:i+4], "little") for i in range(0, 32768, 4)]
    (ROOT / "firmware/cnn_cpu.hex").write_text("".join(f"{w:08x}\n" for w in words))
    for lane in range(4):
        text = "WIDTH=8;\nDEPTH=8192;\nADDRESS_RADIX=HEX;\nDATA_RADIX=HEX;\nCONTENT BEGIN\n"
        text += "".join(f"{i:04X} : {(w >> (8*lane)) & 255:02X};\n" for i, w in enumerate(words))
        (ROOT / f"firmware/cnn_cpu_byte{lane}.mif").write_text(text + "END;\n")
    symbols = run(["riscv64-unknown-elf-nm", "-n", "firmware/cnn_cpu.elf"], capture=True)
    addresses = [int(line.split()[0], 16) for line in symbols.splitlines()
                 if len(line.split()) == 3 and line.split()[2] == "scores"]
    if len(addresses) != 1:
        raise RuntimeError("Could not locate the CPU scores array")
    (ROOT / "firmware/cpu_scores_address.mem").write_text(f"{addresses[0]:08x}\n")
    print("Firmware, RAM initialization and simulation symbol files updated.")
    print("For DE2-115 run build_de2_115.py, then program_fpga.py --board de2-115.")
    print("For DE0-Nano recompile de0_riscv_cnn and explicitly program its new output SOF.")
    print("The supplied bitstreams/de0_riscv_cnn.sof was NOT changed.")


if __name__ == "__main__":
    main()
