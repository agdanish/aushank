#!/usr/bin/env python3
"""What 8-bit weights cost in accuracy, on invented bills only: the same pages read with bf16 weights on an NVIDIA A30 (V1's recording) and with 8-bit weights on a processor. Rules: docs/v3/QUANT_PROTOCOL.md.

  .venv/bin/python scripts/v3/quant_invented.py read --until 2026-12-28T07:00     UTC. Goes on where it stopped
  .venv/bin/python scripts/v3/quant_invented.py table                             once, after the reading: results/v3/quant_invented.json
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys
from dataclasses import replace
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_k, "1")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour")]
WORD, MOST = "aushank precision, 28 December 2026|", 60
BF16, INT8 = ROOT / "results/recordings/synthetic-test.jsonl", ROOT / "v3data/recordings/v3-precision.jsonl"
OUT = ROOT / "results/v3/quant_invented.json"
SYSTEMS = ("Patram exact", "Patram tolerant", "Aushank")


def docs() -> list:
    from aushank import data
    every = data.picked("synthetic", "test", data.load("synthetic", "test", to="nobody"))
    return sorted(every, key=lambda d: hashlib.sha256((WORD + d.doc_id).encode()).hexdigest())[:MOST]


def read(until: str) -> int:
    end = dt.datetime.fromisoformat(until).replace(tzinfo=dt.timezone.utc)
    os.environ.update(PATRAM_BASE_URL="http://localhost:8011/v1", PATRAM_CONCURRENCY="1", PATRAM_TIMEOUT="3600", PATRAM_PRECISION="8bit-cpu", PATRAM_GPU="none, 4 processor cores",
                      PATRAM_REVISION="02bef1fe7f87ee19288aacca852a7314567e3d96", PATRAM_MODEL_NAME="patram")
    from aushank.backends import Replay, WithWitness, make
    from aushank.reader import Doc, Reader
    from v3 import pipeline
    inner, bad = WithWitness(make("openai")), 0
    if "8bit-cpu" not in inner.identity or "SIMULATED" in inner.identity:
        sys.exit(f"REFUSED: the server calls itself {inner.identity}")
    for k, d in enumerate(docs(), 1):
        if dt.datetime.now(dt.timezone.utc) >= end:
            print(f"the time is over before page {k}")
            return 0
        tape = Replay(inner, INT8)
        try:
            r = Reader(tape, pipeline.config())
            r.read([Doc(d.doc_id, d.source, "synthetic")])
        finally:
            tape.close()
        bad += bool(r.failed)
        print(f"{dt.datetime.now(dt.timezone.utc):%H:%M:%S} {k} of {MOST} done" + (", CALLS FAILED" if r.failed else ""), flush=True)
    return 2 if bad else 0


def table() -> int:
    if OUT.exists():
        sys.exit("REFUSED: computed already. The result stands")
    import contribution as c
    import eligible as e
    from aushank import parse
    from aushank.reader import Doc, Reader
    from v3 import pipeline

    def reading(d, tape, name, part):
        r = Reader(c.b.Replay(None, tape, "replay"), pipeline.config())
        try:
            whole = r.read([Doc(d.doc_id, d.source, "synthetic")])[0]
        except (c.b.MissingReplies, FileNotFoundError):
            return None
        o = r.last_replies[0].get("o")
        return whole.only("fo"), replace(whole, lines=r._add_witness([], parse.witness_lines(o) if o is not None and not o.error else []), rows_in_reply=0)

    e.reading = reading
    t, taus = c.setting("invented")
    rows, gone, same = {"bf16, NVIDIA A30": [], "8 bit, processor": []}, [], 0
    text = lambda f: {(x["doc_id"], x["view"]): x["text"] for x in map(json.loads, f.open(encoding="utf-8")) if x["view"] in ("f", "totals")}       # noqa: E731
    a, b = text(BF16), text(INT8)
    for d in docs():
        truth = {**d.truth, "family": d.truth["group"]}
        two = [e.page(d, truth, f, "synthetic", "seen", t, taus) for f in (BF16, INT8)]
        if None in two:
            gone.append(d.doc_id)
            continue
        same += all(a[d.doc_id, v] == b[d.doc_id, v] for v in ("f", "totals"))
        for k, r in zip(rows, two):
            rows[k].append(r)
    full, small = rows.values()
    if not full:
        sys.exit("nothing is recorded")
    right = lambda r, f: sum(x["patram"]["right"].get(f, False) for x in r["lines"])                                                             # noqa: E731
    count = lambda r, f: sum(f in x["fields"] for x in r["lines"])                                                                               # noqa: E731
    pair = [{"recalls": x["recalls"], "a": x, "b": y} for x, y in zip(full, small)]
    fields = {}
    for f in c.FIELDS:
        q = [{**p, "recalls": count(p["a"], f)} for p in pair]
        fields[f] = {"values": sum(p["recalls"] for p in q), "right": {k: sum(right(r, f) for r in v) for k, v in rows.items()}, "8 bit minus bf16": _bare(c.b.s.compare(q, lambda p, f=f: right(p["b"], f), lambda p, f=f: right(p["a"], f)))}
    out = {"what": __doc__.splitlines()[0], "kind": "described, on pages of which one reading was seen before", "pages": len(full), "not_read": gone, "pages_with_the_same_two_replies_letter_for_letter": same, "fields": fields,
           "slips": {z: {**{k: sum(r[z]["slips"] for r in v) for k, v in rows.items()}, "8 bit minus bf16": _bare(c.b.s.compare(pair, lambda p, z=z: p["b"][z]["slips"], lambda p, z=z: p["a"][z]["slips"]))} for z in SYSTEMS},
           "work": {z: {k: sum(r[z]["work"] for r in v) for k, v in rows.items()} for z in SYSTEMS}, "recalls": sum(r["recalls"] for r in full), "printed_rows": sum(r["printed"] for r in full)}
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


def _bare(x: dict) -> dict:
    """Without the words "fewer" and "more": this is a description and no test."""
    return {k: v for k, v in x.items() if k not in ("verdict", "pages_better", "pages_worse", "p")}


if __name__ == "__main__":
    if sys.argv[1:3] == ["read", "--until"] and len(sys.argv) == 4:
        sys.exit(read(sys.argv[3]))
    if sys.argv[1:] == ["table"]:
        sys.exit(table())
    sys.exit(__doc__)
