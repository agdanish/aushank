#!/usr/bin/env python3
"""Scores the replies of scripts/v3/column_probe.py. No server. EXPLORATORY, invented pages only.

  .venv/bin/python scripts/v3/column_score.py                        results/v3/column_replies.jsonl -> results/v3/column_scores.json
  .venv/bin/python scripts/v3/column_score.py --replies FILE --page FILE --print      a dry run: printed, nothing is written

Looks, all on the same printed rows with a legible batch number:
  page     V1's question about the whole page, 8-bit weights. Challenge pages: v3data/recordings/challenge-development.jsonl. Calibration pages: asked by the probe
  column   the batch column on its sheet      ocr  plain OCR of the page      ocr_sheet  plain OCR of the sheet that Patram got
Page look: a reply line belongs to a printed row by its content (mock.pairs, frozen). The other three: by the place on the page. So the page look has the easier rule.
A number that a look does not give counts as wrong, and as a disagreement.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import column_probe as pr                                                     # noqa: E402
from crop_score import sign                                                   # noqa: E402
from aushank import codes, mock, parse                                        # noqa: E402
from aushank.schema import Completion                                         # noqa: E402

LOOKS = ("page", "column", "ocr", "ocr_sheet")
CHALLENGE = pr.ROOT / "v3data/recordings/challenge-development.jsonl"


def ratio(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def by_content(x: dict, text: str, cut: bool) -> dict[int, str | None]:
    got = parse.lines(Completion(text, truncated=cut), "f")[0]
    return {i: codes.batch(got[j].get("batch")) for i, j in mock.pairs(mock.truth_lines({"lines": x["printed"]}), got).items()}


def looks_of(x: dict, design: str, replies: dict, page_text: tuple | None) -> dict | None:
    """look -> {printed row: number or None}. None when the page look or the column look is not there yet."""
    column = pr.column_rows(x, design, replies)
    if column is None or page_text is None:
        return None
    out = {"page": by_content(x, *page_text), "column": {i: codes.batch(v[0]) for i, v in column.items()}, "ocr": {}, "ocr_sheet": {}}
    if x["places"]:
        out["ocr"] = {i: codes.batch(b) for i, b in zip(x["places"]["is"], x["places"]["ocr"]) if i is not None}
        for s in x["sheets"][design]:
            out["ocr_sheet"].update({x["places"]["is"][r]: codes.batch(b) for r, b in zip(s["rows"], s["ocr"]) if x["places"]["is"][r] is not None})
    return out


def two(rows: list[dict], a: str, b: str) -> dict:
    """Do two looks fail independently? Counts of rows, and how often both would be wrong if they did."""
    A, B = [r[a] != r["truth"] for r in rows], [r[b] != r["truth"] for r in rows]
    both, n = sum(p and q for p, q in zip(A, B)), len(rows)
    return {f"{a} wrong": sum(A), f"{b} wrong": sum(B), "both wrong": both, "both wrong if independent": round(sum(A) * sum(B) / n, 2) if n else None,
            "both wrong with the same number": sum(p and q and r[a] == r[b] and r[a] is not None for p, q, r in zip(A, B, rows)), "either right": n - both}


def flags(rows: list[dict], how) -> dict:
    """A rule that flags rows, judged by the numbers of the page look."""
    wrong, right = [r for r in rows if r["page"] != r["truth"]], [r for r in rows if r["page"] == r["truth"]]
    return {"wrong numbers of the page look": len(wrong), "found": sum(map(how, wrong)), "right numbers": len(right), "flagged for nothing": sum(map(how, right))}


def vote(r: dict) -> str | None:
    """The number that two of three looks give; else that of the page look, then OCR."""
    c = Counter(v for v in (r["page"], r["column"], r["ocr"]) if v)
    top = c.most_common(1)
    return top[0][0] if top and top[0][1] > 1 else r["page"] or r["ocr"]


def part(pages: list[tuple[dict, dict]]) -> dict:
    rows, per = [], {k: [] for k in LOOKS}
    for x, got in pages:
        mine = [{"page_id": x["doc_id"], "truth": codes.batch(t["batch"]), **{k: got[k].get(i) for k in LOOKS}} for i, t in enumerate(x["printed"]) if codes.batch(t["batch"])]
        rows += mine
        for k in LOOKS:
            per[k].append(sum(r[k] == r["truth"] for r in mine))
    if not rows:
        return {"pages": 0}

    def against(a: str, b: str) -> dict:
        up, down = sum(p > q for p, q in zip(per[a], per[b])), sum(p < q for p, q in zip(per[a], per[b]))
        n = np.array([sum(bool(codes.batch(t["batch"])) for t in x["printed"]) for x, _ in pages])
        d, pick = np.array(per[a]) - np.array(per[b]), np.random.default_rng(3).integers(0, len(pages), (4000, len(pages)))
        lo, hi = np.percentile(100 * d[pick].sum(1) / np.maximum(1, n[pick].sum(1)), [2.5, 97.5])
        return {"pages better": up, "pages worse": down, "p_exact_two_sided": round(sign(up, down), 5), "difference per 100": round(100 * d.sum() / n.sum(), 2), "interval_95_by_page": [round(float(lo), 2), round(float(hi), 2)]}
    n = len(rows)
    union = lambda *ks: sum(any(r[k] == r["truth"] for k in ks) for r in rows)                          # noqa: E731
    differ = lambda k: lambda r: r[k] != r["page"]                                                       # noqa: E731
    silent = [r for r in rows if r["ocr"] == r["page"]]                                                  # OCR has no objection
    return {"pages": len(pages), "legible_numbers": n, "exactly_right": {k: [sum(per[k]), ratio(sum(per[k]), n)] for k in LOOKS},
            "column_against_page": against("column", "page"), "column_against_ocr": against("column", "ocr"), "ocr_against_page": against("ocr", "page"), "column_against_ocr_on_the_same_sheet": against("column", "ocr_sheet"),
            "at_least_one_right": {"page or ocr": ratio(union("page", "ocr"), n), "page or column": ratio(union("page", "column"), n), "ocr or column": ratio(union("ocr", "column"), n), "page, ocr or column": ratio(union("page", "ocr", "column"), n)},
            "two_of_three": [sum(vote(r) == r["truth"] for r in rows), ratio(sum(vote(r) == r["truth"] for r in rows), n)],
            "fail_together": {"page and column": two(rows, "page", "column"), "ocr and column": two(rows, "ocr", "column"), "page and ocr": two(rows, "page", "ocr")},
            "doubt": {"ocr differs from page": flags(rows, differ("ocr")), "column differs from page": flags(rows, differ("column")), "ocr or column differs from page": flags(rows, lambda r: r["ocr"] != r["page"] or r["column"] != r["page"]),
                      "ocr on the sheet differs from page": flags(rows, differ("ocr_sheet")), "column differs, where OCR has no objection": flags(silent, differ("column"))},
            "wrong_in_all_three_with_one_number": sum(r["page"] == r["column"] == r["ocr"] != r["truth"] and r["page"] is not None for r in rows)}


def strips(some: set) -> dict:
    """V1's strips against V1's page look on the same calibration pages, both bf16 as recorded for V1. For the size of the effect; other weights than the rest."""
    sys.path.insert(0, str(pr.ROOT / "scripts/rigour"))
    from patram_common import load
    n, right = 0, Counter()
    for p in load("invented calibration"):
        if p.doc_id not in some:
            continue
        numbers = [i for i, t in enumerate(p.printed) if codes.batch(t.get("batch"))]
        n += len(numbers)
        for name in ("s", "f"):
            seen = [next(v for k, v in ln.views.items() if k[0] == name and k != "fd") for ln in p.reading.lines if any(k[0] == name and k != "fd" for k in ln.views)]
            at = mock.pairs(p.printed, seen)
            right[name] += sum(i in at and codes.batch(seen[at[i]].get("batch")) == codes.batch(p.printed[i].get("batch")) for i in numbers)
    return {"weights": "bf16", "numbers": n, "strips": [right["s"], ratio(right["s"], n)], "page": [right["f"], ratio(right["f"], n)]}


def score(replies_file: Path, page_file: Path) -> dict:
    pl = json.loads(pr.PLAN.read_text(encoding="utf-8"))
    replies = pr.recorded(replies_file, pl)
    design, chosen = pr.choice(pl, replies)
    out = {"what": "EXPLORATORY, V3 development, invented pages with exact labels. " + ("NOT PATRAM: a stub answered. " if any(d["model"] == "SIMULATED" for d in replies.values()) else ""), "model": sorted({d["model"] for d in replies.values()}),
           "primary": pl["primary"], "choice": {"design": design, "exact numbers on 10 pages": chosen}}
    if design is None:
        return {**out, "state": "the choice is not complete"}
    challenge = {}
    if page_file.exists():
        for line in page_file.open(encoding="utf-8"):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d["view"] == "f" and not d.get("error"):
                challenge[d["doc_id"]] = (d["text"], d["cut"])
    ready, open_ = [], Counter()
    for x in pl["items"]:
        if x["part"] == "choose":
            continue
        d = replies.get((x["doc_id"], "page:0"))
        got = looks_of(x, design, replies, challenge.get(x["doc_id"]) if x["part"] == "challenge" else (d["text"], d["cut"]) if d else None)
        if got is None:
            open_[x["part"]] += 1
        else:
            ready.append((x, got))
    both = part(ready)
    out |= {"state": "complete" if not open_ else f"INTERIM, pages without all looks: {dict(open_)}", "no batch column found": [x["doc_id"] for x, _ in ready if not x["places"]], "all": both,
            "challenge": part([p for p in ready if p[0]["part"] == "challenge"]), "calibration": part([p for p in ready if p[0]["part"] == "calibration"]),
            "families": {f: {k: v for k, v in part([p for p in ready if p[0]["part"] == "challenge" and p[0]["family"] == f]).items() if k in ("pages", "legible_numbers", "exactly_right")}
                         for f in sorted({p[0]["family"] for p in ready if p[0]["part"] == "challenge"})},
            "v1_strips_on_the_calibration_pages": strips({x["doc_id"] for x in pl["items"] if x["part"] == "calibration"})}
    if both["pages"]:
        extra, mine = both["doubt"]["column differs, where OCR has no objection"], both["doubt"]["column differs from page"]
        first = both["column_against_page"]
        useful = extra["wrong numbers of the page look"] > 0 and 2 * extra["found"] >= extra["wrong numbers of the page look"] and mine["flagged for nothing"] <= 0.05 * mine["right numbers"]
        out["rules"] = {"1 instead of the page look": first["p_exact_two_sided"] < 0.05 and first["pages better"] > first["pages worse"], "2 as a third witness": useful,
                        "3 OCR alone is as good": both["exactly_right"]["ocr"][0] >= both["exactly_right"]["column"][0]}
    sec = {k: [d["sec"] for (_, v), d in replies.items() if v.startswith(k)] for k in (design, "page")}
    tok = {k: [d["in"] for (_, v), d in replies.items() if v.startswith(k)] for k in (design, "page")}
    out["cost"] = {("column, one sheet" if k == design else "page"): {"calls": len(sec[k]), "seconds_median": round(statistics.median(sec[k]), 1), "tokens_in_median": statistics.median(tok[k])} for k in sec if sec[k]}
    out["wrong"] = [{"page": x["doc_id"], "truth": codes.batch(t["batch"]), **{k: got[k].get(i) for k in LOOKS}} for x, got in ready for i, t in enumerate(x["printed"])
                    if codes.batch(t["batch"]) and any(got[k].get(i) != codes.batch(t["batch"]) for k in LOOKS)]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--replies", type=Path, default=pr.TAPE)
    ap.add_argument("--page", type=Path, default=CHALLENGE)
    ap.add_argument("--print", action="store_true", dest="only_print")
    a = ap.parse_args()
    if not a.replies.exists():
        sys.exit(f"no replies at {a.replies}")
    s = score(a.replies, a.page)
    print(json.dumps({k: v for k, v in s.items() if k not in ("wrong", "families")}, indent=1, ensure_ascii=False))
    if not a.only_print:
        if any("SIMULATED" in m for m in s["model"]):
            sys.exit("REFUSED: replies of a stub are not written down as scores")
        pr.cp.save(pr.OUT / "column_scores.json", s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
