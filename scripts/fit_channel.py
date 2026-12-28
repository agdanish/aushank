#!/usr/bin/env python3
"""Learn which characters Patram confuses, from TUNING pages only, and store them for the matcher.

  python evaluate.py --live --tune-only --on dev --sets bills --out results/fit
  python evaluate.py --live --tune-only --on tune --sets synthetic --out results/fit
  python scripts/fit_channel.py --recordings results/fit/recordings --sets bills:dev synthetic:tune

Writes data/channel.json. Switch it on by setting "channel": "data/channel.json" in configs/policy.json, and
keep it only if it lowers missed batches or eye checks on the calibration split. Test splits are refused.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aushank import codes, data, mock                                           # noqa: E402
from aushank.backends import Replay                                             # noqa: E402
from aushank.channel import Channel                                             # noqa: E402
from aushank.reader import Config, Reader, _align                               # noqa: E402
from aushank.schema import uses                                                 # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--recordings", default="results/fit/recordings")
    ap.add_argument("--sets", nargs="+", default=["bills:dev", "synthetic:tune"])
    a = ap.parse_args()
    pairs, used = [], []
    for item in a.sets:
        name, split = item.split(":")
        if split in ("blind", "test"):
            sys.exit("the test split must not teach the matcher anything")
        docs = data.load(name, split, to="nobody")
        f = next((p for p in (ROOT / a.recordings).glob(f"{name}-*.jsonl*") if split in p.name), None)
        if not docs or f is None:
            print(f"{item}: nothing recorded, skipped")
            continue
        cfg = Config(**json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8")), ask_doubt=True, ask_raw=True)
        for b, d in zip(Reader(Replay(None, f, "replay"), cfg).read(docs), docs):
            tl = mock.truth_lines(d.truth)
            for use in ("f", "s"):
                ls = [x for x in b.lines if any(uses(k, use) for k in x.views)]
                shown = mock.shown_lines(ls, use)
                for i, j in _align(tl, shown, need=1.0):
                    if i is not None and j is not None and (t := codes.batch(tl[i].get("batch"))) and (r := codes.batch(shown[j].get("batch"))):
                        pairs.append((t, r))
        used.append(item)
    if not pairs:
        sys.exit("no pairs found")
    ch = Channel.fit(pairs, f"{len(pairs)} readings from {', '.join(used)}")
    ch.save(ROOT / "data/channel.json")
    top = sorted(((v, x, y) for x, d in ch.confusions.items() for y, v in d.items()), reverse=True)[:15]
    print(f"{len(pairs)} readings, {100 * sum(t == r for t, r in pairs) / len(pairs):.1f}% exact. Wrong character {ch.sub:.3f}, missed {ch.drop:.3f}, added {ch.extra:.3f}")
    print("most common: " + ", ".join(f"{x} read as {y} ({int(v)})" for v, x, y in top))


if __name__ == "__main__":
    main()
