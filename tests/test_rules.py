"""What may go to a model, and which result file is the report. Both from the second red team, 26 December 2026."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from aushank import data, rules                                                # noqa: E402


def git(repo, *a):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=x", "-c", "user.email=x@example.invalid", *a], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repository of its own, not frozen, with one empty picture for every split of every set."""
    git(tmp_path, "init", "-q")
    for name, splits in {"bills": ("dev", "holdout", "blind"), "synthetic": ("tune", "calibration", "test"), "lists": ("calibration", "test"), "phone": ("test",)}.items():
        (tmp_path / "data" / name / "images").mkdir(parents=True)
        for s in splits:
            Image.new("RGB", (40, 40), "white").save(tmp_path / f"data/{name}/images/{s}.png")
        data.write(name, [{"doc_id": s, "split": s, "image": f"images/{s}.png", "truth": {"lines": []}} for s in splits], tmp_path / "data")
    monkeypatch.setattr(data, "ROOT", tmp_path)
    monkeypatch.setattr(data, "DATA", tmp_path / "data")
    return tmp_path


def signed(repo):
    from aushank import privacy
    (repo / "state").mkdir(exist_ok=True)
    (repo / "state/masks_ok.txt").write_text(f"looked at a, b [rules {privacy.version()}]", encoding="utf-8")


def freeze(repo, tag=True):
    (repo / "LOCKS.json").write_text("{}", encoding="utf-8")
    git(repo, "add", "LOCKS.json")
    git(repo, "commit", "-qm", "freeze")
    if tag:
        git(repo, "tag", "freeze-v1")


TESTS = [("bills", "blind"), ("bills", None), ("bills", "dev+blind"), ("synthetic", "test"), ("synthetic", None), ("lists", "test"), ("phone", "test"), ("phone", None)]


@pytest.mark.parametrize("to", ["openai", "transformers", "a server", "ocr"])
def test_no_test_page_is_loaded_for_a_model_before_the_freeze(repo, to):
    signed(repo)
    for name, split in TESTS:
        with pytest.raises(SystemExit, match="test split"):
            data.load(name, split, to=to)
        assert data.load(name, split, to="nobody")                               # labels, and replies that are recorded already
    assert [d.doc_id for d in data.load("bills", "dev+holdout", to=to)] == ["dev", "holdout"] and data.load("synthetic", "calibration", to=to)
    with pytest.raises(SystemExit, match="test split"):                           # who says nothing gets the strict rule
        data.load("lists", "test")
    freeze(repo)
    assert all(data.load(n, s, to=to) for n, s in TESTS)


def test_the_pretend_reader_sees_invented_test_pages_only(repo):
    assert data.load("synthetic", "test", to="simulated")
    for name in ("bills", "lists", "phone"):                                      # the plain OCR beside it is real, so its score would be too
        with pytest.raises(SystemExit, match="test split"):
            data.load(name, None, to="simulated")


def test_a_copy_without_the_tag_counts_as_frozen_by_its_committed_locks(repo, tmp_path):
    (repo / "LOCKS.json").write_text("{}", encoding="utf-8")
    assert rules.frozen(repo) == ""                                               # tools/freeze.sh stopped between the file and the commit
    freeze(repo, tag=False)
    assert rules.frozen(repo) == "LOCKS.json"
    bare = tmp_path / "unpacked"                                                  # a copy without git's folder
    bare.mkdir()
    assert not rules.frozen(bare)


def test_real_bills_need_the_look_at_the_masks_on_every_way_to_a_model(repo):
    for to in ("openai", "transformers", "a server"):
        with pytest.raises(SystemExit, match="masks-ok"):
            data.load("bills", "dev", to=to)
    assert data.load("bills", "dev", to="ocr") and data.load("lists", "calibration", to="openai")      # OCR on this computer, and pages without private data
    signed(repo)
    assert data.load("bills", "dev", to="openai")


class Asked:
    """Any model: remembers what it was asked about."""
    identity = "real"

    def __init__(self):
        self.seen = set()

    def run(self, rs):
        from aushank.backends.witness import _geometry
        from aushank.schema import Completion
        self.seen |= {r.meta.get("doc_id") for r in rs}
        return [_geometry(r) if r.meta["view"] == "geom" else Completion('{"lines": []}') for r in rs]


