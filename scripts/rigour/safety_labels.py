"""Do the 9 "skipped lines" of the blind bills exist on the paper? Exploratory, after the results were seen.

Four counts of the rows on every blind page are laid side by side:
  checked   data/labels/checked/blind.csv, the labels of the report (rows marked "drop" left out)
  eye       data/labels/draft2/blind.csv, a separate reader, committed 25 December (8695241), before the freeze and before Patram saw a page
  picture   SEEN below: rows counted by this audit on the masked pictures, 27 December, after the results. Not blind
  geometry  rows of print that the frozen code found in the picture (reading.counted_rows)
A checked row is called a phantom when it came from the draft source "named by the public labels, not found by OCR" and the page has fewer rows than labels by three counts.
Then the frozen scoring is repeated without the phantom rows, with the thresholds of the report. The labels and the report are not touched.
"""
from __future__ import annotations

import copy
import csv
from collections import defaultdict

from safety_common import ROOT, SETS, json, matcher_parts, replay, write
from aushank import codes, evaluation as ev, mock

SEEN = {"001": 2, "002": 6, "003": 1, "005": 2, "006": 2, "007": 1, "008": 4, "009": 2, "010": 1, "013": 1, "015": 3, "016": 2, "019": 4, "020": 1, "021": 1, "024": 6, "025": 1, "026": 1, "027": 1, "028": 4,
        "029": 1, "030": 1, "031": 2, "033": 1, "035": 4, "036": 3, "038": 2, "040": 1, "041": 1, "042": 3, "046": 1, "048": 7, "049": 7, "050": 1, "051": 2, "052": 2, "053": 2, "054": 7, "055": 2, "056": 2,
        "058": 3, "059": 4, "060": 1, "062": 1, "064": 6, "066": 2, "067": 2, "068": 1, "069": 1, "070": 1, "071": 6, "072": 2, "075": 2, "076": 3, "078": 2, "079": 4, "080": 1, "081": 3, "082": 1, "083": 1,
        "084": 1, "085": 7, "086": 2, "087": 1, "090": 1, "092": 2, "094": 1, "095": 4}


def table(path):
    out = defaultdict(dict)
    with open(ROOT / path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["bill_id"]][int(r["line"])] = r
    return out


def phantoms():
    """{bill: [position in truth["lines"], ...]} of the label rows that no count of the page supports."""
    checked, first, eye = table("data/labels/checked/blind.csv"), table("data/labels/draft/blind.csv"), table("data/labels/draft2/blind.csv")
    out = {}
    for b, rows in checked.items():
        kept = [k for k in sorted(rows) if (rows[k]["legible"] or "yes") != "drop"]
        n = SEEN[b[-3:]]
        if len(kept) > n and len(eye[b]) == n:
            lost = [i for i, k in enumerate(kept) if "not found by OCR" in first[b].get(k, {}).get("source", "")]
            assert len(kept) - len(lost) == n, b
            out[b] = lost
    return out


def score(docs, got, keep=lambda d, i: True, fix=None):
    """The frozen scoring of the blind bills with the thresholds of the report, on all label rows or a part of them."""
    docs = copy.deepcopy(docs)
    for d in docs:
        d.truth["lines"] = [{**x, **((fix or {}).get((d.doc_id, i)) or {})} for i, x in enumerate(d.truth["lines"]) if keep(d, i)]
    reg, ch, policy = matcher_parts("bills:blind")
    s = json.loads((ROOT / "results/summary.json").read_text(encoding="utf-8"))
    taus = {k: v["threshold"] for k, v in s["sets"]["bills"]["methods"].items()}
    ms = [m for m in ev.METHODS if m.name in taus]
    trials, idle = ev.collect(got, docs, reg, ch, policy, ms)
    t = ev.table(trials, idle, taus, ms)
    from aushank.match import Matcher
    a = t[ev.APP]["against"][ev.REFERENCE]
    return {"labelled_rows": sum(len(d.truth["lines"]) for d in docs), "batch_numbers": t[ev.APP]["lines"],
            "missed": {k: {"lines": v["missed_lines"], "per_100": v["missed_per_100"], "low": v["missed_low"], "high": v["missed_high"], "eye_checks_per_100": v["eye_checks_per_100"], "omitted_per_100": v["dropped_per_100"]} for k, v in t.items()},
            "ours_against_reference": {k: a[k] for k in ("difference", "low", "high", "bills_better", "bills_worse", "p")},
            "rows_check": ev.rows_check(got, docs, Matcher(reg, ch, policy)),
            "failures": [{k: f[k] for k in ("doc_id", "line", "batch", "why", "read")} for f in ev.failures(trials, taus, docs, got)],
            "fields": {k: {a: v.get(a) for a in ("batch", "expiry", "qty", "amount", "lines_found", "lines_invented")} for k, v in ev.fields(got, docs).items()}}


