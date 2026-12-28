#!/usr/bin/env python3
"""The systems side by side on real, masked trade bills: Patram alone, the simple system, the V1 app, V3 as it is shown (docs/rigour/V2_COMPARISON_PROTOCOL.md). V3 uses the replies that V2 records anyway; only thin pages need two more questions, on a white sheet.

  .venv/bin/python scripts/v3/v3_on_bills.py seen            V1's real bills, each printed line once, recorded replies: seen, so an expectation and no result     results/v3/v3_on_seen_bills.json
  .venv/bin/python scripts/v3/v3_on_bills.py read --until T  the thin V2 pages on a sheet, after v2_read.py
  .venv/bin/python scripts/v3/v3_on_bills.py score           once, after V2's labels are final, committed and scored                                            results/rigour/v2_comparison.json
  .venv/bin/python scripts/v3/v3_on_bills.py freeze | check
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour")]

import v2_score as v2                                                             # noqa: E402
import v3_as_shown as shown                                                       # noqa: E402
import v3_score as s                                                              # noqa: E402

import numpy as np                                                                # noqa: E402
from scipy.optimize import linear_sum_assignment                                  # noqa: E402

from aushank import codes, complete, data, mock, page                             # noqa: E402
from aushank.backends import Replay                                               # noqa: E402
from aushank.backends.cache import MissingReplies                                 # noqa: E402
from aushank.channel import Channel                                               # noqa: E402
from aushank.match import Matcher, Policy                                         # noqa: E402
from aushank.methods import BY_NAME, FIRST, second_look                           # noqa: E402
from aushank.reader import Doc, Reader, _same_row                                 # noqa: E402
from aushank.registry import Failed, Registry                                     # noqa: E402
from v3 import decide as d3                                                       # noqa: E402
from v3 import pipeline                                                           # noqa: E402

shown.BillReading.only, s._pointed = shown.only, shown.pointed                    # V3 as it is shown: the lines that it hides are hidden here too (docs/v3/V3_ERRATA.md)
LOCK, OUT = ROOT / "docs/rigour/V2_COMPARISON_LOCKS.json", ROOT / "results/rigour/v2_comparison.json"
FILES = ["docs/rigour/V2_COMPARISON_PROTOCOL.md", "docs/v3/V3_LOCKS.json", "docs/rigour/V2_LOCKS.json", "scripts/v3/v3_on_bills.py", "scripts/v3/v3_as_shown.py", "scripts/rigour/adjudicate.py", "docs/rigour/V2_ADJUDICATION.md", "results/rigour/v2_gate.json"]
SHEETS, V2TAPE = ROOT / "v3data/recordings/v3-bills.jsonl", ROOT / "v2/recordings/bills-blind.jsonl"
FEWEST, APP_TAU = 100, 1.1521                                                                  # V1's own, as in V2's protocol
s.TAUS.update({"fo_part": v2.NEW_TAUS["fo_part"], "fo_linkage": v2.NEW_TAUS["fo_linkage"]})      # the rivals get the thresholds from V1's 64 real tuning bills; V3 keeps the one it was frozen with


def alike(a, b) -> float:
    """How likely two readings are the same printed row: the rule of V1 and the expiry month. Typed labels hold no product name, so without the month a misread number and amount leave nothing to pair by."""
    x, y = codes.expiry(a.get("expiry")), codes.expiry(b.get("expiry"))
    return _same_row(a, b) + (0.6 if x and x == y else 0.0)


def pairs(printed: list, shown: list, need: float = 1.0) -> dict[int, int]:
    """Printed row -> shown line, one to one, by content as in V1 (mock.pairs), with the month. What is left over on both sides in the same number is paired in order: then no row can be missing, only misread."""
    if not printed or not shown:
        return {}
    m = np.array([[alike(a, b) + 0.02 * (1 - abs(i / len(printed) - j / len(shown))) for j, b in enumerate(shown)] for i, a in enumerate(printed)])
    m[m < need] = 0.0
    at = {int(i): int(j) for i, j in zip(*linear_sum_assignment(-m)) if m[i, j] > 0}
    p, q = [i for i in range(len(printed)) if i not in at], [j for j in range(len(shown)) if j not in at.values()]
    return at | (dict(zip(p, q)) if len(p) == len(q) else {})


mock.pairs = pairs                                                                # in this program only; the frozen scorers keep their own


def pointed_beside(reading, me, truth: dict, i: int, tau: float, t) -> bool:
    """A row can stand on the screen twice, once from each reader, when the two readings differ too much to be joined. The person is sent to the row if ANY of its lines is stopped or flagged."""
    x = truth["lines"][i]
    own = mock._matcher([Failed("", x["batch"], "", codes.expiry(x.get("expiry")) or "", list="mock")], *t)
    lines, row = mock.lines_of(reading, me), mock.truth_lines(truth)[i]
    for ln, seen in zip(lines, mock.shown_lines(lines, me.views)):
        if alike(row, seen) >= 1.0 and any(codes.batch(v.get("batch")) for v in ln.views.values()):      # flagged for its number, near this batch. A line without a number is flagged on any page and points nowhere
            stop, need = me.judge(ln, own, reading)
            if stop or need >= tau:
                return True
    return False


def tools():
    cfg = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
    return Registry.held(ROOT, old_bills=True), Channel.load(ROOT / cfg["channel"]) if cfg["channel"] else Channel(), Policy(**cfg["policy"])


def is_thin(d) -> bool:
    return min(page.straighten(page.load(d.source))[0].size) < pipeline.THIN


def one(d, tape: Path, t) -> dict | None:
    """One bill: V3, simple, careful and the V1 app, from one recording. Truth: d.truth["lines"]. A line whose number nobody could read is no recall, but it is a printed row."""
    reg, ch, pol = t
    box = lambda f: Replay(None, f, "replay")                                       # noqa: E731
    m = Matcher(reg, ch, pol)
    try:
        thin = is_thin(d)
        r = Reader(box(tape), pipeline.config())
        b1 = r.read([d])[0].only("fo")
    except (MissingReplies, FileNotFoundError):
        return None
    try:
        got = pipeline.read(box(SHEETS), Doc(d.doc_id, d.source, "v3-bills")) if thin else pipeline.read(box(tape), d)
    except (MissingReplies, FileNotFoundError):
        got = None                                                                # V3 has no reply on a sheet for this thin page: the other systems are scored all the same
    have, full, _ = v2.read([d], tape, {})
    if not have:
        return None
    truth = {"doc_id": d.doc_id, "lines": d.truth["lines"]}
    n = len(truth["lines"])
    trials, idle, a, kept = [], [], None, None
    if got:
        a = pipeline.answer(got, m)
        ghosts = {id(x) for x in a.not_on_paper}
        b3 = got.reading.only("fo")
        kept = d3.replace(b3, lines=[x for x in b3.lines if id(x) not in ghosts])
        kept = d3.join(kept) if d3.V3.join else kept
        trials, idle = mock.run(kept, truth, [s.RULES[0]], reg, ch, pol)
    for rule in s.RULES[1:3]:
        x, y = mock.run(b1, truth, [rule], reg, ch, pol)
        trials, idle = trials + x, idle + y
    x, y = mock.run(b1.only("f"), truth, [BY_NAME["plain"]], reg, ch, pol)          # what Patram alone gives: its lines, and the exact number on the list
    trials, idle = trials + x, idle + y
    x, y = mock.run(b1.only("f"), truth, [BY_NAME["near_expiry"]], reg, ch, pol)    # Patram alone with one edit and the expiry: only for the comparison at the same budget
    trials, idle = trials + x, idle + y
    x, y = mock.run(full[0], truth, [BY_NAME["lean"]], reg, ch, pol)
    trials, idle = trials + x, idle + y
    f, o = sum("f" in x.views for x in b1.lines), sum("o" in x.views for x in b1.lines)
    sums = bool(b1.lines) and complete.assess(b1).proven
    mine = full[0].only("fspo" if second_look(m, full[0]) else FIRST)
    simply = not (sums or f == o and f > 0)
    count = {"patram": False, "patram, fuzzy": False, "V3": a.account.count_page if a else None, "simple": simply, "app, page rule of simple": simply, "careful": not sums, "app": not (bool(mine.lines) and complete.assess(mine).proven)}
    taus = {**s.TAUS, "lean": APP_TAU, "plain": 0.0, "near_expiry": s.TAUS["near_expiry"]}
    near = s._pointed(a, got, truth, trials) if a else set()
    first = b1.only("f")
    what = {"decide": (kept, s.RULES[0]), "fo_part": (b1, s.RULES[1]), "fo_linkage": (b1, s.RULES[2]), "lean": (mine, BY_NAME["lean"]), "plain": (first, BY_NAME["plain"]), "near_expiry": (first, BY_NAME["near_expiry"])}
    out = {"page": d.doc_id, "group": d.truth.get("group"), "printed": n, "recalls": sum(x.method == "fo_part" for x in trials), "thin": thin, "turned": bool(got and got.turned), "state": a.account.state if a else None,
           "rows_not_on_paper_shown": {"V3": max(0, len(kept.lines) - n) if a else 0, "simple": max(0, len(b1.lines) - n), "app": max(0, len(mine.lines) - n)}}
    for name, k in (("V3", "decide"), ("simple", "fo_part"), ("careful", "fo_linkage"), ("app", "lean"), ("app, page rule of simple", "lean"), ("patram", "plain"), ("patram, fuzzy", "near_expiry")):
        if name == "V3" and not a:
            out[name] = None
            continue
        tr = [x for x in trials if x.method == k]
        miss = [bool(x) and not pointed_beside(*what[k], truth, x_.line, taus[k], t) for x, x_ in zip(mock.missed(tr, taus[k]), tr)]
        lost = [w and x.omitted for w, x in zip(miss, tr)]
        seen = [count[name] or name == "V3" and x.line in near for x in tr]
        eye = int(mock.reviewed([x for x in idle if x.method == k], taus[k]).sum())
        out[name] = {"slips": float(sum(w and not (g and z) for w, g, z in zip(miss, lost, seen))), "missed": float(sum(miss)), "row_not_shown": sum(lost), "eye_checks": eye,
                     "needs": {"listed": [[float(x.need), bool(x.stop), bool(x.omitted and z)] for x, z in zip(tr, seen)], "innocent": [[float(x.need), bool(x.stop)] for x in idle if x.method == k and not x.on_list]},
                     "work": n if count[name] else eye + (len(a.account.places) if name == "V3" else 0), "page_to_count": count[name]}      # a page to count holds its flagged lines: they are not work twice
    return out


def at_budget(rows: list[dict], name: str, per_100: float) -> dict | None:
    """Slips of one system with its threshold moved after the fact as low as its work allows: at most so many rows to look at for 100 printed ones, pages to count included. None: counting pages alone costs more."""
    most = per_100 * sum(r["printed"] for r in rows) / 100
    rows = [r for r in rows if r[name]]
    fixed = sum(r[name]["work"] if r[name]["page_to_count"] else r[name]["work"] - r[name]["eye_checks"] for r in rows)
    idle = [n for r in rows if not r[name]["page_to_count"] for n, stop in r[name]["needs"]["innocent"] if not stop]
    if fixed > most:
        return None
    best = None
    for tau in sorted({*idle, 3e9}, reverse=True):
        if fixed + sum(n >= tau for n in idle) > most:
            break
        best = tau
    if best is None:
        return None
    below = max((n for n in idle if n < best), default=-2e9)                       # as low as it goes without one more look
    slips = [sum(not (stop or n > below or found) for n, stop, found in r[name]["needs"]["listed"]) for r in rows]
    return {"slips": sum(slips), "rows_to_look_at": fixed + sum(n > below for n in idle), "bills_with_a_slip": sum(x > 0 for x in slips)}


def summary(rows: list[dict]) -> dict:
    names = ("patram", "patram, fuzzy", "simple", "app", "app, page rule of simple", "V3", "careful")
    out = {"bills": len(rows), "printed_rows": sum(r["printed"] for r in rows), "recalls": sum(r["recalls"] for r in rows), "thin": sum(r["thin"] for r in rows), "turned": sum(r["turned"] for r in rows)}
    for z in names:
        have = [r for r in rows if r[z]]
        out[z] = {"bills": len(have)} | {k: sum(r[z][k] for r in have) for k in ("slips", "missed", "row_not_shown", "eye_checks", "work", "page_to_count")} | {"bills_without_any_work": sum(r[z]["work"] == 0 for r in have)}
    out["rows_not_on_paper_shown"] = {z: sum(r["rows_not_on_paper_shown"][z] for r in rows) for z in ("V3", "simple", "app")}
    pair = lambda k, a, b: s.compare([r for r in rows if r[a] and r[b]], lambda r: r[a][k], lambda r: r[b][k])                     # noqa: E731
    first, second = pair("slips", "simple", "patram"), pair("work", "simple", "app")
    enough = len(rows) >= FEWEST
    out["tests_in_order"] = [{"1. slips: simple against Patram alone": first if enough else "not tested, too few bills"},
                             {"2. rows to look at: simple against the V1 app": second if enough and first["verdict"] == "fewer" else "not tested"}]
    out["tests"] = {f"{k}: {a} against {b}": pair(k, a, b) for k in ("slips", "work") for a, b in (("simple", "patram"), ("simple", "app"), ("V3", "simple"), ("V3", "app"), ("app", "patram"), ("simple", "careful"), ("simple", "app, page rule of simple"), ("simple", "patram, fuzzy"))}
    out["same_budget"] = {f"at most {b} rows of 100": {z: at_budget(rows, z, b) for z in ("patram, fuzzy", "simple", "app", "V3", "careful")} for b in (1, 2, 3, 5, 10, 20)}
    out["slips_of_V3"] = [r["page"] for r in rows if r["V3"] and r["V3"]["slips"]]
    out["slips"] = {z: [r["page"] for r in rows if r[z] and r[z]["slips"]] for z in names}
    return out


def show(r: dict) -> None:
    print(json.dumps({k: v for k, v in r.items() if k != "tests"}, indent=1))
    for k, v in r["tests"].items():
        print(k, v)


def seen() -> None:
    """The V1 bills. Blind ones without the 13 doubled label rows (results/rigour/method_rescore.json)."""
    twice = json.loads((ROOT / "results/rigour/method_rescore.json").read_text(encoding="utf-8"))["phantom_rows"]
    t, out = tools(), {"what": "frozen V3 on V1's real bills from recorded bf16 replies. These bills were seen while V3 was made: an expectation, no result. V3 has no reply on a sheet for thin pages and is not scored there"}
    parts = {"blind, each line once": (["blind"], "bills-blind"), "tuning": (["dev", "holdout"], "bills-dev-holdout")}
    for name, (splits, tape) in parts.items():
        docs = [d for x in splits for d in data.load("bills", x, to="nobody") if d.truth["lines"]]
        for d in docs:
            d.truth["lines"] = [x for i, x in enumerate(d.truth["lines"]) if i + 1 not in twice.get(d.doc_id, [])]                 # the file counts from 1
        got = [one(d, ROOT / f"results/recordings/{tape}.jsonl", t) for d in docs]
        out[name] = {**summary([r for r in got if r]), "left_out": [d.doc_id for d, r in zip(docs, got) if not r],
                     "bills_one_by_one": {r["page"]: {z: [r[z]["slips"], r[z]["work"]] for z in ("patram", "simple", "app", "V3", "careful") if r[z]} for r in got if r}}
        print("==", name)
        show({k: v for k, v in out[name].items() if k != "bills_one_by_one"})
    (ROOT / "results/v3/v3_on_seen_bills.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


def sha(f: str) -> str:
    return hashlib.sha256((ROOT / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def committed(f: Path) -> bool:
    n = f.relative_to(ROOT).as_posix()
    return f.exists() and not subprocess.run(["git", "diff", "--quiet", "HEAD", "--", n], cwd=ROOT).returncode and not subprocess.run(["git", "ls-files", "--error-unmatch", n], cwd=ROOT, capture_output=True).returncode


def must_fit() -> None:
    import v2_gate_apply
    import v2_lock
    import v3_lock
    v2_lock.must_fit()
    v3_lock.must_fit()
    v2_gate_apply.check()
    if not committed(LOCK):
        sys.exit("REFUSED: the freeze of this analysis is not committed")
    want = json.loads(LOCK.read_text(encoding="utf-8"))["files"]
    if bad := [f for f in FILES if want.get(f) != sha(f)]:
        sys.exit("REFUSED: changed since the freeze: " + ", ".join(bad))


def read(until: str) -> int:
    must_fit()
    end = dt.datetime.fromisoformat(until).replace(tzinfo=dt.timezone.utc)
    os.environ.update(PATRAM_BASE_URL="http://localhost:8011/v1", PATRAM_CONCURRENCY="1", PATRAM_TIMEOUT="3600", PATRAM_PRECISION="8bit-cpu", PATRAM_GPU="none, 4 processor cores",
                      PATRAM_REVISION="02bef1fe7f87ee19288aacca852a7314567e3d96", PATRAM_MODEL_NAME="patram")
    from aushank.backends import WithWitness, make
    inner, n, bad = WithWitness(make("openai")), 0, 0
    if "8bit-cpu" not in inner.identity or "SIMULATED" in inner.identity:
        sys.exit(f"REFUSED: the server calls itself {inner.identity}")
    for d in sorted(data.load("bills", "blind", root=ROOT / "v2", to="openai"), key=lambda d: d.doc_id):
        if dt.datetime.now(dt.timezone.utc) >= end:
            print("the time is over")
            break
        if is_thin(d):
            tape = Replay(inner, SHEETS)
            try:
                bad += bool(pipeline.read(tape, Doc(d.doc_id, d.source, "v3-bills")).failed)
            finally:
                tape.close()
            n += 1
    print(f"{n} thin pages on a sheet, {bad} with failed calls")
    return 2 if bad else 0


def score() -> None:
    must_fit()
    final = ROOT / "v2/labels/final.json"
    if OUT.exists():
        sys.exit("REFUSED: scored already. The result stands")
    if not committed(final) or not committed(v2.OUT):
        sys.exit("REFUSED: V2's labels and V2's own result come first, committed")
    typed, left, docs = json.loads(final.read_text(encoding="utf-8"))["bills"], {}, []
    old = {v2.key(r["truth"]["lines"]): r["doc_id"] for r in data.rows("bills") if r["truth"]["lines"]}
    for d in sorted(data.load("bills", "blind", root=ROOT / "v2", to="nobody"), key=lambda d: d.doc_id):      # the same bills as V2: typed, with products, no repeats
        x = typed.get(d.doc_id)
        if x is None or x["other"] or not x["lines"]:
            left[d.doc_id] = "not typed" if x is None else x["other"] or "no lines"
            continue
        d.truth["lines"] = [{"sno": None, "product": None, "batch": None if q or not b else b, "expiry": e or None, "qty": None, "amount": a or None} for b, e, a, q in x["lines"]]
        k = v2.key(d.truth["lines"])
        if k in old:
            left[d.doc_id] = f"the same lines as {old[k]}"
            continue
        old[k] = d.doc_id
        docs.append(d)
    t, rows = tools(), []
    for d in docs:
        r = one(d, V2TAPE, t)
        if r:
            rows.append(r)
        else:
            left[d.doc_id] = "not read"
    r = {"what": __doc__.splitlines()[0], "left_out": left, **summary(rows), "bills_one_by_one": rows}
    OUT.write_text(json.dumps(r, indent=1), encoding="utf-8")
    show({k: v for k, v in r.items() if k != "bills_one_by_one"})


if __name__ == "__main__":
    what = (sys.argv[1:2] or [""])[0]
    if what == "seen":
        seen()
    elif what == "read":
        sys.exit(read(sys.argv[sys.argv.index("--until") + 1]))
    elif what == "score":
        score()
    elif what == "freeze":
        if LOCK.exists():
            sys.exit("frozen already")
        LOCK.write_text(json.dumps({"what": "freeze of V3 on V2's bills, before Patram read a V2 page and before a person typed one", "files": {f: sha(f) for f in FILES}}, indent=1), encoding="utf-8")
        print("made. Now commit it")
    elif what == "check":
        must_fit()
        print("V3 on V2: everything fits")
    else:
        sys.exit(__doc__)
