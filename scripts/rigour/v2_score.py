#!/usr/bin/env python3
"""The one scoring run of V2, by docs/rigour/V2_CONFIRMATION_PROTOCOL.md. The V1 code scores; this file only chooses the bills, the thresholds and the order of the tests.

  python scripts/rigour/v2_score.py --check-v1     the same way on the V1 bills with their frozen labels: has to give the misses and eye checks of results/summary.json, and the rival's of agent 5
  python scripts/rigour/v2_score.py                once, after the labels are final and committed: results/rigour/v2_results.json. It never overwrites that file
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/rigour")]

import numpy as np                                                                # noqa: E402

from aushank import codes, complete, data, mock, parse                            # noqa: E402
from aushank import evaluation as ev                                              # noqa: E402
from aushank.backends import Replay                                               # noqa: E402
from aushank.backends.cache import MissingReplies                                 # noqa: E402
from aushank.channel import Channel                                               # noqa: E402
from aushank.match import Matcher, Policy                                         # noqa: E402
from aushank.methods import BY_NAME, FIRST, PART, Method, _edits, _linkage, second_look               # noqa: E402
from aushank.reader import Config, Reader                                         # noqa: E402
from aushank.registry import Registry                                             # noqa: E402

V1 = ["plain", "near_expiry", "near_or_unsure", "disagree", "ocr", "ocr_part", "lean"]
NEW = [Method("fo_linkage", "One look + OCR, record linkage", "fo", _linkage("fo"), looks="1 look + OCR"), Method("fo_part", "One look + OCR, fuzzy match + expiry, a part of the OCR number counts", "fo", _edits("fo", True, PART), looks="1 look + OCR")]
NEW_TAUS = {"fo_linkage": 4.073154679626678, "fo_part": -0.22236180904522485}     # from the 64 calibration bills of V1 alone (results/rigour/baseline_simple_once.json, thresholds)
SEQUENCE = ["plain", "near_expiry", "fo_linkage"]                                 # each is a test only if the one before it said "fewer"
FEWEST, OUT = 100, ROOT / "results/rigour/v2_results.json"


def key(lines) -> tuple:
    return tuple(sorted((codes.batch(x.get("batch")) or "", codes.expiry(x.get("expiry")) or "", str(parse.money(x.get("amount")))) for x in lines))


def score(docs, readings) -> dict:
    cfg = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
    reg, ch, pol = Registry.held(ROOT, old_bills=True), Channel.load(ROOT / cfg["channel"]) if cfg["channel"] else Channel(), Policy(**cfg["policy"])
    for m in NEW:
        BY_NAME[m.name] = m
    methods = [BY_NAME[n] for n in V1] + NEW
    old = json.loads((ROOT / "results/summary.json").read_text(encoding="utf-8"))["sets"]["bills"]["methods"]
    taus = {**{n: old[n]["threshold"] for n in V1}, **NEW_TAUS}
    trials, idle = ev.collect(readings, docs, reg, ch, pol, methods, workers=1)
    out = {"bills": len(docs), "lines": sum(len(d.truth["lines"]) for d in docs), "thresholds_from_V1": taus}
    tab = ev.table(trials, idle, taus, methods)
    out["methods"] = {k: {a: b for a, b in v.items() if a not in ("against", "described")} for k, v in tab.items()}
    bills = sorted({x.doc_id for x in [*trials, *idle]})
    per = {m.name: ev._per_bill([t.doc_id for t in trials if t.method == m.name], mock.missed([t for t in trials if t.method == m.name], taus[m.name]), bills) for m in methods}
    pick = np.random.default_rng(1).integers(0, len(bills), (4000, len(bills)))
    out["app_against"] = {n: ev.paired(*per["lean"], *per[n], pick) for n in per if n != "lean"}
    group = {d.doc_id: d.truth["group"] for d in docs}
    out["app_against_by_supplier"] = {n: ev.regrouped(trials, taus, group, name=n) for n in SEQUENCE}
    said, go = [], len(docs) >= FEWEST
    for n in SEQUENCE:
        v = out["app_against"][n]["verdict"] if go else "not tested"
        said.append({"against": n, "label": BY_NAME[n].label, "verdict": v})
        go = go and v == "fewer"
    out["tests_in_order"] = said
    m = Matcher(reg, ch, pol)
    out["rows"] = ev.rows_check(readings, docs, m)
    count = Counter()
    for b, d in zip(readings, docs):                                              # the plain rule for missing lines, described only
        f, o, printed = sum("f" in x.views for x in b.lines), sum("o" in x.views for x in b.lines), len(d.truth["lines"])
        count["one look has as many rows as printed"] += f == printed
        count["fewer"] += f < printed
        count["more"] += f > printed
        count["same number, OCR has another"] += f == printed and o != f
        count["fewer, OCR has the same"] += f < printed and o == f
        count["same number, arithmetic of the app does not prove it"] += f == printed and not (bool(b.lines) and complete.assess(b.only("f")).proven)
    out["row_counts_of_one_look"] = dict(count)
    app = Counter()                                                               # the same by number alone for what the app shows and says
    for b, d in zip(readings, docs):
        use = "fspo" if second_look(m, b) else FIRST
        mine = b.only(use)
        shown, printed, sure = len(mock.shown_lines(mine.lines, use)), len(d.truth["lines"]), bool(mine.lines) and complete.assess(mine).proven
        app[("as many rows as printed" if shown == printed else "fewer rows" if shown < printed else "more rows") + (", says the lines look complete" if sure else ", asks a person to count")] += 1
    out["row_counts_of_the_app"] = dict(app)
    out["failures_of_the_app"] = ev.failures(trials, taus, docs, readings)
    return out


def read(docs, tape: Path, extra: dict) -> tuple[list, list, list]:
    cfg, got, have, gone = Config(**json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8")), **extra), [], [], []
    box = Replay(None, tape, "replay")
    for d in docs:
        try:
            got += Reader(box, cfg).read([d])
            have.append(d)
        except MissingReplies:
            gone.append(d.doc_id)
    return have, got, gone


def thin(docs) -> list[str]:
    """Pages whose straightened picture is under 112 pixels on one side. Patram takes such a picture in as one small tile (agent 4, results/rigour/patram_pixels.json). Counted, not left out."""
    from PIL import Image

    from aushank import page
    return [d.doc_id for d in docs if min(page.straighten(Image.open(d.source).convert("RGB"))[0].size) < 112]


def main() -> int:
    if "--check-v1" in sys.argv:
        docs = data.load("bills", "blind", to="nobody")
        have, got, gone = read(docs, ROOT / "results/recordings/bills-blind.jsonl", {"ask_doubt": True, "ask_raw": True})
        keep = [i for i, d in enumerate(have) if d.truth["lines"]]
        r = score([have[i] for i in keep], [got[i] for i in keep])
        old = json.loads((ROOT / "results/summary.json").read_text(encoding="utf-8"))["sets"]["bills"]["methods"]
        bad = [n for n in V1 if any(r["methods"][n][k] != old[n][k] for k in ("missed_lines", "eye_checks", "lines"))]
        print({n: (v["missed_lines"], v["eye_checks"]) for n, v in r["methods"].items()}, "| differs from V1:", bad or "none", "| missing:", gone or "none")
        print(r["row_counts_of_the_app"], r["row_counts_of_one_look"], r["app_against"]["near_expiry"])
        return 1 if bad or (r["methods"]["fo_linkage"]["missed_lines"], r["methods"]["fo_linkage"]["eye_checks"]) != (10, 2) else 0
    import v2_lock
    v2_lock.must_fit()
    final = ROOT / "v2/labels/final.json"
    if OUT.exists():
        sys.exit("REFUSED: V2 has been scored. The result stands")
    if subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "HEAD", "--", str(final)]).returncode or subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch", str(final)], capture_output=True).returncode:
        sys.exit("REFUSED: the final labels are not committed")
    typed = json.loads(final.read_text(encoding="utf-8"))["bills"]
    docs, left, seen = [], {}, {key(r["truth"]["lines"]): r["doc_id"] for r in data.rows("bills") if r["truth"]["lines"]}
    for d in sorted(data.load("bills", "blind", root=ROOT / "v2", to="nobody"), key=lambda d: d.doc_id):
        t = typed.get(d.doc_id)
        if t is None or t["other"] == "unusable" or not t["lines"]:
            left[d.doc_id] = "not typed" if t is None else "no bill with products"
            continue
        d.truth["lines"] = [{"sno": None, "product": None, "batch": None if q or not b else b, "expiry": e or None, "qty": None, "amount": a or None} for b, e, a, q in t["lines"]]
        d.truth["labels"] = f"typed by {t['by']}"
        k = key(d.truth["lines"])
        if k in seen:
            left[d.doc_id] = f"the same lines as {seen[k]}"
            continue
        seen[k] = d.doc_id
        docs.append(d)
    have, got, gone = read(docs, ROOT / "v2/recordings/bills-blind.jsonl", {})
    left |= {i: "not read in time" for i in gone}
    r = {"what": "V2: the V1 method, unchanged, on new real bills of the same source. Patram with 8-bit weights on a processor.", "frozen_by": hashlib.sha256((ROOT / "docs/rigour/V2_LOCKS.json").read_bytes()).hexdigest(),
         "labels_sha256": hashlib.sha256(final.read_bytes()).hexdigest(), "recording_sha256": hashlib.sha256((ROOT / "v2/recordings/bills-blind.jsonl").read_bytes()).hexdigest(),
         "left_out": left, "thin_pages": thin(have), "labels": dict(Counter(d.truth["labels"] for d in have)), **score(have, got)}
    two = [i for i, d in enumerate(have) if d.truth["labels"] != "typed by one"]
    if 20 <= len(two) < len(have):
        r["only_bills_typed_by_two"] = {k: v for k, v in score([have[i] for i in two], [got[i] for i in two]).items() if k in ("bills", "lines", "methods", "app_against", "tests_in_order")}
    ev.dump(r, OUT)
    print(json.dumps({k: r[k] for k in ("bills", "lines", "tests_in_order", "app_against", "row_counts_of_one_look", "row_counts_of_the_app", "rows")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
