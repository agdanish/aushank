#!/usr/bin/env python3
"""What each guard of product/guard.py costs: how many more rows a person has to look at, for 100 rows, than with product/simple.py alone. Recorded replies, no model.

  .venv/bin/python scripts/guard_cost.py            writes product/guard_cost.json

Real bills: those of V1 that passed the privacy gate (results/rigour/v1_gate.json), seen before. Invented pages: the 100 test pages. It counts cost only. It says nothing about benefit.
On a page that has to be counted all its rows are looked at once, as in docs/rigour/V2_COMPARISON_PROTOCOL.md, section 3.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from aushank import codes                                                         # noqa: E402
from aushank.backends import Replay                                               # noqa: E402
from aushank.backends.cache import MissingReplies                                 # noqa: E402
from aushank.channel import Channel                                               # noqa: E402
from aushank.match import Matcher, Policy                                         # noqa: E402
from aushank.reader import Doc, Reader                                            # noqa: E402
from aushank.registry import Registry                                             # noqa: E402
from product import guard, simple                                                 # noqa: E402


UNMEASURED = {"two_tables": "needs every word that plain OCR saw on the picture. The recordings hold the rows of the table only. See product/two_tables.json"}
UNMEASURED["no_column"] = UNMEASURED["two_tables"]


def pages(name: str, splits: set[str], keep: set[str] | None) -> list[Doc]:
    rows = [json.loads(x) for x in (ROOT / "data" / name / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    return [Doc(r["doc_id"], ROOT / "data" / name / r["image"], name) for r in rows if r["split"] in splits and (keep is None or r["doc_id"] in keep)]


def measure(parts: list[tuple[str, set[str], set[str] | None, str]], m: Matcher) -> dict:
    names, n, base, unread, differ = tuple(k for k in guard.LINE + guard.PAGE if k not in UNMEASURED), 0, 0, [], 0
    fires, extra, where, spare = dict.fromkeys(names, 0), dict.fromkeys((*names, "all together", "those that ask by default"), 0), {k: [] for k in names}, 0
    bills = 0
    for name, splits, keep, tape in parts:
        reader = Reader(Replay(None, ROOT / f"results/recordings/{tape}.jsonl", "replay"), simple.config())
        for d in pages(name, splits, keep):
            try:
                b = reader.read([d])[0].only("fo")
            except (MissingReplies, FileNotFoundError):
                unread.append(d.doc_id)
                continue
            a = simple.from_reading(b, m)
            rows = guard.left_out(b, reader.last_replies[0])
            bills, n, base, spare = bills + 1, n + len(a.lines), base + a.rows_to_look_at, spare + len(rows)

            def looks(on) -> int:
                x = guard.look(b, a, m, rows, on, simple.judge)
                return len(a.lines) if a.count_page or x.page else sum(y.says != simple.NONE or i in x.asks for i, y in enumerate(a.lines))
            for k in names:
                x = guard.look(b, a, m, rows, {k}, simple.judge)
                hit = len(x.asks) + len(x.page)
                fires[k] += hit
                more = looks({k}) - a.rows_to_look_at
                extra[k] += more
                if hit:
                    where[k].append(d.doc_id)
            extra["all together"] += looks(set(names)) - a.rows_to_look_at
            extra["those that ask by default"] += looks(guard.ON) - a.rows_to_look_at
            differ += sum(len({codes.batch(v.get("batch")) for v in y.line.views.values()} - {None}) > 1 for y in a.lines)
    return {"bills": bills, "rows": n, "rows_to_look_at_with_simple": base, "rows_of_plain_ocr_left_out_by_the_reader": spare, "rows_with_two_different_numbers": differ, "pages_without_a_recording": len(unread),
            "guards": {k: {"fires": fires.get(k), "extra_looks": v, "extra_looks_per_100_rows": round(100 * v / max(1, n), 2), **({"pages": where[k][:12]} if k in where else {})} for k, v in extra.items()} | {k: {"not_measured": v} for k, v in UNMEASURED.items()}}


def main() -> None:
    cfg = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
    ch, pol = Channel.load(ROOT / cfg["channel"]) if cfg["channel"] else Channel(), Policy(**cfg["policy"])
    gate = json.loads((ROOT / "results/rigour/v1_gate.json").read_text(encoding="utf-8"))["pages"]
    passed = {k for k, v in gate.items() if v["pass"]}
    old, new = Matcher(Registry.held(ROOT, old_bills=True), ch, pol), Matcher(Registry.held(ROOT), ch, pol)
    out = {"what": "cost of the guards in rows to look at, beside product/simple.py. Seen bills, recorded replies. No benefit was measured", "guard": guard.VERSION, "on": sorted(guard.ON),
           "rule": "a guard asks by default only when it costs under 1 look for 100 rows on the real bills",
           "real bills of V1 that passed the gate": measure([("bills", {"blind"}, passed, "bills-blind"), ("bills", {"dev", "holdout"}, passed, "bills-dev-holdout")], old),
           "invented test pages": measure([("synthetic", {"test"}, None, "synthetic-test")], new)}
    (ROOT / "product/guard_cost.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
