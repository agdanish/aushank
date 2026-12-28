"""SIMULATION, not a result: how do matching policies behave under Patram-like character errors?

No model is called. True batch numbers get character errors drawn from the published counts in
data/public_confusions.json; the matcher only knows the generic look-alike prior, so it does not
see the noise it is tested on. Use this to size experiments and to check that the idea is sound.
Never quote these numbers as Patram results.
"""
from __future__ import annotations

import argparse
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

from aushank.channel import ALPHABET, Reading, edit_distance
from aushank.match import CHECK, NO_MATCH, STOP, Matcher, Policy
from aushank.registry import Failed, Registry

ROOT = Path(__file__).resolve().parents[1]


class Noise:
    def __init__(self, table: dict, rate: float):
        self.sub, self.occ = defaultdict(Counter), Counter()
        kinds = Counter()
        for k, v in table["ops"].items():
            if k == "=":
                continue
            o, pair = k.split(":")
            x, y = pair.split(">")
            kinds[o] += v
            if o == "s":
                self.sub[x][y] += v
        total = sum(kinds.values())
        self.kind = [(o, kinds[o] / total) for o in "sdi"]
        self.rate = rate

    def spoil(self, code: str, rng: random.Random, sticky: list[float], share: float = 0.5) -> str:
        """``sticky`` makes two looks at the same page repeat about half of their mistakes, as recorded runs do."""
        out = []
        for i, ch in enumerate(code):
            u = sticky[i] if rng.random() < share else rng.random()
            if u >= self.rate:
                out.append(ch)
                continue
            r = random.Random(f"{sticky[i]}") if rng.random() < share else rng
            o = r.choices([k for k, _ in self.kind], [p for _, p in self.kind])[0]
            if o == "s":
                opts = self.sub.get(ch)
                out.append(r.choices(list(opts), list(opts.values()))[0] if opts else r.choice(ALPHABET))
            elif o == "i":
                out += [ch, r.choice(ALPHABET)]
        return "".join(out)


def sibling(code: str, taken: set, rng: random.Random) -> str | None:
    """A different batch by the same maker: one of the last digits changed."""
    pos = [i for i, c in enumerate(code) if c.isdigit()][-3:]
    for _ in range(40):
        if not pos:
            return None
        i = rng.choice(pos)
        s = code[:i] + rng.choice("0123456789") + code[i + 1:]
        if s not in taken:
            return s
    return None


def unrelated(code: str, rng: random.Random) -> str:
    return "".join(rng.choice("0123456789") if c.isdigit() else rng.choice("ABCDEFGHIJKLMNPRSTUVWXYZ") if rng.random() < 0.6 else c
                   for c in code)


def grow(rows: list[Failed], n: int, rng: random.Random) -> list[Failed]:
    """Pad the list to a realistic size with invented codes that follow the shapes of real ones."""
    out, taken = list(rows), {r.code for r in rows}
    while len(out) < n:
        c = unrelated(rng.choice(rows).code, rng)
        if c not in taken:
            taken.add(c)
            out.append(Failed("padding", c, "", f"{rng.choice([2026, 2027, 2028])}-{rng.randint(1, 12):02d}", list="padding"))
    return out


def run(size: int, full_rate: float, strip_rate: float, lines: int, seed: int, thresholds: list[float], mix: dict) -> dict:
    rng = random.Random(seed)
    table = json.loads((ROOT / "data/public_confusions.json").read_text(encoding="utf-8"))
    real = [r for r in Registry.load(ROOT / "data/registry/nsq_sample.csv").rows if len(r.code) >= 4]
    reg = Registry(grow(real, size, rng))
    taken = set(reg.codes)
    n1, n2 = Noise(table["full_page"], full_rate), Noise(table["zoomed_header_crop"], strip_rate)
    m = Matcher(reg, policy=Policy(threshold=min(thresholds)))
    res = defaultdict(Counter)
    for _ in range(lines):
        kind = rng.choices(list(mix), list(mix.values()))[0]
        r = rng.choice(real)
        exp = r.expiry
        if kind == "failed":
            code = r.code
        elif kind == "sibling":
            code = sibling(r.code, taken, rng)
            if not code:
                continue
        else:
            code, exp = unrelated(r.code, rng), f"{rng.choice([2026, 2027, 2028])}-{rng.randint(1, 12):02d}"
            if code in taken:
                continue
        sticky = [rng.random() for _ in code]
        a, b = n1.spoil(code, rng, sticky), n2.spoil(code, rng, sticky)
        if rng.random() < 0.03:
            exp = f"{rng.choice([2026, 2027, 2028])}-{rng.randint(1, 12):02d}"

        def rec(policy, d):
            res[policy][(kind, d)] += 1
        rec("A full page, exact match", STOP if a in taken else NO_MATCH)
        rec("B strip, exact match", STOP if b in taken else NO_MATCH)
        rec("C full page, any code 1 edit away", STOP if a in taken else CHECK if any(
            abs(len(c) - len(a)) <= 1 and edit_distance(c, a) <= 1 for c in taken) else NO_MATCH)
        d = m.decide([Reading(a), Reading(b)], exp, r.product if kind != "unrelated" else None)
        for t in thresholds:
            s = d.status if d.status == STOP else CHECK if (d.score >= t or (a in taken or b in taken)) else NO_MATCH
            rec(f"D strip + full, doubt reaches list, threshold {t:+.0f}", s)
        db = m.decide([Reading(b)], exp, r.product if kind != "unrelated" else None)
        rec("E strip only, doubt reaches list, threshold +0", db.status if db.status == STOP else CHECK if db.score >= 0 else NO_MATCH)
    out = {}
    for name, c in sorted(res.items()):
        failed = sum(v for (k, _), v in c.items() if k == "failed")
        other = sum(v for (k, _), v in c.items() if k != "failed")
        total = failed + other
        out[name] = {"failed_lines": failed, "missed": c[("failed", NO_MATCH)] / failed, "sent_to_person": sum(
            v for (_, d), v in c.items() if d == CHECK) / total, "unrelated_sent": c[("unrelated", CHECK)] / max(1, sum(
                v for (k, _), v in c.items() if k == "unrelated")), "false_stop": sum(
            v for (k, d), v in c.items() if d == STOP and k != "failed") / max(1, other)}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--size", type=int, default=6000, help="entries on the failed list (two years is about 6,000)")
    ap.add_argument("--full", type=float, default=0.048)
    ap.add_argument("--strip", type=float, default=0.031)
    ap.add_argument("--lines", type=int, default=1500)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    r = run(a.size, a.full, a.strip, a.lines, a.seed, [-3, 0, 3], {"failed": 0.3, "sibling": 0.1, "unrelated": 0.6})
    print(f"SIMULATED errors. List of {a.size} batches, {a.lines} lines, character error {a.full:.1%} full page and {a.strip:.1%} strip.")
    print(f"{'policy':58s} {'missed':>8s} {'unrelated lines sent':>21s} {'false stop':>11s}")
    for k, v in r.items():
        print(f"{k:58s} {v['missed']:8.1%} {v['unrelated_sent']:21.1%} {v['false_stop']:11.2%}")
