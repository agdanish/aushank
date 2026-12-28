#!/usr/bin/env python3
"""Receipts of CORD v2: how often does Patram's one look drop, merge, repeat or invent a row on a real photograph, and which rule sees it? Needs the files of receipts_fetch.py and receipts_ocr.py.

  .venv/bin/python scripts/v3/receipts_eval.py test              replies of V1 (bf16, GPU), results/recordings/receipts-test.jsonl
  .venv/bin/python scripts/v3/receipts_eval.py validation        replies of scripts/v3/receipts_read.py (8 bits, processor). Scores the receipts that are there and says how many
  .venv/bin/python scripts/v3/receipts_eval.py locked            refused until V3 is frozen
Writes results/v3/receipts_eval_<part>.json. The rules were built on test and are EXPLORATORY there. The receipt is the unit, intervals are exact (Clopper and Pearson, 95%).

reading as_given: Patram's list as it came. items_only: lines named total, tax, payment or discount, and all after them, set aside by code (v3/receipts.only_items).
natural    what really happened, and for each rule: sent = receipts sent to a person, silent = receipts with a wrong list that the rule calls complete
simulated  on receipts that Patram read right, with two rows or more, one row chosen by a fixed hash is spoilt:
  patram_drops, both_drop    the row is missing in Patram's list, or in OCR as well (its ink stays on the page)
  ..._free                   the same, and the row cost nothing: the sum stays as it was
  both_lose_what_ocr_really_lost   no choice: on receipts where OCR really lost rows, Patram's list loses the same ones
  repeats, merges, invents   the row twice; joined with the next one under one price; a row of another receipt behind it
"""
from __future__ import annotations

import copy
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import numpy as np                                                                # noqa: E402
from scipy.stats import beta                                                      # noqa: E402

from aushank import page                                                          # noqa: E402
from v3 import receipts as R                                                      # noqa: E402

TWICE = {"cord-validation-059": "cord-test-038"}                                  # the same photo in both parts (results/v3/receipts_locked.json): scored once, in test


def rate(k: int, n: int) -> dict:
    if not n:
        return {"k": 0, "n": 0, "percent": None, "interval": None}
    lo = float(beta.ppf(0.025, k, n - k + 1)) if k else 0.0
    hi = float(beta.ppf(0.975, k + 1, n - k)) if k < n else 1.0
    return {"k": k, "n": n, "percent": round(100 * k / n, 1) if n else None, "interval": [round(100 * lo, 1), round(100 * hi, 1)] if n else None}


def without(ocr: dict, row: R.Row) -> dict:
    """OCR as if it had seen nothing on this row. The ink stays."""
    a, b = row.band
    return {**ocr, "words": [w for w in ocr["words"] if not a - 1 <= (w[2] + w[4]) / 2 <= b + 1]}


def spoil(kind: str, lines, ocr, inv, k: int, other: R.Read, adds: bool):
    lines, row = copy.deepcopy(lines), None
    if "both" in kind:
        x = lines[k]
        row = next((r for r in inv.rows if r.price == x.price and R.same(x.name, x.price, r.text, [], {r.price})), None)
        if row is None:
            return None
    if "drop" in kind:
        lines.pop(k)
    elif kind == "repeats":
        lines.insert(k, copy.deepcopy(lines[k]))
    elif kind == "merges":
        j = k if k + 1 < len(lines) else k - 1
        lines[j:j + 2] = [R.Read(f"{lines[j].name} {lines[j + 1].name}", lines[j + 1].price)]
    elif kind == "invents":
        lines.insert(k + 1, copy.deepcopy(other))
    return lines, R.inventory(without(ocr, row)) if row else inv, adds if kind.endswith("free") else None


def blind_spots(label: dict, ocr: dict, inv: R.Inventory) -> list[tuple[str, bool, bool]]:
    """Prices of items, by their labelled place, where OCR gave no word at all: (price, a row of ink is there, the check reports ink there)."""
    out = []
    for v in label.get("valid_line", []):
        if v["category"] not in ("menu.price", "menu.sub.price", "menu.itemsubtotal") or not v["words"]:
            continue
        q = [page.move(np.array(ocr["matrix"]), w["quad"][f"x{k}"], w["quad"][f"y{k}"]) for w in v["words"] for k in (1, 2, 3, 4)]
        x0, x1, y0, y1 = min(p[0] for p in q), max(p[0] for p in q), min(p[1] for p in q), max(p[1] for p in q)
        y = (y0 + y1) / 2
        if any(min(x1, w[3]) - max(x0, w[1]) > 0.2 * (x1 - x0) and w[2] - 2 <= y <= w[4] + 2 for w in ocr["words"]):
            continue
        near = lambda bands: any(a - 3 <= y <= b + 3 for a, b in bands)           # noqa: E731
        out.append((" ".join(w["text"] for w in v["words"]), near([x["band"] for x in ocr["rows"]]), near(inv.faint)))
    return out


