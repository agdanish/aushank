#!/usr/bin/env python3
"""Patram reads the V3 challenge pages in their fixed order, one after another, on the processor (serve/cpu_server.py, 8-bit weights). The same command goes on where it stopped: nothing is asked twice.

  python scripts/v3/read_challenge.py development --plan                          number of calls and minutes, asks nothing
  python scripts/v3/read_challenge.py development --until 2026-12-27T03:30        UTC. No new page is begun after it
  python scripts/v3/read_challenge.py locked --until ...                          120 pages. Refuses until V3 is frozen (challenge.not_frozen says what is missing)
  python scripts/v3/read_challenge.py print --until ...                           the named photos of the printed sheets (make_challenge.py photos). Refuses as the locked part does

  --looks page    page table, totals, place of the table, plain OCR: 3 calls a page (default)
          app     the same, and strips and doubtful numbers where the frozen app would take a second look
          all     strips and doubtful numbers on every page
  --first N       only the first N pages. The order is balanced: every twelve pages hold each family once
  --turn NAME=90  read a page turned by so many degrees counter-clockwise, as the app's user would after an empty reading. Kept in a recording of its own

The questions are those of V1, word for word. The truth of a page never reaches the reader. It prints how many pages are done and nothing about what was read.
Replies go to v3data/recordings/challenge-<part>.jsonl.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "v3")]

import challenge                                                                  # noqa: E402

SECONDS = {"f": 64.1, "totals": 29.7, "where": 13.3, "o": 18.1, "strip": 59.0, "spell": 50.7}       # means of results/gate-cpu8/recordings (64 real tuning bills), same server


def pages(part: str) -> list[dict]:
    if part == "print":
        rows = json.loads((ROOT / "v3data/challenge-print/photos.json").read_text(encoding="utf-8"))["rows"]
        import hashlib
        order = lambda r: (r["how"], r["who"], hashlib.sha256(f"{challenge.WORD}|{r['sheet']}".encode()).hexdigest())      # noqa: E731    # each way of each person as a whole, the sheets by hash
        return sorted((r for r in rows if r["counts"]), key=order)
    f = ROOT / f"v3data/challenge-{part}"
    if part == "development":
        return [json.loads(x) for x in (f / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    return json.loads((f / "seals.json").read_text(encoding="utf-8"))["rows"]


def same_picture(part: str, r: dict, path: Path) -> bool:
    if part == "print":
        import hashlib
        return hashlib.sha256(path.read_bytes()).hexdigest() == r["file"]
    from PIL import Image
    return challenge.mark(Image.open(path)) == r["pixels"]


def cost(part: str, rows: list[dict], looks: str) -> str:
    n = len(rows)
    calls, sec = 3 * n, n * sum(SECONDS[k] for k in ("f", "totals", "where", "o"))
    text = f"{n} pages, --looks page: {calls} calls, about {sec / 60:.0f} minutes at the speed of the tuning bills"
    if looks == "page":
        return text
    if part != "development":
        return text + ". Strips and doubtful numbers come on top; their number is known only when the pages are read"
    strips = sum(math.ceil(r["truth"]["ink_rows"] / 5) for r in rows)
    more = lambda spell: (strips * SECONDS["strip"] + spell * n * SECONDS["spell"]) / 60                     # noqa: E731
    return text + f". --looks {looks}: up to {strips} strips and, as on the invented tuning pages, about 2 doubtful numbers a page: {calls + strips + 2 * n} calls, {sec / 60 + more(2):.0f} minutes if every page gets them"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", choices=["development", "locked", "print"])
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--until")
    ap.add_argument("--looks", choices=["page", "app", "all"], default="page")
    ap.add_argument("--first", type=int)
    ap.add_argument("--turn", action="append", default=[], metavar="NAME=DEGREES")
    ap.add_argument("--url", default="http://localhost:8011/v1")
    ap.add_argument("--tape", type=Path, help="another recording file, for trying this script against a stand-in server")
    a = ap.parse_args()
    if not a.plan:
        challenge.must_be_frozen(a.part)
    rows = pages(a.part)[: a.first]
    turns = {n: int(g) for n, g in (x.split("=") for x in a.turn)}
    if set(turns) - {r["doc_id"] for r in rows} or set(turns.values()) - {90, 180, 270}:
        sys.exit("--turn takes names of pages of this part and 90, 180 or 270")
    rows = [r for r in rows if r["doc_id"] in turns] if turns else rows
    if a.plan:
        print(cost(a.part, rows, a.looks))
        return 0
    if not a.until:
        ap.error("--until is needed")
    end = dt.datetime.fromisoformat(a.until).replace(tzinfo=dt.timezone.utc)
    os.environ.update(PATRAM_BASE_URL=a.url, PATRAM_CONCURRENCY="1", PATRAM_TIMEOUT="3600", PATRAM_PRECISION="8bit-cpu", PATRAM_GPU="none, 4 processor cores",
                      PATRAM_REVISION="02bef1fe7f87ee19288aacca852a7314567e3d96", PATRAM_MODEL_NAME="patram")
    from aushank import page
    from aushank.backends import Replay, WithWitness, make
    from aushank.reader import Config, Doc, Reader
    base = ROOT / f"v3data/challenge-{a.part}"
    for r in rows:
        if not same_picture(a.part, r, base / r["image"]):
            sys.exit(f"REFUSED: the picture of {r['doc_id']} is not the one whose fingerprint was kept")
    cfg = replace(Config(**json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8"))), ask_where=True)
    worth = {"page": lambda b: False, "all": None}.get(a.looks)
    if a.looks == "app":
        from aushank.channel import Channel
        from aushank.match import Matcher, Policy
        from aushank.methods import second_look
        from aushank.registry import Registry
        policy = Policy(**json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))["policy"])
        m = Matcher(Registry.held(ROOT), Channel(), policy)
        worth = lambda b: second_look(m, b)                                       # noqa: E731
    inner, t0, wrong = WithWitness(make("openai")), time.time(), 0
    if "8bit-cpu" not in inner.identity or "SIMULATED" in inner.identity:
        sys.exit(f"REFUSED: the server calls itself {inner.identity}")
    tape_file = a.tape or ROOT / f"v3data/recordings/challenge-{a.part}{'-turned' if turns else ''}.jsonl"
    tape_file.parent.mkdir(parents=True, exist_ok=True)
    for k, r in enumerate(rows, 1):
        if dt.datetime.now(dt.timezone.utc) >= end:
            print(f"the time is over before page {k} of {len(rows)}")
            return 0
        name, src = r["doc_id"], base / r["image"]
        if g := turns.get(name):
            name, src = f"{name}-turned{g}", page.load(src).rotate(g, expand=True)
        tape = Replay(inner, tape_file)
        try:
            reader = Reader(tape, cfg)
            reader.read([Doc(name, src, f"challenge-{a.part}")], worth)
        finally:
            tape.close()
        wrong += bool(reader.failed)
        print(f"{dt.datetime.now(dt.timezone.utc):%H:%M:%S} {k} of {len(rows)} done, {(time.time() - t0) / 60:.0f} min" + (", CALLS FAILED: the next start asks them again" if reader.failed else ""), flush=True)
        if wrong > 5:
            print("STOPPED: calls keep failing")
            return 1
    return 2 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
