"""Shared by the baseline_*.py scripts of the audit. Reads the frozen code and recordings, changes nothing.

The bills are put together from the recorded replies exactly as evaluate.py does it (Replay, Config with every look). The mock
recalls (own batch listed, look-alike listed, real list) come from the frozen aushank.mock.run, so a new rule is judged by the
same trials as the ones in results/summary.json. The scripts first check that they give the frozen numbers again.

RIGOUR_CACHE: a folder for the readings, rebuilt in under a minute when it is empty. Default: the system's folder for temporary files.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("OMP_NUM_THREADS", "1")

from aushank import data, evaluation as ev, mock                                # noqa: E402
from aushank.backends import Replay                                             # noqa: E402
from aushank.channel import Channel                                             # noqa: E402
from aushank.match import Policy                                                # noqa: E402
from aushank.reader import Config, Reader                                       # noqa: E402
from aushank.registry import Registry                                           # noqa: E402

CACHE = Path(os.environ.get("RIGOUR_CACHE") or Path(tempfile.gettempdir()) / "aushank-rigour-baseline")
OUT = ROOT / "results/rigour"
NOTE = "Exploratory: made on 27 December 2026, after the results of the test run had been seen. It decides nothing. The one confirmatory test is in results/summary.json, primary (p = 0.25)."


def setting(name: str):
    pcfg = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
    ch = Channel.load(ROOT / pcfg["channel"]) if pcfg["channel"] else Channel()
    return Registry.held(ROOT, old_bills=name == "bills"), ch, Policy(**pcfg["policy"])


def readings(name: str, split: str, folder: str = "results/recordings"):
    """(docs, readings) of one split, from the recording alone."""
    rcfg = json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8"))
    docs = data.picked(name, split, data.load(name, split, to="nobody"))
    f = ROOT / folder / f"{name}-{split.replace('+', '-')}.jsonl"
    c = CACHE / f"{folder.replace('/', '_')}-{f.stem}.pkl"
    if c.exists():
        return docs, pickle.loads(c.read_bytes())
    tape = Replay(None, f, "replay")
    got = Reader(tape, Config(**rcfg, ask_doubt=True, ask_raw=True)).read(docs)
    tape.close()
    CACHE.mkdir(parents=True, exist_ok=True)
    c.write_bytes(pickle.dumps(got))
    return docs, got


def labelled(docs, got):
    keep = [i for i, d in enumerate(docs) if d.truth["lines"]]
    return [docs[i] for i in keep], [got[i] for i in keep]


def frozen() -> dict:
    return json.loads((ROOT / "results/summary.json").read_text(encoding="utf-8"))


def dump(name: str, d: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote results/rigour/{name}")


__all__ = ["ROOT", "OUT", "NOTE", "setting", "readings", "labelled", "frozen", "dump", "ev", "mock", "data"]
