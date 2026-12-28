#!/usr/bin/env python3
"""V4 is chosen here: which places need a second witness. Exploratory, on pages that were all seen before.

  .venv/bin/python scripts/v4/v4_dev.py cache tuning calibration development      readings and ink of each page, kept outside the repository
  .venv/bin/python scripts/v4/v4_dev.py where tuning                              what V3's looks are about
  .venv/bin/python scripts/v4/v4_dev.py choose                                    all variants on the three sets of choice           results/v4/dev.json
  .venv/bin/python scripts/v4/v4_dev.py report                                    the chosen one, once, on blind and seen            the same file

Sets. tuning, blind: the real masked bills of V1, ONLY those that passed the privacy gate (results/rigour/v1_gate.json: order of the person, 27 December 08:00), blind without the doubled label rows.
calibration, seen: 60 and 100 invented pages of V1. development: 60 invented challenge pages. Replies are the recorded ones, no model is called.

RULE OF CHOICE, written before any variant was scored: among the variants
  1. whose slips are not above V3's on each of tuning, calibration, development (the lower of V3's two counts, see below),
  2. that still notice on each of the three sets at least as many injected priced double skips as "sums or same count",
take the one with the fewest looks over the three sets together; at a tie the fewest on tuning, then the one that notices more injected skips, then the one with fewer switches.

Counts of V3. "V3" is what v3/pipeline.py really answers. "V3, as its scorer counts" is what scripts/v3/v3_score.py makes of it: that scorer means to leave out the lines that V3 does not show, but it
compares id() of objects from two different copies of the reading, so none is ever left out, and a line that V3 dropped counts there as shown.
What happened before the table that stands in the result file: a first run of "choose" used a memo with id() of its own and was wrong. A second one was right but took a dropped line for a slip even where V3
asks about it, and its variants could still be "accounted for" on a page without a single placed line. Both tables were thrown away; both chose "witness". The rule of choice was not changed, but for the
stricter limit for slips. One report was begun
with the second state and stopped when the task was changed: its table for blind had gone to a log, which was deleted unread. seen was not scored.

Slips and looks are counted as in scripts/v3/v3_score.py: a slip is a listed batch that is let through, or not
shown while nothing asks a person about it; looks are lines for a person + open places + all
rows of a page that has to be counted.
Injections. Each printed row that some reader shows is taken out of both readers, one at a time; the picture keeps it. Noticed: the page is not called complete. new: it is noticed although the page was
complete before, so the injection itself was seen. "ink lost too": the detector of rows loses it as well and no print is left in the space. "free": the row costs nothing and the printed totals are the
sum of the others (pages whose sum proves them).
"""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import sys
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour")]

import v3_score as s                                                              # noqa: E402

from aushank import codes, complete, data, mock, page, parse                      # noqa: E402
from aushank.backends import Replay                                               # noqa: E402
from aushank.channel import Channel                                               # noqa: E402
from aushank.match import Matcher, Policy                                         # noqa: E402
from aushank.methods import ALWAYS, LISTED, NEVER, PART, Method, _edits           # noqa: E402
from aushank.reader import Doc, Reader                                            # noqa: E402
from aushank.registry import Registry                                             # noqa: E402
from v3 import decide as d3                                                       # noqa: E402
from v3 import pipeline as p3                                                     # noqa: E402
from v4 import ledger as l4                                                       # noqa: E402
from v4 import pipeline as p4                                                     # noqa: E402

OUT, CACHE = ROOT / "results/v4/dev.json", Path(os.environ.get("AUSHANK_V4_CACHE") or Path(tempfile.gettempdir()) / "aushank-v4")
CHOICE, REPORT = ("tuning", "calibration", "development"), ("blind", "seen")
R = l4.Rule
VARIANTS = {                                                                      # written down before the first score
    "witness": R(room="witness"),
    "own_step": R(own_step=True),
    "settled": R(settled=True),
    "batch": R(ocr_batch=True),
    "witness+batch": R(room="witness", ocr_batch=True),
    "witness+batch+settled": R(room="witness", ocr_batch=True, settled=True),
    "witness+batch+settled+row_like": R(room="witness", ocr_batch=True, settled=True, row_like=True),
    "print+batch+row_like": R(room="print", ocr_batch=True, row_like=True),
}
VARIANTS = {n: replace(r, unplaced="shown") for n, r in VARIANTS.items()}         # a repair, the same for all, made after a first scoring run showed that V3 drops lines (see "counts of V3")
VARIANTS["witness, asked"] = R(room="witness", unplaced="asked")                  # the ninth: the other way to treat such a line, on the simplest variant. Written down before it was scored
V3RULE = R()
AS_SCORED = "V3, as its scorer counts"
TAU_BILLS = -0.22236180904522485                                                  # the simple rule's own threshold for real bills, as in scripts/v3/v3_on_bills.py


