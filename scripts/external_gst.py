#!/usr/bin/env python3
"""A small check on documents that somebody else made: synthetic Indian GST invoices (Divya52/indian-gst-invoices, CC BY 4.0). Rules: docs/EXTERNAL_PROTOCOL.md.

  python scripts/external_gst.py pick                         the sample, before any reply exists: results/external/gst_sample.json
  python scripts/external_gst.py fetch                        the pictures, from Hugging Face, each checked against its fingerprint. They are not redistributed
  python scripts/external_gst.py read --until 2026-12-28T10:30     UTC. Patram and plain OCR, in the fixed order. Goes on where it stopped; nothing is asked twice
  python scripts/external_gst.py score [--check]              results/external/gst_invoices.json from the recorded replies. --check only compares

It is no evidence about batch numbers: these invoices print none. Its figures are never added to those of the main test.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

REV = "fece40b9a96ac3949934fc05c714853a5283d730"
URL = f"https://huggingface.co/datasets/Divya52/indian-gst-invoices/resolve/{REV}/"
WORD = "aushank external, 28 December 2026|"
LAYOUTS, LEVELS = ("classic", "minimal", "handwritten", "thermal"), ("clean", "scan", "photo")
SAMPLE, TAPE, WORDS, OUT = (ROOT / "results/external" / x for x in ("gst_sample.json", "gst_recordings.jsonl", "gst_ocr_words.jsonl", "gst_invoices.json"))
PICTURES = ROOT / "data/external/gst"


def get(name: str) -> bytes:
    with urllib.request.urlopen(URL + name, timeout=120) as r:
        return r.read()


def pick() -> None:
    if SAMPLE.exists():
        sys.exit("the sample is fixed already")
    rank = lambda x: hashlib.sha256((WORD + x["id"]).encode()).hexdigest()                                              # noqa: E731
    main = [json.loads(x) for x in get("synthetic/metadata.jsonl").decode().splitlines()]
    hindi = [json.loads(x) for x in get("regional/metadata.jsonl").decode().splitlines()]
    cells = {(a, b): sorted((x for x in main if x["split"] == "test" and x["layout"] == a and x["level"] == b), key=rank) for a in LAYOUTS for b in LEVELS}
    chosen = [("synthetic", cells[a, b][k]) for k in (0, 1) for a in LAYOUTS for b in LEVELS] + [("regional", x) for x in sorted((x for x in hindi if x["script"] == "deva"), key=rank)[:4]]
    pages = []
    for part, x in chosen:
        label = json.loads(x["label"]) if isinstance(x["label"], str) else x["label"]
        name = f"{part}/{x['file_name']}"
        pages.append({"doc_id": x["id"], "file": name, "sha256": hashlib.sha256(get(name)).hexdigest(), "part": "english" if part == "synthetic" else "hindi", "layout": x["layout"], "level": x["level"],
                      "rows": [{"product": i["description"], "qty": i["quantity"], "amount": i["taxable_value"], "hsn": i["hsn_sac"]} for i in label["line_items"]]})
    SAMPLE.parent.mkdir(parents=True, exist_ok=True)
    SAMPLE.write_text(json.dumps({"source": "https://huggingface.co/datasets/Divya52/indian-gst-invoices", "licence": "CC BY 4.0", "revision": REV, "word": WORD, "available": {"english test pages": sum(map(len, cells.values())), "hindi pages": sum(x["script"] == "deva" for x in hindi)},
                                  "pages": pages}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(len(pages), "pages,", sum(len(p["rows"]) for p in pages), "rows")


def sample() -> list[dict]:
    return json.loads(SAMPLE.read_text(encoding="utf-8"))["pages"]


def covered(text: str) -> str:
    """The tax and PAN numbers on these pages are invented. They are not kept all the same, so that no file of ours holds anything of that form. No figure is made from them."""
    return re.sub(r"(?:\d{2} ?)?[A-Z]{3}[A-Z][A-Z] ?\d{4} ?[A-Z](?: ?[0-9A-Z] ?Z ?[0-9A-Z])?", "[tax number]", text)


def cover() -> int:
    """The first pages were kept before ``covered`` was there. Once, after the reading."""
    rows = [json.loads(x) for x in WORDS.open(encoding="utf-8")]
    WORDS.write_text("".join(json.dumps({**r, "words": [covered(w) for w in r["words"]]}, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return 0


def fetch() -> None:
    PICTURES.mkdir(parents=True, exist_ok=True)
    for p in sample():
        f = PICTURES / Path(p["file"]).name
        raw = f.read_bytes() if f.exists() else get(p["file"])
        if hashlib.sha256(raw).hexdigest() != p["sha256"]:
            sys.exit(f"{p['file']} is another picture than the one that was fixed")
        f.write_bytes(raw)
    print(len(sample()), "pictures in", PICTURES)


def read(until: str) -> int:
    end = dt.datetime.fromisoformat(until).replace(tzinfo=dt.timezone.utc)
    fetch()
    from aushank import witness
    from aushank.backends import Replay, WithWitness, make
    from aushank.reader import Doc, Reader, _Page
    from product import simple
    inner = WithWitness(make("openai"))
    if "SIMULATED" in inner.identity:
        sys.exit("REFUSED: this is no Patram")
    have = {json.loads(x)["doc_id"] for x in WORDS.open(encoding="utf-8")} if WORDS.exists() else set()
    for k, p in enumerate(sample(), 1):
        if dt.datetime.now(dt.timezone.utc) >= end:
            print(f"the time is over before page {k}")
            return 0
        d, tape = Doc(p["doc_id"], PICTURES / Path(p["file"]).name, "external-gst"), Replay(inner, TAPE)
        try:
            r = Reader(tape, simple.config())
            r.read([d])
        finally:
            tape.close()
        if p["doc_id"] not in have:
            t = time.perf_counter()
            ws = witness.words(_Page(d).img)
            with WORDS.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"doc_id": p["doc_id"], "sec": round(time.perf_counter() - t, 2), "words": [covered(w.text) for w in ws]}, ensure_ascii=False) + "\n")
        print(f"{dt.datetime.now(dt.timezone.utc):%H:%M:%S} page {k}" + (f" FAILED CALLS {len(r.failed)}" if r.failed else ""), flush=True)
    return 0


def by_name(rows: list[dict], shown: list, right) -> dict:
    """Added after the replies were read (docs/EXTERNAL_PROTOCOL.md, "Added afterwards"). A printed row and a shown row are the same when the name is right, by the rule of evaluate.py.
    The amount of a paired row is the taxable value, or another amount of that row (a tax at a rate of the GST, or the total with tax), or neither."""
    import numpy as np
    from difflib import SequenceMatcher
    from scipy.optimize import linear_sum_assignment

    from aushank import parse
    out = dict.fromkeys(("name", "qty", "taxable_value", "another_amount_of_the_row", "wrong_amount", "extra"), 0)
    s = np.array([[(1 + SequenceMatcher(None, str(r["product"]).lower(), str(x.get("product")).lower()).ratio() + 0.3 * (parse.money(x.get("qty")) == r["qty"]) - 0.01 * abs(i - j)) if right("product", r["product"], x.get("product")) else 0.0
                   for j, x in enumerate(shown)] for i, r in enumerate(rows)]) if shown else np.zeros((len(rows), 0))
    at = [(i, j) for i, j in zip(*linear_sum_assignment(-s)) if s[i, j] > 0]
    for i, j in at:
        r, x = rows[i], shown[j]
        a, t = parse.money(x.get("amount")), r["amount"]
        out["name"] += 1
        out["qty"] += bool(right("qty", str(r["qty"]), x.get("qty")))
        rates = (0.0, 0.0025, 0.03, 0.05, 0.12, 0.18, 0.28, 0.4)
        other = a is not None and any(abs(a - v) < 0.021 for q in rates for v in (t * q, t * q / 2, t * (1 + q)))
        out["taxable_value" if a is not None and abs(a - t) < 0.011 else "another_amount_of_the_row" if other else "wrong_amount"] += 1
    out["extra"] = len(shown) - len(at)
    return out


def score(check: bool) -> int:
    import numpy as np
    from scipy import stats
    from aushank import codes, mock, parse
    from aushank import evaluation as ev
    from aushank.backends import Replay
    from aushank.backends.cache import MissingReplies
    from aushank.channel import Channel
    from aushank.match import Matcher, Policy
    from aushank.reader import Doc, Reader
    from aushank.registry import Registry
    from product import guard, simple
    m = Matcher(Registry.held(ROOT), Channel(), Policy.load(ROOT))
    words = {x["doc_id"]: x for x in map(json.loads, WORDS.open(encoding="utf-8"))}
    letters = lambda t: re.sub(r"[\W_]+", "", str(t).lower())                                                            # noqa: E731
    pages, missing = [], []
    for p in sample():
        f = PICTURES / Path(p["file"]).name
        if not f.exists():
            sys.exit("first: python scripts/external_gst.py fetch")
        reader = Reader(Replay(None, TAPE, "replay"), simple.config())
        try:
            b = reader.read([Doc(p["doc_id"], f, "external-gst")])[0]
        except MissingReplies:
            missing.append(p["doc_id"])
            continue
        c = reader.last_replies[0]
        truth = mock.truth_lines({"lines": [{**r, "sno": None, "batch": None, "expiry": None} for r in p["rows"]]})
        got = {"patram": parse.lines(c["f"], "f")[0], "ocr": parse.witness_lines(c["o"])}
        row, right = {}, {}
        for who, shown in got.items():
            at = mock.pairs(truth, shown)
            hit = {n: [i in at and ev._right(n, t.get(n), shown[at[i]].get(n)) for i, t in enumerate(truth)] for n in ("product", "qty", "amount")}
            right[who] = {**hit, "whole": [all(x) for x in zip(*hit.values())]}
            row[who] = {"found": len(at), **{n: sum(v) for n, v in right[who].items()}, "extra": len(shown) - len(at)}
            if who == "patram":
                cells = [(shown[at[i]].get("batch"), str(p["rows"][i]["hsn"])) for i in at if codes.batch(shown[at[i]].get("batch"))]
                row[who]["batch_cell_filled"], row[who]["batch_cell_is_the_tax_code"] = len(cells), sum(codes.batch(x) == h for x, h in cells)
        row["by_name"] = {who: by_name(p["rows"], shown, ev._right) for who, shown in got.items()}
        text = [letters(w) for w in words[p["doc_id"]]["words"]]
        whole, amounts = "".join(text), {parse.money(x) for w in words[p["doc_id"]]["words"] for x in re.findall(r"\d[\d.,]*\d", w)}
        row["ocr_anywhere"] = {"product": sum(letters(r["product"]) in whole for r in p["rows"]), "amount": sum(any(a is not None and abs(a - r["amount"]) < 0.011 for a in amounts) for r in p["rows"])}
        a = simple.from_reading(b.only("fo"), m)
        x = guard.look(b.only("fo"), a, m, guard.left_out(b.only("fo"), c), guard.ON, simple.judge)
        says = ["CHECK" if y.says == simple.NONE and i in x.asks else y.says for i, y in enumerate(a.lines)]
        row["app"] = {"lines": len(says), "NO MATCH": says.count(simple.NONE), "STOP SALE": says.count(simple.STOP), "asks_for_a_count": bool(a.count_page or x.page)}
        fa, oa = right["patram"]["amount"], right["ocr"]["amount"]
        row["amount"] = {"both": sum(i and j for i, j in zip(fa, oa)), "only_patram": sum(i and not j for i, j in zip(fa, oa)), "only_ocr": sum(j and not i for i, j in zip(fa, oa)), "neither": sum(not i and not j for i, j in zip(fa, oa))}
        pages.append({"doc_id": p["doc_id"], "part": p["part"], "layout": p["layout"], "level": p["level"], "rows": len(truth), **row, "seconds_patram": round(sum(v.seconds for k, v in c.items() if k not in ("o", "geom")), 1), "seconds_ocr": words[p["doc_id"]]["sec"],
                      "failed": bool(c["f"].error or c["f"].truncated)})

    def total(ps: list[dict]) -> dict:
        add = lambda *k: sum(_dig(q, k) for q in ps)                                                                     # noqa: E731
        return {"pages": len(ps), "rows": add("rows"), "patram": {k: add("patram", k) for k in ("found", "product", "qty", "amount", "whole", "extra", "batch_cell_filled", "batch_cell_is_the_tax_code")},
                "ocr": {k: add("ocr", k) for k in ("found", "product", "qty", "amount", "whole", "extra")}, "ocr_anywhere": {k: add("ocr_anywhere", k) for k in ("product", "amount")},
                "amount": {k: add("amount", k) for k in ("both", "only_patram", "only_ocr", "neither")}, "added_afterwards_paired_by_name": {w: {k: add("by_name", w, k) for k in ("name", "qty", "taxable_value", "another_amount_of_the_row", "wrong_amount", "extra")} for w in ("patram", "ocr")}, "app": {k: add("app", k) for k in ("lines", "NO MATCH", "STOP SALE", "asks_for_a_count")}}
    en, hi = ([q for q in pages if q["part"] == k] for k in ("english", "hindi"))
    n, pick_ = np.array([q["rows"] for q in en]), np.random.default_rng(1).integers(0, len(en), (4000, len(en)))
    ci = lambda v: [round(float(q), 1) for q in np.quantile(100 * np.array(v)[pick_].sum(1) / n[pick_].sum(1), [0.025, 0.975])]                       # noqa: E731
    diff = [q["patram"]["whole"] - q["ocr"]["whole"] for q in en]
    up, down, sec = sum(d > 0 for d in diff), sum(d < 0 for d in diff), sorted(q["seconds_patram"] for q in pages)
    out = {"what": "Patram 1.5 and plain OCR on synthetic GST invoices made by somebody else. A supplementary check: no evidence about batch numbers, never added to the main test", "protocol": "docs/EXTERNAL_PROTOCOL.md",
           "planned_pages": len(sample()), "read_pages": len(pages), "not_read": missing, "pages_with_a_failed_or_cut_reply": sum(q["failed"] for q in pages),
           "english": total(en), "english_interval_percent": {w: {k: ci([q[w][k] for q in en]) for k in ("product", "qty", "amount", "whole")} for w in ("patram", "ocr")},
           "whole_row_pages": {"patram_better": up, "ocr_better": down, "same": len(en) - up - down, "p": round(float(stats.binomtest(up, up + down).pvalue), 6) if up + down else 1.0},
           "by_level": {k: total([q for q in en if q["level"] == k]) for k in LEVELS}, "by_layout": {k: total([q for q in en if q["layout"] == k]) for k in LAYOUTS}, "hindi": total(hi),
           "seconds": {"patram_median": round(float(np.median(sec)), 1), "patram_max": sec[-1], "ocr_median": round(float(np.median([q["seconds_ocr"] for q in pages])), 1)}, "each_page": pages}
    text = json.dumps(out, indent=1, ensure_ascii=False) + "\n"
    if check:
        same = OUT.read_text(encoding="utf-8") == text
        print("the same" if same else "NOT the same as the stored result")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "each_page"}, indent=1, ensure_ascii=False))
    return 0


def _dig(q, keys):
    for k in keys:
        q = q[k]
    return q


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["pick", "fetch", "read", "cover", "score"])
    ap.add_argument("--until", default="2026-12-28T10:30")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    os.environ.setdefault("AUSHANK_OCR_THREADS", "1")
    sys.exit({"pick": pick, "fetch": fetch, "read": lambda: read(a.until), "cover": cover, "score": lambda: score(a.check)}[a.what]())
