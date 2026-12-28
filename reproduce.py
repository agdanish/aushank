#!/usr/bin/env python3
"""This replays recorded replies of Patram 1.5. No model runs.

  python reproduce.py                 every result whose files are here, made again and compared with the stored one. About 6 minutes on 4 processors
  python reproduce.py --quick         a sample of pages of each result, under a minute
  python reproduce.py --list          what can be made again here, and what is missing for the rest
  python reproduce.py v2_comparison   one of them, or several names
  --jobs N   so many at once (default: the number of processors, at most 4)      --keep FOLDER   keep what was computed

Nothing in results/ is written. The scoring programs of the tests refuse to run twice; they stay as they are and are called here with a temporary folder in the place of results/.
They also ask git whether their freeze was committed. A public copy has one commit, so git cannot show that. Here every file is compared with the fingerprints made at the freeze instead; when the freezes
were made stands in docs/FREEZES.md and can only be proven from the private history.
No real trade bill is in the public copy, and no result here rests on one (docs/ELIGIBILITY.md). The benchmark CORD v2 is not redistributed: python scripts/fetch_receipts.py brings it, 230 MB, and until then
that one table is left out.
Running Patram itself is another matter: docs/REPRODUCE.md, part 2.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")
ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "tools"), str(ROOT / "scripts"), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour")]
SAYS = "This replays recorded replies of Patram 1.5. No model runs."
FILTER, RELEASED = ROOT / "results/public_filter.json", ROOT / "results/released"
SAMPLE = 5                                                                        # pages of each result with --quick


def load(f) -> dict:
    return json.loads((ROOT / f).read_text(encoding="utf-8"))


def held() -> dict:
    return load(FILTER) if FILTER.exists() else {}


# ---- the freezes -----------------------------------------------------------------------------------------------------------------
def fingerprints() -> tuple[list[tuple], list[str]]:
    """[(lock file, same, filtered, left out)] and what is wrong. A file of the copy that was filtered must fit the fingerprint that the export noted for it, and its original the one of the freeze."""
    known, rows, wrong = held().get("files", {}), [], []
    left = tuple(held().get("not_in_this_copy", ()))
    for lock in sorted([ROOT / "LOCKS.json", *(ROOT / "docs").glob("*/*LOCKS.json")]):
        if not lock.exists():
            continue
        want = json.loads(lock.read_text(encoding="utf-8"))
        flat = "files" not in want
        want, n = ({k: v for k, v in want.items() if not k.startswith("_")} if flat else want["files"]), {"same": 0, "filtered": 0, "left out": 0}
        for f, h in want.items():
            p = ROOT / f
            if not p.exists():
                if f in left:
                    n["left out"] += 1
                else:
                    wrong.append(f"{f} is missing ({lock.name})")
                continue
            raw = p.read_bytes()
            now = hashlib.sha256(raw if flat else raw.replace(b"\r\n", b"\n")).hexdigest()
            if now == h:
                n["same"] += 1
            elif f in known and known[f]["copy_sha256"] == hashlib.sha256(raw).hexdigest() and h in (known[f]["original_sha256"], known[f]["original_sha256_plain_line_ends"]):
                n["filtered"] += 1
            else:
                wrong.append(f"{f} differs from {lock.name}")
        rows.append((lock.relative_to(ROOT).as_posix(), n["same"], n["filtered"], n["left out"]))
    return rows, wrong


# ---- the jobs --------------------------------------------------------------------------------------------------------------------
class Elsewhere(type(ROOT)):
    """The root folder for a program that writes under a fixed name: files whose names begin with ``begins`` come from and go to ``to``."""
    begins, to = "\0", None

    def __truediv__(self, name):
        return self.to / Path(str(name)).name if str(name).startswith(self.begins) else ROOT / name


def git_says_yes(*modules) -> None:
    """The fingerprints have been checked by ``fingerprints``. The question whether they were committed has no answer in a copy with one commit."""
    yes = SimpleNamespace(run=lambda *a, **k: SimpleNamespace(returncode=0, stdout="-", stderr=""))
    for m in modules:
        if hasattr(m, "subprocess"):
            m.subprocess = yes
        if hasattr(m, "committed"):
            m.committed = lambda *a: True


def ready(facts: dict):
    """What every job needs: the checks of the freeze answered, recordings found also where the public copy keeps them, truths of sealed pages from the file when they fit their seal."""
    import make_challenge
    import v2_gate_apply
    import v2_lock
    import v3_lock
    import v3_read
    from aushank.backends import cache
    from v3 import challenge as c2
    c1 = make_challenge.challenge                                                 # the same file under a second name
    if bad := fingerprints()[1]:
        sys.exit("STOPPED: not the files of the freeze\n" + "\n".join(bad[:8]))
    c1.not_frozen = c2.not_frozen = lambda: []
    v2_lock.wrong, v3_lock.must_fit, v2_gate_apply.check = (lambda: []), (lambda: None), (lambda: None)
    v3_lock.__dict__["must_fit"] = lambda: None
    git_says_yes(v2_lock, v2_gate_apply)

    first = cache.Replay.__init__

    def init(self, inner, path, *a, **k):                                         # a recording of which only the released bills are here lies in recordings/released: evaluate.py must not take a part for the whole
        p = Path(path)
        if not p.exists() and not Path(f"{p}.gz").exists() and Path(f"{p.parent / 'released' / p.name}.gz").exists():
            p = p.parent / "released" / p.name
        first(self, inner, p, *a, **k)
    cache.Replay.__init__ = init

    draw = make_challenge.truths

    def truths(part):
        kept = facts.setdefault("truth", {}).get(part)
        if part == "development":
            return draw(part)
        if kept is None:
            kept = facts["truth"][part] = json.loads(json.dumps(draw(part), ensure_ascii=False))
        for r in load(c2.SEALS[part])["rows"]:
            if c2.mark(kept[r["doc_id"]]) != r["truth_mark"]:
                sys.exit(f"STOPPED: the truth of {r['doc_id']} does not fit the fingerprint made before the freeze")
        return kept
    make_challenge.truths = truths

    asked = v3_read.docs

    def docs(part):
        if part != "locked":
            return asked(part)
        base, out = ROOT / f"v3data/challenge-{part}", []
        for r in load(f"v3data/challenge-{part}/seals.json")["rows"]:
            p = base / r["image"]
            if p.exists() and not v3_read_same(part, r, p):
                sys.exit(f"STOPPED: the picture of {r['doc_id']} is not the one whose fingerprint was kept")
            out.append((r["doc_id"], p))
        return out
    from read_challenge import same_picture as v3_read_same
    v3_read.docs = docs


def only(sample):
    return (lambda n: True) if sample is None else (lambda n: n in sample)


def few(sample) -> None:
    """--quick: the scorers see only the pages of the sample."""
    from aushank import data
    whole = data.load
    if sample is not None:
        data.load = lambda *a, **k: [d for d in whole(*a, **k) if d.dataset != "bills" or d.doc_id in sample]


def repeats_of_held_back(b=None) -> dict:
    """V2 bills that the scorers left out because they repeat a V1 bill. Where that bill is held back, the copy cannot see it, so the stored result says which they are."""
    for f in ("results/rigour/v2_comparison.json", "results/rigour/v2_results.json"):
        if (ROOT / f).exists():
            return {k: v for k, v in load(f)["left_out"].items() if str(v).startswith("the same lines as") and "held back" in str(v)}
    return {}


def without_repeats() -> dict:
    from aushank import data
    gone, whole = repeats_of_held_back(), data.load
    if gone:
        data.load = lambda *a, **k: [d for d in whole(*a, **k) if d.doc_id not in gone]
    return gone


def v2_protocol(tmp: Path, sample) -> dict:
    import v2_score as v2
    from aushank import page
    few(sample)
    gone = without_repeats()
    git_says_yes(v2)
    v2.OUT = tmp / "v2_results.json"
    v2.thin = lambda docs: [d.doc_id for d in docs if min(page.straighten(page.load(d.source))[0].size) < 112]
    tape = ROOT / "v2/recordings/bills-blind.jsonl"
    if not tape.exists():                                                         # the scorer notes the fingerprint of the file: unpack it for that
        import gzip
        whole, packed = Path.read_bytes, Path(f"{tape}.gz")
        Path.read_bytes = lambda self: gzip.decompress(whole(packed)) if self == tape else whole(self)
    sys.argv = ["v2_score.py"]
    v2.main()
    r = json.loads(v2.OUT.read_text(encoding="utf-8"))
    r["left_out"] |= gone
    return r


def v2_comparison(tmp: Path, sample) -> dict:
    import v3_on_bills as b
    few(sample)
    gone = without_repeats()
    git_says_yes(b)
    b.must_fit, b.OUT = (lambda: None), tmp / "v2_comparison.json"
    b.score()
    r = json.loads(b.OUT.read_text(encoding="utf-8"))
    r["left_out"] |= gone
    return r


def _v3(tmp: Path, sample, what: str = "confirm") -> dict:
    import v3_score as s
    pages, ok = s.pages, only(sample)
    s.pages = lambda part: [x for x in pages(part) if ok(x[0].doc_id)]
    s.OUT = tmp
    sys.argv = ["v3_score.py", what]
    s.main()
    return json.loads(next(tmp.glob("*.json")).read_text(encoding="utf-8"))


def v3_confirm(tmp: Path, sample) -> dict:
    return _v3(tmp, sample)


def v3_confirm_as_shown(tmp: Path, sample, what: str = "confirm") -> dict:
    import v3_as_shown as shown
    shown.BillReading.only, shown.s._pointed = shown.only, shown.pointed
    return _v3(tmp, sample, what)


def v3_development_as_shown(tmp: Path, sample) -> dict:
    return v3_confirm_as_shown(tmp, sample, "development")


def robust(tmp: Path, sample) -> dict:
    import robust as r
    ok = only(sample)
    git_says_yes(r)

    def pages():
        rows = load(r.SEALS)["rows"] + (json.loads((r.HERE / "photos.json").read_text(encoding="utf-8"))["rows"] if (r.HERE / "photos.json").exists() else [])
        rows.sort(key=lambda x: (r.BLOCKS.index((x["kind"], x["level"])), hashlib.sha256(f"aushank robust|{x['sheet']}".encode()).hexdigest()))
        for x in rows:
            p = r.HERE / x["image"]
            if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() != x["file"]:
                sys.exit(f"STOPPED: {x['doc_id']} is not the picture whose fingerprint was kept")
        return [x for x in rows if ok(x["doc_id"])]
    r.pages, r.must_fit, r.OUT = pages, (lambda: None), tmp / "robust.json"
    r.score()
    return json.loads(r.OUT.read_text(encoding="utf-8"))


def _contribution(what: str):
    def job(tmp: Path, sample) -> dict:
        import contribution as c
        ok = only(sample)
        git_says_yes(c.b)
        c.b.must_fit = lambda: None
        few(None if what == "invented" else sample)
        gone = without_repeats() if what == "v2" else {}
        pages = c.b.s.pages
        c.b.s.pages = lambda part: [x for x in pages(part) if ok(x[0].doc_id)]
        Elsewhere.begins, Elsewhere.to = "results/v3/contribution_", tmp
        if not (ROOT / "results/rigour/v1_gate.json").exists():                    # it says which real bills may be quoted as examples. None is in the public copy
            (tmp / "v1_gate.json").write_text('{"pages": {}}', encoding="utf-8")
            Elsewhere.begins = ("results/v3/contribution_", "results/rigour/v1_gate")
        c.ROOT = Elsewhere(ROOT)
        c.os = SimpleNamespace(environ={}, nice=lambda n: 0)
        sys.argv = ["contribution.py", what]
        c.main()
        r = json.loads(next(tmp.glob("contribution_*.json")).read_text(encoding="utf-8"))
        r["left_out"] |= gone
        r.pop("check")                                                            # a comparison with another file of the same bills
        return r
    return job


def new_folder(tmp: Path) -> Path:
    """eligible.py asks whether V3's own result is there before it scores, and refuses to write twice: it gets a new folder that holds only a copy of the first."""
    f = ROOT / "results/v3/confirm.json"
    if f.exists():
        (tmp / "confirm.json").write_bytes(f.read_bytes())
    return tmp


