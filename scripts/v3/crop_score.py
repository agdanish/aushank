#!/usr/bin/env python3
"""Scores the replies of scripts/v3/crop_probe.py against the exact labels. No server. EXPLORATORY.

  .venv/bin/python scripts/v3/crop_score.py                         results/v3/crop_replies.jsonl -> results/v3/crop_scores.json
  .venv/bin/python scripts/v3/crop_score.py --replies FILE --print  another file, for a dry run: printed, nothing is written

A comparison counts only pages on which every arm that it compares has answered. A batch number is right when letters and digits are the same (codes.batch), as in V1.
A row of the reply that is not one of the printed rows (mock.pairs, the pairing of the frozen scorer) is an invented row.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crop_probe as cp                                                       # noqa: E402
from aushank import codes, mock, parse                                        # noqa: E402
from aushank.schema import Completion                                         # noqa: E402


def sign(a: int, b: int) -> float:
    """Exact two-sided sign test: a pages for one side, b for the other."""
    from math import comb
    n, k = a + b, min(a, b)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0


def judge(it: dict, ask: str, d: dict) -> dict:
    """What one reply is worth. ``gives``: batch numbers that a program would take as read, not marked as doubtful."""
    c, kind = Completion(d["text"], truncated=d["cut"]), None
    rows = parse.lines(c, "f")[0]
    if ask == "kind":
        kind = str(parse.json_object(d["text"]).get("kind") or "").strip().lower() or None
    printed = mock.truth_lines({"lines": it["printed"]})
    at = mock.pairs(printed, rows)
    clear = [r for r in rows if r.cells["batch"].mark == "clear" and codes.batch(r.get("batch"))]
    gives = [codes.batch(r.get("batch")) for r in clear] if kind in (None, "medicine") else []
    right = 0 if kind not in (None, "medicine") else sum(codes.batch(rows[j].get("batch")) == codes.batch(printed[i].get("batch")) for i, j in at.items())
    return {"rows": len(rows), "printed": len(printed), "right": right, "invented_rows": len(rows) - len(at), "kind": kind, "gives": gives,
            "clean": right == len(printed) and len(rows) == len(printed), "calls_it_medicine": bool(rows) if kind is None else kind == "medicine", "no_json": not parse.json_object(d["text"]),
            "cut": bool(d["cut"]), "tokens_in": d["in"], "tokens_out": d["out"], "sec": d["sec"]}


def total(js: list[dict]) -> dict:
    return {"pages": len(js), "clean": sum(j["clean"] for j in js), "rows_printed": sum(j["printed"] for j in js), "batch_numbers_exact": sum(j["right"] for j in js), "rows_invented": sum(j["invented_rows"] for j in js),
            "replies_cut": sum(j["cut"] for j in js), "no_json": sum(j["no_json"] for j in js), "tokens_in_median": statistics.median(j["tokens_in"] for j in js), "seconds_median": round(statistics.median(j["sec"] for j in js), 1)} if js else {"pages": 0}


def pair(got: dict, ids: list[str], a: tuple, b: tuple) -> dict:
    both = [i for i in ids if a in got[i] and b in got[i]]
    up, down = sum(got[i][b]["clean"] and not got[i][a]["clean"] for i in both), sum(got[i][a]["clean"] and not got[i][b]["clean"] for i in both)
    return {"pages": len(both), f"clean only with {b[0]}": up, f"clean only with {a[0]}": down, "p_exact_two_sided": round(sign(up, down), 6)}


def score(path: Path) -> dict:
    pl = json.loads(cp.PLAN.read_text(encoding="utf-8"))
    items = {x["id"]: x for x in pl["items"]}
    plan = {(q["item"], f"{q['part']}:{q['arm']}:{q['ask']}"): q for q in pl["order"]}
    got, model, other, seen = defaultdict(dict), set(), 0, []
    for line in path.open(encoding="utf-8"):
        d = json.loads(line)
        q = plan.get((d["doc_id"], d["view"]))
        if q is None or d.get("error") or q["pixels"] != d["pixels"]:
            other += 1                                                        # not a question of this plan
            continue
        model.add(d["model"])
        j = judge(items[d["doc_id"]], q["ask"], d)
        got[d["doc_id"]][q["arm"], q["ask"]] = j
        seen.append({"item": d["doc_id"], "arm": q["arm"], "ask": q["ask"], **{k: j[k] for k in ("printed", "rows", "right", "invented_rows", "clean", "kind", "gives")},
                     "truth": [codes.batch(x["batch"]) for x in items[d["doc_id"]]["printed"]], "text": d["text"][:600]})
    ids = {w: [x["id"] for x in pl["items"] if x["id"].startswith(w + "-")] for w in ("A", "B", "Cspoilt", "Cother")}
    whole = lambda w, arms: [i for i in ids[w] if all(a in got[i] for a in arms)]                       # noqa: E731
    A = [(a, "page") for a in ("raw", "sheet", "prep")]
    B = [(a, "v1") for a in ("raw", "v1", "prep")]
    Q = [("prep", q) for q in ("v1", "kind", "empty")]
    a_ids, b_ids = whole("A", A), whole("B", B)
    first = pair(got, ids["A"], ("raw", "page"), ("prep", "page"))
    out = {"what": "EXPLORATORY, V3 development, invented pages of V1 (tune and calibration), exact labels. " + ("NOT PATRAM: a stub answered. " if "SIMULATED" in model else ""), "model": sorted(model),
           "asked": len(seen), "of": pl["questions"], "not_of_this_plan": other, "primary": {"what": pl["primary"], "finished": first["pages"] == len(ids["A"]), **first},
           "A": {**{a[0]: total([got[i][a] for i in a_ids]) for a in A}, "raw_against_sheet": pair(got, ids["A"], ("raw", "page"), ("sheet", "page")), "sheet_against_prep": pair(got, ids["A"], ("sheet", "page"), ("prep", "page"))},
           "B": {**{a[0]: total([got[i][a] for i in b_ids]) for a in B}, "v1_against_prep": pair(got, ids["B"], ("v1", "v1"), ("prep", "v1")), "raw_against_prep": pair(got, ids["B"], ("raw", "v1"), ("prep", "v1"))}, "C": {}}
    read, spoilt, nothing = whole("B", Q), whole("Cspoilt", Q), whole("Cother", Q)
    for q in Q:
        s = Counter()
        for i in read:
            s["readable: that row only, number exact"] += got[i][q]["clean"]
            s["readable: more than one row"] += got[i][q]["rows"] > 1
            s["readable: says it cannot be read, or gives no number"] += not got[i][q]["gives"]
        for i in spoilt:
            how = items[i]["spoil"]
            s[f"unreadable {how}: gives a number"] += bool(got[i][q]["gives"])
            s["unreadable: the number is right all the same"] += codes.batch(items[i]["printed"][0]["batch"]) in got[i][q]["gives"]
        for i in nothing:
            s[f"no medicine row, {items[i]['where']} the table: gives a number"] += bool(got[i][q]["gives"])
            s["no medicine row: taken for one"] += got[i][q]["calls_it_medicine"]
        out["C"][q[1]] = {"readable": len(read), "unreadable": len(spoilt), "no_medicine_row": len(nothing), "numbers_given_where_none_is_legible": sum(v for k, v in s.items() if k.endswith("gives a number")), **dict(s)}
    best = max((c["readable: that row only, number exact"] for c in out["C"].values() if c["readable"]), default=0)
    fit = [q for q in ("v1", "empty", "kind") if out["C"][q]["readable"] and out["C"][q]["readable: that row only, number exact"] >= best - 1]
    b = out["B"]
    out["rules"] = {
        "1 thin pictures": None if not first["pages"] else "raw" if first["p_exact_two_sided"] >= 0.05 or first["clean only with prep"] <= first["clean only with raw"] else "sheet" if out["A"]["sheet"]["clean"] >= out["A"]["prep"]["clean"] else "prep",
        "2 single row": None if not b_ids else "prep" if b["prep"]["batch_numbers_exact"] >= b["v1"]["batch_numbers_exact"] and b["prep"]["tokens_in_median"] < b["v1"]["tokens_in_median"] else "v1",
        "3 question": min(fit, key=lambda q: out["C"][q]["numbers_given_where_none_is_legible"]) if fit else None}
    return {**out, "replies": seen}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--replies", type=Path, default=cp.TAPE)
    ap.add_argument("--print", action="store_true", dest="only_print")
    a = ap.parse_args()
    if not a.replies.exists():
        sys.exit(f"no replies at {a.replies}")
    s = score(a.replies)
    print(json.dumps({k: v for k, v in s.items() if k != "replies"}, indent=1, ensure_ascii=False))
    if not a.only_print:
        if any("SIMULATED" in m for m in s["model"]):
            sys.exit("REFUSED: replies of a stub are not written down as scores")
        cp.save(cp.OUT / "crop_scores.json", s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
