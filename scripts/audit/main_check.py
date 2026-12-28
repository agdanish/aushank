#!/usr/bin/env python3
"""The main result counted again by the second scorer (recompute.py), which shares no code with the first: the 340 new invented bills, Aushank, Patram alone and plain OCR alone.

  .venv/bin/python scripts/audit/main_check.py          results/audit/recompute_main.json. Compares every page with results/v3/eligible.json, which is not changed whatever comes out

Written on 28 December, after the first scorer had run. The tolerant rules of the single readers are the simple rule of recompute.py on one reader's cells, with the thresholds of docs/v3/ELIGIBLE_PROTOCOL.md.
Made by another program of the same AI, not by an outside party.

First run, 28 December, 11:10 IST (kept in results/audit/recompute_main_first.json): the same verdict in all four tests; Aushank's slips the same on every page; two causes of difference, both in this check:
  1. lines to check, Aushank 100 against 63: on six pages the printed number of items says that every row was read. The product uses that (src/aushank/complete.py), this check used only the sums. Now it uses both
  2. plain OCR with the tolerant rule, 101 slips and 37 lines against 93 and 51: the registered rule adds the doubt that OCR itself reports (src/aushank/methods.py, _unsure), this check had left it out. Now it is in
"""
import copy
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/audit"), str(ROOT / "scripts/v3"), str(ROOT), str(ROOT / "src")]
import recompute as r                                                             # noqa: E402

WHICH = {"patram": "Patram exact", "patram tolerant": "Patram tolerant", "ocr": "OCR exact", "ocr tolerant": "OCR tolerant", "simple": "Aushank"}
TAU = {"patram tolerant": ("f", -0.9427), "ocr tolerant": ("o", -0.4855)}


def pages(_name):
    import make_challenge
    import v3_read
    truth, out = make_challenge.truths("locked"), []
    seen = lambda rows: [x for x in rows if x.get("visible", True) is not False]   # noqa: E731
    for name, picture in v3_read.docs("locked"):
        out.append({"id": "locked:" + name, "doc": name, "picture": picture, "rows": seen(truth[name]["lines"]), "tape": ROOT / "v3data/recordings/v3-locked.jsonl", "part": "locked"})
    made = {x["doc_id"]: x for x in r.jsonl("data/synthetic/manifest.jsonl")}
    for name, picture in v3_read.docs("reserved"):
        out.append({"id": "reserved:" + name, "doc": name, "picture": picture, "rows": seen(made[name]["truth"]["lines"]), "tape": ROOT / "v3data/recordings/v3-reserved.jsonl", "part": "reserved"})
    return out


class Page(r.Page):
    tapes: dict = {}

    def __init__(self, p, tools, tau, which):
        from aushank import page
        from aushank.backends import Replay
        from aushank.reader import Doc, Reader
        from v3 import pipeline as v3
        self.p, self.tools, self.tau, self.left, self.got = p, tools, tau, {}, None
        if p["tape"] not in self.tapes:
            self.tapes[p["tape"]] = Replay(None, p["tape"], "replay")
        self.thin = min(page.straighten(page.load(p["picture"]))[0].size) < 112
        self.one = Reader(self.tapes[p["tape"]], v3.config()).read([Doc(p["doc"], p["picture"], f"{'asitis' if self.thin else 'v3'}-{p['part']}")])[0].only("fo")

    def says(self, system, m, real, extra):
        if system in ("patram", "simple"):
            a = super().says(system, m, real, extra)
            if system == "simple" and a.count and self.one.printed_count is not None and self.one.printed_count == len(a.lines):
                a.count = False
            return a
        view, out = "o" if system == "ocr" else TAU[system][0], []
        for ln in self.one.lines:
            if view not in ln.views:
                continue
            cells, code = {k: ln.views[view].get(k) for k in ("batch", "product", "expiry", "amount")}, r.batch(ln.views[view].get("batch"))
            if system == "ocr":
                state, need = r.LOOK if not code else r.STOP if code in real.codes or extra and code in extra.codes else r.CLEAR, None
            else:
                alone = copy.copy(ln)
                alone.views = {view: ln.views[view]}
                stop, need = r.simple_need(alone, real, extra)
                if system == "ocr tolerant" and not stop and code and (p := ln.views["o"].cells["batch"].logprob) is not None:
                    need += 0.999 * (1 - math.exp(min(0.0, p)))
                state = r.STOP if stop else r.LOOK if need >= TAU[system][1] else r.CLEAR
            out.append({**cells, "state": state, "need": need, "at": None})
        return r.Said(out)


if __name__ == "__main__":
    r.pages, r.Page = pages, Page
    if (ROOT / "v3data/challenge-locked/images").exists():
        got = r.run("main", list(WHICH))
    else:                                                                          # a copy without the pictures: their measurements stand in, as in reproduce.py
        sys.path.insert(0, str(ROOT / "tools"))
        import page_facts
        import reproduce
        facts = page_facts.read("v3")
        reproduce.ready(facts)
        with page_facts.standing_in(facts):
            got = r.run("main", list(WHICH))
    first = json.loads((ROOT / "results/v3/eligible.json").read_text(encoding="utf-8"))
    one = {q["page"]: {WHICH[s]: [len(z["slips"]), z["looks"]] for s, z in q["systems"].items()} for q in got["pages"]}
    old = first["pages_one_by_one"]
    differ = {s: {p: {"second": one[p][s], "first": old[p][s]} for p in one if one[p][s] != old[p][s]} for s in WHICH.values()}
    pairs = (("simple", "patram"), ("simple", "ocr tolerant"), ("simple", "patram tolerant"), ("patram tolerant", "ocr tolerant"))
    out = {"what": __doc__.splitlines()[0], "pages": len(one), "recalls": got["recalls"], "printed_rows": got["printed"],
           "total_second": {WHICH[s]: {k: got["total"][s][k] for k in ("slips", "looks")} for s in WHICH},
           "total_first": {s: {"slips": first["systems"][s]["slips"]["count"], "looks": first["systems"][s]["work"]["count"]} for s in WHICH.values()},
           "pages_that_differ": {s: len(x) for s, x in differ.items()}, "differences": differ,
           "tests_second": {f"{WHICH[a]} against {WHICH[b]}": r.tests(got["pages"], a, b)["slips"] for a, b in pairs}}
    to = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results/audit/recompute_main.json"
    to.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "differences"}, indent=1))
