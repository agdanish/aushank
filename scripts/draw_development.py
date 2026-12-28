#!/usr/bin/env python3
"""The 60 development pictures of V3 (40 MB) are not in the package: they are drawn again from their seeds, and each has to equal the fingerprint in v3data/challenge-development/manifest.jsonl.

  python scripts/draw_development.py          about 40 seconds. reproduce.py calls it by itself when a result needs the pictures
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "v3data/challenge-development"


def rows() -> list[dict]:
    return [json.loads(x) for x in (FOLDER / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]


def here() -> bool:
    return all((FOLDER / r["image"]).exists() for r in rows())


def draw() -> str:
    """Empty when all 60 pictures are there, else why not. Never leaves a picture that differs, nor a part of them."""
    if here():
        return ""
    sys.path[:0] = [str(ROOT / "scripts/v3"), str(ROOT / "v3"), str(ROOT / "src")]
    import make_challenge
    try:
        new = {r["doc_id"]: (r["pixels"], r["truth_mark"]) for r in make_challenge._pages("development")}
        bad = [r["doc_id"] for r in rows() if new.get(r["doc_id"]) != (r["pixels"], r["truth_mark"])]
        why = f"{len(bad)} of 60 pictures came out different here, such as {bad[0]}: other versions of Pillow, numpy or OpenCV draw other pixels" if bad else ""
    except BaseException:
        shutil.rmtree(FOLDER / "images", ignore_errors=True)
        raise
    if why:
        shutil.rmtree(FOLDER / "images", ignore_errors=True)
    return why


if __name__ == "__main__":
    print(draw() or "All 60 development pictures are here and equal their fingerprints.")
    sys.exit(not here())
