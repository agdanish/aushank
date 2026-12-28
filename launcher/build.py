#!/usr/bin/env python3
"""Builds the start programs into programs/, always the same bytes for the same Go. Needs Go 1.21 or newer and nothing from the internet.

  python launcher/build.py            builds, and writes programs/SHA256SUMS
  python launcher/build.py --check    builds elsewhere and compares
"""
import hashlib
import os
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "programs"
PLAN = {"Aushank-Windows.exe": ("windows", "amd64"), "Aushank-Windows-ARM.exe": ("windows", "arm64"), "Aushank-Linux": ("linux", "amd64"), "Aushank-Linux-ARM": ("linux", "arm64"), "mac-amd64": ("darwin", "amd64"), "mac-arm64": ("darwin", "arm64")}


def one(folder: Path, name: str) -> None:
    system, chip = PLAN[name]
    env = {**os.environ, "GOOS": system, "GOARCH": chip, "CGO_ENABLED": "0", "GOTOOLCHAIN": "local", "GOFLAGS": "", "GOAMD64": "v1", "GOARM64": "v8.0"}
    subprocess.run(["go", "build", "-trimpath", "-buildvcs=false", "-ldflags", "-s -w -buildid=", "-o", str(folder / name), "."], cwd=HERE, env=env, check=True)


def both(intel: bytes, arm: bytes) -> bytes:
    """One file for every Mac: Apple's universal form, a header with the two programs behind it. The signature that Go gives the arm64 part stays as it is."""
    parts, at, head, body = [(0x01000007, 3, intel), (0x0100000C, 0, arm)], 1 << 14, struct.pack(">II", 0xCAFEBABE, 2), b""
    for cpu, sub, data in parts:
        head += struct.pack(">IIIII", cpu, sub, at + len(body), len(data), 14)
        body += data + b"\0" * (-len(data) % (1 << 14))
    return head.ljust(at, b"\0") + body


def build(folder: Path) -> dict[str, str]:
    folder.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda n: one(folder, n), PLAN))
    mac = [folder / n for n in ("mac-amd64", "mac-arm64")]
    (folder / "Aushank-macOS").write_bytes(both(*(f.read_bytes() for f in mac)))
    for f in mac:
        f.unlink()
    names = sorted([*(n for n in PLAN if not n.startswith("mac-")), "Aushank-macOS"])
    for n in names:
        (folder / n).chmod(0o755)
    return {n: hashlib.sha256((folder / n).read_bytes()).hexdigest() for n in names}


if __name__ == "__main__":
    if "--check" in sys.argv:
        with tempfile.TemporaryDirectory() as d:
            made = build(Path(d))
        held = {n: hashlib.sha256((OUT / n).read_bytes()).hexdigest() for n in made}
        sys.exit(0 if made == held else "OTHER BYTES: " + ", ".join(n for n in made if made[n] != held[n]) + ". Another version of Go gives other bytes; ours is in launcher/README.md")
    sums = build(OUT)
    (OUT / "SHA256SUMS").write_text("".join(f"{h}  {n}\n" for n, h in sums.items()), encoding="utf-8", newline="\n")
    for n in sums:
        print(f"{(OUT / n).stat().st_size:>10,}  {n}")
