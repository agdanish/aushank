#!/usr/bin/env python3
"""One look at each tuning page, asked in different ways, and what each way reads. Tuning pages only; nothing here is a result for the report.

  python scripts/look_ab.py --sets bills --on dev                       the real tuning bills
  python scripts/look_ab.py --sets synthetic --on tune --limit 60       invented pages, phone photos among them

Arms: json24 is what is sent today. markdown24 asks for a markdown table. json48 asks the server for twice the tiles (mm_processor_kwargs).
One request a page and arm. Replies are recorded in --out, so a second run costs nothing. Written to --out/summary.json: batch numbers read right,
rows read, pages with no usable table, prompt and output tokens, seconds; and each arm against json24, page by page.
If an arm has the same mean prompt tokens as json24 although it asked for more tiles, the server ignored the request: the summary says so.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aushank import codes, data, parse, prompts                                  # noqa: E402
from aushank.backends import Replay, make                                        # noqa: E402
from aushank.reader import Config, Reader, _Page                                 # noqa: E402

ARMS = {"json24": {"layout": "json", "max_crops": 0}, "markdown24": {"layout": "markdown", "max_crops": 0}, "json48": {"layout": "json", "max_crops": 48}}


def right(truth: list[dict], read) -> tuple[int, int]:
    """(batch numbers of the labels that the look holds exactly, how many the labels hold). Each read number counts once."""
    want = Counter(k for x in truth if (k := codes.batch(x.get("batch"))))
    got = Counter(k for x in read if (k := codes.batch(x.get("batch"))))
    return sum((want & got).values()), sum(want.values())


def summarise(pages: dict[str, list[dict]]) -> dict:
    """``pages``: arm -> one record per page, the same pages in the same order."""
    out = {}
    for arm, rs in pages.items():
        out[arm] = {"pages": len(rs), "batch_right": sum(r["right"] for r in rs), "batch_labelled": sum(r["of"] for r in rs),
                    "rows_read": sum(r["rows"] for r in rs), "rows_labelled": sum(r["rows_of"] for r in rs), "no_usable_table": sum(r["trouble"] for r in rs),
                    "prompt_tokens": round(statistics.mean(r["in"] for r in rs)), "output_tokens": round(statistics.mean(r["out"] for r in rs)),
                    "seconds": round(statistics.mean(r["sec"] for r in rs), 2)}
        if arm != "json24" and "json24" in pages:
            pair = [r["right"] - b["right"] for r, b in zip(rs, pages["json24"])]
            out[arm]["against_json24"] = {"pages_better": sum(x > 0 for x in pair), "pages_worse": sum(x < 0 for x in pair)}
            if ARMS[arm]["max_crops"]:
                out[arm]["tiles_honoured"] = out[arm]["prompt_tokens"] > 1.05 * statistics.mean(r["in"] for r in pages["json24"])
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sets", default="bills", choices=["bills", "synthetic"])
    ap.add_argument("--on", default="dev", choices=["dev", "holdout", "tune", "calibration"])     # no test split can be named
    ap.add_argument("--limit", type=int)
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--backend", default="openai", choices=["openai", "simulated"])
    ap.add_argument("--out", default="results/look_ab")
    a = ap.parse_args()
    backend = make(a.backend)
    docs = data.load(a.sets, a.on, a.limit, to=a.backend)
    if not docs:
        sys.exit(f"no pages in {a.sets}:{a.on}")
    out = ROOT / a.out
    tape = Replay(backend, out / "replies.jsonl", "live")
    pages: dict[str, list[dict]] = {}
    for arm in a.arms.split(","):
        reader = Reader(tape, Config(**ARMS[arm]))
        pgs = [_Page(d) for d in docs]
        reqs = [reader._req(pg, "f", prompts.table(d.kind, reader.cfg.layout), lambda pg=pg: pg.whole) for d, pg in zip(docs, pgs)]
        got = tape.run(reqs)
        if lost := [c.error for c in got if c.error]:
            sys.exit(f"{arm}: {len(lost)} requests got no answer, first: {lost[0]}. Nothing is written; run the same command again")
        pages[arm] = []
        for d, c in zip(docs, got):
            read = parse.lines(c, "f")[0]
            ok, of = right(d.truth["lines"], read)
            pages[arm].append({"doc_id": d.doc_id, "right": ok, "of": of, "rows": len(read), "rows_of": len(d.truth["lines"]),
                               "trouble": bool(parse.trouble(c)), "in": c.prompt_tokens, "out": c.output_tokens, "sec": c.seconds})
    tape.close()
    s = {"of": f"{a.sets}:{a.on}", "model": tape.identity, "arms": summarise(pages), "pages": pages}
    (out / "summary.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
    print(f"{s['of']}, {s['model']}")
    for arm, x in s["arms"].items():
        print(arm, json.dumps(x))
    return 0


if __name__ == "__main__":
    sys.exit(main())