@pytest.mark.parametrize("line, refused", [
    ("evaluate.py --live", "test split"), ("evaluate.py --live --sets synthetic", "test split"), ("evaluate.py --live --backend transformers --sets lists", "test split"),
    ("evaluate.py --live --sets bills --out x", "test split"), ("evaluate.py --live --backend simulated", "test split"), ("evaluate.py --live --fresh", "test split"), ("evaluate.py --live --sets phone --tune-only", ""),
    ("speed.py --set bills --split blind", "test split"), ("speed.py --set synthetic --split test", "test split"), ("speed.py --set phone", "no tuning pages"),
    ("speed.py --set bills --backend transformers", "")])
def test_the_programs_ask(repo, monkeypatch, line, refused):
    import evaluate
    import speed
    signed(repo)
    m, (name, *argv) = Asked(), line.split()
    for mod in (evaluate, speed):
        monkeypatch.setattr(mod, "ROOT", repo)
        monkeypatch.setattr(mod, "make", lambda kind: m)
        monkeypatch.setattr(mod, "WithWitness", lambda inner, workers=1: inner)
    (repo / "configs").mkdir()
    for n in ("reader", "policy"):
        (repo / f"configs/{n}.json").write_text((ROOT / f"configs/{n}.json").read_text(encoding="utf-8"), encoding="utf-8")
    from aushank.registry import Registry
    held = Registry.held(ROOT)
    monkeypatch.setattr(Registry, "held", classmethod(lambda cls, *a, **k: held))
    monkeypatch.setattr(sys, "argv", [name, *argv, *(["--pages", "4", "--single", "1", "--gpu-inr-per-hour", "1"] if name == "speed.py" else [])])
    go = (evaluate if name == "evaluate.py" else speed).main
    if refused:
        with pytest.raises(SystemExit, match=refused):
            go()
        assert not m.seen
    else:
        go()
        assert m.seen <= {"dev", "holdout"} and (m.seen or "phone" in line)


# Which file is the report ------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def small(tmp_path, monkeypatch, make_doc):
    """Three invented bills on calibration and three on test, in a repository of its own that is not frozen, read by a stand-in for a real model."""
    import evaluate
    from aushank.backends.simulated import SimulatedReader
    from aushank.registry import Registry
    from test_server import WithoutOcr
    git(tmp_path, "init", "-q")
    (tmp_path / "configs").mkdir()
    for n in ("reader", "policy"):
        (tmp_path / f"configs/{n}.json").write_text((ROOT / f"configs/{n}.json").read_text(encoding="utf-8"), encoding="utf-8")
    for name in ("synthetic", "lists"):
        rows = []
        (tmp_path / f"data/{name}/images").mkdir(parents=True)
        for split in ("calibration", "test"):
            for k in range(3):
                doc, _, d = make_doc(700 + k + 10 * (split == "test"), "ruled", "clean_scan", n=4)
                d.image.save(tmp_path / f"data/{name}/images/{split}-{k}.png")
                rows.append({"doc_id": f"{split}-{k}", "split": split, "image": f"images/{split}-{k}.png", "group": "ruled", "recipe": "clean_scan", "truth": {**doc.truth, "doc_id": f"{split}-{k}"}})
        data.write(name, rows, tmp_path / "data")
    held = Registry.held(ROOT)
    monkeypatch.setattr(Registry, "held", classmethod(lambda cls, *a, **k: held))
    monkeypatch.setattr(data, "ROOT", tmp_path)
    monkeypatch.setattr(data, "DATA", tmp_path / "data")
    monkeypatch.setattr(evaluate, "ROOT", tmp_path)
    monkeypatch.setattr(evaluate, "SHELF", tmp_path / "shelf")
    monkeypatch.setattr(evaluate, "WithWitness", lambda inner: WithoutOcr(inner))
    monkeypatch.chdir(tmp_path)

    def make(kind):
        m = SimulatedReader(char_error=0.0, drop_row=0.0)
        m.identity = "a real model, for this test" if kind != "simulated" else m.identity
        return m
    monkeypatch.setattr(evaluate, "make", make)

    def go(line):
        monkeypatch.setattr(sys, "argv", ["evaluate.py", *line.split()])
        return evaluate.main()
    return tmp_path, go


