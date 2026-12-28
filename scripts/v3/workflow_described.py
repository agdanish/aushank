#!/usr/bin/env python3
"""What lies behind the timing test. DESCRIBED AFTER THE RESULT WAS SEEN: it changes nothing in results/v3/workflow_ready.json, which stands as registered.

  .venv/bin/python scripts/v3/workflow_described.py       results/v3/workflow_described.json

1. The test page sorts the rows of the tool: those on the list come first, without a line number. The answer buttons say "Line 1, Line 2 ...". So "Line 1" can mean the first line on the paper or the first row of the table.
   The registered rule counts lines on the paper. Here is counted how many of the "wrong" answers name the table row that holds the listed batch.
2. The pairs without the bills on which somebody left the page.
3. What the tool had said about the listed batch, and whether the person then named it. Our main measure takes a flagged line as found. That holds only if the person decides rightly.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/v3")]
OUT = ROOT / "results/v3/workflow_described.json"
flat = lambda s: re.sub(r"[^A-Z0-9]", "", (s or "").upper())                      # noqa: E731


def ratio(pairs: list[tuple[float, float]]) -> dict:
    """The arithmetic of the registered measure (scripts/v3/workflow.py, result) on other pairs."""
    d = np.array([np.log(max(1, t) / max(1, h)) for h, t in pairs])
    g = np.random.default_rng(1)
    flips = np.abs((g.choice([-1, 1], (20000, len(d))) * d).mean(1))
    boot = d[g.integers(0, len(d), (4000, len(d)))].mean(1)
    return {"pairs": len(d), "time_ratio": round(float(np.exp(d.mean())), 3), "low": round(float(np.exp(np.quantile(boot, 0.025))), 3), "high": round(float(np.exp(np.quantile(boot, 0.975))), 3),
            "p": round(float((1 + (flips >= abs(d.mean()) - 1e-12).sum()) / 20001), 5)}


def named(answer, on_paper: int, rows: list, batch: str) -> str:
    """What an answer on a bill with a listed batch names. rows: the table of the tool as it stood on the page."""
    if answer == on_paper + 1:
        return "the line on the paper"
    if isinstance(answer, int) and answer <= len(rows) and any(flat(e).startswith(flat(batch)) for e in rows[answer - 1][5]):
        return "the row of the table that holds the listed batch"
    return "no line" if answer == "none" else "something else"


def main() -> None:
    from aushank import data
    r = json.loads((ROOT / "results/v3/workflow_ready.json").read_text(encoding="utf-8"))["persons"]
    truth = {x["doc_id"]: x["truth"]["lines"] for x in data.rows("synthetic", "test")}
    out = {"what": __doc__.splitlines()[0], "persons": {}}
    for k in (1, 2):
        page = (ROOT / f"reviewer-package/check-bills-{k}.html").read_text(encoding="utf-8")
        rows = {b["id"]: b.get("lines", []) for b in json.loads(re.search(r"const D=(\{.*?\}),L=", page, re.S)[1])["bills"]}
        a = r[f"person-{k}"]["answers"]
        tool = [x for x in a if x["way"] == "tool" and x["kind"] == "listed"]
        kinds = [named(x["answer"], x["line"], rows[x["bill"]], truth[x["bill"]][x["line"]]["batch"]) for x in tool]
        verdicts: dict = {}
        for x, n in zip(tool, kinds, strict=True):
            here = [e[3] for e in rows[x["bill"]] if any(flat(z).startswith(flat(truth[x["bill"]][x["line"]]["batch"])) for z in e[5])]
            v = verdicts.setdefault(here[0] if here else "not flagged", {"bills": 0, "named": 0})
            v["bills"] += 1
            v["named"] += n.startswith("the")
        pairs: dict = {}
        for x in a:
            pairs.setdefault(x["pair"], {})[x["way"]] = x
        full = [p for p in pairs.values() if len(p) == 2]
        calm = [(p["hand"]["seconds"], p["tool"]["seconds"]) for p in full if not p["hand"]["left_the_page"] and not p["tool"]["left_the_page"]]
        wrong = {way: {kind: [sum(x["way"] == way and x["kind"] == kind and not x["right"] for x in a), sum(x["way"] == way and x["kind"] == kind for x in a)] for kind in ("listed", "neighbour", "none")} for way in ("hand", "tool")}
        out["persons"][f"person-{k}"] = {"listed_bills_with_the_tool": len(tool), "their_answers_name": {n: kinds.count(n) for n in ("the line on the paper", "the row of the table that holds the listed batch", "no line", "something else")},
                                         "found_by_either_numbering": sum(n.startswith("the") for n in kinds), "by_what_the_tool_said": verdicts, "found_by_hand": r[f"person-{k}"]["hand"]["listed_and_named"], "wrong_of_bills_by_task": wrong,
                                         "pairs_without_interruption": ratio(calm), "longest_seconds": max(x["seconds"] for x in a)}
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
