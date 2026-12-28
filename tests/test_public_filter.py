"""What tools/public_filter.py lets out, on a small invented set. Three bills passed the check, four did not. Every name, number and product here is made up."""
import csv
import gzip
import hashlib
import io
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import public_filter as pf                                                        # noqa: E402

LINES = {"blind-901": ("FREE1111A", "OPENAMOL TABLETS 10S"), "blind-902": ("SHUT2222B", "HIDDENAMOL TABLETS 10S"), "bill-91": ("SHUT3333C", "SECRETOCILLIN CAPS 6S"), "hold-91": ("FREE4444D", "SHOWNICILLIN CAPS 6S"),
         "v2-901": ("FREE5555E", None), "v2-902": ("SHUT6666F", None), "v2-903": ("SHUT7777G", None)}
HELD = ("blind-902", "bill-91", "v2-902", "v2-903", "hold-99")                    # hold-99 never got a masked picture, v2-903 passed and was taken out later
SAID = {n: f"| 1 | {p or 'NAMELESS'} | {b} | 12/27 | 44.10 |" for n, (b, p) in LINES.items()}


def jsonl(rows) -> str:
    return "".join(json.dumps(r) + "\n" for r in rows)


@pytest.fixture(autouse=True)
def as_planned_until_27_december(monkeypatch):
    """These tests are about the filter for released bills. Since 28 December none is released; the last test is about that."""
    monkeypatch.setattr(pf, "RELEASE_REAL_BILLS", True)


@pytest.fixture
def work(tmp_path):
    root = tmp_path / "work"

    def put(name, text):
        f = root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(text if isinstance(text, bytes) else (text if isinstance(text, str) else json.dumps(text, indent=1)).encode())
    v1, v2 = [n for n in LINES if not n.startswith("v2")], [n for n in LINES if n.startswith("v2")]
    put("results/rigour/v1_gate.json", {"passed": 2, "pages": {n: {"pass": n not in HELD, "reasons": ["seen: handwriting"] if n in HELD else []} for n in v1}})
    put("results/rigour/v2_gate.json", {"passed": 2, "pages": {n: {"pass": n != "v2-902", "reasons": ["seen: a stamp"] if n == "v2-902" else []} for n in v2}})
    put("results/rigour/v2_withdrawn.json", {"what": "taken out", "bills": ["v2-903"]})
    put("data/bills/dropped.json", [{"bill_id": "hold-99", "why": "no headings"}])
    put("data/bills/manifest.jsonl", jsonl({"doc_id": n, "split": "blind", "truth": {"lines": [{"batch": LINES[n][0], "product": LINES[n][1]}]}} for n in v1))
    put("v2/bills/manifest.jsonl", jsonl({"doc_id": n, "truth": {"lines": []}} for n in v2))
    put("v2/labels/final.json", {"bills": {n: {"other": "", "lines": [[LINES[n][0], "12/27", "44.10", False]]} for n in v2}})
    put("v2/labels/typed/A.json", {"who": "A", "bills": [{"id": n, "lines": [[LINES[n][0], "12/27", "44.10", False]]} for n in v2]})
    b = io.StringIO()
    csv.writer(b).writerows([["bill_id", "line", "product", "batch"], *([n, 1, LINES[n][1], LINES[n][0]] for n in v1)])
    put("data/labels/checked/blind.csv", b.getvalue())
    put("results/recordings/bills-blind.jsonl", jsonl({"doc_id": n + t, "text": SAID[n]} for n in v1 for t in ("", "-turned180")))
    put("v2/recordings/bills-blind.jsonl", jsonl({"doc_id": n, "text": SAID[n]} for n in v2))
    put("data/ocr_readings/tuning.readings.json.gz", gzip.compress(json.dumps({n: {"doc_id": n, "lines": [LINES[n]]} for n in v1}).encode()))
    put("results/table.json", {"bills": 7, "missed": 3, "per_bill": {n: [1, 2] for n in LINES}, "misses": [{"doc": n, "batch": LINES[n][0]} for n in LINES], "worst": [["blind-902", 5], ["blind-901", 4]], "names": list(LINES), "one": {"page": "bill-91", "read": "x"},
                               "again": ["blind-902/p1", "blind-901/p1"], "note": "blind-902 prints SHUT2222B and blind-901 prints FREE1111A"})
    put("docs/AUDIT.md", "On blind-902 the paper says SHUT2222B (HIDDENAMOL TABLETS 10S), misread as SHUT22Z2 or SHU2222B, on blind-901 FREE1111A. See `internal/rigour/04.md` and [notes](../internal/a.md).\n")
    put("docs/PLAIN.md", "Nothing to take out here.\r\n")
    put("data/registry/failed.csv", "batch\nLISTED999\n")
    put("LOCKS.json", {n: hashlib.sha256((root / n).read_bytes()).hexdigest() for n in ("docs/PLAIN.md", "data/bills/manifest.jsonl", "data/registry/failed.csv")} | {"_made_at": "today"})
    return root