def _eligible(what: str):
    """scripts/v3/eligible.py: Aushank, Patram alone and plain OCR alone on invented bills. ``rehearse``: the 60 development pages."""
    def job(tmp: Path, sample) -> dict:
        import eligible as e
        ok = only(sample)
        git_says_yes(e.c.b)
        pages = e.s.pages
        e.s.pages = lambda part: [x for x in pages(part) if ok(f"{part}:{x[0].doc_id}")]
        e.OUT, e.os = new_folder(tmp), SimpleNamespace(nice=lambda n: 0)
        sys.argv = ["eligible.py", what]
        e.main()
        return json.loads(next(tmp.glob("eligible*.json")).read_text(encoding="utf-8"))
    return job


def lab_contribution(tmp: Path, sample) -> dict:
    """scripts/lab_contribution.py: asked afterwards, on the recordings of the main test. Nothing registered is written."""
    import eligible as e
    import lab_contribution as q
    git_says_yes(e.c.b)
    return q.compute()


def precision(tmp: Path, sample) -> dict:
    import gzip
    import quant_invented as q
    for k in ("BF16", "INT8"):                                                    # that program opens the recordings itself, and the public copy keeps them packed
        f = getattr(q, k)
        if not f.exists():
            (tmp / f.name).write_bytes(gzip.decompress(Path(f"{f}.gz").read_bytes()))
            setattr(q, k, tmp / f.name)
    q.OUT = tmp / "quant_invented.json"
    q.table()
    return json.loads(q.OUT.read_text(encoding="utf-8"))


