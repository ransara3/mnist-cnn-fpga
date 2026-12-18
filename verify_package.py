"""Check original packaged files. New custom images/output files are allowed."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    manifest = json.loads((ROOT / "PACKAGE_MANIFEST.json").read_text())
    failures = []
    for name, record in manifest["files"].items():
        path = ROOT / name
        if not path.is_file():
            failures.append("Missing: " + name)
        elif hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
            failures.append("Modified: " + name)
    if failures:
        raise SystemExit("\n".join(failures))
    print(f"PACKAGE VERIFIED: {len(manifest['files'])} original files match their checksums.")
    print("Additional custom images and generated output files are not considered errors.")


if __name__ == "__main__":
    main()
