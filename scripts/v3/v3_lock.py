#!/usr/bin/env python3
"""The freeze of V3: fingerprints of its protocol, code, scripts and of every V1 file it uses.

  .venv/bin/python scripts/v3/v3_lock.py make      writes docs/v3/V3_LOCKS.json. The commit of that file is the freeze
  .venv/bin/python scripts/v3/v3_lock.py           checks. The runner and the scorer ask here first
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from v3 import challenge                                                          # noqa: E402

OWN = ["docs/v3/V3_PROTOCOL.md", *(f"v3/{x}.py" for x in ("__init__", "pipeline", "crops", "ledger", "decide", "challenge")), *(f"scripts/v3/{x}.py" for x in ("v3_lock", "v3_read", "v3_score", "read_challenge", "make_challenge")),
       *challenge.SEALS.values(), "serve/cpu_server.py", "serve/amx8.c", "LOCKS.json"]


def files() -> list[str]:
    return OWN + sorted(k for k in json.loads((ROOT / "LOCKS.json").read_text(encoding="utf-8")) if not k.startswith("_"))


def must_fit() -> None:
    bad = challenge.not_frozen()
    if not bad:
        want = json.loads(challenge.LOCK.read_text(encoding="utf-8"))["files"]
        bad = [f"{f} is not in the freeze" for f in files() if f not in want]
    if bad:
        raise SystemExit("REFUSED: V3 is not frozen as it stands\n" + "\n".join(bad[:8]))


if __name__ == "__main__":
    if sys.argv[1:] == ["make"]:
        if challenge.LOCK.exists():
            sys.exit("V3 is frozen already")
        challenge.LOCK.write_text(json.dumps({"what": "freeze of V3, before any page of its confirmation was opened", "files": {f: _ for f in files() for _ in [__import__("hashlib").sha256((ROOT / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()]}}, indent=1), encoding="utf-8")
        print(f"{len(files())} files. Now commit and push docs/v3/V3_LOCKS.json")
    else:
        must_fit()
        print("V3 freeze: everything fits")
