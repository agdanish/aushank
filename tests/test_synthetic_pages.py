"""The command that makes the invented pages must make the pages that were scored, today and in a year, whatever has become of the list."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_the_command_draws_the_committed_pages(tmp_path):
    f = ROOT / "data/synthetic/manifest.jsonl"
    if not f.exists():
        pytest.skip("the invented pages have not been made")
    sys.path.insert(0, str(ROOT / "scripts"))
    import make_synthetic
    make_synthetic._init(2026)
    want = {r["doc_id"]: r for r in map(json.loads, open(f, encoding="utf-8"))}
    for i, (split, k) in enumerate((("tune", 0), ("calibration", 5), ("test", 3))):
        got = make_synthetic.one((str(tmp_path), split, k, 2026 * 100000 + i * 10000 + k))
        assert json.loads(json.dumps(got, default=str)) == want[got["doc_id"]]
