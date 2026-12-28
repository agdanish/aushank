#!/usr/bin/env python3
"""Patram reads pages for V3 (v3/pipeline.py): two questions a page, on a white sheet when the page is thin. For thin pages the same two questions on the picture as it is, for comparison.

  .venv/bin/python scripts/v3/v3_read.py locked --until 2026-12-27T15:00        UTC. Goes on where it stopped; nothing is asked twice
  parts: development (only its thin pages: the others lie recorded with the same pictures), locked, reserved, print. All but development refuse until docs/v3/V3_LOCKS.json is committed and fits

  locked      120 challenge pages, order of the set (every block of 12 holds each family once)
  reserved    the 220 invented test pages of V1's generator that no model has read, order by SHA-256 of a fixed word and the name
  print       photographs of the 24 printed sheets
It prints how far it is and nothing about what was read.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3")]
WORD = "aushank V3 reserved, 27 December 2026|"


def docs(part: str) -> list:
    """[(name, picture)] in the fixed order."""
    from aushank import data
    from v3 import challenge
    if part == "reserved":
        import v3_lock
        v3_lock.must_fit()
        every = data.load("synthetic", "test", to="nobody")
        read = {d.doc_id for d in data.picked("synthetic", "test", every)}
        left = [d for d in every if d.doc_id not in read]
        return [(d.doc_id, d.source) for d in sorted(left, key=lambda d: hashlib.sha256((WORD + d.doc_id).encode()).hexdigest())]
    challenge.must_be_frozen(part)
    import read_challenge
    base = ROOT / f"v3data/challenge-{part}"
    rows = read_challenge.pages(part)
    for r in rows:
        if not read_challenge.same_picture(part, r, base / r["image"]):
            sys.exit(f"REFUSED: the picture of {r['doc_id']} is not the one whose fingerprint was kept")
    return [(r["doc_id"], base / r["image"]) for r in rows]


def tape_file(part: str) -> Path:
    return ROOT / f"v3data/recordings/v3-{part}.jsonl"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", choices=["development", "locked", "reserved", "print"])
    ap.add_argument("--until", required=True)
    a = ap.parse_args()
    end = dt.datetime.fromisoformat(a.until).replace(tzinfo=dt.timezone.utc)
    os.environ.update(PATRAM_BASE_URL="http://localhost:8011/v1", PATRAM_CONCURRENCY="1", PATRAM_TIMEOUT="3600", PATRAM_PRECISION="8bit-cpu", PATRAM_GPU="none, 4 processor cores",
                      PATRAM_REVISION="02bef1fe7f87ee19288aacca852a7314567e3d96", PATRAM_MODEL_NAME="patram")
    from aushank import page
    from aushank.backends import Replay, WithWitness, make
    from aushank.reader import Doc, Reader
    from v3 import pipeline
    todo = docs(a.part)
    inner, t0, wrong = WithWitness(make("openai")), time.time(), 0
    if "8bit-cpu" not in inner.identity or "SIMULATED" in inner.identity:
        sys.exit(f"REFUSED: the server calls itself {inner.identity}")
    tape_file(a.part).parent.mkdir(parents=True, exist_ok=True)
    for k, (name, src) in enumerate(todo, 1):
        if dt.datetime.now(dt.timezone.utc) >= end:
            print(f"the time is over before page {k} of {len(todo)}")
            return 0
        thin = min(page.straighten(page.load(src))[0].size) < pipeline.THIN
        if a.part == "development" and not thin:
            continue
        tape = Replay(inner, tape_file(a.part))
        try:
            bad = pipeline.read(tape, Doc(name, src, f"v3-{a.part}")).failed
            if thin:                                                          # the picture as it is, as V1 would send it
                r = Reader(tape, pipeline.config())
                r.read([Doc(name, src, f"asitis-{a.part}")])
                bad = bad or r.failed
        finally:
            tape.close()
        wrong += bool(bad)
        print(f"{dt.datetime.now(dt.timezone.utc):%H:%M:%S} {k} of {len(todo)} done, {(time.time() - t0) / 60:.0f} min" + (", CALLS FAILED: the next start asks them again" if bad else ""), flush=True)
        if wrong > 5:
            print("STOPPED: calls keep failing")
            return 1
    return 2 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
