#!/usr/bin/env python3
"""Aushank on the 340 invented pages of the V3 confirmation, against Patram alone and plain OCR alone. Rules: docs/v3/ELIGIBLE_PROTOCOL.md, registered before a page of these was scored. Recorded replies only, no model is called.

  .venv/bin/python scripts/v3/eligible.py rehearse     60 development pages, seen before: only to see that the program runs    results/v3/eligible_rehearsal.json
  .venv/bin/python scripts/v3/eligible.py score        once, after results/v3/confirm.json is committed                       results/v3/eligible.json

No real bill enters: pages, labels and all thresholds are invented or come from the 60 invented calibration pages of V1.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import replace
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_k, "1")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour")]

import contribution as c                                                          # noqa: E402

from aushank import codes, complete, mock, parse                                  # noqa: E402
from aushank.methods import BY_NAME                                               # noqa: E402
from aushank.reader import Doc, Reader                                            # noqa: E402
from v3 import pipeline                                                           # noqa: E402

s = c.b.s
SYSTEMS = ("Patram exact", "Patram tolerant", "OCR exact", "OCR tolerant", "Aushank", "Aushank, threshold as shipped")
TESTS = (("Aushank", "Patram exact"), ("Aushank", "OCR tolerant"), ("Aushank", "Patram tolerant"), ("Patram tolerant", "OCR tolerant"))
SHIPPED = -0.22236180904522485                                                    # product/simple.py. It came from 64 real tuning bills, so it stands beside and is no test
OUT = ROOT / "results/v3"
LOCK = ROOT / "docs/v3/ELIGIBLE_LOCKS.json"
FILES = ("docs/v3/ELIGIBLE_PROTOCOL.md", "scripts/v3/eligible.py", "scripts/v3/contribution.py", "scripts/v3/v3_on_bills.py", "scripts/v3/v3_score.py", "docs/v3/V3_LOCKS.json", "results/v3/decide_test.json")


def reading(d: Doc, tape: Path, name: str, part: str):
    """What Patram and plain OCR gave for the page as it is: the reading of the simple system in scripts/v3/v3_score.py, by the same steps. None when a reply is missing."""
    box = lambda f: c.b.Replay(None, f, "replay")                                 # noqa: E731
    try:
        if part == "development":
            r, x = Reader(box(tape), pipeline.config()), Doc(d.doc_id, d.source, "challenge-development")
        else:
            got = pipeline.read(box(tape), Doc(d.doc_id, d.source, name))
            r = (pipeline.Careful if got.turned else Reader)(box(tape), pipeline.config())
            x = Doc(d.doc_id, d.source, name.replace("v3-", "asitis-") if got.thin else name)
        whole = r.read([x])[0]
    except (c.b.MissingReplies, FileNotFoundError):
        return None
    o = r.last_replies[0].get("o")
    ocr = replace(whole, lines=r._add_witness([], parse.witness_lines(o) if o is not None and not o.error else []), rows_in_reply=0)
    return whole.only("fo"), ocr


def page(d: Doc, truth: dict, tape: Path, name: str, part: str, t, taus: dict) -> dict | None:
    got = reading(d, tape, name, part)
    if got is None:
        return None
    both, ocr = got
    lines = s.lines_of(truth)
    q = {"doc_id": d.doc_id, "lines": lines}
    f, o = sum("f" in x.views for x in both.lines), sum("o" in x.views for x in both.lines)
    count = not (bool(both.lines) and complete.assess(both).proven or f == o and f > 0)
    rule = s.RULES[1]
    first = both.only("f")
    out = {"page": d.doc_id, "part": part, "family": truth["family"], "printed": len(lines),
           "Patram exact": c.system(first, BY_NAME["plain"], q, 0.0, False, t), "Patram tolerant": c.system(first, BY_NAME["near_expiry"], q, taus["near_expiry"], False, t),
           "OCR exact": c.system(ocr, c.OCR_EXACT, q, 0.0, False, t), "OCR tolerant": c.system(ocr, BY_NAME["ocr_part"], q, taus["ocr_part"], False, t),
           "Aushank": c.system(both, rule, q, taus["fo_part"], count, t), "Aushank, threshold as shipped": c.system(both, rule, q, SHIPPED, count, t)}
    out["recalls"] = len(out["Aushank"]["needs"]["listed"])
    for z in SYSTEMS:
        out[z]["false_stops"] = sum(stop for _, stop in out[z]["needs"]["innocent"])
    printed = mock.truth_lines(q)
    readers = {"patram": mock.shown_lines(first.lines, "f"), "ocr": mock.shown_lines(ocr.lines, "o")}
    columns = [k for k in c.FIELDS if k in c.ORDERS.get(truth.get("layout"), c.FIELDS)]
    out["lines"] = c.lines_of_page(printed, readers, columns)
    out["rows"] = {w: len(x) for w, x in readers.items()}
    out["same_number_wrong"] = sum(1 for x in out["lines"] if "batch" in x["fields"] and not x["patram"]["right"]["batch"] and codes.batch(x["patram"]["read"]) and codes.batch(x["patram"]["read"]) == codes.batch(x["ocr"]["read"]))
    return out


def figures(rows: list[dict]) -> dict:
    pick = c.draws(len(rows))
    n, k = [r["printed"] for r in rows], [r["recalls"] for r in rows]
    return {"pages": len(rows), "printed_rows": sum(n), "recalls": sum(k), "systems": {z: {"slips": c.share([r[z]["slips"] for r in rows], k, pick), "work": c.share([r[z]["work"] for r in rows], n, pick), "pages_with_a_slip": sum(r[z]["slips"] > 0 for r in rows),
                                                                                         "false_stops": sum(r[z]["false_stops"] for r in rows), "pages_to_count": sum(r[z]["page_to_count"] for r in rows)} for z in SYSTEMS}}


def summary(rows: list[dict]) -> dict:
    pick, out, go = c.draws(len(rows)), figures(rows), True
    out["tests_in_order"] = []
    for a, b in TESTS:
        x = s.compare(rows, lambda r: r[a]["slips"], lambda r: r[b]["slips"])
        out["tests_in_order"].append({"slips": f"{a} against {b}", **(x if go else {**x, "verdict": f"not tested, because the test before did not say fewer (it would read: {x['verdict']})"})})
        go = go and x["verdict"] == "fewer"
    out["work_beside_the_tests"] = {f"{a} against {b}": s.compare(rows, lambda r: r[a]["work"], lambda r: r[b]["work"]) for a, b in TESTS}
    out["same_budget"] = {f"at most {q} rows of 100": {z: c.b.at_budget(rows, z, q) for z in SYSTEMS} for q in (1, 2, 3, 5, 10)}
    out["reading"], out["together"], out["kinds"] = c.reading(rows, pick), c.together(rows, pick), c.kinds(rows)
    out["both_readers_the_same_wrong_number"] = sum(r["same_number_wrong"] for r in rows)
    out["by_part"] = {p: figures(x) for p in sorted({r["part"] for r in rows}) if (x := [r for r in rows if r["part"] == p])}
    out["by_family"] = {f: {"pages": len(x), "recalls": sum(r["recalls"] for r in x), "printed_rows": sum(r["printed"] for r in x), **{z: [sum(r[z]["slips"] for r in x), sum(r[z]["work"] for r in x)] for z in SYSTEMS}}
                        for f in sorted({r["family"] for r in rows}) if (x := [r for r in rows if r["family"] == f])}
    return out


def main() -> int:
    what = (sys.argv[1:2] or [""])[0]
    if what == "freeze":
        if LOCK.exists() or (OUT / "confirm.json").exists():
            sys.exit("REFUSED: frozen already, or too late: the pages are scored")
        LOCK.write_text(json.dumps({"what": "registration of docs/v3/ELIGIBLE_PROTOCOL.md, before one of its pages was scored", "files": {f: c.b.sha(f) for f in FILES}}, indent=1), encoding="utf-8")
        print("made. Now commit it")
        return 0
    if what not in ("rehearse", "score"):
        sys.exit(__doc__)
    if what == "score" and (bad := [f for f, h in json.loads(LOCK.read_text(encoding="utf-8"))["files"].items() if c.b.sha(f) != h]):
        sys.exit(f"REFUSED: changed since the registration: {bad}")
    out = OUT / ("eligible.json" if what == "score" else "eligible_rehearsal.json")
    if what == "score":
        import v3_lock
        v3_lock.must_fit()
        if out.exists():
            sys.exit("REFUSED: scored already. The result stands")
        if not c.b.committed(OUT / "confirm.json"):
            sys.exit("REFUSED: the registered confirmation of V3 comes first, committed")
    os.nice(max(0, 15 - os.nice(0)))
    t, taus = c.setting("invented")
    rows, gone = [], []
    for part in ["locked", "reserved"] if what == "score" else ["development"]:
        for d, truth, tape, name in s.pages(part):
            r = page(d, truth, tape, name, part, t, taus)
            (rows if r else gone).append(r or f"{part}:{d.doc_id}")
    if not rows:
        sys.exit("nothing is recorded")
    r = {"what": __doc__.splitlines()[0], "kind": "registered confirmation on pages nobody had seen" if what == "score" else "rehearsal on pages that were seen", "thresholds": {k: taus[k] for k in ("near_expiry", "ocr_part", "fo_part")}, "not_read": gone, **summary(rows),
         "pages_one_by_one": {f"{q['part']}:{q['page']}": {z: [q[z]["slips"], q[z]["work"]] for z in SYSTEMS} for q in rows}}
    out.write_text(json.dumps(r, indent=1), encoding="utf-8")
    print(r["pages"], "pages,", r["recalls"], "recalls,", r["printed_rows"], "printed rows; not read:", len(gone))
    for z in SYSTEMS:
        x = r["systems"][z]
        print(f"  {z:32s} slips {x['slips']['count']:4.0f} = {x['slips']['per_100']} ({x['slips']['low']}, {x['slips']['high']})   work {x['work']['count']:4.0f} = {x['work']['per_100']}   false stops {x['false_stops']}")
    for x in r["tests_in_order"]:
        print(" ", x)
    return 0


if __name__ == "__main__":
    sys.exit(main())
