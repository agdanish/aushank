"""Recordings of killed runs, and odd characters in replies. From the second red team, 26 December 2026."""
import json
import random
import sys
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

import test_redteam as t                                                       # noqa: E402
from aushank import parse                                                      # noqa: E402
from aushank.backends.cache import Replay                                      # noqa: E402
from aushank.backends.pool import Pool, arrivals                               # noqa: E402
from aushank.backends.witness import WithWitness                               # noqa: E402
from aushank.reader import Config, Doc, Reader                                 # noqa: E402
from aushank.schema import Completion, Request                                 # noqa: E402


def req(k="a"):
    return Request(Image.new("RGB", (20, 20), "white"), "p", meta={"dataset": "t", "doc_id": k, "view": "f"})


class One:
    identity = "x"

    def __init__(self, text):
        self.text = text

    def run(self, rs):
        return [Completion(self.text) for _ in rs]


@pytest.mark.parametrize("cut", ["sign", "sign2", "hindi", "json", "newline"])
def test_a_run_killed_anywhere_in_a_line_goes_on(tmp_path, cut):
    f = tmp_path / "r.jsonl"
    a = Replay(One("Total ₹ 100 दवा"), f)
    a.run([req()])
    a.close()
    raw = f.read_bytes()
    end = {"sign": raw.index("₹".encode()) + 1, "sign2": raw.index("₹".encode()) + 2, "hindi": raw.index("द".encode()) + 1, "json": 40, "newline": len(raw) - 1}[cut]
    f.write_bytes(raw[:end] if cut == "newline" else raw + raw[:end])
    b = Replay(One("y"), f)
    assert len(b.store) == 1
    b.run([req("b")])
    b.close()
    rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]                                # clean again for every tool that reads it
    assert [r["text"] for r in rows] == ["Total ₹ 100 दवा", "y"] and len(Replay(None, f, "replay").store) == 2


def test_half_a_pair_of_surrogates_is_recorded_and_goes_no_further(tmp_path):
    f, text = tmp_path / "r.jsonl", json.dumps({"lines": t._bill("AB\ud83d12")}, ensure_ascii=False)
    a = Replay(One(text), f)
    live = a.run([req()])[0].text
    a.close()
    assert live == text == Replay(None, f, "replay").run([req()])[0].text                                     # as the model wrote it
    for x in (text, json.dumps({"lines": t._bill("AB\ud83d12")})):                                            # also when the half stands as an escape in the reply
        rows = parse.lines(Completion(x), "f")[0]
        assert len(rows) == len(t._bill("x")) and all((c.value or "").encode("utf-8") is not None for r in rows for c in r.cells.values())


class Slow:
    """Answers late, out of order, now and then with an error. Every answer names the bill that it belongs to."""
    identity, bills_at_once = "slow", 8

    def __init__(self, seed, fail=0.0):
        self.pool, self.rnd, self.fail, self.lock = Pool(6), random.Random(seed), fail, threading.Lock()

    def hungry(self):
        return self.pool.hungry()

    def one(self, r):
        with self.lock:
            wait, bad = self.rnd.random() * .02, self.rnd.random() < self.fail
        time.sleep(wait)
        n, v = int(r.meta["doc_id"]), r.meta["view"]
        if bad:
            return Completion("", error="late")
        if v == "totals":
            return Completion(json.dumps(t.TOTAL))
        if v == "where":
            return Completion(json.dumps({"rows": [100, 100 + n % 5 * 20, 900, 700], "headings": [100, 40, 900, 90]}))
        return t._reply(t._bill(f"HK{n:05d}")) if v == "f" or v[0] == "s" else Completion("H K " + " ".join(f"{n:05d}"))

    def each(self, rs):
        return arrivals({self.pool.submit(r.meta.get("rank", ()), lambda r=r: self.one(r), r.meta.get("picture")): i for i, r in enumerate(rs)})

    def run(self, rs):
        return [c for _, c in sorted(self.each(rs), key=lambda x: x[0])]


def test_bills_never_swap_and_a_broken_run_ends_like_one_go(tmp_path):
    docs = lambda: [Doc(str(n), Image.new("RGB", (300, 300 + n), "white"), "t") for n in range(16)]                       # noqa: E731
    bare = lambda b: json.dumps({k: v for k, v in b.to_json().items() if k != "seconds"}, sort_keys=True)                 # noqa: E731
    cfg, whole = Config(use_witness=False), Replay(WithWitness(Slow(1)), tmp_path / "a.jsonl")
    one = Reader(whole, cfg).read(docs())
    whole.close()
    for n, b in enumerate(one):
        assert {v.get("batch") for v in b.lines[0].views.values()} <= {f"HK{n:05d}"}, n
    for k in range(60):
        tape = Replay(WithWitness(Slow(100 + k, .25)), tmp_path / "b.jsonl")
        r = Reader(tape, cfg)
        two = r.read(docs())
        tape.close()
        if not r.failed:
            break
    assert k and not r.failed and [bare(x) for x in one] == [bare(x) for x in two]
