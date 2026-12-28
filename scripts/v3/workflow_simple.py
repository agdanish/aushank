#!/usr/bin/env python3
"""The timing test with the simple system in the place of V3 (docs/v3/WORKFLOW_AMENDMENT.md). Bills, pairs, order, list, measures and arithmetic are those of scripts/v3/workflow.py, called as they are.

  .venv/bin/python scripts/v3/workflow_simple.py practice | freeze | check | build | score
  .venv/bin/python scripts/v3/workflow_simple.py add F.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3")]

import workflow as w                                                              # noqa: E402

w.LOCK, w.OUT, w.HERE = ROOT / "docs/v3/WORKFLOW_SIMPLE_LOCKS.json", ROOT / "results/v3/workflow_simple.json", ROOT / "results/v3/workflow_simple"
w.FILES = ["docs/v3/WORKFLOW_AMENDMENT.md", "docs/v3/WORKFLOW_PROTOCOL.md", "docs/v3/V3_LOCKS.json", "scripts/v3/workflow.py", "scripts/v3/workflow_simple.py", "product/simple.py"]
OLD = "Red and orange lines are the ones it is not sure about or found on the list. Orange frames on the picture show where they stand, blue frames a place where a line may be missing. Check those against the picture."
NEW = "Red and orange lines are the ones it found on the list or is not sure about. Orange frames on the picture show where they stand. Check those against the picture. If the tool says that the lines have to be counted, count the printed lines and look for one that it does not show."
if w.HTML.count(OLD) != 1 or w.HTML.count("<b>Blue frames:</b> ") != 1:
    sys.exit("the page of workflow.py has changed")
w.HTML = w.HTML.replace(OLD, NEW).replace("<b>Blue frames:</b> ", "<b>Count the lines:</b> ")


def shown(got, matcher) -> dict:
    """What the simple system puts before a person."""
    from PIL import ImageDraw
    from product import simple
    if got.thin or got.turned:
        sys.exit("a thin or turned page: V3 reads it in another way than the simple system")
    a = simple.from_reading(got.reading, matcher)
    img = got.page.img.convert("RGB").copy()
    d, lines = ImageDraw.Draw(img), []
    for x in a.lines:
        lines.append([x.product, x.batch, x.expiry, x.says if x.says != simple.NONE else "no match in the lists held", x.why, [f"{e.batch} {e.expiry}".strip() for e in x.listed]])
        if x.says != simple.NONE and x.line.band:
            d.rectangle((4, int(x.line.band[0]) - 4, img.width - 4, int(x.line.band[1]) + 4), outline=(214, 90, 0), width=4)
    order = {simple.STOP: 0, simple.LOOK: 1}
    return {"pic": w.jpeg(img), "lines": sorted(lines, key=lambda z: order.get(z[3], 2)), "places": [a.why_count] if a.count_page else []}


w.shown = shown


def committed(n: str) -> bool:
    return _committed(w.LOCK.relative_to(ROOT).as_posix() if n == "docs/v3/WORKFLOW_LOCKS.json" else n)


_committed, w.committed = w.committed, committed

if __name__ == "__main__":
    what = (sys.argv[1:2] or [""])[0]
    if what in ("practice", "build"):
        w.build(what == "practice")
    elif what == "freeze":
        if w.LOCK.exists():
            sys.exit("frozen already")
        w.LOCK.write_text(json.dumps({"what": "freeze of the amended workflow test, before a person saw one of its bills", "files": {f: w.sha(f) for f in w.FILES}}, indent=1), encoding="utf-8")
        print("made. Now commit it")
    elif what == "check":
        w.must_fit()
        print("amended workflow freeze: everything fits")
    elif what == "add":
        import time
        d = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        if d.get("what") != "aushank workflow" or d.get("id") not in ("person-1", "person-2"):
            sys.exit("REFUSED: not an answer of this test")
        w.HERE.mkdir(parents=True, exist_ok=True)
        (w.HERE / f"{d['id']}-{int(time.time())}.json").write_text(json.dumps(d, indent=0), encoding="utf-8")
        print(d["id"], len(d["answers"]), "bills")
    elif what == "score":
        w.must_fit()
        if w.OUT.exists():
            sys.exit("REFUSED: scored already")
        r = w.score()
        w.OUT.write_text(json.dumps(r, indent=1), encoding="utf-8")
        print(json.dumps({k: {a: b for a, b in v.items() if a != "answers"} for k, v in r["persons"].items()}, indent=1))
    else:
        sys.exit(__doc__)
