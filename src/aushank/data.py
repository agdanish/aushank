"""Labelled documents on disk. One folder per set, one line per document in manifest.jsonl.

  {"doc_id", "split", "image", "group", "recipe", "truth": {"lines": [...], "amount_total", "item_count"}}

``group`` is the distributor or the source file: neighbouring pages share a layout, so intervals are
also reported by group. Pictures of real bills are never committed; a replay does not need them.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import time
from pathlib import Path

from . import rules
from .reader import Doc

ROOT = Path(__file__).resolve().parents[2]                       # the folder of this code and no other: the freeze is asked here
DATA = Path(os.environ.get("AUSHANK_DATA", ROOT / "data"))
SETS = {
    "bills": "Real distributor bills, public set (CC BY 4.0), masked before any model saw them",
    "phone": "Our own printed test bills, photographed with a phone",
    "lists": "Pages of the official failed-batch lists, printed and damaged; answers come from the PDF text layer",
    "synthetic": "Invented bills, 8 layouts, 9 kinds of damage and a clean scan",
    "receipts": "CORD v2 test split, public benchmark of receipt photos (CC BY 4.0)",
}
# set -> (tuning and calibration pages, test pages). Thresholds are chosen on the first and reported on the second. The phone photos have no calibration pages of their own.
SPLITS = {"bills": ("dev+holdout", "blind"), "synthetic": ("calibration", "test"), "lists": ("calibration", "test"), "phone": (None, "test")}


def write(name: str, rows: list[dict], root: Path | None = None) -> Path:
    p = (root or DATA) / name / "manifest.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    new = p.with_suffix(".new")
    new.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")                 # the file is locked by its bytes: the same on every system
    for k in range(40):                                              # never half a file. On Windows it cannot be replaced while somebody reads it
        try:
            os.replace(new, p)
            break
        except PermissionError:
            if k == 39:
                raise
            time.sleep(0.05)
    return p


def rows(name: str, split: str | None = None, root: Path | None = None) -> list[dict]:
    p = (root or DATA) / name / "manifest.jsonl"
    if not p.exists():
        return []
    out = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r for r in out if split is None or r["split"] in split.split("+")]


def may_go(name: str, split: str | None, to: str, root: Path | None = None) -> None:
    """Stops the program when these pages may not go there. load() asks it too; ask it earlier where a refusal should come before the work."""
    rules.may_go(name, set(split.split("+")) if split else {r["split"] for r in rows(name, None, root)}, to, ROOT, (root or DATA) / name / "images")


def load(name: str, split: str | None = None, limit: int | None = None, root: Path | None = None, to: str = "a server") -> list[Doc]:
    """The one door to labelled pages. ``to`` says who will look at them (rules.may_go). Who does not say it gets the strictest rule."""
    may_go(name, split, to, root)
    base, out = (root or DATA) / name, []
    for r in rows(name, split, root)[:limit]:
        t = {**r["truth"], "doc_id": r["doc_id"], "recipe": r.get("recipe"), "group": r.get("group") or r["doc_id"], "split": r["split"]}
        out.append(Doc(r["doc_id"], base / r["image"], name, r.get("kind", "bill"), t))
    return out


def picked(name: str, split: str | None, docs: list[Doc]) -> list[Doc]:
    """The pages of a set that evaluate.py asks about. configs/pages.json, locked at the freeze, may give a number for a split: then those come whose names have the smallest
    SHA-256 together with a fixed word. Neither the content of a page nor any reply has a part in it. The order of the pages stays."""
    f = ROOT / "configs/pages.json"
    c = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    want = c.get(name, {}).get(split or "")
    if want is None or want >= len(docs):
        return docs
    mark = lambda d: hashlib.sha256(f"{c['word']}|{name}|{d.doc_id}".encode()).hexdigest()                  # noqa: E731
    keep = {d.doc_id for d in sorted(docs, key=mark)[:want]}
    return [d for d in docs if d.doc_id in keep]


def labels(path) -> dict[str, list[dict]]:
    """Checked labels: bill_id, line, sno, product, batch, expiry, qty, amount, legible, source, checked_at, seconds.
    The newest answer for a line counts. ``legible`` = drop marks a row that is not a medicine line."""
    last: dict[tuple[str, int], dict] = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            last[r["bill_id"], int(r["line"])] = r
    out: dict[str, list[dict]] = {}
    for (bill, _), r in sorted(last.items()):
        how = (r.get("legible") or "yes").lower()
        if how != "drop":
            out.setdefault(bill, []).append({"sno": r.get("sno") or None, "product": r.get("product") or None, "batch": (r.get("batch") or None) if how != "no" else None,
                                             "expiry": r.get("expiry") or None, "qty": r.get("qty") or None, "amount": r.get("amount") or None})
    return out
