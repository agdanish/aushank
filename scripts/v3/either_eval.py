#!/usr/bin/env python3
"""Decide alone, the part rule alone, or a person looks when either of them asks. Development pages only. The choice is made on the 60 calibration pages, by the plan's rule: at most 3 of 100 innocent lines.

  .venv/bin/python scripts/v3/either_eval.py        results/v3/either.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3")]

import v3_score as s                                                              # noqa: E402
from aushank import data, mock                                                    # noqa: E402
from aushank.backends import Replay                                               # noqa: E402
from aushank.reader import Doc, Reader                                            # noqa: E402
from v3 import decide as d3                                                       # noqa: E402
from v3 import pipeline                                                           # noqa: E402


def run(part: str) -> dict:
    if part == "challenge":
        docs = [(Doc(d.doc_id, d.source, "challenge-development"), t) for d, t, *_ in s.pages("development") if t["family"] != "thin"]      # thin pages were read as they are there, so they say nothing about V3
        tape = ROOT / "v3data/recordings/challenge-development.jsonl"
    else:
        split = {"calibration": "calibration", "seen": "test"}[part]
        docs = [(d, d.truth) for d in data.picked("synthetic", split, data.load("synthetic", split, to="nobody"))]
        tape = ROOT / f"results/recordings/synthetic-{split}.jsonl"
    got = Reader(Replay(None, tape, "replay"), pipeline.config()).read([d for d, _ in docs])
    n = {"lines": 0, "innocent": 0, **{k: [0, 0] for k in ("decide", "part", "either")}}
    for b, (d, t) in zip(got, docs):
        truth = {"doc_id": d.doc_id, "lines": s.lines_of(t)}
        b = d3.join(b.only("fo"))
        a, ia = mock.run(b, truth, [s.RULES[0]], *TOOLS)
        c, ic = mock.run(b, truth, [s.RULES[1]], *TOOLS)
        ma, mc = mock.missed(a, s.TAUS["decide"]), mock.missed(c, s.TAUS["fo_part"])
        ra, rc = mock.reviewed(ia, s.TAUS["decide"]), mock.reviewed(ic, s.TAUS["fo_part"])
        n["lines"], n["innocent"] = n["lines"] + len(a), n["innocent"] + mock.innocent(ia)
        for k, m, r in (("decide", ma, ra), ("part", mc, rc), ("either", [x and y for x, y in zip(ma, mc)], [x or y for x, y in zip(ra, rc)])):
            n[k][0] += int(sum(map(bool, m)))
            n[k][1] += int(sum(map(bool, r)))
    return {**n, **{k: {"missed": n[k][0], "looks": n[k][1], "looks_per_100": round(100 * n[k][1] / max(1, n["innocent"]), 2)} for k in ("decide", "part", "either")}}


TOOLS = s.setting()
if __name__ == "__main__":
    out = {"what": __doc__.splitlines()[0], **{p: run(p) for p in ("calibration", "seen", "challenge")}}
    (ROOT / "results/v3/either.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
