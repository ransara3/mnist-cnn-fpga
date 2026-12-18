"""Run CPU/accelerator predictions with the 50 MHz DE2-115 or DE0-Nano design."""
import argparse
import json
import os
import time
from pathlib import Path
from PIL import Image, ImageOps
from jtag_client import JTAGClient
from quartus_runtime import configure_quartus


def expect(client, value, timeout):
    actual = client.read_exact(len(value), timeout=timeout)
    if actual != value:
        raise RuntimeError(f"Expected {value!r}, received {actual!r}")


def transaction(client, pixels, mode, timeout):
    command, reply = (b"C", b"c") if mode == "cpu" else (b"H", b"h")
    client.write_all(command)
    expect(client, reply, timeout)
    begin = time.perf_counter()
    client.write_all(b"I")
    expect(client, b"R", timeout)
    for i in range(0, 784, 32):
        client.write_all(pixels[i:i+32])
        expect(client, b"A", timeout)
    packet = client.read_exact(8, timeout=timeout)
    transaction_ms = (time.perf_counter() - begin) * 1000
    if packet[0] != ord("D") or not 0 <= packet[1] <= 9:
        raise RuntimeError(f"Invalid prediction packet: {packet.hex(' ')}")
    if int.from_bytes(packet[6:8], "little") != sum(pixels) & 0xffff:
        raise RuntimeError("Input checksum mismatch")
    cycles = int.from_bytes(packet[2:6], "little")
    if cycles == 0:
        raise RuntimeError("Invalid zero cycle count")
    client.write_all(b"T")
    expect(client, b"T", timeout)
    core_cycles = int.from_bytes(client.read_exact(4, timeout=timeout), "little")
    if mode == "cpu" and core_cycles != 0:
        raise RuntimeError("Unexpected accelerator count in CPU mode")
    if mode == "accel" and not 0 < core_cycles < cycles:
        raise RuntimeError("Invalid core/CPU-controlled timing relationship")
    result = dict(mode=mode, prediction=packet[1], cycles=cycles,
                  compute_ms=cycles/50000.0, accelerator_core_cycles=core_cycles,
                  accelerator_core_ms=core_cycles/50000.0,
                  transaction_ms=transaction_ms)
    print(f"{mode}: prediction={packet[1]}, cycles={cycles}, "
          f"compute={result['compute_ms']:.4f} ms, "
          f"full transaction={transaction_ms:.2f} ms")
    if mode == "accel":
        print(f"  Accelerator core only: {core_cycles} clocks, "
              f"{result['accelerator_core_ms']:.4f} ms")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--mode", choices=["cpu", "accel", "compare"], default="compare")
    parser.add_argument("--invert", action="store_true")
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--quartus-root", type=Path, help="Optional Quartus installation folder")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    if not args.image.is_file():
        parser.error("Input image not found")
    with Image.open(args.image) as source:
        image = source.convert("L")
    if args.invert:
        image = ImageOps.invert(image)
    if image.size != (28, 28):
        image = image.resize((28, 28), Image.Resampling.LANCZOS)
    pixels = image.tobytes()
    outputs = Path(__file__).resolve().parent / "outputs"
    outputs.mkdir(exist_ok=True)
    image.save(outputs / "last_input_riscv.png")
    _, _, dll_handle = configure_quartus(args.quartus_root)
    import intel_jtag_uart
    link = intel_jtag_uart.intel_jtag_uart()
    try:
        deadline = time.monotonic() + 0.3
        while time.monotonic() < deadline:
            link.read()
            time.sleep(0.01)
        client = JTAGClient(link)
        client.write_all(b"P")
        expect(client, b"K", args.timeout)
        modes = ["cpu", "accel"] if args.mode == "compare" else [args.mode]
        results = [transaction(client, pixels, mode, args.timeout) for mode in modes]
        report = dict(image=str(args.image), clock_hz=50000000, results=results,
                      scope="CPU software versus CPU-controlled acceleration; "
                            "accelerated timing includes CPU pixel-copy/control overhead")
        if len(results) == 2:
            if results[0]["prediction"] != results[1]["prediction"]:
                raise RuntimeError("CPU and accelerator predictions disagree")
            speedup = results[0]["cycles"] / results[1]["cycles"]
            report["speedup"] = speedup
            print(f"CPU / CPU-controlled accelerated compute ratio: {speedup:.3f}x")
            print("Both input checksums and predictions match.")
        (outputs / "riscv_comparison.json").write_text(json.dumps(report, indent=2))
        print("Saved outputs/riscv_comparison.json")
    finally:
        link.close()
        if dll_handle is not None:
            dll_handle.close()


if __name__ == "__main__":
    main()