def files(root):
    return sorted(p.relative_to(root).as_posix() for p in (root / "results").rglob("*") if p.is_file())


def test_a_tuning_or_partial_run_never_becomes_the_report(small):
    root, go = small
    (root / "results").mkdir()
    tune = "--live --tune-only --sets synthetic"
    for line in (f"{tune} --out results", f"{tune} --out ./results/", f"{tune} --out results/../results", f"{tune} --out {root}/results", f"{tune} --on tune --out results",
                 "--live --backend simulated --sets synthetic --out results", "--tune-only --sets synthetic --out results"):
        with pytest.raises(SystemExit, match="results/ holds the report"):
            go(line)
    assert files(root) == []
    assert go(tune) == 0                                                          # without --out: everything goes to results/partial, the recording too
    assert files(root) == ["results/partial/recordings/synthetic-calibration.jsonl", "results/partial/report.md", "results/partial/risk_coverage.json", "results/partial/summary.json"]
    s = json.loads((root / "results/partial/summary.json").read_text(encoding="utf-8"))
    assert s["app_threshold"] is not None and "tuning pages" in rules.not_the_report(s)
    assert "Not the report" in (root / "results/partial/report.md").read_text(encoding="utf-8")
    assert go("--tune-only --sets synthetic") == 0                                # and can be scored again from there
    freeze(root)
    for line in ("--live --sets synthetic --out results", "--live --sets lists,synthetic --out results", "--live --limit 2 --out results", f"{tune} --out results"):
        with pytest.raises(SystemExit, match="results/ holds the report"):         # after the freeze a part is still a part
            go(line)
    assert not (root / "results/summary.json").exists() and not (root / "results/recordings").exists()


def test_the_test_run_after_the_freeze_is_the_report(small):
    root, go = small
    freeze(root)
    assert go("--live") == 0
    s = json.loads((root / "results/summary.json").read_text(encoding="utf-8"))
    assert s["run"] == {"what": rules.TEST_RUN, "frozen": "freeze-v1", "left_out": ["bills", "phone"]} and rules.not_the_report(s) == ""      # it says what was not there
    assert {x["split"] for x in s["sets"].values()} == {"test"}
    git(root, "tag", "-d", "freeze-v1")                                          # a stranger's copy has no tag
    assert go("") == 0 and json.loads((root / "results/summary.json").read_text(encoding="utf-8"))["sets"] == s["sets"]
    before = (root / "results/summary.json").read_bytes()
    assert go("--sets lists") == 0 and (root / "results/summary.json").read_bytes() == before         # a part, scored from the recordings of the report
    assert "leaves out" in rules.not_the_report(json.loads((root / "results/partial/summary.json").read_text(encoding="utf-8")))
    (root / "results/recordings/lists-test.jsonl").unlink()
    assert go("") == 0 and (root / "results/summary.json").read_bytes() == before                     # test pages that were never read: thresholds would come from the scored pages
    assert go("--live --sets bills,phone,lists,receipts --out results") == 0                         # gate G5: the invented bills left out as a whole
    s = json.loads((root / "results/summary.json").read_text(encoding="utf-8"))
    assert not rules.not_the_report(s) and s["run"]["left_out"] == ["bills", "phone", "synthetic"]