# ---- pages -----------------------------------------------------------------------------------------
def pages(key):
    """(page, printed lines, recording for V3, name in it, recording as it is, name in it)"""
    rec = ROOT / "results/recordings"
    if key in ("tuning", "blind"):
        ok = json.loads((ROOT / "results/rigour/v1_gate.json").read_text(encoding="utf-8"))["pages"]
        twice = json.loads((ROOT / "results/rigour/method_rescore.json").read_text(encoding="utf-8"))["phantom_rows"]
        tape = rec / ("bills-blind.jsonl" if key == "blind" else "bills-dev-holdout.jsonl")
        for split in ("blind",) if key == "blind" else ("dev", "holdout"):
            for d in data.load("bills", split, to="nobody"):
                if d.truth["lines"] and ok[d.doc_id]["pass"]:
                    yield d, [x for i, x in enumerate(d.truth["lines"]) if i + 1 not in twice.get(d.doc_id, [])], None, None, tape, "bills"
    elif key in ("calibration", "seen"):
        split = "calibration" if key == "calibration" else "test"
        for d in data.picked("synthetic", split, data.load("synthetic", split, to="nobody")):
            if d.truth["lines"]:
                yield d, s.lines_of(d.truth), None, None, rec / f"synthetic-{split}.jsonl", "synthetic"
    else:
        for d, t, tape, _ in s.pages("development"):
            yield d, s.lines_of(t), ROOT / "v3data/recordings/v3-development.jsonl", "v3-development", tape, "challenge-development"


def cache(key):
    CACHE.mkdir(parents=True, exist_ok=True)
    out, gone = [], []
    for d, lines, tape3, set3, tape1, set1 in pages(key):
        try:
            asis = Reader(Replay(None, tape1, "replay"), p3.config()).read([Doc(d.doc_id, d.source, set1)])[0].only("fo")
            thin = min(page.straighten(page.load(d.source))[0].size) < p3.THIN
            got = p3.read(Replay(None, tape3 if thin and tape3 else tape1, "replay"), Doc(d.doc_id, d.source, set3 if thin and set3 else set1))
            if thin and not tape3:
                raise FileNotFoundError("thin, and no reply on a sheet")
        except Exception as e:                                                    # noqa: BLE001  a page without its replies is left out and named
            gone.append([d.doc_id, type(e).__name__])
            continue
        out.append({"doc_id": d.doc_id, "lines": lines, "b": got.reading.only("fo"), "asis": asis, "ink": p4.ink_of(got), "thin": got.thin, "turned": got.turned})
    (CACHE / f"{key}.pkl").write_bytes(pickle.dumps({"pages": out, "left_out": gone}))
    print(key, len(out), "pages, left out:", gone)


def load(key):
    return pickle.loads((CACHE / f"{key}.pkl").read_bytes())                      # noqa: S301  written by this script a moment ago


def tools(key):
    if key in ("tuning", "blind"):
        c = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
        return Registry.held(ROOT, old_bills=True), Channel.load(ROOT / c["channel"]) if c["channel"] else Channel(), Policy(**c["policy"])
    return s.setting()


# ---- scoring ---------------------------------------------------------------------------------------
def judge(rule, bare=frozenset()):
    def f(ln, m, bill):
        v = p4.final(ln, m, bill, rule, bare)
        need = LISTED if v.listed and v.state != d3.CLEAR and v.score != float("inf") else ALWAYS if v.score == float("inf") else NEVER if v.score == float("-inf") else v.score
        if v.state in (d3.LOOK, d3.CANNOT, d3.STOP) and need != ALWAYS and need < d3.THRESHOLD:
            need = d3.THRESHOLD + 1e-6
        return v.state == d3.STOP, need
    return f


def count(key, trials, idle, tau):
    w = [bool(x) for x in mock.missed(trials, tau)]
    return w, int(mock.reviewed(idle, tau).sum())


