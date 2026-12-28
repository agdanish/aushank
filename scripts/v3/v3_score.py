#!/usr/bin/env python3
"""V3 as a whole against the strongest simple system, on the same pages: what slips by unseen, and what a person has to look at.

  .venv/bin/python scripts/v3/v3_score.py seen           the 100 invented test pages of V1 (seen, bf16)                      development figures
  .venv/bin/python scripts/v3/v3_score.py development    the 60 challenge pages for development (8 bits)                     development figures
  .venv/bin/python scripts/v3/v3_score.py confirm        locked and reserved pages together, once, after the freeze          results/v3/confirm.json, never overwritten

MOCK RECALL: every printed line that can be seen at all is put on a copy of the list with its true batch, one at a time, also a line whose number nobody can read: then the only right answer is to send
a person (to the pack). For invented pages the true number is known. "legible only" gives the same without those lines, as V1 counted.
  slips by      the line is let through or not shown, AND nothing points a person to it: no open place on its row, no page to count. This is what harms
  rows to look  lines sent to a person + open places + for a page that has to be counted, all printed rows of that page. The same count for every system
SYSTEMS
  V3            v3/pipeline.py: thin pages on a white sheet, one look by Patram, plain OCR, account of the page, decide
  simple        the page as it is, one look by Patram, plain OCR; fuzzy match with expiry where a part of the number counts (fo_part); a page is complete when its sums agree OR Patram and OCR have the same
                number of rows, else it is counted
  simple at equal work    simple, its threshold lowered after the fact until a person has at least as many rows to look at as with V3
  careful       the same with record linkage (fo_linkage) and V1's rule: only sums prove that a page is complete
  matching alone (no question of completeness): V3's verdicts ("decide" in the tables: decide, with the simple rule as a second opinion) against fo_part, fo_linkage and near_expiry on V3's own readings
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour")]

import numpy as np                                                                # noqa: E402

from aushank import complete, data, mock                                          # noqa: E402
from aushank import evaluation as ev                                              # noqa: E402
from aushank.backends import Replay                                               # noqa: E402
from aushank.backends.cache import MissingReplies                                 # noqa: E402
from aushank.channel import Channel                                               # noqa: E402
from aushank.match import Matcher, Policy                                         # noqa: E402
from aushank.methods import ALWAYS, BY_NAME, LISTED, NEVER, PART, Method, _edits, _linkage      # noqa: E402
from aushank.reader import Doc, Reader                                            # noqa: E402
from aushank.registry import Registry                                             # noqa: E402
from v3 import challenge, pipeline                                                # noqa: E402
from v3 import decide as d3                                                       # noqa: E402

OUT = ROOT / "results/v3"
TAUS = {"fo_part": -0.2449, "fo_linkage": 3.2542, "near_expiry": -0.9427}         # from the 60 invented calibration pages (results/v3/decide_test.json); decide has its own constant


def _judge(ln, m, bill):
    """What v3/pipeline.py says, in the words of the mock recall: a need above the threshold is a person."""
    v = pipeline.verdict(ln, m, bill)
    need = LISTED if v.listed and v.state != d3.CLEAR and v.score != math.inf else ALWAYS if v.score == math.inf else NEVER if v.score == -math.inf else v.score
    if v.state in (d3.LOOK, d3.CANNOT, d3.STOP) and need != ALWAYS and need < d3.THRESHOLD:
        need = d3.THRESHOLD + 1e-6
    return v.state == d3.STOP, need


RULES = [Method("decide", "V3 decide", "fo", _judge), Method("fo_part", "part rule", "fo", _edits("fo", True, PART)), Method("fo_linkage", "linkage", "fo", _linkage("fo")), BY_NAME["near_expiry"]]
for _m in RULES:
    BY_NAME[_m.name] = _m
TAUS["decide"] = d3.THRESHOLD


def setting():
    p = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
    return Registry.held(ROOT), Channel(), Policy(**p["policy"])


def pages(part: str) -> list[tuple[Doc, dict, Path, str]]:
    """(page, truth, recording, name of the set in it). The truth of a page: {"lines": [...], "family"}."""
    if part == "seen":
        docs = data.picked("synthetic", "test", data.load("synthetic", "test", to="nobody"))
        return [(d, {**d.truth, "family": d.truth["group"]}, ROOT / "results/recordings/synthetic-test.jsonl", "synthetic") for d in docs]
    if part == "reserved":
        import v3_read
        every = {d.doc_id: d for d in data.load("synthetic", "test", to="nobody")}
        return [(every[n], {**every[n].truth, "family": every[n].truth["group"]}, v3_read.tape_file(part), f"v3-{part}") for n, _ in v3_read.docs(part)]
    import make_challenge
    folder = ROOT / f"v3data/challenge-{part}"
    truth = make_challenge.truths(part) if part != "development" else {r["doc_id"]: r["truth"] for r in map(json.loads, (folder / "manifest.jsonl").read_text(encoding="utf-8").splitlines())}
    import v3_read
    names = [json.loads(x) for x in (folder / "manifest.jsonl").read_text(encoding="utf-8").splitlines()] if part == "development" else None
    todo = [(r["doc_id"], folder / r["image"]) for r in names] if names else v3_read.docs(part)
    return [(Doc(n, p), truth[n], ROOT / "v3data/recordings/challenge-development.jsonl" if part == "development" else v3_read.tape_file(part), f"v3-{part}") for n, p in todo]


def lines_of(truth: dict) -> list[dict]:
    """Printed rows as the mock recall wants them. A row that is not visible at all is none."""
    return [{k: x.get(k) for k in ("sno", "product", "expiry", "qty", "amount", "batch")} for x in truth["lines"] if x.get("visible", True) is not False]


def one(d: Doc, truth: dict, tape: Path, name: str, part: str, tools) -> dict | None:
    reg, ch, pol = tools
    box = lambda f: Replay(None, f, "replay")                                      # noqa: E731
    try:
        if part in ("seen", "development"):                                       # not thin: V3 sees the same picture as V1, so the V1 recording answers
            from aushank import page
            thin = min(page.straighten(page.load(d.source))[0].size) < pipeline.THIN
            tape3, set3 = (ROOT / "v3data/recordings/v3-development.jsonl", "v3-development") if thin else (tape, "synthetic" if part == "seen" else "challenge-development")
            tape1, set1 = tape, "synthetic" if part == "seen" else "challenge-development"
        else:
            thin, tape3, set3, tape1, set1 = None, tape, name, tape, name.replace("v3-", "asitis-")
        got = pipeline.read(box(tape3), Doc(d.doc_id, d.source, set3))
        r = Reader(box(tape1), pipeline.config())
        asis = r.read([Doc(d.doc_id, d.source, set1)])[0] if (got.thin or part in ("seen", "development")) else got.reading if not got.turned else None
        if asis is None:                                                          # the simple system does not turn pages: it has the first reading, in which nobody read a line
            r = pipeline.Careful(box(tape3), pipeline.config())
            asis = r.read([Doc(d.doc_id, d.source, set3)])[0]
    except (MissingReplies, FileNotFoundError):
        return None
    t = {"doc_id": d.doc_id, "lines": lines_of(truth)}
    a = pipeline.answer(got, Matcher(reg, ch, pol))
    ghosts = {id(x) for x in a.not_on_paper}
    b3, b1 = got.reading.only("fo"), asis.only("fo")
    kept = d3.join(d3.replace(b3, lines=[x for x in b3.lines if id(x) not in ghosts])) if d3.V3.join else b3
    trials, idle = mock.run(kept, t, [RULES[0]], reg, ch, pol)
    for r_ in RULES[1:]:
        x, y = mock.run(b1, t, [r_], reg, ch, pol)
        trials, idle = trials + x, idle + y
        x, y = mock.run(b3, t, [Method(f"{r_.name}@v3", r_.label, r_.views, r_.judge)], reg, ch, pol)
        trials, idle = trials + x, idle + y
    printed = len(t["lines"])
    f, o = sum("f" in x.views for x in b1.lines), sum("o" in x.views for x in b1.lines)
    sums = bool(b1.lines) and complete.assess(b1).proven
    open_page = {"V3": a.account.count_page, "simple": not (sums or f == o and f > 0), "careful": not sums}
    unread = {i for i, x in enumerate(x for x in truth["lines"] if x.get("visible", True) is not False) if x.get("legible", "yes") != "yes"}
    miss = lambda k: mock.missed([x for x in trials if x.method == k], TAUS[k.split("@")[0]])                    # noqa: E731
    eye = lambda k: int(mock.reviewed([x for x in idle if x.method == k], TAUS[k.split("@")[0]]).sum())          # noqa: E731
    res = {"page": d.doc_id, "part": part, "family": truth["family"], "printed": printed, "recalls": sum(x.method == "decide" for x in trials), "recalls_not_legible": sum(x.method == "decide" and x.line in unread for x in trials), "thin": got.thin, "turned": got.turned, "state": a.account.state,
           "rows_not_on_paper_shown": {"V3": max(0, len(kept.lines) - printed), "simple": max(0, len(b1.lines) - printed)}, "match": {k: [float(miss(k).sum()), eye(k)] for k in sorted({x.method for x in trials})}}
    tr, idl = [x for x in trials if x.method == "fo_part"], [x for x in idle if x.method == "fo_part" and not x.on_list]
    res["simple_needs"] = {"recalls": [[float(x.need), bool(x.stop), bool(x.omitted)] for x in tr], "innocent": [[float(x.need), bool(x.stop)] for x in idl]}
    near = _pointed(a, got, t, trials)
    for s, k in (("V3", "decide"), ("simple", "fo_part"), ("careful", "fo_linkage")):
        tr = [x for x in trials if x.method == k]
        m = miss(k)
        lost = [bool(w) and x.omitted for x, w in zip(tr, m)]
        seen = [open_page[s] or s == "V3" and x.line in near for x in tr]
        slip = [float(w and not (gone and to)) for w, gone, to in zip(m, lost, seen)]
        res[s] = {"slips": sum(slip), "slips_legible": sum(z for z, x in zip(slip, tr) if x.line not in unread), "missed": float(m.sum()), "row_not_shown": sum(lost),
                  "work": eye(k) + (printed if open_page[s] else 0) + (0 if s != "V3" or open_page[s] else len(a.account.places)), "page_to_count": open_page[s]}
    return res


def _pointed(a, got, t, trials) -> set[int]:
    """Printed rows without a shown line to which an open place points. Rows have no pixels in the truth of every set, so the test is by number: the page has at least as many open places as rows not shown."""
    gone = {x.line for x in trials if x.method == "decide" and x.omitted}
    return gone if len([p for p in a.account.places if p.kind in ("row", "room", "page")]) >= len(gone) else set()


def compare(rows: list[dict], a, b, seed: int = 1) -> dict:
    """Page by page: exact sign test, and 95% interval of the difference per 100 recalls from resampling pages."""
    x, y, n = (np.array([f(r) for r in rows], float) for f in (a, b, lambda r: r["recalls"]))
    better, worse = int((x < y - 1e-9).sum()), int((x > y + 1e-9).sum())
    pick = np.random.default_rng(seed).integers(0, len(rows), (4000, len(rows)))
    d = 100 * (x[pick].sum(1) - y[pick].sum(1)) / np.maximum(1, n[pick].sum(1))
    from scipy import stats
    p = float(stats.binomtest(better, better + worse).pvalue) if better + worse else 1.0
    lo, hi = np.quantile(d, [0.025, 0.975])
    return {"first": float(x.sum()), "second": float(y.sum()), "difference_per_100": round(100 * float(x.sum() - y.sum()) / max(1.0, float(n.sum())), 2), "low": round(float(lo), 2), "high": round(float(hi), 2), "pages_better": better, "pages_worse": worse, "p": round(p, 5),
            "verdict": "fewer" if hi < 0 and p < 0.05 else "more" if lo > 0 and p < 0.05 else "no difference shown"}


def equal_work(rows: list[dict]) -> dict:
    """The simple system with its threshold lowered after the fact until it sends at least as many rows to a person as V3 does. It errs in favour of the simple system: it gets the whole step of the threshold
    that reaches V3's number. Fills rows[i]["simple_equal"] with its slips."""
    want = sum(r["V3"]["work"] for r in rows)
    fixed = sum(r["printed"] if r["simple"]["page_to_count"] else 0 for r in rows)
    needs = sorted({n for r in rows for n, stop in r["simple_needs"]["innocent"] if not stop} | {TAUS["fo_part"]}, reverse=True)
    tau = TAUS["fo_part"]
    work = lambda t: fixed + sum(n >= t and not stop for r in rows for n, stop in r["simple_needs"]["innocent"])      # noqa: E731
    for t in needs:
        if t <= TAUS["fo_part"]:
            tau = t
            if work(t) >= want:
                break
    for r in rows:
        r["simple_equal"] = float(sum(not (stop or n >= tau) and not (gone and r["simple"]["page_to_count"]) for n, stop, gone in r["simple_needs"]["recalls"]))
    return {"threshold": tau, "rows_to_look_at": work(tau), "V3_rows_to_look_at": want, "slip_by_unseen": sum(r["simple_equal"] for r in rows)}


