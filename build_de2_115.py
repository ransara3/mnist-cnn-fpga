"""Generate DE2-115 JTAG IP, compile the FPGA, and record the resulting SOF hash."""
import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from quartus_runtime import configure_quartus, executable

ROOT = Path(__file__).resolve().parent
PROJECT = "de2_115_riscv_cnn"
PART = "EP4CE115F29C7"
OUTPUT = ROOT / "output_files" / "de2_115_riscv"
BOARD_PINS = {
    "CLOCK_50": "Y2",
    **{f"LEDG[{i}]": p for i, p in enumerate(
        ["E21", "E22", "E25", "E24", "H21", "G20", "G22", "G21", "F17"])},
    **{f"HEX0[{i}]": p for i, p in enumerate(
        ["G18", "F22", "E17", "L26", "L25", "J22", "H22"])},
    **{f"KEY[{i}]": p for i, p in enumerate(["M23", "M21", "N21"])},

}


def check_board_pins(pin_report):
    rows = {}
    for line in pin_report.splitlines():
        fields = [f.strip() for f in line.split(":")]
        if len(fields) >= 4:
            rows[fields[0]] = fields[1:]
    for signal, pin in BOARD_PINS.items():
        row = rows.get(signal, [])
        voltage = "3.3-V LVTTL" if signal == "CLOCK_50" else "2.5 V"
        direction = "input" if signal == "CLOCK_50" or signal.startswith("KEY[") else "output"
        if len(row) < 3 or row[:3] != [pin, direction, voltage]:
            raise RuntimeError(f"Incorrect fitted pin/voltage for {signal}: {row}; expected {pin}, {direction}, {voltage}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quartus-root", type=Path)
    args = parser.parse_args()
    root, binary_dir, handle = configure_quartus(args.quartus_root)
    try:
        generator = root / "sopc_builder" / "bin" / ("qsys-generate.exe" if os.name == "nt" else "qsys-generate")
        if not generator.is_file():
            raise FileNotFoundError(f"Platform Designer generator not found: {generator}")
        receipt = OUTPUT / f"{PROJECT}.build.json"
        # A failed rebuild must not leave a previous artifact marked ready.
        receipt.unlink(missing_ok=True)
        commands = [
            [str(generator), "ip_de2_115/jtag_link.qsys", "--upgrade-ip-cores", f"--part={PART}"],
            [str(generator), "ip_de2_115/jtag_link.qsys", "--synthesis=VERILOG",
             f"--part={PART}", "--output-directory=ip_de2_115/jtag_link"],
            [str(executable(binary_dir, "quartus_sh")), "--flow", "compile", PROJECT],
        ]
        for command in commands:
            print("Running:", " ".join(command), flush=True)
            subprocess.run(command, cwd=ROOT, check=True)
        fit = (OUTPUT / f"{PROJECT}.fit.summary").read_text()
        if not re.search(r"Device\s*:\s*" + PART + r"\b", fit):
            raise RuntimeError("Fitter report does not describe the expected DE2-115 device")
        check_board_pins((OUTPUT / f"{PROJECT}.pin").read_text())
        timing = (OUTPUT / f"{PROJECT}.sta.summary").read_text()
        slacks = [float(s) for s in re.findall(r"Slack\s*:\s*(-?\d+(?:\.\d+)?)", timing)]
        if not slacks or min(slacks) < 0:
            raise RuntimeError("Timing did not pass; inspect the TimeQuest reports before programming")
        sof = OUTPUT / f"{PROJECT}.sof"
        record = dict(board="de2-115", device=PART, clock_hz=50000000,
                      sof=sof.relative_to(ROOT).as_posix(),
                      sha256=hashlib.sha256(sof.read_bytes()).hexdigest(),
                      minimum_reported_slack_ns=min(slacks),
                      board_pins_checked=True,
                      quartus_root=str(root), physical_board_tested=False)
        receipt.write_text(json.dumps(record, indent=2) + "\n")
        print(f"DE2-115 BUILD READY: {sof}\nBuild record: {receipt}")
        print("Physical board testing is still required.")
    finally:
        if handle is not None:
            handle.close()


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Build stopped: {error}")
