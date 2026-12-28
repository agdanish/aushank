#!/usr/bin/env python3
"""Patram reads receipts of CORD v2 on the server of the lead (port 8011, 8-bit weights on the processor).

  .venv/bin/python scripts/v3/receipts_read.py --part validation                  100 receipts, 2 questions each
  .venv/bin/python scripts/v3/receipts_read.py --part locked                      300 receipts. Refused until docs/v3/V3_LOCKS.json is committed and names the files of v3/receipts.FROZEN
      --minutes 60    begin no further receipt after this time          --plan    ask nothing, print tokens and minutes          --dry    a stub answers, nothing is kept

The same command goes on where it stopped: nothing is asked twice. Each reply is on the disk at once, in results/v3/receipts_replies_<part>.jsonl, in the format of V1's recordings.
The order is fixed by SHA-256 of a fixed word and the name, so a run that is stopped leaves a chance sample. Prints nothing about what was read.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from aushank import tiles                                                         # noqa: E402
from aushank.backends import Replay, make                                         # noqa: E402
from aushank.schema import Completion                                             # noqa: E402
from v3 import receipts                                                           # noqa: E402


class Stub:
    """For --dry only. NOT PATRAM."""
    identity = "SIMULATED"

    def run(self, rs):
        return [Completion('{"lines": []}' if r.meta["view"] == "f" else '{"amounts": []}', None, 1, 1, 0.0) for r in rs]


def seconds(tokens: int) -> float:
    """From the log of the server: 17 milliseconds a token read, a fifth of a second a token written, 3 s to begin again with a picture it knows. V1 wrote 93 and 87 tokens a receipt."""
    return 0.017 * tokens + 0.2 * 93 + 3 + 0.2 * 87


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--part", required=True, choices=["validation", "locked"])
    ap.add_argument("--minutes", type=float)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    docs = receipts.load(a.part)                                                  # refuses here when the part is locked
    if a.plan:
        see = []
        for i, (b, _) in docs.items():
            pg, qs = receipts.questions(i, b)
            t = tiles.seen(*qs[0].pixels().size)
            see.append(196 + 95 * t.tiles + len(qs[0].prompt) // 4)              # about: a tile is 9.5 x 9.5 visual tokens
            pg.close()
        print(f"{len(docs)} receipts, {2 * len(docs)} questions, {sum(see) / len(see):.0f} tokens a picture, about {sum(map(seconds, see)) / 60:.0f} minutes")
        return 0
    for k, v in {"PATRAM_BASE_URL": "http://localhost:8011/v1", "PATRAM_CONCURRENCY": "1", "PATRAM_TIMEOUT": "3600", "PATRAM_PRECISION": "8bit-cpu", "PATRAM_GPU": "none, 4 processor cores",
                 "PATRAM_REVISION": "02bef1fe7f87ee19288aacca852a7314567e3d96", "PATRAM_MODEL_NAME": "patram"}.items():
        os.environ.setdefault(k, v)
    path = Path(tempfile.mkdtemp()) / "dry.jsonl" if a.dry else receipts.OUT / f"receipts_replies_{a.part}.jsonl"
    tape = Replay(Stub() if a.dry else make("openai"), path, "live", batch=1)
    if not a.dry and "SIMULATED" in tape.identity:
        sys.exit("REFUSED: this server is a pretend one")
    print(f"{len(docs)} receipts, model {tape.identity}, replies go to {path}", flush=True)
    t0, asked = time.time(), 0
    for n, (doc_id, (raw, _)) in enumerate(docs.items(), 1):
        if a.minutes and time.time() - t0 > 60 * a.minutes:
            print(f"time is over before receipt {n}. The same command goes on from here")
            break
        pg, qs = receipts.questions(doc_id, raw)
        todo = [q for q in qs if not tape.has(q)]
        if not todo:
            continue
        got = tape.run(todo)
        pg.close()
        if bad := next((c for c in got if c.error), None):
            print(f"{doc_id}: {bad.error[:200]}\nstopped. The same command goes on from here", flush=True)
            tape.close()
            return 1
        asked += len(todo)
        print(f"{n}/{len(docs)} {doc_id} {sum(c.seconds for c in got):.0f} s, {(time.time() - t0) / 60:.0f} min", flush=True)
    tape.close()
    print(f"asked now: {asked}. Replies in {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
