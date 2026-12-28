#!/usr/bin/env python3
"""One script, every number.

  python evaluate.py                    replay the recorded replies: no GPU, no pictures, a few minutes
  python evaluate.py --live             after the freeze: ask a running Patram server for every reply that is not recorded yet
  python evaluate.py --live --fresh     the same, a second pass, kept apart in results/rerun; replies already recorded there are used again
  python evaluate.py --live --tune-only --out results/gate      calibration pages only, test pages stay unseen
  python evaluate.py --live --tune-only --on dev --sets bills --out results/try1      one tuning split, for trying a change
  python evaluate.py --prepare --sets bills,lists,synthetic     before a server is there: plain OCR of the calibration pages, put on a shelf
  python evaluate.py --live --tune-only --sets bills --out results/gate --plan      for a slow server: the looks that decide most come first, and
                                        after every step results/gate/so_far.json holds the score of the bills that are complete. --minutes 55 ends it in time
  python evaluate.py --so-far --tune-only --sets bills --out results/gate    the same table at any moment, also while another run is at work
  python evaluate.py --sets phone        a part of it. Only the whole test run after the freeze may write into results/. A partial run goes to results/partial,
                                        and so do its recordings; with --out results it is refused. The summary says in "run" what it is

Thresholds come from the calibration split by one rule for every method (see aushank/evaluation.py).
Test splits are only scored, and before the freeze no program can load them for a model (src/aushank/rules.py). Results go to results/summary.json and results/report.md.

If a single model call failed, nothing is written: a page without an answer must not be scored as a page that the model could
not read. Run the same command again, and only the missing calls are asked. Requests that the server refuses for good are
listed; --keep-refusals then records them as what they are, and the report counts them.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import threading
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from aushank import data, evaluation as ev, riskcover, rules                  # noqa: E402
from aushank.backends import Replay, WithWitness, make                        # noqa: E402
from aushank.backends.cache import InUse, MissingReplies                      # noqa: E402
from aushank.backends.witness import prepare                                  # noqa: E402
from aushank.channel import Channel                                           # noqa: E402
from aushank.match import Matcher, Policy                                              # noqa: E402
from aushank.reader import Config, Reader                                     # noqa: E402
from aushank.registry import Registry                                         # noqa: E402

SPLITS = data.SPLITS
ALL_SETS = "bills,phone,lists,synthetic,receipts"
SHELF = ROOT / "state/auto/prepared"                                  # OCR done before the server was there (--prepare)
WORKERS = int(os.environ.get("EVALUATE_WORKERS", os.cpu_count() or 1))


# The looks in the order of what they tell, with the methods that can be scored once they are there. The first level gives the fair baseline, plain OCR
# and one look at the page; the second gives everything ours needs, and with it the decision of scripts/gate.py; the third adds two more baselines.
# The app's route cannot be scored earlier: it looks again when a batch comes close to a listed one, and in the mock recalls every batch is listed once.
LEVELS = {"page": ({"use_strips": False, "use_spell": False}, lambda m: set(m.views) <= set("fo")),
          "looks": ({}, lambda m: m.views not in ("raw", "fd")),
          "full": ({"ask_doubt": True, "ask_raw": True}, lambda m: True)}
FIRST_BILLS = int(os.environ.get("EVALUATE_FIRST_BILLS", 8))               # on these the plan goes down to the second level before it takes in the others


def _same(a: Path, b: Path) -> bool:
    """One folder, however it is written: ./results, results/, a link, or other capitals on a system that does not tell them apart."""
    return a.resolve() == b.resolve() or a.exists() and b.exists() and a.samefile(b)


def in_order(docs: list) -> list:
    """Bills with labels first, else by the fingerprint of the name: an order that has nothing to do with how easy or how long a bill is."""
    return sorted(docs, key=lambda d: (not any(x.get("batch") for x in d.truth["lines"]), sha256(d.doc_id.encode()).hexdigest()))


def plan(docs: list) -> list[tuple[str, list]]:
    docs = in_order(docs)
    few = docs[:FIRST_BILLS]
    return [("page", few), ("looks", few), *([("page", docs), ("looks", docs)] if len(docs) > len(few) else []), ("full", docs)]


def so_far(name: str, split: str, docs: list, f: Path, base: dict, budget: float, setting: tuple) -> dict:
    """The score of the bills whose replies are complete, level by level, from the recording alone. An interim figure: it never goes into the report."""
    out = {}
    if not f.exists() or not f.stat().st_size:
        return out
    tape = Replay(None, f, "replay")
    for level, (looks, fits) in LEVELS.items():
        got, have = [], []
        for d in docs:
            try:
                got += Reader(tape, Config(**{**base, **looks})).read([d])
                have.append(d)
            except MissingReplies:
                continue
        labelled = [i for i, d in enumerate(have) if d.truth["lines"]]
        if not labelled:
            break
        r, ds = [got[i] for i in labelled], [have[i] for i in labelled]
        methods = [x for x in ev.usable(r) if fits(x)]
        trials, idle = ev.collect(r, ds, *setting, methods)
        if not trials:
            break
        taus = ev.thresholds(trials, idle, budget, methods)
        out[level] = {"bills": len(have), "of": len(docs), "sets": {name: {"split": split, "bills": len(ds), "methods": ev.table(trials, idle, taus, methods), "fields": ev.fields(r, ds)}}, "simulated": "SIMULATED" in tape.identity}
        print(f"SO FAR, {name}, {level}: {len(have)} of {len(docs)} bills complete. Missed per 100 / eye checks per 100: "
              + ", ".join(f"{k} {v['missed_per_100']} / {v['eye_checks_per_100']}" for k, v in out[level]["sets"][name]["methods"].items() if k in (ev.REFERENCE, "near_or_unsure", "ocr", "disagree", "near_or_unsure_all", ev.APP, "aushank")), flush=True)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--live", action="store_true", help="call the model for replies that are not recorded")
    ap.add_argument("--fresh", action="store_true", help="with --live: a second pass in results/rerun; replies already recorded there are used again")
    ap.add_argument("--backend", default="openai", choices=["openai", "transformers", "simulated"])
    ap.add_argument("--sets", default=ALL_SETS)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--keep-refusals", action="store_true", help="with --live: record requests that the server refuses for good, after you have looked at them")
    ap.add_argument("--tune-only", action="store_true", help="score the calibration split only; the test split stays unseen")
    ap.add_argument("--on", help="with --tune-only: use this split instead of the calibration split (dev, holdout, tune)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--prepare", action="store_true", help="only OCR of the calibration pages, for a later run. No model is asked")
    ap.add_argument("--plan", action="store_true", help="with --live --tune-only: for a slow server. Asks for the same replies, the most telling first, with interim scores")
    ap.add_argument("--so-far", action="store_true", help="with --tune-only: score what the recording holds already")
    ap.add_argument("--minutes", type=float, help="with --live: ask for nothing more after this time. What has come is recorded")
    a = ap.parse_args()
    if a.on and (not (a.tune_only or a.prepare) or set(a.on.split("+")) & {"blind", "test"}):
        sys.exit("--on is for tuning splits and needs --tune-only")
    if (a.plan and not (a.live and a.tune_only)) or (a.so_far and not a.tune_only):
        sys.exit("--plan needs --live --tune-only, and --so-far needs --tune-only")
    if a.prepare:                                                             # tuning and calibration pages only: OCR is a model too
        docs = [d for s in a.sets.split(",") if s in SPLITS and SPLITS[s][0] for d in data.picked(s, a.on or SPLITS[s][0], data.load(s, a.on or SPLITS[s][0], to="ocr"))[:a.limit]]
        bad = prepare(docs, SHELF, WORKERS)
        if not a.limit and not bad:
            for s in a.sets.split(","):
                (SHELF / f"{s}.done").write_text(f"{sum(d.dataset == s for d in docs)} pages\n", encoding="utf-8")
        print(f"{len(docs)} pages prepared in {SHELF.relative_to(ROOT)}, {bad} could not be read")
        return 0
    to = a.backend if a.live else "nobody"
    for s in filter(None, a.sets.split(",")):                                 # refuse before the work, not in the middle of it
        cal, test = SPLITS.get(s, (None, "test"))
        for split in [a.on or cal] if a.tune_only else [cal, test]:
            if split:
                data.may_go(s, split, to)
    t0 = time.time()
    rcfg, pcfg = (json.loads((ROOT / f"configs/{n}.json").read_text(encoding="utf-8")) for n in ("reader", "policy"))
    reg, old, policy = Registry.held(ROOT), Registry.held(ROOT, old_bills=True), Policy(**pcfg["policy"])
    ch = Channel.load(ROOT / pcfg["channel"]) if pcfg["channel"] else Channel()
    inner = WithWitness(make(a.backend)) if a.live else None
    if inner is not None:
        inner.shelf = SHELF
    sim = a.backend == "simulated" or "SIMULATED" in getattr(inner, "identity", "")       # also the fake server of tools/fake_patram_server.py
    asked = {x for x in a.sets.split(",") if x}
    why = ("it comes from the simulated reader" if sim else "it is a run on tuning pages" if a.tune_only or a.on else f"it stops after {a.limit} pages of each set" if a.limit is not None
           else f"it leaves out {', '.join(sorted(gone))}" if (gone := set(ALL_SETS.split(",")) - asked - rules.INVENTED) else "" if rules.frozen(ROOT) else "nothing is frozen yet")
    base = ROOT / ("results/simulated" if sim else "results/rerun" if a.fresh else "results")
    out = Path(a.out) if a.out else base
    if a.live and not why and (odd := [k for k in ("AUSHANK_DATA", "AUSHANK_LAYOUT", "AUSHANK_MAX_CROPS", "AUSHANK_FORCED") if os.environ.get(k)]):
        sys.exit(f"REFUSED: {', '.join(odd)} would change the report and leave no trace in it. Unset it and run again")
    if why and _same(out, ROOT / "results"):
        if a.out:
            sys.exit(f"REFUSED: results/ holds the report, and this would not be {rules.TEST_RUN}: {why}. Take another folder, such as --out results/gate or results/try1")
        out = base / "partial"
    elif not a.out and (a.limit or a.tune_only or asked != set(ALL_SETS.split(","))):
        out = base / "partial"
    held = base / "recordings"                                        # one folder per model setting, so precisions never mix
    rec = held if not a.out and (sim or out == base or not a.live and any(held.glob("*.jsonl*"))) else out / "recordings"      # a part of the report is scored from its recordings, and never written into them
    cfg = Config(**rcfg, ask_doubt=True, ask_raw=True)
    if a.minutes and hasattr(getattr(inner, "inner", None), "stop"):
        def enough() -> None:
            inner.inner.stop = f"the {a.minutes:g} minutes are over"
        clock = threading.Timer(60 * a.minutes, enough)
        clock.daemon = True
        clock.start()
    summary, report, taus, used, cut, levels = {"sets": {}, "benchmarks": {}, "list": {"batches": len(reg), "coverage": reg.coverage, "batches_for_old_bills": len(old)}, "budget_eye_checks_per_100": pcfg["budget_eye_checks_per_100"], "app_threshold": None, "token_probabilities": True}, [], None, set(), 0, {}

    failed, refused, useless, skipped, absent = [], [], {}, [], set()
    risk = {}                                                                 # where the reading is silently wrong, and what flags it

    def read(docs, f, config, name):
        """One set of pages, answered live or from the recording. None: calls failed, so there is nothing to score."""
        t, tape = time.time(), Replay(inner, f, "live" if a.live else "replay", keep_refusals=a.keep_refusals)
        reader, over = Reader(tape, config), threading.Event()

        def pulse() -> None:                                                  # a line a minute in the log: is it getting on?
            before = len(tape.store)
            while not over.wait(60):
                print(f"{name}: {len(tape.store) - before} replies in {(time.time() - t) / 60:.0f} min", flush=True)
        if a.live:
            threading.Thread(target=pulse, daemon=True).start()
        try:
            got = reader.read(docs)
        finally:
            over.set()
            tape.close()
        if a.live:
            views = Counter({"s": "strips", "p": "spelled"}.get(v[0], v) if v not in ("fd", "raw", "totals", "where", "geom") else v for r in reader.last_replies for v in r)
            print(f"{name}: {len(docs)} pages read in {time.time() - t:.0f} s. Looks: {', '.join(f'{k} {n}' for k, n in views.items())}", flush=True)
        used.update(set(reader.backend.identities) | {reader.backend.identity})
        for d, v, _ in reader.useless:
            kind = {"s": "strips"}.get(v[0], v)
            useless.setdefault(name, {})[kind] = useless.get(name, {}).get(kind, 0) + 1
        lost = [(name, *x) for x in reader.failed] + ([] if a.keep_refusals or not a.live else [(name, *x) for x in reader.refused if x[1] not in ("o", "geom")])
        failed.extend(lost)
        refused.extend((name, *x) for x in reader.refused)
        if lost:
            print(f"{name}: {len(lost)} calls without an answer, first: {lost[0][1]}/{lost[0][2]}: {lost[0][3][:160]}", file=sys.stderr)
        return None if lost else got

    names, real_paper = [s for s in a.sets.split(",") if s and s != "receipts"], []
    if "phone" in names and not data.rows("bills", "dev+holdout"):                # the photos have no calibration pages of their own: without the bills their thresholds come from the other sets
        names = [s for s in names if s != "phone"] + ["phone"]
    for name in names:
        cal, test = (a.on, None) if a.on else SPLITS[name]
        parts, lists = {}, old if name == "bills" else reg                       # the public bills are from about 2020 to 2023
        for split in [cal] if a.tune_only else [cal, test]:
            docs = data.picked(name, split, data.load(name, split, to=to))[:a.limit] if split else []
            if not docs:
                absent |= {name} if split == test else set()
                continue
            f = rec / f"{name}-{split.replace('+', '-')}.jsonl"
            if not a.live and not f.exists() and not f.with_suffix(".jsonl.gz").exists():
                print(f"{name}/{split}: no recording, skipped")
                if name not in rules.INVENTED:
                    skipped.append(f"{name}/{split}")
                continue
            if a.plan or a.so_far:
                def interim() -> None:
                    levels[f"{name}/{split}"] = so_far(name, split, docs, f, rcfg, pcfg["budget_eye_checks_per_100"], (lists, ch, policy))
                    ev.dump({"interim": "Only the bills that are complete so far. Not for the report", "sets": levels}, out / "so_far.json")
                if a.so_far:
                    interim()
                    continue
                for level, some in plan(docs)[:-1]:                               # the last step is the ordinary run below, which finds the rest recorded
                    tape = Replay(inner, f)
                    r = Reader(tape, Config(**{**rcfg, **LEVELS[level][0], "ask_where": True}))
                    r.read(some)
                    tape.close()
                    interim()
                    if r.failed:                                                  # the server is gone, or the time is over: the ordinary run says what is missing
                        break
            try:
                reading = read(docs, f, cfg, f"{name}/{split}")
            except MissingReplies as e:
                print(f"STOP: {e}", file=sys.stderr)
                return 2
            if reading is None:
                continue
            cut += sum("was cut off" in w for b in reading for w in b.warnings)
            have = [i for i, d in enumerate(docs) if d.truth["lines"]]                # bills without our own labels yet still count for the public benchmark
            summary["token_probabilities"] &= len(ev.usable(reading)) == len(ev.METHODS)
            parts[split] = (docs, reading, have, *ev.collect([reading[i] for i in have], [docs[i] for i in have], lists, ch, policy, ev.usable(reading), workers=WORKERS))
        if not parts:
            continue
        split = test if test in parts else cal
        docs, reading, have, trials, idle = parts[split]
        everything = (reading, docs)                                          # the benchmark's labels also cover bills without labels of ours
        if name == "bills":
            board, gone = (json.loads(p.read_text(encoding="utf-8")) if p.exists() else None for p in (data.DATA / "bills/leaderboard.json", data.DATA / "bills/dropped.json"))
            for sp, r in ev.benchmark(reading, docs, board, gone or [], Matcher(lists, ch, policy)).items():
                summary["benchmarks"].setdefault("pharmacy_invoices", {})[sp] = r
                report.append(f"### Public benchmark: real Indian pharmacy invoices, `{sp}`\n\n{ev.benchmark_markdown(sp, r)}\n")
                print(report[-1])
        if cal in parts and parts[cal][3]:
            taus = ev.thresholds(parts[cal][3], parts[cal][4], pcfg["budget_eye_checks_per_100"])
            if summary["app_threshold"] is None:                                  # the first set is the real bills; the app reads this (Policy.load)
                summary["app_threshold"] = round(taus[ev.APP], 4)
        sheet = {d.doc_id: d.truth["group"] for d in docs} if name == "phone" else None       # several photos of one printed sheet
        if found := riskcover.report(*everything, trials, idle, taus, units=sheet):
            risk[name] = {"split": split, "bills": len(everything[1]), "readers": found}
        if taus is None or not trials:
            print(f"{name}/{split}: no batch and expiry labels or no thresholds yet, so no mock recalls")
            continue
        docs, reading = [docs[i] for i in have], [reading[i] for i in have]
        some = [m for m in ev.METHODS if m.name in ev.BARE]
        units = {d.doc_id: d.truth["group"] for d in docs} if name == "phone" else None       # several photos of one printed sheet
        bare = ev.table(ev.collect(reading, docs, lists, ch, policy, some, bare=True, workers=WORKERS)[0], idle, taus, some, units=units)
        by = {"layout": {d.doc_id: d.truth["group"] for d in docs} if name == "synthetic" else {}, "damage": {d.doc_id: d.truth.get("recipe") or "not stated" for d in docs}}
        s = {"split": split, "calibration": cal, "bills": len(docs), "lines": sum(len(d.truth["lines"]) for d in docs), "labels": dict(Counter(d.truth.get("labels") or "known exactly" for d in docs)), "groups": len({d.truth["group"] for d in docs}),
             "methods": ev.table(trials, idle, taus, units=units), "bare_list": bare, "rows_check": ev.rows_check(reading, docs, Matcher(lists, ch, policy)), "fields": ev.fields(reading, docs), "curves": ev.curves(trials, idle), "by": {k: ev.by_part(trials, idle, taus, x) for k, x in by.items() if len(set(x.values())) > 1},
             "second_look_share": round(ev.second_look_rate(reading, lists, ch, policy), 3), "failures": ev.failures(trials, taus, docs, reading)}
        summary["sets"][name] = s
        if name in ("bills", "phone") and split == test:
            real_paper.append((name, trials, idle, dict(taus), units or {d.doc_id: d.doc_id for d in docs}, {d.doc_id: d.truth["group"] for d in docs}))
        if name == "synthetic":                                               # section 4.2 of the plan: the same comparison and nothing else, so the other rules are left out
            u, r0 = ({k: v for k, v in s["methods"][m].items() if k != "against"} for m in (ev.APP, ev.REFERENCE))
            u["against"] = {ev.REFERENCE: s["methods"][ev.APP]["against"][ev.REFERENCE]}
            summary["second"] = {"set": name, "split": split, "calibration": cal, "pages": len(docs), "lines": u["lines"], "methods": {ev.APP: u, ev.REFERENCE: r0}, "by_layout": ev.regrouped(trials, taus, by["layout"])}
        report.append(ev.markdown(name, data.SETS[name], s))
        print(report[-1])
    real_paper = [x for x in real_paper if x[0] == "bills"] or real_paper       # our own photos of our own sheets decide only when there are no public bills: any number of them can be taken
    if real_paper:                                                    # the one comparison that was fixed before the run (docs/TEST_PLAN.md, section 4)
        units = {k: v for x in real_paper for k, v in x[4].items()}
        both = ev.table([t for x in real_paper for t in x[1]], [i for x in real_paper for i in x[2]], real_paper[0][3], [m for m in ev.METHODS if m.name in (*ev.AGAINST, ev.APP, "ocr", ev.PLAIN)], units=units)
        summary["primary"] = {"sets": [x[0] for x in real_paper], "pages": len(units), "lines": both[ev.APP]["lines"], "methods": both,
                              "by_supplier": ev.regrouped(real_paper[0][1], real_paper[0][3], real_paper[0][5]) if real_paper[0][0] == "bills" else None} if ev.APP in both and ev.REFERENCE in both else None
        if summary["primary"]:
            u, r0 = both[ev.APP], both[ev.REFERENCE]
            report.insert(0, f"### The comparison fixed before the run: {' and '.join(data.SETS[x[0]] for x in real_paper)}\n\n{len(units)} pages, {u['lines']} lines. Failed batches missed per 100: {u['label']} {u['missed_per_100']}, {r0['label']} {r0['missed_per_100']}, "
                             f"difference {u['vs_reference']} (95% interval {u['vs_low']} to {u['vs_high']}). Eye checks per 100 innocent lines: {u['eye_checks_per_100']} and {r0['eye_checks_per_100']}.\n{ev.against_markdown(u, decides=True)}\n\n{ev.described_sentence(u)}\n\n{ev.regrouped_sentence(summary['primary']['by_supplier'], 'supplier')}\n")
            print(report[0])
    if summary.get("second"):
        report.insert(1 if summary.get("primary") else 0, ev.second_markdown(summary["second"]))
        print(report[1 if summary.get("primary") else 0])
    report += [riskcover.markdown(f"{data.SETS[n]}, split `{x['split']}`", x["readers"], decides=n == "bills") for n, x in risk.items()]
    summary["silent"] = {n: {"split": x["split"], "bills": x["bills"], **{k: v for k, v in x["readers"].get("patram", {}).items() if k != "fields"},
                             "fields": {k: {a: b for a, b in v.items() if a != "curves"} for k, v in x["readers"].get("patram", {}).get("fields", {}).items()}} for n, x in risk.items()}
    if "receipts" in a.sets.split(",") and not a.tune_only:           # the public benchmark: rows and arithmetic only, it has no batch numbers
        docs, f = data.load("receipts", "test", a.limit, to=to), rec / "receipts-test.jsonl"
        if docs and (a.live or f.exists() or f.with_suffix(".jsonl.gz").exists()):
            try:
                reading = read(docs, f, Config(**rcfg), "receipts/test")
            except MissingReplies as e:
                print(f"STOP: {e}", file=sys.stderr)
                return 2
            if reading is not None:
                r = ev.rows_check(reading, docs)
                summary["benchmarks"]["receipts"] = {"name": data.SETS["receipts"], "pages": len(docs), "rows_check": r, "fields": ev.fields(reading, docs)}
                report.append(f"### {data.SETS['receipts']}\n\n{len(docs)} pages. Nothing was tuned on them.\n\n{ev.rows_markdown(r)}\n")
                print(report[-1])
        elif docs:
            print("receipts/test: no recording, skipped")
            skipped.append("receipts/test")
    if failed:
        if a.tune_only and not a.plan:
            print("What is complete so far: the same command with --so-far in place of --live", file=sys.stderr)
        hard = sum(x[1:3] in {y[1:3] for y in refused} for x in failed)
        print(f"\nNOTHING WAS WRITTEN. {len(failed)} model calls have no answer. Every answer so far is recorded: run the same command again and only the missing ones are asked."
              + (f"\n{hard} of them were refused for good. Read the messages above. If a setting is the reason, correct it. If the page is, add --keep-refusals." if hard else ""), file=sys.stderr)
        return 3
    if a.so_far:
        return 0 if any(levels.values()) else 1
    if not summary["sets"] and not summary["benchmarks"]:
        print("Nothing to score. Build the data first (scripts/), then run with --live once.", file=sys.stderr)
        return 1
    who = sorted(x for x in used if x and x != "none")
    summary.update(model=who, cut_off_replies=cut, useless_replies=useless, refused_calls=[f"{n}/{d}/{v}: {e[:200]}" for n, d, v, e in refused], simulated=any("SIMULATED" in x for x in who))
    summary["run"] = {"what": "not the report", "why_not": why or f"there is no recording of {', '.join(skipped)}"} if why or skipped else {
        "what": rules.TEST_RUN, "frozen": rules.frozen(ROOT), "left_out": sorted(set(ALL_SETS.split(",")) - asked | absent)}
    if why := rules.not_the_report(summary):
        summary["run"] = {"what": "not the report", "why_not": why}
        if _same(out, ROOT / "results"):
            print(f"NOT THE REPORT: {why}. So it goes to results/partial", file=sys.stderr)
            out = ROOT / "results/partial"
    head = "# Results\n\n" + ("**SIMULATED REPLIES. These numbers test the code. They say nothing about Patram.**\n\n" if summary["simulated"] else f"**Not the report: {why}.**\n\n" if why else "")
    head += f"Model: {', '.join(who)}. Failed-batch lists: {len(reg)} batches, {reg.coverage}; for the public bills of about 2020 to 2023, {len(old)} batches including expired ones. Budget: at most {pcfg['budget_eye_checks_per_100']} of 100 innocent lines sent to a person.\n\n"
    head += f"Replies that held no usable table, by look: {useless or 'none'}. Replies cut off: {cut}. Requests refused by the server: {len(refused)}.\n\n"
    head += "".join(f"- Refused: {x}\n" for x in summary["refused_calls"]) + ("\n" if refused else "")
    if any(x.startswith("api:") for x in who):
        head += "The replies came from the API that BharatGen gives to hackathon teams. Nobody outside can check which weights answer there.\n\n"
    if not summary["token_probabilities"]:
        head += f"The server gave no token probabilities. These rules are therefore left out: {', '.join(m.label for m in ev.METHODS if m.name in ev.NEED_PROBABILITIES)}.\n\n"
    if summary["run"].get("left_out"):
        head += f"Sets of the plan that this run left out: {', '.join(summary['run']['left_out'])}.\n\n"
    if _same(out, ROOT / "results"):
        report += ev.stored_figures(ROOT)
        print("\n".join(ev.stored_figures(ROOT)))
    ev.dump(summary, out / "summary.json")
    ev.dump({k: summary[k] for k in ("model", "simulated", "run")} | {"sets": risk}, out / "risk_coverage.json")
    (out / "report.md").write_text(head + "\n".join(report), encoding="utf-8")
    print(f"written to {out}/summary.json and report.md in {time.time() - t0:.0f} s; model: {', '.join(who)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except InUse as e:
        sys.exit(str(e))