def test_every_result_block_of_the_public_text_fills_from_a_test_run(small, monkeypatch, make_doc):
    """From replies to README: a whole test run on made-up pages, with bills that have the public benchmark's labels too. The reader makes mistakes, and no page is real."""
    import evaluate
    from aushank.backends.simulated import SimulatedReader
    root, go = small
    sys.path.insert(0, str(ROOT / "tools"))
    import fill_results as fr
    (root / "data/bills/images").mkdir(parents=True)
    rows = []
    for split in ("dev", "holdout", "blind"):
        for k in range(4):
            doc, _, d = make_doc(800 + len(rows), "ruled", "clean_scan", n=5)
            d.image.save(root / f"data/bills/images/{split}-{k}.png")
            t = {"lines": doc.truth["lines"], "labels": "made up", "checked": ["batch", "expiry"], "published": [{"brand": x["product"], "qty": int(x["qty"]), "pack": 10, "amounts": [float(x["amount"])]} for x in doc.truth["lines"]]}
            rows.append({"doc_id": f"{split}-{k}", "split": split, "image": f"images/{split}-{k}.png", "group": f"s{k // 2}", "recipe": "real scan", "truth": t})
    data.write("bills", rows, root / "data")
    signed(root)

    def make(kind):
        m = SimulatedReader(char_error=0.08, drop_row=0.05)
        m.identity = "a real model, for this test"
        return m
    monkeypatch.setattr(evaluate, "make", make)
    freeze(root)
    assert go("--live") == 0
    s = json.loads((root / "results/summary.json").read_text(encoding="utf-8"))
    assert s["primary"]["sets"] == ["bills"] and s["primary"]["by_supplier"]["groups"] == 2 and s["second"]["split"] == "test" and set(s["second"]["methods"]["lean"]["against"]) == {"near_expiry"}
    assert s["primary"]["methods"]["lean"]["against"] == s["sets"]["bills"]["methods"]["lean"]["against"]
    monkeypatch.setattr(fr, "ROOT", root)
    b = fr.blocks()
    assert {"headline", "primary", "others", "second", "silent", "silent-line", "table-bills", "fields-bills", "limit", "labels", "parts", "wrong", "benchmark"} <= set(b)
    assert "one comparison we had fixed" in b["primary"] and "Resampled by supplier (2)" in b["primary"] and b["others"].count("after Holm's adjustment for 5 rules") == 5
    assert "on invented bills" in b["second"] and "generator only" in b["second"] and "Resampled by layout" in b["second"]
    assert "batch numbers silently wrong" in b["silent-line"] and "was not tested" in b["silent-line"]      # there is no OCR reading in this run, and the text says so
    text = (root / "results/report.md").read_text(encoding="utf-8")
    assert text.count("| Verdict |") == 1 and "Second analysis" in text and "The one test." in text


def test_only_the_report_says_that_it_is_the_report():
    good = {"simulated": False, "app_threshold": 1.7, "run": {"what": rules.TEST_RUN}, "sets": {"bills": {"split": "blind"}}}
    assert rules.not_the_report(good) == ""
    for bad in (None, {}, {**good, "simulated": True}, {k: v for k, v in good.items() if k != "run"}, {**good, "run": {"what": "not the report", "why_not": "x"}},
                {**good, "sets": {}}, {**good, "sets": {**good["sets"], "synthetic": {"split": "calibration"}}}):
        assert rules.not_the_report(bad)


@pytest.mark.parametrize("change, ok", [({}, True), ({"run": {"what": "not the report", "why_not": "it is a run on tuning pages"}}, False), ({"run": None}, False), ({"simulated": True}, False)])
def test_no_text_takes_its_numbers_from_another_file(tmp_path, monkeypatch, change, ok):
    sys.path.insert(0, str(ROOT / "tools"))
    import fill_results
    (tmp_path / "results").mkdir()
    (tmp_path / "results/summary.json").write_text(json.dumps({"simulated": False, "run": {"what": rules.TEST_RUN}, "sets": {}, "benchmarks": {"receipts": {}}, **change}), encoding="utf-8")
    monkeypatch.setattr(fill_results, "ROOT", tmp_path)
    if ok:
        fill_results.blocks()
    else:
        with pytest.raises(SystemExit, match="is not the report"):
            fill_results.blocks()


def test_fewer_invented_pages_are_picked_by_their_names_alone(tmp_path):
    """configs/pages.json: whoever draws again gets the same pages, whatever stands on them and in whatever order they come."""
    from aushank import data
    docs = data.load("synthetic", "test", to="nobody")
    a = data.picked("synthetic", "test", docs)
    b = data.picked("synthetic", "test", docs[::-1])
    assert len(a) == 100 and {d.doc_id for d in a} == {d.doc_id for d in b} and [d.doc_id for d in a] == sorted(d.doc_id for d in a)
    assert len(data.picked("synthetic", "calibration", data.load("synthetic", "calibration", to="nobody"))) == 60
    assert len({d.truth["group"] for d in a}) == 8
    bills = data.load("bills", "blind", to="nobody")
    assert (len(bills) == 68 or (ROOT / "results/public_filter.json").exists()) and data.picked("bills", "blind", bills) is bills
