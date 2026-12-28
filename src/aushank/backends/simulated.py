"""A pretend reader for testing the plumbing. IT IS NOT PATRAM.

It knows the true lines and makes mistakes on purpose: wrong characters in batch numbers (fewer in an
enlarged strip), missing rows, rows misread in the same way twice, and confident wrong values on very
bad pages. Use it for unit tests, for checking that certificates behave, and for sizing runs. Numbers
made with it must never be reported as results: everything it produces is stamped SIMULATED.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re

from .. import codes
from ..channel import LOOKALIKE
from ..page import move
from ..parse import money
from ..schema import Completion, Request, Token

# damage recipe -> how much harder the page is than a clean scan
HARD = {"clean_scan": 1.0, "worn_scan": 1.6, "carbon_scan": 2.4, "faded_scan": 2.0, "photocopy": 1.8, "phone": 1.2, "phone_hard": 2.2,
        "carbon_phone": 3.2, "forwarded": 2.0, "blurred": 9.0}


class SimulatedReader:
    identity = "SIMULATED"

    def __init__(self, char_error: float = 0.03, strip_gain: float = 0.45, spell_gain: float = 0.35, drop_row: float = 0.012,
                 sticky: float = 0.5, seed: int = 0):
        self.e, self.gain, self.sgain, self.drop, self.sticky, self.seed = char_error, strip_gain, spell_gain, drop_row, sticky, seed
        self.calls = 0
        self.probabilities = os.environ.get("SIMULATED_PROBABILITIES", "1") != "0"      # 0: like a server that gives none

    def _rng(self, *parts) -> random.Random:
        return random.Random(int(hashlib.sha256("|".join(map(str, (self.seed, *parts))).encode()).hexdigest()[:12], 16))

    def _code(self, true: str, rate: float, page_rng: random.Random, view_rng: random.Random) -> tuple[str, list[float]]:
        out, conf = [], []
        for ch in true:
            same = page_rng.random()
            u, r = (same, page_rng) if view_rng.random() < self.sticky else (view_rng.random(), view_rng)
            if ch.isalnum() and u < rate:
                k = r.random()
                if k < 0.85:
                    out.append(r.choice(LOOKALIKE.get(ch.upper(), "8")))
                    conf.append(view_rng.uniform(0.35, 0.97))
                elif k < 0.95:
                    continue
                else:
                    out += [ch, ch]
                    conf += [view_rng.uniform(0.5, 0.95)] * 2
            else:
                out.append(ch)
                conf.append(view_rng.betavariate(40, 0.6))
        return "".join(out), conf

    def _rows(self, r: Request, idx: list[int], kind: str):
        t = r.meta["truth"]
        hard = HARD.get(t.get("recipe", "clean_scan"), 1.5)
        rate = min(0.6, self.e * hard * (self.gain if kind == "strip" else 1.0))
        rows, toks = [], []
        for i in idx:
            v = self._rng(r.meta["doc_id"], r.meta["view"], i)
            if v.random() < self.drop * hard * (0.3 if kind == "strip" else 1.0):
                continue
            ln = t["lines"][i]
            code, conf = self._code(ln["batch"] or "", rate, self._rng(r.meta["doc_id"], i), v)
            y, m = (codes.expiry(ln.get("expiry")) or "2027-01").split("-")
            if v.random() < 0.01 * hard:
                m = f"{v.randint(1, 12):02d}"
            amt = money(ln.get("amount"))
            if amt is not None and v.random() < 0.004 * hard:
                amt = round(amt + v.choice([10, 100, -1, 0.6]), 2)
            rows.append(({"sno": str(ln["sno"]) if ln.get("sno") else None, "product": ln["product"], "batch": code or None, "expiry": f"{m}/{y[2:]}" if ln["batch"] else None, "qty": str(ln["qty"]),
                          "amount": None if amt is None else f"{amt:,.0f}" if r.meta["page"].doc.kind == "receipt" else f"{amt:.2f}"}, conf))
        text, toks = '{"lines": [', [Token('{"lines": [', -0.001)]
        for k, (row, conf) in enumerate(rows):
            s = json.dumps(row)
            at = s.find(json.dumps(row["batch"])) + 1 if row["batch"] else -1
            if at > 0:
                b = row["batch"]
                toks.append(Token(s[:at], -0.001))
                toks += [Token(ch, math.log(max(0.02, min(0.9999, c)))) for ch, c in zip(b, conf + [0.9] * len(b))]
                toks.append(Token(s[at + len(b):], -0.001))
            else:
                toks.append(Token(s, -0.001))
            text += s
            if k < len(rows) - 1:
                text += ", "
                toks.append(Token(", ", -0.001))
        text += ']}'
        toks.append(Token(']}', -0.001))
        return text, toks

    def _one(self, r: Request) -> Completion:
        t, view, pg = r.meta["truth"], r.meta["view"], r.meta["page"]
        n, rng = len(t["lines"]), self._rng(r.meta["doc_id"], view)
        if view == "where" and "boxes" not in t:
            return Completion('{"headings": null, "rows": null}', None, 2900, 10)
        if view == "where":
            H, b = pg.img.height, t["boxes"]
            m = pg.matrix
            at = lambda box: [move(m, x, y)[1] / H for x in (box[0], box[2]) for y in (box[1], box[3])]                         # noqa: E731
            ys = lambda box: [min(at(box)), max(at(box))]                                                                      # noqa: E731
            f = lambda box: [20, *[int(1000 * min(1, max(0, v + rng.gauss(0, 0.004)))) for v in ys(box)][:1], 980,                 # noqa: E731
                             int(1000 * min(1, max(0, ys(box)[1] + rng.gauss(0, 0.004))))]
            text = json.dumps({"headings": {"bbox": f(b["head"])}, "rows": {"bbox": f(b["body"])}, "has_batch_column": True})
            return Completion(text, None, 2900, 60)
        if view == "totals":
            tot = t.get("amount_total")
            if pg.doc.kind == "receipt":
                s = f"{sum(x['amount'] for x in t['lines']):,.0f}"
                return Completion(json.dumps({"amounts": [{"label": "TOTAL", "amount": s}, {"label": "CASH", "amount": "500,000"}]}), None, 1500, 30)
            rates = t.get("tax_rows") or []
            text = json.dumps({"item_count": t.get("item_count"),
                               "amounts": [] if tot is None else [{"label": "Sub Total", "amount": tot}, {"label": "Grand Total", "amount": float(round(tot))}],
                               "tax_rows": [{"label": f"GST {r}%", "amount": a} for r, a in rates]})
            return Completion(text, None, 2900, 40)
        if view in ("f", "fd", "raw"):
            text, toks = self._rows(r, list(range(n)), "full")
            return Completion(text, toks, 2900, 45 * n)
        if view[0] == "s":
            i, per = int(view[1:]), [len(s.rows) for s in pg.strips]
            total = sum(per)
            if total >= n and total - n <= 2 and per[-1] > 0:
                a = sum(per[:i])
                idx = [k for k in range(a, a + per[i]) if k < n]
            else:                                                  # rows could not be told apart: split evenly by height
                k = len(pg.strips)
                idx = list(range(i * n // k, (i + 1) * n // k))
            text, toks = self._rows(r, idx, "strip")
            return Completion(text, toks, 2500, 45 * len(idx))
        m = re.search(r"serial number (\d+)", r.prompt)           # spell one batch number
        if not n:                                                 # a bill without our own labels: nothing to pretend
            return Completion("null", None, 1500, 2)
        i = int(m[1]) - 1 if m and 0 < int(m[1]) <= n else 0
        code, conf = self._code(re.sub(r"[^0-9A-Za-z]", "", t["lines"][i]["batch"] or ""), min(0.6, self.e * self.sgain * HARD.get(t.get("recipe", "clean_scan"), 1.5)),
                                self._rng(r.meta["doc_id"], i), rng)
        toks = []
        for k, ch in enumerate(code):
            p = min(0.9999, conf[k]) if k < len(conf) else 0.9
            alt = rng.choice(LOOKALIKE.get(ch, "8"))
            toks.append(Token((" " if k else "") + ch, math.log(p), [(ch, math.log(p)), (alt, math.log(max(1e-4, 0.8 * (1 - p))))]))
        return Completion(" ".join(code) or "null", toks or None, 1500, 2 * len(code))

    def run(self, requests: list[Request]) -> list[Completion]:
        self.calls += len(requests)
        out = [self._one(r) for r in requests]
        for c in out if not self.probabilities else []:
            c.tokens = None
        return out
