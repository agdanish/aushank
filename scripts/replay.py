#!/usr/bin/env python3
"""Every published table that needs no reply of Patram to us, made again from recordings in this repository. No GPU, no pictures, no network.

  python scripts/replay.py            makes each one in a temporary place and compares it with the file in results/, number by number. TIMES
  python scripts/replay.py fresh      one of them: codes, bills, fresh, confirm, tuning

  codes    results/public_readings.json   what the real Patram answered to other teams      scripts/real_readings.py
  bills    results/ocr_on_bills.json      plain OCR on the 64 real tuning bills             scripts/ocr_on_bills.py
  fresh    results/compare_fresh.json     every rule on 400 invented pages, plain OCR       scripts/compare.py
  confirm  results/compare_confirm.json   the same on 300 pages of another seed              scripts/compare.py
  tuning   results/compare.json           the same on 260 invented and the 64 real pages    scripts/compare.py

The recordings of the OCR are in data/ocr_readings. To read the pages anew instead, see results/README.md. The tables with Patram come from evaluate.py.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEPT = ROOT / "data/ocr_readings"
TIMES = {"ocr_seconds_per_page_median"}                          # how long the OCR took, not what it found


def numbers(x):
    return {k: numbers(v) for k, v in x.items() if k not in TIMES} if isinstance(x, dict) else [numbers(v) for v in x] if isinstance(x, list) else x


def differ(a, b, where: str = "") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(set(a) | set(b)) for x in differ(a.get(k), b.get(k), f"{where}/{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for k, (p, q) in enumerate(zip(a, b)) for x in differ(p, q, f"{where}/{k}")]
    if isinstance(a, float) and isinstance(b, (int, float)) and abs(a - b) <= 1e-9:
        return []
    return [] if a == b else [f"{where}: published {str(a)[:60]}, now {str(b)[:60]}"]


def run(*args: str) -> None:
    r = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        sys.exit(f"{' '.join(args)} stopped:\n{(r.stdout + r.stderr)[-1500:]}")


def codes(tmp: Path) -> Path:
    run("scripts/real_readings.py", "--out", str(tmp / "codes.json"))
    return tmp / "codes.json"


def bills(tmp: Path) -> Path:
    """The script writes into results/, so the published file is put back afterwards."""
    f = ROOT / "results/ocr_on_bills.json"
    shutil.copy2(f, tmp / "published.json")
    try:
        run("scripts/ocr_on_bills.py")
        shutil.copy2(f, tmp / "bills.json")
    finally:
        shutil.copy2(tmp / "published.json", f)
    return tmp / "bills.json"


def compare(tmp: Path, sets: str, readings: str, manifests: dict[str, bytes]) -> Path:
    """scripts/compare.py on a folder with the labels only. What OCR read is put where the script keeps it between two runs."""
    root = tmp / f"pages-{readings}"
    for name, raw in manifests.items():
        (root / "data" / name).mkdir(parents=True)
        (root / "data" / name / "manifest.jsonl").write_bytes(raw)
    cache = ROOT / "state/compare" / hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:8]
    out = [ROOT / f"results/replay-{readings}.{x}" for x in ("json", "md")]
    try:
        cache.mkdir(parents=True, exist_ok=True)
        (cache / "first.json").write_bytes(gzip.decompress((KEPT / f"{readings}.readings.json.gz").read_bytes()))
        run("scripts/compare.py", "--root", str(root), "--sets", sets, "--name", out[0].stem)
        return Path(shutil.copy2(out[0], tmp))
    finally:
        shutil.rmtree(cache, ignore_errors=True)
        for f in out:
            f.unlink(missing_ok=True)
        for d in (cache.parent, cache.parent.parent):             # state/ is not part of a public copy
            if d.exists() and not any(d.iterdir()):
                d.rmdir()


def fresh(tmp: Path) -> Path:
    return compare(tmp, "invented", "fresh", {"synthetic": gzip.decompress((KEPT / "fresh.manifest.jsonl.gz").read_bytes())})


def confirm(tmp: Path) -> Path:
    return compare(tmp, "invented", "confirm", {"synthetic": gzip.decompress((KEPT / "confirm.manifest.jsonl.gz").read_bytes())})


def tuning(tmp: Path) -> Path:
    return compare(tmp, "invented,real", "tuning", {n: (ROOT / "data" / n / "manifest.jsonl").read_bytes() for n in ("synthetic", "bills")})


TABLES = {"codes": (codes, "public_readings"), "bills": (bills, "ocr_on_bills"), "fresh": (fresh, "compare_fresh"), "confirm": (confirm, "compare_confirm"), "tuning": (tuning, "compare")}


def main() -> int:
    asked, bad = sys.argv[1:] or list(TABLES), 0
    if set(asked) - set(TABLES):
        print(__doc__)
        return 1
    for name in asked:
        make, file = TABLES[name]
        t = time.time()
        with tempfile.TemporaryDirectory() as d:
            now = json.loads(make(Path(d)).read_text(encoding="utf-8"))
        diff = differ(numbers(json.loads((ROOT / f"results/{file}.json").read_text(encoding="utf-8"))), numbers(now))
        diff = [x for x in diff if not x.startswith("/what:")]
        bad += bool(diff)
        print(f"{name:7s} results/{file}.json: " + (f"DIFFERS in {len(diff)} places" if diff else "the same numbers") + f", {time.time() - t:.0f} s", flush=True)
        print("".join(f"  {x}\n" for x in diff[:8]), end="")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