def main():
    docs, got, _ = replay("bills:blind")
    checked, first, eye = table("data/labels/checked/blind.csv"), table("data/labels/draft/blind.csv"), table("data/labels/draft2/blind.csv")
    ph, pages = phantoms(), []
    for d, b in zip(docs, got):
        n = len(d.truth["lines"])
        pages.append({"doc_id": d.doc_id, "checked": n, "eye": len(eye[d.doc_id]), "picture": SEEN[d.doc_id[-3:]], "geometry": b.counted_rows, "app_lines": len(b.lines)})
    rows = []
    for d in docs:
        others = [codes.batch(x.get("batch")) for i, x in enumerate(d.truth["lines"]) if i not in ph.get(d.doc_id, [])]
        for i in ph.get(d.doc_id, []):
            x = d.truth["lines"][i]
            rows.append({"doc_id": d.doc_id, "line": i + 1, "product": x["product"], "batch": x["batch"], "same_batch_as_a_real_row": codes.batch(x["batch"]) in others if x["batch"] else None})
    # batch numbers on which the checked labels and the eye draft differ, real rows only
    differ = []
    for d in docs:
        tl = mock.truth_lines({"lines": [x for i, x in enumerate(d.truth["lines"]) if i not in ph.get(d.doc_id, [])]})
        el = mock.truth_lines({"lines": [{k: r.get(k) or None for k in ("sno", "product", "batch", "expiry", "qty", "amount")} for _, r in sorted(eye[d.doc_id].items())]})
        pr = mock.pairs(tl, el)
        for i, t in enumerate(tl):
            e = el[pr[i]].get("batch") if i in pr else None
            if codes.batch(t.get("batch")) != codes.batch(e):
                differ.append({"doc_id": d.doc_id, "row": i + 1, "checked": t.get("batch"), "eye": e})
    out = {"what": __doc__.split("\n")[0], "exploratory": True, "pages": pages,
           "pages_where_checked_exceeds_all_other_counts": sorted(ph), "phantom_rows": rows, "phantoms": len(rows), "phantoms_with_a_batch_number": sum(bool(r["batch"]) for r in rows),
           "eye_equals_picture_on_pages": sum(p["eye"] == p["picture"] for p in pages), "checked_equals_picture_on_pages": sum(p["checked"] == p["picture"] for p in pages), "geometry_equals_picture_on_pages": sum(p["geometry"] == p["picture"] for p in pages),
           "app_equals_picture_on_pages": sum(p["app_lines"] == p["picture"] for p in pages),
           "batch_labels_that_differ_from_the_eye_draft": differ,
           "as_reported": score(docs, got), "without_phantom_rows": score(docs, got, lambda d, i: i not in ph.get(d.doc_id, []))}
    write("safety_labels.json", out)
    for k in ("eye_equals_picture_on_pages", "checked_equals_picture_on_pages", "geometry_equals_picture_on_pages", "app_equals_picture_on_pages", "phantoms", "phantoms_with_a_batch_number"):
        print(k, out[k])
    for r in rows:
        print(r)
    for r in differ:
        print("differ", r)
    for w in ("as_reported", "without_phantom_rows"):
        x = out[w]
        print(w, x["batch_numbers"], {k: (v["lines"], v["eye_checks_per_100"]) for k, v in x["missed"].items()}, x["ours_against_reference"])
        print("   ", x["rows_check"], "\n   ", x["failures"], "\n   ", x["fields"])


if __name__ == "__main__":
    main()