def summary(rows: list[dict]) -> dict:
    out = {"pages": len(rows), "recalls": sum(r["recalls"] for r in rows), "of_these_not_legible": sum(r["recalls_not_legible"] for r in rows), "printed_rows": sum(r["printed"] for r in rows), "thin_pages": sum(r["thin"] for r in rows), "turned_pages": sum(r["turned"] for r in rows)}
    for s in ("V3", "simple", "careful"):
        out[s] = {"slip_by_unseen": sum(r[s]["slips"] for r in rows), "of_these_legible": sum(r[s]["slips_legible"] for r in rows), "missed_in_all": sum(r[s]["missed"] for r in rows), "rows_to_look_at": sum(r[s]["work"] for r in rows), "pages_to_count": sum(r[s]["page_to_count"] for r in rows),
                  "pages_without_any_work": sum(r[s]["work"] == 0 for r in rows)}
    out["rows_not_on_paper_shown"] = {s: sum(r["rows_not_on_paper_shown"][s] for r in rows) for s in ("V3", "simple")}
    out["matching_alone"] = {k: {"missed": sum(r["match"][k][0] for r in rows), "eye_checks": sum(r["match"][k][1] for r in rows)} for k in rows[0]["match"]}
    out["tests"] = {f"{what}: V3 against {s}": compare(rows, lambda r, s=s, k=k: r["V3"][k], lambda r, s=s, k=k: r[s][k]) for what, k in (("slips", "slips"), ("work", "work")) for s in ("simple", "careful")}
    out["simple_at_equal_work"] = equal_work(rows)
    out["tests"]["slips: V3 against simple with at least as many rows to look at"] = compare(rows, lambda r: r["V3"]["slips"], lambda r: r["simple_equal"])
    out["tests"]["rows shown that nobody printed: V3 against simple"] = compare(rows, lambda r: r["rows_not_on_paper_shown"]["V3"], lambda r: r["rows_not_on_paper_shown"]["simple"])
    out["slips_of_V3"] = [r["page"] for r in rows if r["V3"]["slips"]]
    out["tests"]["matching alone: decide against fo_part, same readings"] = compare(rows, lambda r: r["match"]["decide"][0], lambda r: r["match"]["fo_part@v3"][0])
    out["by_family"] = {f: {"pages": len(x), "recalls": sum(r["recalls"] for r in x), **{s: [sum(r[s]["slips"] for r in x), sum(r[s]["work"] for r in x)] for s in ("V3", "simple", "careful")}} for f in sorted({r["family"] for r in rows}) if (x := [r for r in rows if r["family"] == f])}
    return out