def cord(tmp: Path, sample) -> dict:
    import cord_baseline as q
    q.OUT = tmp / "cord_baseline.json"
    q.main()
    return json.loads(q.OUT.read_text(encoding="utf-8"))


def v1_bills(tmp: Path, sample) -> dict:
    """The first test on real bills with the frozen code and the frozen thresholds (results/summary.json). With all 68 bills it has to give that file again."""
    from dataclasses import replace
    from aushank import data, evaluation as ev, mock
    from aushank.backends import Replay
    from aushank.channel import Channel
    from aushank.match import Matcher, Policy
    from aushank.reader import Config, Reader
    from aushank.registry import Registry
    few(sample)
    p = load("configs/policy.json")
    reg, pol, ch = Registry.held(ROOT, old_bills=True), Policy(**p["policy"]), Channel.load(ROOT / p["channel"]) if p["channel"] else Channel()
    docs = data.picked("bills", "blind", data.load("bills", "blind", to="nobody"))
    got = Reader(Replay(None, ROOT / "results/recordings/bills-blind.jsonl", "replay"), Config(**load("configs/reader.json"), ask_doubt=True, ask_raw=True)).read(docs)
    old = load("results/summary.json")["sets"]["bills"]["methods"]
    taus = {k: v["threshold"] for k, v in old.items()}
    twice = load("results/rigour/method_rescore.json")["phantom_rows"]
    once = [replace(d, truth={**d.truth, "lines": [x for i, x in enumerate(d.truth["lines"], 1) if i not in twice.get(d.doc_id, [])]}) for d in docs]
    out, one = {}, {}
    for name, ds in (("as_published", docs), ("each_line_once", once)):
        have = [i for i, d in enumerate(ds) if d.truth["lines"]]
        trials, idle = ev.collect([got[i] for i in have], [ds[i] for i in have], reg, ch, pol, ev.usable(got), workers=1)
        tab = ev.table(trials, idle, taus)
        out[name] = {"bills": len(have), "lines": sum(len(ds[i].truth["lines"]) for i in have), "methods": tab if name == "as_published" else {k: {a: v[a] for a in ("lines", "missed_lines", "eye_checks")} for k, v in tab.items()}}
        if name == "each_line_once":
            for m in (ev.APP, ev.REFERENCE):
                for x, w in zip(ts := [t for t in trials if t.method == m], mock.missed(ts, taus[m])):
                    one.setdefault(x.doc_id, {}).setdefault(m, [0, 0])
                    one[x.doc_id][m][0] += int(w)
                    one[x.doc_id][m][1] += 1
    if sample is None:
        out["benchmark"] = ev.benchmark(got, docs, load("data/bills/leaderboard.json"), load("data/bills/dropped.json"), Matcher(reg, ch, pol))
    return json.loads(json.dumps({**out, "bills_one_by_one": one}))