def names(root):
    return [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()]


def everything(copy: Path) -> str:
    return "\n".join(f"{p.relative_to(copy)}\n" + (gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()).decode() for p in sorted(copy.rglob("*")) if p.is_file())


def test_a_bill_that_is_held_back_appears_nowhere(work, tmp_path):
    copy = tmp_path / "copy"
    pf.export(work, names(work), copy)
    text = everything(copy)
    for n in HELD:
        assert n not in text
    for n in HELD[:4]:
        assert LINES[n][0] not in text and SAID[n] not in text and (LINES[n][1] or "NAMELESS PRODUCT") not in text
    assert pf.leaks(work, copy) == [] and "internal/" not in text and "SHUT22Z2" not in text and "SHU2222B" not in text


def test_the_released_bills_and_the_published_totals_stay(work, tmp_path):
    copy = tmp_path / "copy"
    said = pf.export(work, names(work), copy, results={"first": list(LINES), "clean": ["blind-901"]})
    text = everything(copy)
    for n in ("blind-901", "hold-91", "v2-901"):
        assert n in text and LINES[n][0] in text and SAID[n].replace('"', '\\"') in text
    t = json.loads((copy / "results/table.json").read_text())
    assert (t["bills"], t["missed"]) == (7, 3)                                     # a frozen number is never changed
    assert list(t["per_bill"]) == ["blind-901", "hold-91", "v2-901"] and t["worst"] == [["blind-901", 4]] and "one" not in t and t["again"] == ["blind-901/p1"]
    assert said["V1"]["held_back"] == 2 and said["V2"]["held_back"] == 2 and said["V2"]["held_back_by_reason"]["seen: a stamp"] == 1 and said["V1"]["could_not_be_masked"] == 1
    assert said["bills_held_back_of_result"] == {"first": 4}


def test_a_part_never_lies_where_the_whole_is_expected(work, tmp_path):
    """evaluate.py is frozen and would score what is left as if it were everything, and write it into results/."""
    copy = tmp_path / "copy"
    pf.export(work, names(work), copy)
    assert not list((copy / "results/recordings").glob("*.jsonl*")) and (copy / "results/recordings/released/bills-blind.jsonl.gz").exists()


def test_what_needs_no_filter_keeps_its_bytes_and_the_rest_both_fingerprints(work, tmp_path):
    copy = tmp_path / "copy"
    said = pf.export(work, names(work), copy)
    assert (copy / "docs/PLAIN.md").read_bytes() == (work / "docs/PLAIN.md").read_bytes() and "docs/PLAIN.md" not in said["files"]
    m = said["files"]["data/bills/manifest.jsonl"]
    assert m["original_sha256"] == json.loads((work / "LOCKS.json").read_text())["data/bills/manifest.jsonl"] and m["copy_sha256"] == hashlib.sha256((copy / "data/bills/manifest.jsonl").read_bytes()).hexdigest()
    assert m["changed"]["entries"] == 2


def test_a_leak_is_found(work, tmp_path):
    """Fault fed: the check has to see a name, a batch number and a packed reply that somebody put into the copy by hand."""
    copy = tmp_path / "copy"
    pf.export(work, names(work), copy)
    for name, raw in (("results/a.md", b"blind-902"), ("results/b.md", b"it says SHUT3333C"), ("results/c.jsonl.gz", gzip.compress(SAID["v2-902"].encode())), ("results/bill-91.txt", b"")):
        (copy / name).write_bytes(raw)
        assert {x.split(":")[0] for x in pf.leaks(work, copy)} == {name}, name
        (copy / name).unlink()


def test_a_name_that_no_gate_knows_is_held_back(work):
    assert not pf.Policy(work).free("blind-555") and pf.Policy(work).free("blind-901")


def test_a_program_that_names_a_bill_stops_the_export(work, tmp_path):
    (work / "scripts").mkdir()
    (work / "scripts/a.py").write_text("ROWS = {'blind-902': 3}\n")
    with pytest.raises(SystemExit):
        pf.export(work, names(work), tmp_path / "copy")


def test_as_shipped_no_real_bill_is_released(work, monkeypatch):
    monkeypatch.setattr(pf, "RELEASE_REAL_BILLS", False)
    p = pf.Policy(work)
    assert not p.passed and not any(p.free(n) for n in LINES) and set(LINES) <= set(p.why)
    assert p.names(" ".join(LINES)) == set(LINES)


def test_the_switch_is_off():
    assert "\nRELEASE_REAL_BILLS = False" in (ROOT / "tools/public_filter.py").read_text(encoding="utf-8")
