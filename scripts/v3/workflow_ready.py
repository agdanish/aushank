#!/usr/bin/env python3
"""The timing test of scripts/v3/workflow_simple.py on bills whose replies are here already (docs/v3/WORKFLOW_AMENDMENT_2.md): 40 of the 100 invented test pages of V1, read by Patram 1.5 (bf16) on 26 December.
Tool, pairs, order, list, measures and arithmetic do not change.

  .venv/bin/python scripts/v3/workflow_ready.py freeze | check | build | score
  .venv/bin/python scripts/v3/workflow_ready.py add F.json
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3")]

import workflow_simple as ws                                                      # noqa: E402

w = ws.w
w.LOCK, w.OUT, w.HERE = ROOT / "docs/v3/WORKFLOW_READY_LOCKS.json", ROOT / "results/v3/workflow_ready.json", ROOT / "results/v3/workflow_ready"
w.FILES = [*w.FILES, "docs/v3/WORKFLOW_AMENDMENT_2.md", "scripts/v3/workflow_ready.py"]


def ready():
    """[(name, truth)] in the order by SHA-256 that the protocol names, and where the pictures are."""
    import hashlib
    import v3_score as s
    from aushank import page
    from v3 import pipeline
    rows = [(d.doc_id, t, d.source) for d, t, *_ in s.pages("seen") if 3 <= len(t["lines"]) <= 12 and min(page.straighten(page.load(d.source))[0].size) >= pipeline.THIN]
    rows.sort(key=lambda r: hashlib.sha256((w.WORD + r[0]).encode()).hexdigest())
    return [(n, t) for n, t, _ in rows], {n: p for n, _, p in rows}


w.reserved = ready

if __name__ == "__main__":
    what = (sys.argv[1:2] or [""])[0]
    if what == "freeze":
        if w.LOCK.exists():
            sys.exit("frozen already")
        w.LOCK.write_text(json.dumps({"what": "freeze of the timing test, before a person saw one of its bills", "files": {f: w.sha(f) for f in w.FILES}}, indent=1), encoding="utf-8")
        print("made. Now commit it")
    elif what == "check":
        w.must_fit()
        print("timing test: everything fits")
    elif what == "build":
        w.must_fit()
        bills, docs = ready()
        p = w.plan(bills, w.PAIRS)
        for person in (1, 2):
            w.page(f"check-bills-{person}.html", f"person-{person}", w.sequence(p, person), docs, ROOT / "results/recordings/synthetic-test.jsonl", "synthetic",
                   "About 40 minutes. The page keeps your answers on this computer, so you can stop between two bills and go on later.")
    elif what == "add":
        d = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        if d.get("what") != "aushank workflow" or d.get("id") not in ("person-1", "person-2"):
            sys.exit("REFUSED: not an answer of this test")
        w.HERE.mkdir(parents=True, exist_ok=True)
        (w.HERE / f"{d['id']}-{int(time.time())}.json").write_text(json.dumps(d, indent=0), encoding="utf-8")
        print(d["id"], len(d["answers"]), "bills")
    elif what == "score":
        w.must_fit()
        if w.OUT.exists():
            sys.exit("REFUSED: scored already")
        r = w.score()
        w.OUT.write_text(json.dumps(r, indent=1), encoding="utf-8")
        print(json.dumps({k: {a: b for a, b in v.items() if a != "answers"} for k, v in r["persons"].items()}, indent=1))
    else:
        sys.exit(__doc__)
