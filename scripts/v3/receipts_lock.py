#!/usr/bin/env python3
"""Choose the 300 locked receipts of V3 and look for near-duplicates between the parts, by program. Writes ids, hashes and counts only: results/v3/receipts_locked.json.

  .venv/bin/python scripts/v3/receipts_lock.py            needs all files of scripts/v3/receipts_fetch.py. Refuses to choose again

Order: SHA-256 of the fixed word and the name, smallest first. A receipt is passed over when it is a near-duplicate of a test or validation receipt or of one already chosen:
  picture   a 256-bit fingerprint of the coarse shapes (16 x 16 lowest frequencies of the grey picture) differs in at most NEAR bits
  content   the same item names, prices and total, whatever the photo
No picture is shown, no label is printed, and nothing about a train receipt but its hashes is kept.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import cv2                                                                        # noqa: E402
import numpy as np                                                                # noqa: E402
from PIL import Image                                                             # noqa: E402

from v3 import receipts                                                           # noqa: E402

NEAR = 60                                                                         # unrelated pictures differ in 128 of 256 bits. The smallest distance between two different dev receipts is kept in the file


def shape(raw: bytes) -> int:
    g = np.asarray(Image.open(io.BytesIO(raw)).convert("L").resize((64, 64), Image.BOX), np.float32)
    d = cv2.dct(g)[:16, :16].ravel()
    return int("".join("1" if v > np.median(d[1:]) else "0" for v in d), 2)


def content(label: str) -> str:
    g = json.loads(label)["gt_parse"]
    some = [str(v) for k in ("menu", "total") for v in _leaves(g.get(k), ("nm", "price", "total_price"))]
    return hashlib.sha256("|".join(re.sub(r"[^a-z0-9]", "", s.lower()) for s in some).encode()).hexdigest()


def _leaves(v, names):
    if isinstance(v, list):
        return [y for x in v for y in _leaves(x, names)]
    if isinstance(v, dict):
        return [y for k, x in v.items() for y in ([x] if k in names and isinstance(x, str) else _leaves(x, names) if isinstance(x, (dict, list)) else [])]
    return []


def main() -> None:
    if receipts.LOCKED.exists():
        sys.exit("the sample is chosen already")
    seen = {}
    for part in (*receipts.DEV, "train"):
        for doc_id, raw, label in receipts.parquet(part):
            seen[doc_id] = {"picture": hashlib.sha256(raw).hexdigest(), "label": hashlib.sha256(label.encode()).hexdigest(), "shape": shape(raw), "content": content(label)}
        print(part, "done", flush=True)
    dev, train = [i for i in seen if "-train-" not in i], sorted((i for i in seen if "-train-" in i), key=receipts.mark)
    far = lambda a, b: (seen[a]["shape"] ^ seen[b]["shape"]).bit_count()          # noqa: E731
    twin = lambda a, b: far(a, b) <= NEAR or seen[a]["content"] == seen[b]["content"]        # noqa: E731
    pairs = lambda A, B: [[a, b, far(a, b), seen[a]["content"] == seen[b]["content"]] for a in A for b in B if a != b and twin(a, b)]       # noqa: E731
    chosen, passed = [], []
    for i in train:
        if len(chosen) == receipts.SAMPLE:
            break
        why = next((j for j in dev + chosen if twin(i, j)), None)
        if why:
            passed.append([i, why])
        else:
            chosen.append(i)
    d = sorted(far(a, b) for k, a in enumerate(dev) for b in dev[:k])
    out = {"what": __doc__.split("\n")[0], "word": receipts.WORD, "revision": "7f0115a4b758a71d6473b8d085751692da2fef98", "near_bits": NEAR,
           "distances_between_dev_receipts": {"smallest_five": d[:5], "percent_1": d[len(d) // 100], "median": d[len(d) // 2]},
           "near_duplicates": {"test_and_validation": pairs([i for i in dev if "-test-" in i], [i for i in dev if "-validation-" in i]), "dev_and_train": pairs(dev, train)},
           "passed_over": passed, "sample": [{"doc_id": i, "picture": seen[i]["picture"], "label": seen[i]["label"]} for i in chosen]}
    receipts.LOCKED.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(len(chosen), "chosen,", len(passed), "passed over;", {k: len(v) for k, v in out["near_duplicates"].items()}, out["distances_between_dev_receipts"])


if __name__ == "__main__":
    main()
