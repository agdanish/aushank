"""Shared by scripts/rigour/patram_*.py: the recorded replies of Patram, line by line beside what is printed. Replay only, no model, no picture.

Exploratory: written after the results were seen. Reads results/ and data/, writes nothing there.
Invented pages that evaluate.py never asked about (configs/pages.json) are reserved. Their rows are dropped by name before any label is looked at.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from aushank import codes, mock, parse                                       # noqa: E402
from aushank.backends import Replay                                          # noqa: E402
from aushank.reader import Config, Doc, Reader                               # noqa: E402

OUT = ROOT / "results/rigour"
PARTS = {  # name: (set, splits of the manifest, recording)
    "bills tuning": ("bills", {"dev", "holdout"}, "bills-dev-holdout"),
    "bills blind": ("bills", {"blind"}, "bills-blind"),
    "invented calibration": ("synthetic", {"calibration"}, "synthetic-calibration"),
    "invented test": ("synthetic", {"test"}, "synthetic-test"),
    "lists calibration": ("lists", {"calibration"}, "lists-calibration"),
    "lists test": ("lists", {"test"}, "lists-test"),
}


@dataclass
class Page:
    doc_id: str
    recipe: str
    group: str
    printed: list                # ReadLine: what is printed
    replies: dict                # view -> Completion
    reading: object              # BillReading with every look


def docs(name: str) -> list[Doc]:
    """Labelled pages of one part that Patram has read. Reserved pages are not even built."""
    base, splits, rec = PARTS[name]
    seen = set()
    for line in (ROOT / f"results/recordings/{rec}.jsonl").open(encoding="utf-8"):
        seen.add(json.loads(line)["doc_id"])
    out = []
    for line in (ROOT / f"data/{base}/manifest.jsonl").open(encoding="utf-8"):
        doc_id = json.loads(line[: line.index(",")] + "}")["doc_id"]                 # the name stands first: a reserved row is not parsed further
        if doc_id not in seen:
            continue
        r = json.loads(line)
        if r["split"] in splits:
            t = {**r["truth"], "doc_id": doc_id, "recipe": r.get("recipe"), "group": r.get("group") or doc_id, "split": r["split"]}
            out.append(Doc(doc_id, None, base, r.get("kind", "bill"), t))
    return out


def load(name: str, folder: str = "results/recordings", **switches) -> list[Page]:
    ds = docs(name)
    cfg = Config(**{**json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8")), "ask_doubt": True, "ask_raw": True, **switches})
    reader = Reader(Replay(None, ROOT / folder / f"{PARTS[name][2]}.jsonl", "replay"), cfg)
    got = reader.read(ds)
    return [Page(d.doc_id, d.truth["recipe"], d.truth["group"], mock.truth_lines(d.truth), r, b) for d, r, b in zip(ds, reader.last_replies, got)]


def look(p: Page, view: str) -> tuple[list, dict[int, int]]:
    """Rows of one look, and printed line -> row of this look (the pairing of the frozen scorer, mock.pairs)."""
    if view not in p.replies:
        return [], {}
    rows = parse.lines(p.replies[view], view)[0]
    return rows, mock.pairs(p.printed, rows)


def code(x) -> str | None:
    return codes.batch(x.get("batch")) if x is not None else None


# ---- numbers, always resampled by page ------------------------------------------------------------
def auc(score, wrong) -> float:
    """Chance that a wrong one looks less sure than a right one. ``score``: doubt, higher is less sure. Ties count half."""
    from scipy.stats import rankdata
    s, w = np.asarray(score, float), np.asarray(wrong, bool)
    n1, n0 = int(w.sum()), int((~w).sum())
    return float((rankdata(s)[w].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)) if n1 and n0 else float("nan")


def boot(pages, f, n: int = 2000, seed: int = 4) -> dict:
    """``f(list of per-page records) -> number``, with a 95% interval from drawing whole pages with replacement."""
    rng, k = np.random.default_rng(seed), len(pages)
    v = [f([pages[i] for i in rng.integers(0, k, k)]) for _ in range(n)]
    v = [x for x in v if x == x]
    r = lambda x: None if x != x else round(float(x), 4)                      # noqa: E731
    return {"value": r(f(pages)), "low": r(np.quantile(v, 0.025)) if v else None, "high": r(np.quantile(v, 0.975)) if v else None, "pages": k}


def sign(better: int, worse: int) -> float:
    from scipy.stats import binomtest
    return round(float(binomtest(better, better + worse).pvalue), 4) if better + worse else 1.0


def save(name: str, d: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote", OUT / name)