def system(x, rule, t, all_shown=False):
    """One page with one rule: slips, looks."""
    reg, ch, pol = t
    n, truth = len(x["lines"]), {"doc_id": x["doc_id"], "lines": x["lines"]}
    a = p4.settle(x["b"], x["ink"], Matcher(reg, ch, pol), rule, x["thin"], x["turned"])
    kept = d3.join(x["b"]) if all_shown else replace(x["b"], lines=[q for q, _ in a.lines])      # the lines of the answer itself
    bare = p4.nothing_under(x["b"], a.account, rule)
    key = (x["doc_id"], repr([sorted((k, sorted((c, z.value) for c, z in v.cells.items())) for k, v in q.views.items()) for q in kept.lines]), rule.ocr_batch,      # never id(): Python uses one again
           repr([(q.best("product"), q.best("batch"), q.best("amount")) for q in kept.lines if "f" in q.views and id(q.views["f"]) in bare]))
    if key not in _DONE:
        tr, idle = mock.run(kept, truth, [Method("v4", "", "fo", judge(rule, bare))], reg, ch, pol)
        _DONE[key] = tr, count(key, tr, idle, d3.THRESHOLD)
    tr, (miss, eye) = _DONE[key]
    gone = {q.line for q in tr if q.omitted}
    if all_shown:                                                                 # as the frozen scorer: the number of places against the number of rows
        near = gone if len([p for p in a.account.places if p.kind in ("row", "room", "page")]) >= len(gone) else set()
    else:                                                                         # a line that was read but is not shown: is there a question about this very line? One that nobody read: is there a place for it?
        read = mock.pairs(mock.truth_lines(truth), mock.shown_lines(x["b"].lines, "fo"))
        about = {p.line for p in a.account.places if p.kind == "line"}
        near = {i for i in gone if read.get(i) in about and i in read}
        unread = {i for i in gone if i not in read}
        near |= unread if len([p for p in a.account.places if p.kind in ("row", "room")]) >= len(unread) else set()
    slips = [q.line for q, w in zip(tr, miss) if w and not (q.omitted and (a.account.count_page or q.line in near))]
    eye -= sum(v.state == d3.CANNOT and not v.on_paper and any(p.kind == "line" and x["b"].lines[p.line].views.get("f") is ln.views.get("f") for p in a.account.places) for ln, v in a.lines)   # one question, not two
    return {"slips": len(slips), "looks": eye + (n if a.account.count_page else len(a.account.places)), "eye": eye, "places": Counter("page" if p.kind == "page" else p.kind for p in a.account.places),
            "count": a.account.count_page, "open": a.account.state != l4.v3.ACCOUNTED, "hidden": len(gone & set(mock.pairs(mock.truth_lines(truth), mock.shown_lines(x["b"].lines, "fo")))), "false_lines": max(0, len(kept.lines) - n)}


_DONE: dict = {}


def whole(b) -> bool:
    """The simple rule: the sums agree, or Patram and OCR have the same number of rows."""
    f, o = sum("f" in q.views for q in b.lines), sum("o" in q.views for q in b.lines)
    return bool(b.lines) and complete.assess(b).proven or f == o and f > 0


def simple(x, t, tau):
    reg, ch, pol = t
    n = len(x["lines"])
    tr, idle = mock.run(x["asis"], {"doc_id": x["doc_id"], "lines": x["lines"]}, [Method("fo_part", "", "fo", _edits("fo", True, PART))], reg, ch, pol)
    miss, eye = count("", tr, idle, tau)
    ok = whole(x["asis"])
    return {"slips": sum(w and not (q.omitted and not ok) for q, w in zip(tr, miss)), "looks": eye + (0 if ok else n), "eye": eye, "count": not ok, "open": not ok, "places": Counter(), "hidden": 0, "false_lines": max(0, len(x["asis"].lines) - n)}


