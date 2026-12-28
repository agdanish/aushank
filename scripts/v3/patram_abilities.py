#!/usr/bin/env python3
"""What three abilities of Patram 1.5 are worth on the same lines: its own marks of doubt, an enlarged strip, and a doubtful number spelled out sign by sign. EXPLORATORY, on pages that were seen before. Recorded replies only.

  python scripts/v3/patram_abilities.py [FILE.json]          results/v3/patram_abilities.json. Under a minute

The 100 invented test pages of the first evaluation, read with bf16 weights on an NVIDIA A30 on 26 December 2026. No model is called, no threshold is chosen, and nothing of the product depends on this.
A line is a printed line with a batch number, paired with what Patram gave by content (aushank.mock.pairs). Right: every letter and digit of the batch number.

  marks    the same request once without and once with "mark anything you cannot read clearly". Marked: a mark of blur, an entry in the list "unclear", or no number
  strip    the row again on an enlarged strip of the table. Our first app asked for strips on every page where it had doubt or came near a listed batch
  spelled  one row, one number, sign by sign. Asked only where the first app was in doubt, so these are hard lines and not a sample
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "tools"), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour")]


def share(a: int, b: int) -> dict:
    return {"count": a, "of": b, "per_100": round(100 * a / b, 1) if b else None}


def main() -> int:
    if not (ROOT / "data/synthetic/images").exists():
        import page_facts
        import reproduce
        facts = page_facts.read("invented")
        reproduce.ready(facts)
        with page_facts.standing_in(facts):
            return count()
    return count()


def count() -> int:
    import contribution as c
    from aushank import codes, mock
    from aushank.backends import Replay
    from aushank.reader import Config, Reader

    tape = Replay(None, ROOT / "results/recordings/synthetic-test.jsonl", "replay")
    reader = Reader(tape, Config(**json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8")), ask_doubt=True, ask_raw=True))
    docs = [d for d, *_ in c.b.s.pages("seen")]
    n, strips, spelled, pages = Counter(), Counter(), Counter(), 0
    for d in docs:
        reading, printed = reader.read([d])[0], mock.truth_lines({"lines": c.b.s.lines_of(d.truth)})
        pages += 1
        at = mock.pairs(printed, mock.shown_lines(reading.lines, "f"))
        for i, x in enumerate(printed):
            true = codes.batch(x.get("batch"))
            if not true:
                continue
            n["lines"] += 1
            views = reading.lines[at[i]].views if i in at else {}
            got = {k: codes.batch(v.get("batch")) for k, v in views.items()}
            if "f" in views and "fd" in views:
                cell = views["fd"].cells["batch"]
                marked = cell.mark != "clear" or not got["fd"]
                n["both looks"] += 1
                n["plain right"] += got["f"] == true
                n["with marks right"] += got["fd"] == true
                n["marked, " + ("right" if got["fd"] == true else "wrong")] += marked
                n["wrong"] += got["fd"] != true
                n["same number in both looks"] += got["f"] == got["fd"]
            for tally, k in ((strips, "s"), (spelled, "p")):
                seen = [got[v] for v in got if v[0] == k and v not in ("fd",)]
                if seen and "f" in got:
                    before, after = got["f"] == true, seen[-1] == true
                    tally["lines"] += 1
                    tally["first look right"] += before
                    tally["this look right"] += after
                    tally["mended"] += after and not before
                    tally["spoiled"] += before and not after
                    tally["other number than the first look"] += seen[-1] != got["f"]
                    tally["other number, and the first look was wrong"] += seen[-1] != got["f"] and not before
    wrong, right = n["wrong"], n["both looks"] - n["wrong"]
    v1 = json.loads((ROOT / "results/summary.json").read_text(encoding="utf-8"))["sets"]["synthetic"]["methods"]
    methods = {k: {q: v1[k][q] for q in ("label", "missed_per_100", "eye_checks_per_100") if q in v1[k]} for k in ("plain", "abstains", "near_expiry", "patram_only", "aushank")}
    out = {"what": __doc__.splitlines()[0], "kind": "exploratory, on pages that were seen before", "pages": pages, "lines_with_a_batch_number": n["lines"],
           "marks": {"lines": n["both looks"], "right without the request for marks": share(n["plain right"], n["both looks"]), "right with it": share(n["with marks right"], n["both looks"]),
                     "same number in both looks": share(n["same number in both looks"], n["both looks"]),
                     "wrong numbers that Patram marked": share(n["marked, wrong"], wrong), "right numbers that Patram marked": share(n["marked, right"], right)},
           "strip": dict(strips), "spelled": dict(spelled), "methods of the first evaluation, from results/summary.json": methods}
    to = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results/v3/patram_abilities.json"
    to.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
