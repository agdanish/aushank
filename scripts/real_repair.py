#!/usr/bin/env python3
"""Puts one mistake in data/public_readings right. Needs a clone of github.com/priyansh-narang2308/satyapan (Apache 2.0); no model call.

  python scripts/real_repair.py PATH_TO_CLONE        writes data/public_readings/satyapan_probabilities.jsonl.gz

For 81 pages (calib-*, certify-*) that team stored the lowest token probability of the WHOLE reply beside every field. In codes.jsonl.gz it stood as the
probability of each code of the page, so right codes looked doubtful, and one wrong code looked doubtful that was not: 5462526 read as 5482526 with 0.91.
The raw replies are published with every token. This script finds the reply of each page (same lowest probability, same codes) and takes the tokens of each code alone.
"""
from __future__ import annotations

import gzip
import json
import math
import re
import sys
import tarfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import real_readings as rr                                                        # noqa: E402


def clean(s: str) -> str:
    return re.sub("[^A-Z0-9]", "", s.upper())


def value(reply: dict, field: str) -> tuple | None:
    """(code, per character 1 minus the probability of its token, lowest log probability of its tokens)"""
    text, at = "".join(reply["tokens"]), [i for i, t in enumerate(reply["tokens"]) for _ in t]
    m = re.search(rf'"{field}"\s*:\s*"([^"]*)"', text)
    if not m:
        return None
    where, lp = range(*m.span(1)), reply["token_logprobs"]
    return "".join(clean(text[i]) for i in where), tuple(round(1 - math.exp(lp[at[i]]), 4) for i in where if clean(text[i])), round(min(lp[at[i]] for i in where), 4)


def main() -> None:
    pages, replies = defaultdict(dict), defaultdict(dict)
    for r in rr.load():
        if r["s"].endswith("satyapan") and r["q"] == "kv_schema" and "lp" in r and "p" not in r:
            pages[r["d"]][r["f"]] = r
    for name in ("raw_calib", "raw_certify"):
        with tarfile.open(Path(sys.argv[1]) / f"results/{name}.tar.gz") as tf:
            for m in tf:
                if m.isfile() and m.name.endswith(".json"):
                    d = json.loads(tf.extractfile(m).read())
                    if d.get("prompt_id") == "r1_schema_v1" and d.get("token_logprobs"):
                        replies[round(min(d["token_logprobs"]), 3)][d["text"]] = d
    out, lost = [], []
    for page, fields in sorted(pages.items()):
        low = next(iter(fields.values()))["lp"]
        fit = set()
        for d in (x for k in (-0.001, 0, 0.001) for x in replies.get(round(low + k, 3), {}).values()):
            got = {f: value(d, f) for f in fields}
            if abs(min(d["token_logprobs"]) - low) < 2e-4 and all(v and len(v[0]) == sum(o[1] if o[0] == "=" else o[0] in "si" for o in fields[f]["ops"]) and v[0] == (fields[f].get("g") or v[0]) for f, v in got.items()):
                fit.add(tuple((f, *v[1:]) for f, v in sorted(got.items())))
        if len(fit) == 1:
            out += [{"d": page, "f": f, "p": list(p), "lp": lp} for f, p, lp in fit.pop()]
        else:
            lost.append((page, len(fit)))
    with gzip.GzipFile(rr.FIXED, "wb", mtime=0) as f:
        f.write("".join(json.dumps(x) + "\n" for x in out).encode())
    print(f"{len(out)} codes on {len(pages) - len(lost)} of {len(pages)} pages; no single reply found for {lost}")


if __name__ == "__main__":
    main()