def holes(x):
    """The reading without one printed row, one at a time: (reading, ink, kind)"""
    b, k = x["b"], x["ink"]
    tl, shown = mock.truth_lines({"lines": x["lines"]}), mock.shown_lines(b.lines, "fo")
    at = mock.pairs(tl, shown)
    if len(tl) < 2:
        return
    ground, stand = l4.v3.claims(k.v3, b.lines)
    c = complete.assess(b)
    for i, j in sorted(at.items()):
        band = ground[stand[j].row].band if stand[j].row is not None else None
        same = {q for q, ln in enumerate(b.lines) if q != j and q not in at.values() and codes.batch(ln.best("batch")) and codes.batch(ln.best("batch")) == codes.batch(b.lines[j].best("batch"))}
        gone = {j} | same | {s_.index for s_ in stand if s_.row is None and s_.index not in at.values() and abs(s_.index - j) == 1}      # the other half of a row that the readers did not pair
        left = replace(b, lines=[replace(ln, index=0) for q, ln in enumerate(b.lines) if q not in gone], rows_in_reply=b.rows_in_reply - sum("f" in b.lines[q].views for q in gone))
        left.lines = [replace(ln, index=q) for q, ln in enumerate(left.lines)]
        priced = parse.money(x["lines"][i].get("amount")) != 0
        if priced:
            yield "priced", left, k
        paid = [parse.money(ln.best("amount")) for ln in left.lines]
        free = replace(left, printed_amounts=[round(sum(paid), 2)], class_amounts=[], loose_amounts=[]) if c.proven and "sum" in c.by and paid and None not in paid else None
        if free:
            yield "free", free, k
        if band in k.v3.rows and len(k.v3.rows) > 1:
            rows = [r for r in k.v3.rows if r != band]
            v = replace(k.v3, rows=rows, step=l4.v3._step(rows), beside=[])
            lost = l4.Ink(v, [(q, dict(k.space).get(q, 0.0)) for q in l4.v3._rooms(v, [l4.v3.RowOfInk(r) for r in rows])], k.like)
            if priced:
                yield "priced, ink lost too", left, lost
            if free:
                yield "free, ink lost too", free, lost


def like_the_frozen_score(got, rows):
    """On the development pages the frozen scorer of V3 has a result for each page (results/v3/system_development.json). This file must give the same for V3 and for the simple rule."""
    want = {r["page"]: r for r in json.loads((ROOT / "results/v3/system_development.json").read_text(encoding="utf-8"))["pages"]}
    bad = [(x["doc_id"], n, r["slips"], r["looks"], w["slips"], w["work"]) for n, z in ((AS_SCORED, "V3"), ("simple", "simple")) for x, r in zip(got["pages"], rows[n]) for w in [want[x["doc_id"]][z]]
           if (r["slips"], r["looks"]) != (w["slips"], w["work"])]
    if bad:
        sys.exit(f"this scorer and the frozen one differ: {bad}")
    print("the same as the frozen scorer of V3 on all", len(got["pages"]), "development pages")


def score(key, rules):
    t, got = tools(key), load(key)
    per, inj = {n: [] for n in ("simple", AS_SCORED, *rules)}, {n: defaultdict(Counter) for n in ("simple", *rules)}
    for x in got["pages"]:
        per["simple"].append(simple(x, t, TAU_BILLS if key in ("tuning", "blind") else s.TAUS["fo_part"]))
        per[AS_SCORED].append(system(x, V3RULE, t, True))
        for n, r in rules.items():
            per[n].append(system(x, r, t))
        for kind, b, k in holes(x):
            for n in inj:
                seen = not whole(b) if n == "simple" else l4.account(b, k, rules[n]).state != l4.v3.ACCOUNTED
                c = inj[n][kind]
                c["cases"] += 1
                c["noticed"] += seen
                c["new"] += seen and not per[n][-1]["open"]
                c["on_a_page_that_was_complete"] += not per[n][-1]["open"]
    if key == "development":
        like_the_frozen_score(got, per)
    n_rows = sum(len(x["lines"]) for x in got["pages"])
    out = {"pages": len(got["pages"]), "left_out": got["left_out"], "printed_rows": n_rows, "systems": {}}
    for n, rs in per.items():
        out["systems"][n] = {"slips": sum(r["slips"] for r in rs), "looks": sum(r["looks"] for r in rs), "looks_per_100_rows": round(100 * sum(r["looks"] for r in rs) / n_rows, 1), "lines_to_a_person": sum(r["eye"] for r in rs),
                             "places": dict(sum((r["places"] for r in rs), Counter())), "pages_to_count": sum(r["count"] for r in rs), "pages_without_any_work": sum(r["looks"] == 0 for r in rs), "lines_shown_that_nobody_printed": sum(r["false_lines"] for r in rs),
                             "printed_lines_read_but_not_shown": sum(r["hidden"] for r in rs), "pages_with_a_slip": [x["doc_id"] for x, r in zip(got["pages"], rs) if r["slips"]], "injected": {k: dict(c) for k, c in inj[n].items()} if n in inj else {}}
    return out