def main(part: str) -> None:
    docs = R.load(part)
    src = ROOT / "results/recordings/receipts-test.jsonl" if part == "test" else R.OUT / f"receipts_replies_{part}.jsonl"
    said: dict = {}
    models = Counter()
    for line in src.read_text(encoding="utf-8").splitlines() if src.exists() else ():
        r = json.loads(line)
        if r["view"] in ("f", "totals"):
            said.setdefault(r["doc_id"], {})[r["view"]] = r
            models[r["model"]] += 1
    seen = {d["doc_id"]: d for d in map(json.loads, (R.OUT / f"receipts_ocr_{part}.jsonl").read_text(encoding="utf-8").splitlines())}
    cols = json.loads((R.OUT / f"receipts_column_{part}.json").read_text(encoding="utf-8"))
    for i, d in seen.items():
        d["column"] = cols[i]
    ids = [i for i in docs if len(said.get(i, {})) == 2 and i in seen and i not in TWICE]
    out: dict = {"what": __doc__, "definition": R.RULE, "part": part, "receipts": len(ids), "of": len(docs), "models": dict(models)}
    state = {}
    for i in ids:
        f, t, ocr = said[i]["f"], said[i]["totals"]["text"] or "", seen[i]
        given = R.patram(f["text"] or "", f["cut"])
        state[i] = {"given": given, "items": R.only_items(given)[0], "totals": t, "ocr": ocr, "inv": R.inventory(ocr), "words": "\n".join(w[0] for w in ocr["words"])}
    for name in ("given", "items") if ids else ():
        pages, found = [], {}
        for i, s in state.items():
            c = found[i] = R.compare(docs[i][1], [(x.name, x.price) for x in s[name]], s["words"])
            pages.append((i, c, R.judge(s[name], s["totals"], s["inv"]), bool(s[name])))
        n, kinds = len(pages), ("missing", "merged", "repeated", "totals", "other", "nowhere")
        res: dict = {"printed_item_rows": sum(c.rows for _, c, _, _ in pages), "rows_missing": sum(len(c.missing) + len(c.merged) for _, c, _, _ in pages),
                     "receipts_read_as_empty": [i for i, _, _, some in pages if not some],
                     "receipts_with": {k: rate(sum(bool(getattr(c, k)) for _, c, _, _ in pages), n) for k in (*kinds, "wrong_price")},
                     "lines": {k: sum(len(getattr(c, k)) for _, c, _, _ in pages) for k in (*kinds, "wrong_price")},
                     "row_missing_although_something_was_read": rate(sum(bool(c.missing or c.merged) for _, c, _, some in pages if some), sum(some for *_, some in pages)),
                     "additions_at_price_0": {"read": sum(c.zero[0] for _, c, _, _ in pages), "printed": sum(c.zero[1] for _, c, _, _ in pages)},
                     "list_right": rate(sum(not c.wrong for _, c, _, _ in pages), n), "rules": {}}
        for r in pages[0][2]:
            wrong = [(i, j[r]) for i, c, j, _ in pages if c.wrong]
            right = [j[r] for _, c, j, _ in pages if not c.wrong]
            res["rules"][r] = {"sent": rate(sum(not j[r] for _, _, j, _ in pages), n), "sent_for_nothing": rate(right.count(False), len(right)), "silent": rate(sum(ok for _, ok in wrong), len(wrong)), "silent_on": [i for i, ok in wrong if ok]}
        res["details"] = {i: {k: v for k, v in vars(c).items() if v and k not in ("rows", "zero")} for i, c, _, _ in pages if c.wrong or c.wrong_price}
        out[{"given": "as_given", "items": "items_only"}[name]] = res
        if name == "items":
            good = [i for i, c, _, _ in pages if not c.wrong and sum(x.price is not None for x in state[i]["items"]) >= 2]
            sim: dict = {}
            for kind in ("patram_drops", "both_drop", "patram_drops_free", "both_drop_free", "repeats", "merges", "invents"):
                quiet, m = Counter(), 0
                for q, i in enumerate(good):
                    s = state[i]
                    priced = [k for k, x in enumerate(s["items"]) if x.price is not None]
                    k = priced[int(R.mark(f"row|{i}")[:8], 16) % len(priced)]
                    other = next(x for x in state[good[(q + 1) % len(good)]]["items"] if x.price)
                    got = spoil(kind, s["items"], s["ocr"], s["inv"], k, other, R.arithmetic(s["items"], s["totals"]))
                    if got is None:
                        continue
                    m += 1
                    quiet.update(r for r, ok in R.judge(got[0], s["totals"], got[1], got[2]).items() if ok)
                sim[kind] = {"receipts": m, "silent": {r: rate(quiet[r], m) for r in pages[0][2]}}
            # The hardest and the most honest one: rows that OCR really lost, taken out of Patram's list as well. Nothing in OCR or ink is changed.
            quiet, m = Counter(), []
            for i, c, *_ in pages:
                inv = state[i]["inv"]
                gone = R.compare(docs[i][1], [(r.text, r.price) for r in inv.rows if not r.off], state[i]["words"])
                rows = [x for x in R.items(docs[i][1]) if x.row and f"{x.name} {sorted(x.prices)}" in gone.missing + gone.merged]
                left = [x for x in state[i]["items"] if not any(R.same(x.name, x.price, y.name, y.also, y.prices) for y in rows)]
                if c.wrong or not rows or len(left) == len(state[i]["items"]):
                    continue
                m.append(i)
                quiet.update(r for r, ok in R.judge(left, state[i]["totals"], inv).items() if ok)
            sim["both_lose_what_ocr_really_lost"] = {"receipts": len(m), "which": m, "silent": {r: rate(quiet[r], len(m)) for r in pages[0][2]}}
            out["simulated"] = sim
    # OCR alone, a natural test of the ink: where OCR really lost a row, does the page itself say so? Needs no reply of Patram, so it covers every receipt of the part.
    lost, clean, ink, n, printed, gone, blind = [], 0, 0, 0, 0, 0, []
    for i in (i for i in docs if i in seen and i not in TWICE):
        inv = R.inventory(seen[i])
        c = R.compare(docs[i][1], [(r.text, r.price) for r in inv.rows if not r.off], "\n".join(w[0] for w in seen[i]["words"]))
        n, clean, printed, gone = n + 1, clean + (not c.wrong), printed + c.rows, gone + len(c.missing) + len(c.merged)
        if c.missing or c.merged:
            lost.append({"doc_id": i, "missing": c.missing + c.merged, "ink_left_over": len(inv.faint), "end_found": inv.ended})
        ink += bool(inv.faint) and not c.wrong
        blind += [{"doc_id": i, "price": p, "row_of_ink": a, "check_reports_it": b} for p, a, b in blind_spots(docs[i][1], seen[i], inv)]
    out["ocr_inventory"] = {"receipts": n, "right": rate(clean, n), "printed_item_rows": printed, "rows_missing": gone, "receipts_with_a_missing_row": rate(len(lost), n),
                            "of_these_seen_by_ink": rate(sum(x["ink_left_over"] > 0 for x in lost), len(lost)), "of_these_seen_by_ink_or_open_end": rate(sum(x["ink_left_over"] > 0 or not x["end_found"] for x in lost), len(lost)),
                            "ink_left_over_on_right_ones": rate(ink, clean), "missing": lost,
                            "prices_where_ocr_gave_no_word": {"prices": len(blind), "receipts": len({x["doc_id"] for x in blind}), "with_a_row_of_ink": sum(x["row_of_ink"] for x in blind), "reported_by_the_check": sum(x["check_reports_it"] for x in blind), "list": blind}}
    path = R.OUT / f"receipts_eval_{part}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(path, len(ids), "of", len(docs), "receipts")
    print({k: v for k, v in out["ocr_inventory"].items() if k not in ("missing",)})
    if not ids:
        return
    for name in ("as_given", "items_only"):
        x = out[name]
        print(f"\n{name}: right {x['list_right']}, empty {x['receipts_read_as_empty']}, row missing although read {x['row_missing_although_something_was_read']}\n  lines {x['lines']} of {x['printed_item_rows']} printed; at price 0 {x['additions_at_price_0']}")
        for r, v in x["rules"].items():
            print(f"  {r:28} sent {v['sent']['percent']:5} {v['sent']['interval']}  for nothing {v['sent_for_nothing']['percent']:5}  silent {v['silent']['k']} of {v['silent']['n']} {v['silent_on'][:6]}")
    for k, v in out["simulated"].items():
        print(f"  {k:30} {v['receipts']:3}  silent " + "  ".join(f"{r} {x['k']}" for r, x in v["silent"].items()))


if __name__ == "__main__":
    main(sys.argv[1])
