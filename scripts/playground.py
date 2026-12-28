#!/usr/bin/env python3
"""First replies of the real Patram by hand: 15 invented bills for the Playground, and the score of what comes back.

  python scripts/playground.py make                    draws the kit again into data/sample/playground/ (same seed, same bills)
  python scripts/playground.py score                   reads data/sample/playground/replies.txt, records the replies and scores them
  python scripts/playground.py score --replies F --out FOLDER      another file, another place

A person does the uploads: data/sample/playground/README.md. No program touches the Playground, whose terms forbid automation.

What this measures: one look of the Playground at each whole page, with the request the app sends for that look. No token
probabilities exist there, the version of the weights cannot be checked, and the strips and the spelling of the app do not
happen. So it is first evidence about reading invented bills, not a result of the app and not a number of the report.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("AUSHANK_OCR_THREADS", "1")

from aushank import check, codes, page, parse, prompts                          # noqa: E402
from aushank.channel import Channel, edit_distance                              # noqa: E402
from aushank.match import Matcher, Policy                                       # noqa: E402
from aushank.reader import Reader, _align                                       # noqa: E402
from aushank.registry import Registry                                           # noqa: E402
from aushank.schema import BillReading, Cell, Completion, Line, ReadLine        # noqa: E402

KIT = ROOT / "data/sample/playground"
SEED = 515000                                   # far from the seeds of data/synthetic (202600000 and up): no page of any split
IDENTITY = "playground:patram-1.5@pasted-by-hand,weights-not-checkable,no-probabilities"
ASKS = {"f": ("", prompts.table()), "fd": ("unclear", prompts.table_with_doubt())}
RECIPES = ["clean_scan", "worn_scan", "faded_scan", "phone", "carbon_scan"]
FOOT = "Invented bill for a software test. Not a real document."


# ---- the kit ------------------------------------------------------------------------------------
def draw_kit(out: Path) -> None:
    import re as _re

    from PIL import ImageDraw

    from aushank.synth import bills, damage
    from aushank.synth.fonts import font

    reg = Registry.held(ROOT)
    generic = [r for r in reg.rows if r.expiry and len(r.code) >= 7 and "brand" not in r.product.lower()
               and _re.match(r"(Compound Sodium Lactate|Paracetamol|Amoxycillin|Metronidazole|Telmisartan|Rabeprazole|Gentamicin|Glimepiride|Pantoprazole|Dextrose)\b", r.product)]
    (out / "pages").mkdir(parents=True, exist_ok=True)
    truth = {}
    for k in range(15):
        layout, recipe = bills.SEEN[k % 5], RECIPES[(k + k // 5) % 5]          # the three layouts kept for the test split are not used
        name, planted = f"kit-{k + 1:02d}", k % 3 != 2                          # ten bills carry one batch from the official list, five none
        n = 16 if layout == "dense" else 5 + (k * 3) % 5
        b = bills.make(name, SEED + k, [r.batch for r in reg.rows], layout, n, set(reg.codes), [generic[(11 * k + 3) % len(generic)]] if planted else None)
        drawn = damage.apply(bills.draw(b, 2200), recipe, SEED + k)
        img = Reader._fit(page.straighten(drawn.image)[0]).convert("RGB")      # the picture as the app would send it
        d = ImageDraw.Draw(img)
        size = max(18, img.width // 80)
        d.rectangle([0, img.height - 2 * size, img.width, img.height], fill=(255, 255, 255))
        d.text((size, img.height - int(1.6 * size)), FOOT, font=font("sans", size), fill=(90, 90, 90))
        img.save(out / "pages" / f"{name}.jpg", quality=88)
        truth[name] = {**b.truth(), "recipe": recipe}
    (out / "truth.json").write_text(json.dumps({"seed": SEED, "list_batches": len(reg), "bills": truth}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for view, (tag, prompt) in ASKS.items():
        (out / f"prompt{'_' + tag if tag else ''}.txt").write_text(prompt + "\n", encoding="utf-8")
    f = out / "replies.txt"
    if not f.exists():
        f.write_text("Paste each reply under its line. Leave a line empty if you did not ask. Lines above the first === are ignored.\n\n"
                     + "".join(f"=== {name} ===\n\n\n" for name in truth) + "".join(f"=== {name} unclear ===\n\n\n" for name in list(truth)[:5]), encoding="utf-8")
    planted = sum(bool(t["planted"]) for t in truth.values())
    print(f"{len(truth)} bills, {sum(len(t['lines']) for t in truth.values())} lines, {planted} with a listed batch -> {out}")


# ---- the replies ----------------------------------------------------------------------------------
_HEAD = re.compile(r"^=== *(kit-\d\d)( +unclear)? *=== *$", re.M)


def pasted(text: str, known: set[str]) -> dict[tuple[str, str], str]:
    """(bill, view) -> reply. Empty blocks are left out; an unknown or a doubled name stops the program."""
    parts, out = _HEAD.split(text.replace("\r\n", "\n").replace("\r", "\n")), {}
    for i in range(1, len(parts), 3):
        key, reply = (parts[i], "fd" if parts[i + 1] else "f"), parts[i + 2].strip()
        if not reply:
            continue
        if key[0] not in known:
            sys.exit(f"{key[0]} is not a bill of the kit")
        if key in out:
            sys.exit(f"{key[0]} has two replies: keep the first one the Playground gave")
        out[key] = reply
    for line in text.splitlines():
        if line.lstrip().startswith("===") and not _HEAD.match(line.strip()):
            sys.exit(f"this heading is not understood: {line!r}")
    return out


def _truth_lines(t: dict) -> list[ReadLine]:
    return [ReadLine({n: Cell(None if r.get(n) is None else str(r[n])) for n in ("sno", "product", "batch", "expiry", "qty", "amount")}) for r in t["lines"]]


def counts(truth: list[dict], want: list[ReadLine], got: list[ReadLine]) -> tuple[dict, dict[int, int]]:
    """Batch numbers of one bill against its labels, and which read line stands for which printed line."""
    c = {"lines": len(truth), "exact": 0, "one_character": 0, "other": 0, "no_batch": 0, "line_missing": 0, "extra_rows": 0}
    pair = {}
    for i, j in _align(want, got):
        if i is None:
            c["extra_rows"] += 1
            continue
        if j is None:
            c["line_missing"] += 1
            continue
        pair[i] = j
        a, b = codes.batch(truth[i]["batch"]), codes.batch(got[j].get("batch"))
        c["exact" if a == b else "no_batch" if b is None else "one_character" if edit_distance(a, b) <= 1 else "other"] += 1
    return c, pair


def against_list(lines: list[Line], m: Matcher, truth: list[dict], want: list[ReadLine], planted: list[int], doc: str, ocr_alone: bool = False) -> dict:
    """What the app's rules say about these readings: listed batches warned about, and other lines sent to a person.

    For OCR alone the rule is asked about the OCR reading only. The app itself sends every line that only OCR saw to a person.
    """
    said = [check.line_decision(x, m, "o").status for x in lines] if ocr_alone else [x.status for x in check.check(BillReading(doc, lines), m).lines]
    pair = dict((i, j) for i, j in _align(want, [Reader._as_read(x) for x in lines]) if i is not None and j is not None)
    c = {"listed_lines": len(planted), "stop": 0, "check": 0, "missed": 0, "other_lines": len(truth) - len(planted), "other_stop": 0, "other_check": 0}
    for i in range(len(truth)):
        s = said[pair[i]] if i in pair else None
        if i in planted:
            c["stop" if s == "stop" else "check" if s == "check" else "missed"] += 1
        elif s in ("stop", "check"):
            c["other_" + s] += 1
    return c


def add(total: dict, part: dict) -> None:
    for k, v in part.items():
        total[k] = total.get(k, 0) + v


def score(replies: Path, kit: Path, out: Path, date: str, use_ocr: bool = True) -> int:
    truth = json.loads((kit / "truth.json").read_text(encoding="utf-8"))["bills"]
    got = pasted(replies.read_text(encoding="utf-8-sig"), set(truth))
    if not got:
        sys.exit(f"no reply in {replies}: paste them under the === lines")
    out.mkdir(parents=True, exist_ok=True)
    rec, now = [], dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for (doc, view), text in sorted(got.items()):
        prompt = ASKS[view][1]
        key = hashlib.sha256("|".join(["playground", doc, view, prompt, prompts.VERSION, IDENTITY]).encode()).hexdigest()[:32]
        rec.append({"key": key, "model": IDENTITY, "dataset": "playground", "doc_id": doc, "view": view, "draw": "", "file_sha256": hashlib.sha256((kit / "pages" / f"{doc}.jpg").read_bytes()).hexdigest(),
                    "prompt": prompt, "prompts_version": prompts.VERSION, "text": text, "cut": False, "asked_on": date, "at": now, "gpu": "not known", "server": "BharatGen Playground, by hand",
                    "tokens": None, "in": 0, "out": 0, "sec": 0})
    (out / "recordings.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rec), encoding="utf-8")

    pol = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
    reg = Registry.held(ROOT)
    m = Matcher(reg, Channel.load(ROOT / pol["channel"]) if pol["channel"] else Channel(), Policy(**pol["policy"]))
    total: dict[str, dict] = {}
    per_bill, no_table = [], []
    for doc in sorted({d for d, v in got if v == "f"}):
        t = truth[doc]
        want = _truth_lines(t)
        reply = Completion(got[doc, "f"])
        rows = parse.lines(reply, "f")[0]
        if parse.trouble(reply):
            no_table.append(f"{doc}: {parse.trouble(reply)}")
        c, _ = counts(t["lines"], want, rows)
        row = {"bill": doc, "recipe": t["recipe"], "layout": t["layout"], "patram": c}
        add(total.setdefault("patram", {}), c)
        lines = [Line(k, {"f": x}) for k, x in enumerate(rows)]
        add(total.setdefault("list_patram", {}), against_list(lines, m, t["lines"], want, t["planted"], doc))
        if use_ocr:
            from aushank import witness
            seen = witness.read(page.load(kit / "pages" / f"{doc}.jpg"))[0]
            o, _ = counts(t["lines"], want, seen)
            row["ocr"] = o
            add(total.setdefault("ocr", {}), o)
            alone = [Line(k, {"o": x}, x.band) for k, x in enumerate(seen)]
            add(total.setdefault("list_ocr", {}), against_list(alone, m, t["lines"], want, t["planted"], doc, ocr_alone=True))
            both = Reader(None)._add_witness([Line(k, {"f": x}) for k, x in enumerate(rows)], seen)
            add(total.setdefault("list_patram_and_ocr", {}), against_list(both, m, t["lines"], want, t["planted"], doc))
        if (doc, "fd") in got:
            marked = parse.lines(Completion(got[doc, "fd"]), "fd")[0]
            u, pair = counts(t["lines"], want, marked)
            wrong = [i for i, j in pair.items() if codes.batch(t["lines"][i]["batch"]) != codes.batch(marked[j].get("batch"))]
            flag = [i for i, j in pair.items() if (cell := marked[j].cells.get("batch")) and cell.mark != "clear"]
            add(total.setdefault("unclear_prompt", {}), {**u, "wrong_and_marked": len(set(wrong) & set(flag)), "wrong_not_marked": len(set(wrong) - set(flag)), "right_and_marked": len(set(flag) - set(wrong))})
        per_bill.append(row)

    summary = {"what": "Invented bills read by hand in the BharatGen Playground: one look at each whole page. Not the app's route, no probabilities, weights not checkable. Not a result of the report.",
               "asked_on": date, "scored_at": now, "model": IDENTITY, "prompts_version": prompts.VERSION, "bills": len(per_bill), "of": len(truth), "list_batches": len(reg),
               "no_usable_table": no_table, "totals": total, "per_bill": per_bill}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(per_bill)} of {len(truth)} bills. Batch numbers against the printed ones:")
    for name in ("patram", "ocr"):
        if c := total.get(name):
            print(f"  {name:7s} {c['exact']} of {c['lines']} exact, {c['one_character']} off by one character, {c['other']} otherwise wrong, {c['no_batch']} without a batch, {c['line_missing']} lines missing, {c['extra_rows']} rows too many")
    for name in ("list_patram", "list_ocr", "list_patram_and_ocr"):
        if c := total.get(name):
            print(f"  {name}: listed lines {c['listed_lines']}: stop {c['stop']}, check {c['check']}, missed {c['missed']}. Other lines {c['other_lines']}: stop {c['other_stop']}, check {c['other_check']}")
    if u := total.get("unclear_prompt"):
        print(f"  unclear prompt: wrong and marked {u['wrong_and_marked']}, wrong and not marked {u['wrong_not_marked']}, right and marked {u['right_and_marked']}")
    for x in no_table:
        print(f"  LOOK: {x}")
    print(f"Written to {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["make", "score"])
    ap.add_argument("--kit", type=Path, default=KIT)
    ap.add_argument("--replies", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "results/playground")
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="the day the replies were asked for")
    ap.add_argument("--no-ocr", action="store_true", help="leave out the comparison with plain OCR")
    a = ap.parse_args()
    if a.what == "make":
        draw_kit(a.kit)
        return 0
    return score(a.replies or a.kit / "replies.txt", a.kit, a.out, a.date, not a.no_ocr)


if __name__ == "__main__":
    sys.exit(main())