def show(key, o):
    print(f"== {key}: {o['pages']} pages, {o['printed_rows']} rows, left out {o['left_out']}")
    for n, r in o["systems"].items():
        print(f"  {n:32s} slips {r['slips']} hidden {r['printed_lines_read_but_not_shown']} looks {r['looks']:3d} ({r['looks_per_100_rows']}/100) lines {r['lines_to_a_person']} {r['places']} count {r['pages_to_count']} | noticed", {k: f"{c['noticed']}/{c['cases']}" for k, c in r["injected"].items()})


def chosen(sets):
    ok = []
    for n, r in VARIANTS.items():
        x = {k: sets[k]["systems"] for k in CHOICE}
        fine = all(x[k][n]["slips"] <= min(x[k]["V3"]["slips"], x[k][AS_SCORED]["slips"]) and x[k][n]["injected"].get("priced", {}).get("noticed", 0) >= x[k]["simple"]["injected"].get("priced", {}).get("noticed", 0) for k in CHOICE)
        if fine:
            ok.append((sum(x[k][n]["looks"] for k in CHOICE), x["tuning"][n]["looks"], -sum(c["noticed"] for k in CHOICE for c in x[k][n]["injected"].values()), sum(v != d for v, d in zip(asdict(r).values(), asdict(V3RULE).values())), n))
    return min(ok)[-1] if ok else None, [list(q) for q in sorted(ok)]


def sha(*files):
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in files}


def main():
    what, keys = (sys.argv[1:2] or [""])[0], sys.argv[2:]
    if what == "cache" and keys and not set(keys) - set(CHOICE + REPORT):
        for k in keys:
            cache(k)
    elif what == "where":
        for k in keys:
            t, m = tools(k), None
            m = Matcher(*t)
            for x in load(k)["pages"]:
                a = p4.settle(x["b"], x["ink"], m, V3RULE)
                look = [(v.state, v.reasons[0][:70], {q: (z.get("product"), z.get("batch"), z.cells["batch"].mark if "batch" in z.cells else None) for q, z in ln.views.items()}) for ln, v in a.lines if v.state in (d3.LOOK, d3.CANNOT)]
                if a.account.places or look:
                    print(x["doc_id"], "n", len(x["lines"]), "f", sum("f" in q.views for q in x["b"].lines), "o", sum("o" in q.views for q in x["b"].lines), a.account.arithmetic["by"], [(p.kind, p.box[1::2]) for p in a.account.places],
                          "rows", x["ink"].v3.rows[:4], "head", x["ink"].v3.head, "step", x["ink"].v3.step, "space", [(q, round(z, 2)) for q, z in x["ink"].space], look)
    elif what == "choose":
        out = {"what": __doc__.splitlines()[0], "kind": "exploratory, all pages seen before", "rule_of_choice": __doc__.split("RULE OF CHOICE, ")[1].split("\n\n")[0], "code": sha("v4/ledger.py", "v4/pipeline.py", "scripts/v4/v4_dev.py"),
               "variants": {n: asdict(r) for n, r in VARIANTS.items()}, "sets": {}}
        for k in CHOICE:
            out["sets"][k] = score(k, {"V3": V3RULE, **VARIANTS})
            show(k, out["sets"][k])
        out["chosen"], out["order"] = chosen(out["sets"])
        print("chosen:", out["chosen"], out["order"])
        OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    elif what == "report":
        out = json.loads(OUT.read_text(encoding="utf-8"))
        if "report" in out:
            sys.exit("REFUSED: reported already. The result stands")
        name = out["chosen"]
        if p4.CHOSEN != VARIANTS[name]:
            sys.exit(f"v4/pipeline.py does not run the chosen variant {name}")
        out["report"] = {"code": sha("v4/ledger.py", "v4/pipeline.py", "scripts/v4/v4_dev.py")}
        for k in REPORT:
            out["report"][k] = score(k, {"V3": V3RULE, "V4": VARIANTS[name]})
            show(k, out["report"][k])
        OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