def main() -> int:
    what = (sys.argv[1:2] or [""])[0]
    parts = {"seen": ["seen"], "development": ["development"], "confirm": ["locked", "reserved"]}.get(what)
    if not parts:
        sys.exit(__doc__)
    out = OUT / {"confirm": "confirm.json"}.get(what, f"system_{what}.json")
    if what == "confirm":
        import v3_lock
        v3_lock.must_fit()
        if out.exists():
            sys.exit("REFUSED: scored already. The result stands")
    tools, rows, gone = setting(), [], []
    for part in parts:
        for d, truth, tape, name in pages(part):
            r = one(d, truth, tape, name, part, tools)
            (rows if r else gone).append(r or f"{part}:{d.doc_id}")
    if not rows:
        sys.exit("nothing is recorded")
    r = {"what": __doc__.splitlines()[0], "kind": "confirmation on pages nobody had seen" if what == "confirm" else "development: these pages were seen while V3 was made", "not_read": gone,
         "all": summary(rows), **({p: summary(x) for p in parts if (x := [r for r in rows if r["part"] == p])} if len(parts) > 1 else {}), "pages": rows}
    OUT.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=1), encoding="utf-8")
    s = r["all"]
    print(json.dumps({k: v for k, v in s.items() if k not in ("by_family", "tests", "simple_needs")}, indent=1))
    for k, v in s["tests"].items():
        print(k, v)
    for k, v in s["by_family"].items():
        print(f"{k:16s}", v)
    print("not read:", len(gone), gone[:6])
    return 0


if __name__ == "__main__":
    sys.exit(main())
