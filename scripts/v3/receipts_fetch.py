#!/usr/bin/env python3
"""Download the parquet files of CORD v2 (CC BY 4.0) to v3data/receipts/raw, each checked against its published sha256.

  .venv/bin/python scripts/v3/receipts_fetch.py test validation          (476 MB)
  .venv/bin/python scripts/v3/receipts_fetch.py train                    (1.8 GB; the file is only stored here, never shown)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from aushank import net                                                             # noqa: E402

REV = "7f0115a4b758a71d6473b8d085751692da2fef98"
FILES = {"test": [("test-00000-of-00001-9c204eb3f4e11791.parquet", "51c65f1788faff392abe2a0b55b023eb23e9be551c509138eaa3a832514224e7")],
         "validation": [("validation-00000-of-00001-cc3c5779fe22e8ca.parquet", "0d0f6dac11fdcc549de2746aa9f53136a3bc22a2a1aff2b0b847f7622ad60c15")],
         "train": [("train-00000-of-00004-b4aaeceff1d90ecb.parquet", "da3994eee1bf9bd3c57f0d53a72c3a6812c8696c5ba26245987949ddf73483cc"),
                   ("train-00001-of-00004-7dbbe248962764c5.parquet", "cce4def16a0d6a6c75f80be712f7494c56c318a8829b712f5c62650155c9e58e"),
                   ("train-00002-of-00004-688fe1305a55e5cc.parquet", "591e2db8fe8b1d364b054f46e8c375b7f00e72578914ba46a573b6858162cab2"),
                   ("train-00003-of-00004-2d0cd200555ed7fd.parquet", "1ffd9de8d6fbcee7630fd4cdfedff05b9b7fabc0fae4fc17557c5fe7cf178748")]}
RAW = ROOT / "v3data/receipts/raw"


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for part in sys.argv[1:]:
        for name, sha in FILES[part]:
            f = RAW / name
            if f.exists():
                print("have", name)
                continue
            raw = net.get(f"https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/{REV}/data/{name}", sha, tries=10)
            half = f.with_suffix(".half")
            half.write_bytes(raw)
            half.rename(f)
            print("saved", name, len(raw), flush=True)


if __name__ == "__main__":
    main()
