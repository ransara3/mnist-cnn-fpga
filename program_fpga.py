"""Program a checked board-specific SOF. The default target is DE2-115."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from quartus_runtime import configure_quartus, executable

ROOT = Path(__file__).resolve().parent


def checked_bitstream(board):
    if board == "de0-nano":
        sof = ROOT / "bitstreams" / "de0_riscv_cnn.sof"
        manifest = json.loads((ROOT / "PACKAGE_MANIFEST.json").read_text())
        expected = manifest["files"]["bitstreams/de0_riscv_cnn.sof"]["sha256"]
    else:
        sof = ROOT / "output_files/de2_115_riscv/de2_115_riscv_cnn.sof"
        receipt = sof.with_suffix(".build.json")
        if not sof.is_file() or not receipt.is_file():
            raise RuntimeError("Build the DE2-115 design first: python build_de2_115.py")
        record = json.loads(receipt.read_text())
        if (record.get("board") != "de2-115" or record.get("device") != "EP4CE115F29C7"
                or record.get("sof") != sof.relative_to(ROOT).as_posix()
                or record.get("board_pins_checked") is not True):
            raise RuntimeError("DE2-115 build record has an unexpected board, device or SOF path")
        expected = record["sha256"]
    if hashlib.sha256(sof.read_bytes()).hexdigest() != expected:
        raise RuntimeError("SOF checksum differs from its build record/package manifest")
    return sof


def parse_chains(text):
    chains = []
    current = None
    for line in text.splitlines():
        header = re.match(r"^\s*(\d+)\)\s+(.+?)\s*$", line)
        if header:
            current = dict(index=header.group(1), name=header.group(2), devices=[])
            chains.append(current)
        else:
            device = re.match(r"^\s+([0-9a-fA-F]{8})\s+(.+?)\s*$", line)
            if current is not None and device:
                current["devices"].append((device.group(1), device.group(2)))
    return chains


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--board", choices=["de2-115", "de0-nano"], default="de2-115")
    parser.add_argument("--list", action="store_true", help="List hardware without programming")
    parser.add_argument("--cable", help="Cable index or exact cable name if several are connected")
    parser.add_argument("--quartus-root", type=Path)
    args = parser.parse_args()
    _, binary_dir, dll_handle = configure_quartus(args.quartus_root)
    try:
        detection = subprocess.run([str(executable(binary_dir, "jtagconfig"))],
            capture_output=True, text=True, timeout=60)
        output = detection.stdout + detection.stderr
        print(output, end="" if output.endswith("\n") else "\n", flush=True)
        if detection.returncode:
            raise RuntimeError("JTAG detection failed. Check board power, USB cable and USB-Blaster driver.")
        chains = parse_chains(output)
        if not chains:
            raise RuntimeError("No JTAG cable was found.")
        if args.list:
            return
        if args.cable:
            selected = [c for c in chains if args.cable in (c["index"], c["name"])]
        else:
            selected = chains if len(chains) == 1 else []
        if len(selected) != 1:
            raise RuntimeError("Connect one board, or select a listed cable with --cable.")
        chain = selected[0]
        device = "EP4CE115" if args.board == "de2-115" else "EP4CE22"
        # Quartus 24.1 truncates the shared EP4CE115 ID's display name to
        # "10CL120(Y|Z)/EP3C120/..". Check IDCODE, not that ambiguous label.
        # Intel Cyclone IV handbook, chapter 10, table 10-1.
        expected_id = "020F70DD" if args.board == "de2-115" else "020F30DD"
        if (len(chain["devices"]) != 1
                or chain["devices"][0][0].upper() != expected_id):
            raise RuntimeError(f"Expected one {device} device for {args.board}; refusing to program this chain.")
        sof = checked_bitstream(args.board)
        if any(c in str(sof) for c in ";@"):
            raise RuntimeError("Move the project to a path without ';' or '@'.")
        command = [str(executable(binary_dir, "quartus_pgm")), "-c", chain["index"],
                   "-m", "jtag", "-o", f"p;{sof.as_posix()}@1"]
        print(f"Programming {args.board}: {sof}", flush=True)
        subprocess.run(command, cwd=ROOT, check=True)
        print("FPGA PROGRAMMED. Leave it powered and run a prediction command.")
    finally:
        if dll_handle is not None:
            dll_handle.close()


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError, KeyError) as error:
        raise SystemExit(f"Programming stopped: {error}")
