"""Locate the existing Quartus tools; no installation or FPGA action at import."""
import os
import shutil
from pathlib import Path


def find_quartus(explicit=None):
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    elif os.environ.get("QUARTUS_ROOTDIR"):
        candidates.append(Path(os.environ["QUARTUS_ROOTDIR"]))
    if not explicit:
        candidates.append(Path(r"C:\intelFPGA_lite\16.1\quartus"))
        found = shutil.which("quartus_pgm.exe") or shutil.which("quartus_pgm")
        if found:
            candidates.append(Path(found).resolve().parent.parent)
        for install in ("altera_lite", "intelFPGA_lite", "intelFPGA", "altera"):
            candidates.extend(sorted((Path.home() / install).glob("*/quartus"), reverse=True))
    for root in candidates:
        for binary_dir in (root / "bin64", root / "bin"):
            name = "quartus_pgm.exe" if os.name == "nt" else "quartus_pgm"
            if (binary_dir / name).is_file():
                return root.resolve(), binary_dir.resolve()
    raise FileNotFoundError(
        "Quartus Programmer was not found. Install Quartus Lite/Programmer with "
        "USB-Blaster drivers, or supply --quartus-root pointing to its quartus folder."
    )


def configure_quartus(explicit=None):
    root, binary_dir = find_quartus(explicit)
    os.environ["QUARTUS_ROOTDIR"] = str(root)
    os.environ["PATH"] = str(binary_dir) + os.pathsep + os.environ.get("PATH", "")
    handle = os.add_dll_directory(str(binary_dir)) if os.name == "nt" else None
    return root, binary_dir, handle


def executable(binary_dir, name):
    path = binary_dir / (name + (".exe" if os.name == "nt" else ""))
    if not path.is_file():
        raise FileNotFoundError(f"Required Quartus tool not found: {path}")
    return path