def v1_stored() -> dict:
    s, once = load("results/summary.json"), load("results/rigour/method_rescore.json")["rows_once"]
    b = s["sets"]["bills"]
    return {"as_published": {k: b[k] for k in ("bills", "lines", "methods")}, "each_line_once": {"lines": once["label_rows"], "methods": {k: {a: v[a] for a in ("lines", "missed_lines", "eye_checks")} for k, v in once["methods"].items()}},
            "benchmark": s["benchmarks"]["pharmacy_invoices"]}


def v1_invented(tmp: Path, sample) -> dict:
    """evaluate.py itself on the invented bills and the pages of the official lists, thresholds and all."""
    (tmp / "run").mkdir()
    (tmp / "run/recordings").symlink_to(ROOT / "results/recordings", target_is_directory=True)
    subprocess.run([sys.executable, str(ROOT / "evaluate.py"), "--sets", "lists,synthetic", "--out", str(tmp / "run")], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    return {k: v for k, v in json.loads((tmp / "run/summary.json").read_text(encoding="utf-8"))["sets"].items()}


def timing(tmp: Path, sample) -> dict:
    import workflow_ready as t
    return json.loads(json.dumps(t.w.score()))


def pages_of(r: dict) -> dict:
    """Page by page, whatever the file calls it."""
    x = next((r[k] for k in ("bills_one_by_one", "pictures_one_by_one", "pages_one_by_one", "pages") if isinstance(r.get(k), (list, dict))), {})
    return x if isinstance(x, dict) else {p["page"]: p for p in x}


pick = lambda *path: lambda r: _at(r, path)                                        # noqa: E731


def _at(r, path):
    for k in path:
        if r is None:
            return None
        r = r[k] if isinstance(r, dict) and k in r else r[k] if isinstance(r, list) and isinstance(k, int) and k < len(r) else None
    return r


def _ladder(z):
    return [(f"slips by unseen, {z[2:]}", pick("ladder", z, "slips", "count")), (f"rows to look at, {z[2:]}", pick("ladder", z, "work", "count"))]


CONTRIBUTION = [("pages", pick("pages")), ("batches put on the list", pick("recalls")), *(x for z in ("1 OCR exact", "2 OCR fuzzy", "3 Patram exact", "4 Patram fuzzy", "6 simple", "7 V1 app") for x in _ladder(z))]
V3 = [("pages", pick("all", "pages")), ("batches put on the list", pick("all", "recalls")), *((f"{what}, {s}", pick("all", s, k)) for s in ("V3", "simple") for what, k in (("slips by unseen", "slip_by_unseen"), ("rows to look at", "rows_to_look_at"))),
      ("slips, V3 against simple", pick("all", "tests", "slips: V3 against simple", "verdict"))]
METHOD = {"lean": "the V1 app", "near_expiry": "one look, one edit and expiry", "plain": "one look, exact match", "ocr": "plain OCR, one edit and expiry"}
#        name                     what it is                                             program                 stored result                            set of measurements   files it needs                                                            figures shown
ELIGIBLE = [("pages", pick("pages")), ("batches put on the list", pick("recalls")), *((f"{what}, {z}", pick("systems", z, k, "count")) for z in ("Patram exact", "Patram tolerant", "OCR exact", "OCR tolerant", "Aushank") for what, k in (("slips", "slips"), ("lines to check", "work"))),
            *((f"test {i + 1}", pick("tests_in_order", i, "verdict")) for i in range(4))]
BOTH = ("bf16, NVIDIA A30", "8 bit, processor")
JOBS = {
    "eligible": ("THE MAIN RESULT: Aushank, Patram and OCR on new invented bills", _eligible("score"), "results/v3/eligible.json", "v3", ["v3data/recordings/v3-locked.jsonl", "v3data/recordings/v3-reserved.jsonl"], ELIGIBLE),
    "lab_contribution": ("Asked afterwards: what each reader adds, and what a new list does to stored bills", lab_contribution, "results/lab/contribution.json", "v3", ["v3data/recordings/v3-locked.jsonl", "v3data/recordings/v3-reserved.jsonl"],
                         [("bills", pick("bills")), *((k, pick("reading_of_the_batch_number", k)) for k in ("both right", "only Patram right", "only OCR right", "both wrong")), ("both give the same wrong number", pick("errors_that_go_together", "both_readers_give_the_same_wrong_number")),
                          *((f"found again, missed by {z}", pick("recovered_and_newly_missed", z, "recovered_by_Aushank")) for z in ("Patram tolerant", "OCR tolerant")), ("lines flagged on a list without these batches", pick("control_list", "CHECK_BY_EYE")),
                          ("stored bills found by a new list", pick("new_list_on_stored_readings", "batch_found"))]),
    "eligible_rehearsal": ("The same on 60 development pages, seen before", _eligible("rehearse"), "results/v3/eligible_rehearsal.json", None, ["v3data/recordings/challenge-development.jsonl", "v3data/challenge-development/images/v3d-001.png"], ELIGIBLE),
    "cord": ("Public benchmark CORD v2: Patram beside plain OCR", cord, "results/v3/cord_baseline.json", None, ["results/recordings/receipts-test.jsonl", "data/receipts/manifest.jsonl"],
             [("receipts", pick("receipts")), ("rows", pick("rows")), *((f"{f} right, {k}", pick(k, f, "right")) for k in ("patram", "ocr rows") for f in ("name", "price", "whole row")), ("price somewhere in the OCR text", pick("ocr words", "price", "right"))]),
    "precision": ("What 8-bit weights cost, on invented bills", precision, "results/v3/quant_invented.json", "invented", ["results/recordings/synthetic-test.jsonl", "v3data/recordings/v3-precision.jsonl"],
                  [("pages", pick("pages")), *((f"{f} right, {k}", pick("fields", f, "right", k)) for f in ("batch", "expiry", "amount") for k in BOTH), *((f"slips, Aushank, {k}", pick("slips", "Aushank", k)) for k in BOTH)]),
    "v2_protocol": ("V2, protocol: V1's method on new real bills", v2_protocol, "results/rigour/v2_results.json", "v2", ["v2/labels/final.json", "v2/recordings/bills-blind.jsonl"],
                    [("bills", pick("bills")), ("lines", pick("lines")), *((f"missed, {t}", pick("methods", k, "missed_lines")) for k, t in METHOD.items()), ("eye checks, the V1 app", pick("methods", "lean", "eye_checks")), *((f"test {i + 1}", pick("tests_in_order", i, "verdict")) for i in range(3))]),
    "v2_comparison": ("V2, comparison of the systems", v2_comparison, "results/rigour/v2_comparison.json", "v2", ["v2/labels/final.json", "v2/recordings/bills-blind.jsonl"],
                      [("bills", pick("bills")), ("batches put on the list", pick("recalls")), *((f"{what}, {s}", pick(s, k)) for s in ("patram", "simple", "app", "V3") for what, k in (("slips by unseen", "slips"), ("rows to look at", "work"))),
                       ("test 1", lambda r: next(iter(r["tests_in_order"][0].values()))), ("test 2", lambda r: next(iter(r["tests_in_order"][1].values())))]),
    "v3_confirm": ("V3 confirmation, frozen scorer", v3_confirm, "results/v3/confirm.json", "v3", ["v3data/recordings/v3-locked.jsonl"], V3),
    "v3_confirm_as_shown": ("V3 confirmation, V3 as it is shown", v3_confirm_as_shown, "results/v3/confirm_as_shown.json", "v3", ["v3data/recordings/v3-locked.jsonl"], V3),
    "robust": ("Robustness: worse pictures", robust, "results/v3/robust.json", "robust", ["v3data/recordings/v3-robust.jsonl"],
               [("pictures", pick("simulated", "pictures")), *((f"{what}, {s}", pick("simulated", s, k)) for s in ("V3", "simple") for what, k in (("slips by unseen", "slip_by_unseen"), ("rows to look at", "rows_to_look_at")))]),
    "contribution_v2": ("What Patram contributes, V2 bills", _contribution("v2"), "results/v3/contribution_v2.json", "v2", ["v2/labels/final.json", "v2/recordings/bills-blind.jsonl"], CONTRIBUTION),
    "contribution_blind": ("What Patram contributes, V1 test bills", _contribution("blind"), "results/v3/contribution_blind.json", "v1", ["results/recordings/bills-blind.jsonl"], CONTRIBUTION),
    "contribution_tuning": ("What Patram contributes, V1 tuning bills", _contribution("tuning"), "results/v3/contribution_tuning.json", "v1", ["results/recordings/bills-dev-holdout.jsonl"], CONTRIBUTION),
    "contribution_invented": ("What Patram contributes, invented bills", _contribution("invented"), "results/v3/contribution_invented.json", "invented", ["results/recordings/synthetic-test.jsonl"], CONTRIBUTION),
    "v1_bills": ("V1, real test bills", v1_bills, v1_stored, None, ["results/recordings/bills-blind.jsonl"],
                 [("bills", pick("as_published", "bills")), *((f"missed, frozen labels, {t}", pick("as_published", "methods", k, "missed_lines")) for k, t in METHOD.items()), ("eye checks, the V1 app", pick("as_published", "methods", "lean", "eye_checks")),
                  *((f"missed, each line once, {t}", pick("each_line_once", "methods", k, "missed_lines")) for k, t in METHOD.items()), ("p, app against one look", pick("as_published", "methods", "lean", "against", "near_expiry", "p"))]),
    "v1_invented": ("V1, invented bills and list pages", v1_invented, lambda: {k: load("results/summary.json")["sets"][k] for k in ("lists", "synthetic")}, None, ["results/recordings/synthetic-test.jsonl", "results/recordings/synthetic-calibration.jsonl"],
                    [("invented bills", pick("synthetic", "bills")), *((f"missed per 100, {t}", pick("synthetic", "methods", k, "missed_per_100")) for k, t in METHOD.items()), ("list pages", pick("lists", "bills"))]),
    "v3_development_as_shown": ("V3 on its development pages", v3_development_as_shown, "results/v3/as_shown_development.json", None, ["v3data/recordings/challenge-development.jsonl", "v3data/challenge-development/images/v3d-001.png"], V3),
    "timing": ("Timing test: by hand or with the tool", timing, "results/v3/workflow_ready.json", "invented", ["results/v3/workflow_ready"],
               [(f"{p}, {k}", pick("persons", p, "tool_against_hand", k)) for p in ("person-1", "person-2") for k in ("time_ratio", "low", "high")]),
}


def there(f: str) -> bool:
    p = ROOT / f
    return p.exists() or Path(f"{p}.gz").exists() or Path(f"{p.parent / 'released' / p.name}.gz").exists()


REAL = ("v2_protocol", "v2_comparison", "contribution_v2", "contribution_blind", "contribution_tuning", "v1_bills")       # about masked real trade bills: in the private repository only (docs/ELIGIBILITY.md)


def withheld() -> bool:
    return bool(held()) and not (ROOT / "data/bills/manifest.jsonl").exists()


def published(name: str):
    x = JOBS[name][2]
    if callable(x):
        return x()
    r = load(x)
    r.pop("check", None)
    return r


def missing(name: str) -> list[str]:
    _, _, stored, facts, need, _ = JOBS[name]
    out = [f for f in need if not there(f)] + ([] if callable(stored) or (ROOT / stored).exists() else [f"{stored} (no result yet)"])
    import page_facts
    folder = {"v1": "data/bills/images", "v2": "v2/bills/images", "v3": "v3data/challenge-locked/images", "robust": "v3data/robust/images", "invented": "data/synthetic/images"}.get(facts)
    if facts and not page_facts.file_of(facts).exists() and not (ROOT / folder).exists():
        out.append(f"results/page_facts/{facts}.json.gz")
    return out


def affected(name: str) -> int:
    """How many bills of this result are not in this copy."""
    return held().get("bills_held_back_of_result", {}).get(name, 0)


def stored(name: str):
    """What the recomputed figures have to equal: the published result, or, where bills are held back, the one made over the released bills when the copy was exported."""
    f = RELEASED / f"{name}.json"
    return published(name) if not affected(name) else json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


# ---- comparing -------------------------------------------------------------------------------------------------------------------
NOT_COMPARED = {"what", "definitions", "frozen_by", "recording_sha256", "labels_sha256"}      # words, and fingerprints of files that are packed in the public copy


def differ(a, b, where: str = "") -> tuple[int, list[str]]:
    """(values compared, those that differ). A key that only one of them has counts as a difference."""
    if isinstance(a, dict) and isinstance(b, dict):
        n, bad = 0, []
        for k in sorted(set(a) | set(b), key=str):
            if k in NOT_COMPARED:
                continue
            if k not in a or k not in b:
                n, bad = n + 1, [*bad, f"{where}/{k}: only in the {'stored' if k in a else 'new'} one"]
                continue
            m, x = differ(a[k], b[k], f"{where}/{k}")
            n, bad = n + m, bad + x
        return n, bad
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        parts = [differ(x, y, f"{where}/{i}") for i, (x, y) in enumerate(zip(a, b))]
        return sum(p[0] for p in parts), [x for p in parts for x in p[1]]
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        same = a == b or abs(a - b) <= 1e-9 or math.isnan(a) and math.isnan(b)
        return 1, [] if same else [f"{where}: stored {a}, now {b}"]
    return 1, [] if a == b else [f"{where}: stored {str(a)[:60]}, now {str(b)[:60]}"]


def part_of(old, new):
    """Of the new result only what the stored table holds: results/rigour/method_rescore.json keeps ten of the methods."""
    return {k: part_of(old[k], v) for k, v in new.items() if k in old} if isinstance(old, dict) and isinstance(new, dict) else new


def cell(x) -> str:
    if isinstance(x, dict):
        x = f"{x.get('verdict', '')} (p {x.get('p')})"
    return "-" if x is None else f"{x:g}" if isinstance(x, float) else str(x)


def report(name: str, new: dict, sample, seconds: float) -> tuple[list[str], bool]:
    title, *_, figures = JOBS[name]
    old, n_held, lines = stored(name), affected(name), []
    head = f"{title}  [{name}]"
    if sample is not None:
        a, b = pages_of(old), pages_of(new)
        n, bad = differ({k: a[k] for k in sample}, b)
        lines = [head, f"  {'sample':44s}{len(sample)} of {len(a)} pages, {n} values, {'all the same' if not bad else f'{len(bad)} DIFFER'}   {seconds:.0f} s"]
        return lines + [f"    {x}" for x in bad[:6]], not bad
    full = published(name) if n_held else None
    if name == "v1_bills":                                                        # results/rigour/method_rescore.json keeps ten of the methods
        new = part_of(old, new)
    lines = [head, f"  {'':44s}{'stored':>22s}{'recomputed':>22s}  same" + (f"   as published, over all bills: not recomputable here, {n_held} bills held back" if n_held else "")]
    for what, get in figures:
        a, b = get(old), get(new)
        if a is None and b is None:
            continue
        lines.append(f"  {what[:43]:44s}{cell(a):>22s}{cell(b):>22s}  {'yes' if not differ(a, b)[1] else 'NO'}" + (f"    {cell(get(full))}" if n_held else ""))
    n, bad = differ(old, new)
    lines.append(f"  {'all values of the file':44s}{n:>22d}{n - len(bad):>22d}  {'yes' if not bad else 'NO'}   {seconds:.0f} s")
    return lines + [f"    {x}" for x in bad[:8]], not bad


# ---- running ---------------------------------------------------------------------------------------------------------------------
def sample_of(name: str) -> list[str] | None:
    """The first pages by the fingerprint of the name, so that nobody chose them. None: this result has no figures page by page."""
    old = stored(name)
    p = pages_of(old) if old else {}
    return sorted(p, key=lambda k: hashlib.sha256(f"sample|{k}".encode()).hexdigest())[:SAMPLE] or None


def job(name: str, out: Path, quick: bool, facts_too: bool) -> None:
    """One result in a process of its own: the programs change one another's settings."""
    import page_facts
    kept = page_facts.read(JOBS[name][3]) if JOBS[name][3] else {}
    ready(kept)
    with tempfile.TemporaryDirectory() as d, (page_facts.recording(kept) if facts_too else page_facts.standing_in(kept)):
        r = JOBS[name][1](Path(d), sample_of(name) if quick else None)
    out.write_text(json.dumps(r), encoding="utf-8")
    if facts_too and JOBS[name][3]:
        if bad := differ(published(name), r)[1]:
            sys.exit("NO MEASUREMENTS WRITTEN: this run does not give the stored result again\n" + "\n".join(bad[:8]))
        print(page_facts.write(JOBS[name][3], kept))


def run(name: str, folder: Path, quick: bool) -> tuple[dict | None, float, str]:
    out, t = folder / f"{name}.json", time.time()
    p = subprocess.run([sys.executable, str(ROOT / "reproduce.py"), "--job", name, "--out", str(out), *(["--quick"] if quick else [])], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = p.returncode == 0 and out.exists()
    return json.loads(out.read_text(encoding="utf-8")) if ok else None, time.time() - t, "" if ok else (p.stdout + p.stderr).strip()[-700:]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", metavar="NAME", help="one or more of: " + ", ".join(JOBS))
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument("--keep", type=Path)
    ap.add_argument("--job", help=argparse.SUPPRESS)
    ap.add_argument("--out", type=Path, help=argparse.SUPPRESS)
    ap.add_argument("--facts", metavar="NAME", help="working repository only, beside the pictures: measure them for the public copy (tools/page_facts.py). A result, or all")
    ap.add_argument("--store", action="store_true", help=argparse.SUPPRESS)           # tools/publish.py: the results over the released bills
    a = ap.parse_args()
    if a.job:
        job(a.job, a.out, a.quick, False)
        return 0
    print(SAYS, flush=True)
    if unknown := set(a.names) - set(JOBS):
        ap.error(f"unknown: {', '.join(sorted(unknown))}. Known: {', '.join(JOBS)}")
    if a.facts == "all":                                                          # after the last scoring and before tools/publish.py
        todo = [n for n in JOBS if JOBS[n][3] and not missing(n)]
        bad = [n for n in todo if subprocess.run([sys.executable, str(ROOT / "reproduce.py"), "--facts", n], cwd=ROOT, stdout=subprocess.DEVNULL).returncode]
        print(f"measured: {', '.join(n for n in todo if n not in bad)}" + (f". FAILED: {', '.join(bad)}" if bad else ""))
        return bool(bad)
    if a.facts:
        with tempfile.TemporaryDirectory() as d:
            job(a.facts, Path(d) / "x.json", False, True)
        return 0
    rows, wrong = fingerprints()
    print("Fingerprints of the freezes. When each was made: docs/FREEZES.md. A copy with one commit cannot prove the time.")
    for lock, same, filtered, left in rows:
        print(f"  {lock:44s}{same:4d} files the same" + (f", {filtered} filtered for privacy" if filtered else "") + (f", {left} not in this copy" if left else ""))
    if wrong:
        print("STOPPED: these are not the files of the freeze\n  " + "\n  ".join(wrong[:12]))
        return 1
    names = a.names or [n for n in JOBS if not (withheld() and n in REAL)]
    if withheld() and not a.names and not a.store:
        print("Not in this copy and not offered as evidence: the work on masked real trade bills (docs/ELIGIBILITY.md).")
    if not (a.list or a.quick or a.store) and any("challenge-development/images" in f for n in names for f in JOBS[n][4]):
        sys.path.insert(0, str(ROOT / "scripts"))
        import draw_development
        if not draw_development.here():
            print("Drawing the 60 development pictures again from their seeds (40 seconds) ...", flush=True)
            if why := draw_development.draw():
                print(f"  {why}. The results that need them are left out.")
    lacks = {n: missing(n) for n in names}
    todo = [n for n in names if not lacks[n] and (not a.store or affected(n))]
    if not a.store:
        for n in names:
            if lacks[n]:
                print(f"  not here: {JOBS[n][0]} [{n}]: {', '.join(lacks[n][:3])}")
    if a.list:
        print("\n".join(f"  here: {JOBS[n][0]} [{n}]" for n in todo))
        return 0
    if a.quick:
        for n in [n for n in todo if not sample_of(n)]:
            print(f"  only in the full run: {JOBS[n][0]} [{n}]")
            todo.remove(n)
    print(flush=True)
    good, t0 = True, time.time()
    with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(max(1, a.jobs)) as pool:
        folder = a.keep or Path(d)
        folder.mkdir(parents=True, exist_ok=True)
        for n, (new, sec, why) in zip(todo, pool.map(lambda n: run(n, folder, a.quick), todo)):
            if new is None:
                print(f"{JOBS[n][0]}  [{n}]\n  STOPPED: {why}\n", flush=True)
                good = False
            elif a.store:
                RELEASED.mkdir(parents=True, exist_ok=True)
                (RELEASED / f"{n}.json").write_text(json.dumps({"what": f"{JOBS[n][0]}: over the released bills only. {affected(n)} bills are held back (results/public_filter.json)", **new}, indent=1), encoding="utf-8")
                print(f"stored results/released/{n}.json", flush=True)
            else:
                lines, same = report(n, new, sample_of(n) if a.quick else None, sec)
                good &= same
                print("\n".join(lines) + "\n", flush=True)
    print(f"{len(todo)} results in {time.time() - t0:.0f} s. " + ("Everything recomputed is the same." if good and todo else "Nothing to recompute." if not todo else "NOT EVERYTHING IS THE SAME, see above."))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
