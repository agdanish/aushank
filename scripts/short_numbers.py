#!/usr/bin/env python3
"""A SIMULATION, no reading of Patram: how many failed batches slip through when one character of the number is misread, by length of the number.

  python scripts/short_numbers.py          writes results/short_numbers.json, about a minute

Listed batches get one invented slip each. The threshold is the one that sends 3 of 100 other batches of the list to a person.
``doubt`` is the chance of an error that the model itself gives to each character: 0.0005 stands for a mistake of which it is sure.
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from aushank.channel import LOOKALIKE, Reading                                       # noqa: E402
from aushank.match import Matcher, Policy                                            # noqa: E402
from aushank.registry import Registry                                                # noqa: E402

LENGTHS, DOUBTS = ((3, 5), (6, 7), (8, 20)), (0.0005, 0.02, 0.1)


def main() -> None:
    full, rnd = Registry.held(ROOT), random.Random(5)
    rows = [r for r in full.rows if r.expiry]
    innocent = rnd.sample(rows, 500)
    gone = {r.code for r in innocent}
    m = Matcher(Registry([r for r in full.rows if r.code not in gone]), None, Policy(threshold=-1e9))

    def score(text: str, doubt: float, expiry: str) -> float:
        x = m.decide([Reading(text, [doubt] * len(text), view="f")], expiry)
        return 1e6 if x.status == "stop" or x.always else x.score
    idle = sorted([score(r.code, 0.0005, r.expiry) for r in innocent] + [score(r.code, 0.1, r.expiry) for r in innocent[:55]], reverse=True)
    at = idle[int(0.03 * len(idle))]
    out = {"what": "SIMULATION: listed batches with one invented slip. Not a reading of Patram", "eye_checks_per_100": 3, "batches_with_expiry": len(rows),
           "short_numbers_per_100": round(100 * sum(len(r.code) < 6 for r in rows) / len(rows), 1), "missed_per_100": {}}
    for lo, hi in LENGTHS:
        pool = [r for r in m.reg.rows if r.expiry and lo <= len(r.code) <= hi]
        pool = rnd.sample(pool, min(250, len(pool)))
        for kind in ("look-alike", "lost"):
            for doubt in DOUBTS:
                n = missed = 0
                for r in pool:
                    i, c = rnd.randrange(len(r.code)), r.code
                    t = c[:i] + c[i + 1:] if kind == "lost" else c[:i] + rnd.choice(LOOKALIKE[c[i]]) + c[i + 1:]
                    if t not in m.reg.index:
                        n, missed = n + 1, missed + (score(t, doubt, r.expiry) < at)
                out["missed_per_100"].setdefault(f"{lo} to {hi} characters", {})[f"{kind}, doubt {doubt}"] = {"missed": round(100 * missed / n, 1), "of": n}
    (ROOT / "results/short_numbers.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
