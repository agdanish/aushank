"""reproduce.py: says what it is, sees a changed value and a changed file, and scores without pictures."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import page_facts                                                                 # noqa: E402
import reproduce                                                                  # noqa: E402


def test_the_first_line_says_that_no_model_runs():
    p = subprocess.run([sys.executable, "reproduce.py", "--list"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout.splitlines()[0] == "This replays recorded replies of Patram 1.5. No model runs."


def test_a_changed_value_is_seen_and_named():
    a = {"what": "words", "x": {"slips": 1.0, "rows": [1, 2]}, "p": 0.25}
    assert reproduce.differ(a, json.loads(json.dumps(a)) | {"what": "other words"}) == (4, [])
    n, bad = reproduce.differ(a, {"x": {"slips": 1.0, "rows": [1, 3]}, "p": 0.25, "new": 1})
    assert [x.split(":")[0] for x in bad] == ["/new", "/x/rows/1"]


def test_a_file_that_is_not_the_frozen_one_stops_it(monkeypatch):
    assert reproduce.fingerprints()[1] == []
    lie = json.loads(json.dumps(reproduce.held() or {"files": {}}))
    real = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: real(self) + (b"\n# changed" if self == ROOT / "evaluate.py" else b""))
    assert any("evaluate.py differs" in x for x in reproduce.fingerprints()[1])
    lie["files"]["evaluate.py"] = {"original_sha256": "0" * 64, "original_sha256_plain_line_ends": "0" * 64, "copy_sha256": "0" * 64}      # a filter file that names it does not help: both fingerprints have to fit
    monkeypatch.setattr(reproduce, "held", lambda: lie)
    assert any("evaluate.py differs" in x for x in reproduce.fingerprints()[1])


def test_measurements_stand_in_for_a_picture_and_for_nothing_else():
    from aushank import page
    with page_facts.standing_in({"size": {"data/none/x.png": [300, 90]}}):
        img, _ = page.straighten(page.load(ROOT / "data/none/x.png"))
        assert img.size == (300, 90) and img.rotate(180).size == (300, 90) and img.rotate(90).size == (90, 300)
        with pytest.raises(page_facts.NoFacts):
            img.convert("RGB")
        with pytest.raises(page_facts.NoFacts):
            page.straighten(page.load(ROOT / "data/none/y.png"))
    assert page.load.__module__ == "aushank.page"


def test_a_sample_comes_out_again_and_results_stay_untouched():
    from scripts import draw_development
    if why := draw_development.draw():
        pytest.skip(why)
    f = ROOT / "results/v3/eligible_rehearsal.json"
    before = f.read_bytes()
    p = subprocess.run([sys.executable, "reproduce.py", "--quick", "--jobs", "1", "eligible_rehearsal"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0 and "all the same" in p.stdout and f.read_bytes() == before, p.stdout[-800:] + p.stderr[-800:]


def test_the_8_bit_comparison_finds_its_recordings_when_they_are_packed(tmp_path, monkeypatch):
    """The public copy keeps recordings as .jsonl.gz, and scripts/v3/quant_invented.py opens a .jsonl itself."""
    import gzip
    import quant_invented as q
    seen = {}
    for k in ("BF16", "INT8"):
        (tmp_path / f"{k}.jsonl.gz").write_bytes(gzip.compress(k.encode()))
        monkeypatch.setattr(q, k, tmp_path / f"{k}.jsonl")
    monkeypatch.setattr(q, "OUT", None)
    monkeypatch.setattr(q, "table", lambda: (seen.update(a=q.BF16.read_text(), b=q.INT8.read_text()), q.OUT.write_text("{}")))
    (tmp_path / "work").mkdir()
    assert reproduce.precision(tmp_path / "work", None) == {} and seen == {"a": "BF16", "b": "INT8"}
