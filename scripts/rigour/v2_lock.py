#!/usr/bin/env python3
"""The freeze of V2: fingerprints of the protocol, the scripts and everything of V1 that V2 uses.

  python scripts/rigour/v2_lock.py make      writes docs/rigour/V2_LOCKS.json. Then commit and push it: that commit is the freeze
  python scripts/rigour/v2_lock.py           checks. v2_pages.py, v2_read.py and v2_score.py ask here first and refuse when anything differs or the file is not committed
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "docs/rigour/V2_LOCKS.json"
OWN = ["docs/rigour/V2_CONFIRMATION_PROTOCOL.md", "results/rigour/v2_source.json", *(f"scripts/rigour/{x}.py" for x in ("v2_lock", "v2_source", "v2_pages", "v2_label_page", "v2_read", "v2_score")), "serve/cpu_server.py", "serve/amx8.c"]


def files() -> list[str]:
    return OWN + sorted(k for k in json.loads((ROOT / "LOCKS.json").read_text(encoding="utf-8")) if not k.startswith("_")) +["LOCKS.json", "results/summary.json"]      # the thresholds of V1 stand in its report


def mark(f: str) -> str:
    return hashlib.sha256((ROOT / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def wrong() -> list[str]:
    if not FILE.exists():
        return ["docs/rigour/V2_LOCKS.json does not exist: V2 is not frozen"]
    if subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "HEAD", "--", str(FILE)]).returncode or subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch", str(FILE)], capture_output=True).returncode:
        return ["docs/rigour/V2_LOCKS.json is not committed: V2 is not frozen"]
    want = json.loads(FILE.read_text(encoding="utf-8"))["files"]
    return [f"{f} differs from the freeze" for f, h in want.items() if not (ROOT / f).exists() or mark(f) != h] + [f"{f} is not in the freeze" for f in files() if f not in want]


def must_fit() -> None:
    if bad := wrong():
        sys.exit("REFUSED\n" + "\n".join(bad[:8]))


if __name__ == "__main__":
    if sys.argv[1:] == ["make"]:
        if FILE.exists():
            sys.exit("V2 is frozen already")
        FILE.write_text(json.dumps({"what": "freeze of V2, made before any V2 page was opened", "files": {f: mark(f) for f in files()}}, indent=1), encoding="utf-8")
        print(f"{len(files())} files. SHA-256 of the lock file: {mark(str(FILE.relative_to(ROOT)))}. Now commit and push")
    else:
        must_fit()
        print("V2 freeze: everything fits")
