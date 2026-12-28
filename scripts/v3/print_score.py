#!/usr/bin/env python3
"""V3 against the simple system on photographs of the 24 printed sheets (docs/v3/PRINT_PROTOCOL.md). The sheet is the unit: its photographs are added up before any test.

  .venv/bin/python scripts/v3/print_score.py make       writes docs/v3/PRINT_LOCKS.json. The commit of that file is the freeze
  .venv/bin/python scripts/v3/print_score.py check
  .venv/bin/python scripts/v3/print_score.py score      once, results/v3/confirm_print.json, never overwritten
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3")]


LOCK, OUT = ROOT / "docs/v3/PRINT_LOCKS.json", ROOT / "results/v3/confirm_print.json"
FILES = ["docs/v3/PRINT_PROTOCOL.md", "docs/v3/V3_LOCKS.json", "scripts/v3/print_score.py", "v3data/print/seals.json"]


def mark(f: str) -> str:
    return hashlib.sha256((ROOT / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def must_fit() -> None:
    import v3_lock
    v3_lock.must_fit()
    rel = LOCK.relative_to(ROOT).as_posix()
    if not LOCK.exists() or subprocess.run(["git", "diff", "--quiet", "HEAD", "--", rel], cwd=ROOT).returncode or not subprocess.run(["git", "ls-files", rel], cwd=ROOT, capture_output=True, text=True).stdout.strip():
        sys.exit(f"REFUSED: {rel} is not committed")
    want = json.loads(LOCK.read_text(encoding="utf-8"))["files"]
    bad = [f for f in FILES if want.get(f) != mark(f)]
    if bad:
        sys.exit("REFUSED: changed since the freeze: " + ", ".join(bad))


def by_sheet(rows: list[dict]) -> list[dict]:
    out = []
    for n in sorted({r["sheet"] for r in rows}):
        x = [r for r in rows if r["sheet"] == n]
        out.append({"page": n, "recalls": sum(r["recalls"] for r in x), "simple_equal": sum(r["simple_equal"] for r in x),
                    **{s: {k: sum(r[s][k] for r in x) for k in ("slips", "work")} for s in ("V3", "simple", "careful")},
                    "rows_not_on_paper_shown": {s: sum(r["rows_not_on_paper_shown"][s] for r in x) for s in ("V3", "simple")}})
    return out


def result(rows: list[dict], gone: list[str]) -> dict:
    """Rows as v3_score.one gives them, with sheet, who and how."""
    import v3_score as s
    whole = s.summary(rows)                                                       # fills simple_equal
    whole.pop("tests")
    x = by_sheet(rows)
    tests = {"slips: V3 against simple": s.compare(x, lambda r: r["V3"]["slips"], lambda r: r["simple"]["slips"]),
             "slips: V3 against simple with at least as many rows to look at": s.compare(x, lambda r: r["V3"]["slips"], lambda r: r["simple_equal"]),
             "slips: V3 against careful": s.compare(x, lambda r: r["V3"]["slips"], lambda r: r["careful"]["slips"]),
             "work: V3 against simple": s.compare(x, lambda r: r["V3"]["work"], lambda r: r["simple"]["work"]),
             "rows shown that nobody printed: V3 against simple": s.compare(x, lambda r: r["rows_not_on_paper_shown"]["V3"], lambda r: r["rows_not_on_paper_shown"]["simple"])}
    parts = {}
    for k in ("how", "who"):
        for v in sorted({r[k] for r in rows}):
            y = [r for r in rows if r[k] == v]
            parts[f"{k}={v}"] = {"photos": len(y), "recalls": sum(r["recalls"] for r in y), **{z: [sum(r[z]["slips"] for r in y), sum(r[z]["work"] for r in y)] for z in ("V3", "simple", "careful")}}
    return {"what": __doc__.splitlines()[0], "photos": len(rows), "sheets": len(x), "not_read": gone, "tests_by_sheet": tests, "parts": parts, "all_photos": whole, "photos_one_by_one": rows}


def score() -> None:
    must_fit()
    if OUT.exists():
        sys.exit("REFUSED: scored already. The result stands")
    import make_challenge
    import read_challenge
    import v3_read
    import v3_score as s
    from aushank.reader import Doc
    truth = list(make_challenge.truths("print").values())                         # in the order of the sheets
    names, tools, rows, gone = {r["doc_id"]: r for r in read_challenge.pages("print")}, s.setting(), [], []
    for name, src in v3_read.docs("print"):
        p = names[name]
        r = s.one(Doc(name, src), truth[p["sheet"] - 1], v3_read.tape_file("print"), "v3-print", "print", tools)
        if r is None:
            gone.append(name)
        else:
            rows.append({**r, "sheet": p["sheet"], "who": p["who"], "how": p["how"]})
    if not rows:
        sys.exit("nothing is recorded")
    r = result(rows, gone)
    OUT.write_text(json.dumps(r, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in r.items() if k not in ("all_photos", "photos_one_by_one")}, indent=1))
    print(json.dumps({k: r["all_photos"][k] for k in ("recalls", "V3", "simple", "careful", "simple_at_equal_work", "rows_not_on_paper_shown")}, indent=1))


if __name__ == "__main__":
    what = (sys.argv[1:2] or [""])[0]
    if what == "make":
        if LOCK.exists():
            sys.exit("frozen already")
        LOCK.write_text(json.dumps({"what": "freeze of the test on photographs, before any photograph was read", "files": {f: mark(f) for f in FILES}}, indent=1), encoding="utf-8")
        print("made. Now commit it")
    elif what == "check":
        must_fit()
        print("photograph freeze: everything fits")
    elif what == "score":
        score()
    else:
        sys.exit(__doc__)
