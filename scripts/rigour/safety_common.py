"""Shared by the safety_*.py scripts: replays recordings through the frozen V1 code. Reads only; writes to results/rigour."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from aushank import data                                                  # noqa: E402
from aushank.backends import Replay                                       # noqa: E402
from aushank.channel import Channel                                       # noqa: E402
from aushank.match import Matcher, Policy                                 # noqa: E402
from aushank.reader import Config, Reader                                 # noqa: E402
from aushank.registry import Registry                                     # noqa: E402

OUT = ROOT / "results/rigour"
SETS = {"bills:blind": ("bills", "blind"), "synthetic:test": ("synthetic", "test"), "lists:test": ("lists", "test"), "receipts:test": ("receipts", "test"),
        "bills:tuning": ("bills", "dev+holdout"), "synthetic:calibration": ("synthetic", "calibration"), "lists:calibration": ("lists", "calibration")}


def docs_of(key):
    """Exactly the pages of the V1 run: data.picked keeps the reserved invented pages out."""
    name, split = SETS[key]
    return data.picked(name, split, data.load(name, split, to="nobody"))


def replay(key):
    """(docs, readings, replies per doc as {view: Completion}), exactly as evaluate.py replays them."""
    name, split = SETS[key]
    rcfg = json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8"))
    cfg = Config(**rcfg) if name == "receipts" else Config(**rcfg, ask_doubt=True, ask_raw=True)
    docs = docs_of(key)
    r = Reader(Replay(None, ROOT / "results/recordings" / f"{name}-{split.replace('+', '-')}.jsonl", "replay"), cfg)
    got = r.read(docs)
    return docs, got, r.last_replies


def matcher_parts(key, threshold=None):
    """(list, channel, policy) as evaluate.py makes them."""
    p = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
    ch = Channel.load(ROOT / p["channel"]) if p["channel"] else Channel()
    return Registry.held(ROOT, old_bills=key.startswith("bills")), ch, Policy(**{**p["policy"], **({} if threshold is None else {"threshold": threshold})})


def app_matcher(key):
    """The matcher of the app, with the threshold that the report measured (results/summary.json, app_threshold)."""
    return Matcher(*matcher_parts(key, json.loads((ROOT / "results/summary.json").read_text(encoding="utf-8"))["app_threshold"]))


def write(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote", OUT / name)
