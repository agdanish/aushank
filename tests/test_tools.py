import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / ".claude/hooks/guard.py"


def guard(tool, folder, **ti):
    r = subprocess.run([sys.executable, str(GUARD)], input=json.dumps({"tool_name": tool, "tool_input": ti}), capture_output=True, text=True, encoding="utf-8", env={**os.environ, "CLAUDE_PROJECT_DIR": str(folder)})
    return r.returncode


@pytest.fixture
def repo(tmp_path):
    for c in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-q", "--allow-empty", "-m", "x"]):
        subprocess.run(["git", *c], cwd=tmp_path, check=True)
    return tmp_path


@pytest.mark.skipif(not GUARD.exists(), reason="internal guard is not part of the public copy")
def test_guard_before_and_after_the_freeze(repo):
    ok, no = 0, 2
    assert guard("Bash", repo, command="python evaluate.py") == ok
    assert guard("Bash", repo, command="python evaluate.py --live --tune-only --out results/gate") == ok
    assert guard("Bash", repo, command="python evaluate.py --live --backend simulated --sets synthetic") == ok
    assert guard("Bash", repo, command="python evaluate.py --live") == no
    assert guard("Edit", repo, file_path=str(repo / "src/aushank/match.py")) == ok
    assert guard("Edit", repo, file_path=str(repo / "data/labels/checked/blind.csv")) == no
    assert guard("Bash", repo, command="echo x > LOCKS.json") == no
    assert guard("Bash", repo, command="cat ~/.patram.env") == no
    assert guard("Bash", repo, command="git push --force origin main") == no
    assert guard("Bash", repo, command="gh repo create x --public") == no
    assert guard("Bash", repo, command="jl destroy 12") == no
    assert guard("Read", repo, file_path=str(repo / "data/bills/original.png")) == no
    assert guard("Read", repo, file_path=str(repo / "data/bills/images/bill-02.png")) == ok
    subprocess.run(["git", "tag", "freeze-v1"], cwd=repo, check=True)
    assert guard("Bash", repo, command="python evaluate.py --live") == ok
    assert guard("Edit", repo, file_path=str(repo / "src/aushank/match.py")) == no
    assert guard("Edit", repo, file_path=str(repo / "app/index.html")) == ok
    (repo / "results").mkdir()
    (repo / "results/blind.done").write_text("x", encoding="utf-8")
    assert guard("Bash", repo, command="python evaluate.py --live") == no
    assert guard("Bash", repo, command="python evaluate.py --live --fresh") == ok


def test_claims_check(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "tools"))
    import claims
    (tmp_path / "results").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "results/summary.json").write_text(json.dumps({"a": 3.47, "b": 0.915, "n": 1240}), encoding="utf-8")
    (tmp_path / "docs/sources.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(claims, "ROOT", tmp_path)
    k, _ = claims.known()
    assert {"3.47", "3.5", "91.5", "1240"} <= k and "4.2" not in k and "3" not in k


def test_claims_check_is_not_fooled_by_long_lists_or_edited_tables(tmp_path):
    """Curves and failures hold so many numbers that almost any invented one would be found among them."""
    for d in ("tools", "results", "docs"):
        (tmp_path / d).mkdir()
    for n in ("claims.py", "fill_results.py", "final_blocks.py", "eligible_blocks.py"):
        (tmp_path / "tools" / n).write_text((ROOT / "tools" / n).read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "src/aushank").mkdir(parents=True)
    for n in ("__init__.py", "rules.py"):
        (tmp_path / "src/aushank" / n).write_text((ROOT / "src/aushank" / n).read_text(encoding="utf-8"), encoding="utf-8")
    run = {"what": "the test run after the freeze"}
    bench = {"lines": 125, "readers": {"Aushank, all looks": {"right": 90, "low": 80.0, "high": 99.0, "kind": "ours"}, "Patram, one look": {"right": 85, "low": 70.0, "high": 95.0, "kind": "part"}},
             "leaderboard": {"GLM-5.2": 81}, "paired": {}}
    (tmp_path / "results/summary.json").write_text(json.dumps({"simulated": False, "run": run, "sets": {"other": {"split": "test", "curves": {"x": [[k / 10, k] for k in range(100)]}, "failures": [{"line": 77}]}}, "benchmarks": {"pharmacy_invoices": {"blind": bench}}}), encoding="utf-8")

    def check(text):
        (tmp_path / "README.md").write_text(text, encoding="utf-8")
        return subprocess.run([sys.executable, str(tmp_path / "tools/claims.py"), "README.md"], capture_output=True, text=True, encoding="utf-8")
    assert check("GLM-5.2 read 81 lines, we read 90 of 125.").returncode == 0                                            # 5.2 is part of a name
    for wrong in ("It missed 4.7 of them.", "It missed 77.", "Of 63 lines."):
        assert check(wrong).returncode == 1, wrong
    (tmp_path / "results/summary.json").write_text(json.dumps({"simulated": False, "run": run, "sets": {}, "benchmarks": {"pharmacy_invoices": {"blind": bench}}}), encoding="utf-8")
    subprocess.run([sys.executable, str(tmp_path / "tools/fill_results.py")], check=True, capture_output=True)
    (tmp_path / "README.md").write_text("<!-- fill:benchmark-line -->\nx\n<!-- /fill -->\n", encoding="utf-8")
    subprocess.run([sys.executable, str(tmp_path / "tools/fill_results.py")], check=True, capture_output=True)
    good = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert check(good).returncode == 0, check(good).stderr
    r = check(good.replace("read 85 lines", "read 90 lines"))
    assert r.returncode == 1 and "changed by hand" in r.stderr


@pytest.mark.skipif(not GUARD.exists(), reason="internal check is not part of the public copy")
def test_parts_and_causes_are_told_as_they_are():
    sys.path.insert(0, str(ROOT / "tools"))
    import fill_results as fr
    m = {k: {"missed_per_100": v, "eye_checks_per_100": 2.5} for k, v in {"doubt_page": 6.0, "patram_only": 4.0, "aushank": 4.0, "edits_all": 5.0, "no_probabilities": 4.5}.items()}
    said = fr.parts({"methods": m})
    assert "enlarged strips and spelling 6.0 (2.5), then 4.0 (2.5)" in said and "On these bills the OCR witness did not lower the misses" in said
    miss = [{"why": "misread", "batch": "AB81", "read": {"f": "ABB1", "s0": "AB81", "o": None}}, {"why": "line skipped", "batch": "X1", "read": {}}, {"why": "misread", "batch": "C9", "read": {"f": None}}]
    said = fr.wrong({"lines": 52, "methods": {fr.APP: {"lines": 50}}, "failures": miss})
    assert "Of 50 batches" in said and "3 slipped through: 2 misread, for example `AB81` read as `ABB1`; 1 on a skipped line without a warning" in said
    assert "no mock recall was missed" in fr.wrong({"lines": 50, "failures": []})
    assert not set(fr.NOT_DONE) & {"headline", "primary", "table-bills", "limit"}                                         # the main result is never excused


@pytest.mark.skipif(not (ROOT / "tools/publish.py").exists(), reason="not part of the public copy")
def test_the_copy_of_the_notebook_has_the_address_and_says_that_nobody_ran_it(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "tools"))
    import publish
    source = (ROOT / "serve/colab.ipynb").read_text(encoding="utf-8")
    out = publish.notebook(source, "https://github.com/someone/some-copy")
    cells = ["".join(c["source"]) for c in json.loads(out)["cells"]]
    assert "PENDING" not in out and 'REPOSITORY = "https://github.com/someone/some-copy"' in "".join(cells)
    assert "PENDING-REPOSITORY-ADDRESS" in publish.notebook(source, "") or "PENDING" not in source                       # an unknown address is not invented
    monkeypatch.setattr(publish, "ROOT", tmp_path)
    assert publish.address() == ""


def test_the_write_up_becomes_a_page():
    sys.path.insert(0, str(ROOT / "tools"))
    import writeup_pdf
    h = writeup_pdf.page("# T\n\n**Why.** Text with `co_de` and [a](https://x.example/a_b).\n\n<!-- fill:x -->\n| A | B |\n|---|---|\n| 1 | **2** |\n<!-- /fill -->\n\n**Cost.**\n\n_Not measured._\n")
    assert "<h1>T</h1>" in h and "<code>co_de</code>" in h and 'href="https://x.example/a_b"' in h and "<td>1</td><td><b>2</b></td>" in h and "<b>Cost.</b> <i>Not measured.</i>" in h and "---" not in h


@pytest.mark.skipif(not (ROOT / ".claude/hooks").exists(), reason="not part of the public copy")
def test_turn_end_check_objects_to_invented_numbers_but_not_to_gaps_or_twice(tmp_path, bash):
    for d in ("tools", "results", "docs"):
        (tmp_path / d).mkdir()
    for n in ("claims.py", "py.sh"):
        (tmp_path / "tools" / n).write_bytes((ROOT / "tools" / n).read_bytes())
    (tmp_path / "results/summary.json").write_text(json.dumps({"missed": 3.5}), encoding="utf-8")

    def end(text, again=False):
        (tmp_path / "README.md").write_text(text, encoding="utf-8")
        return subprocess.run([bash, str(GUARD.parent / "stop_check.sh")], input=json.dumps({"stop_hook_active": again}), text=True, encoding="utf-8", capture_output=True,
                              env={**os.environ, "CLAUDE_PROJECT_DIR": str(tmp_path)}).returncode
    assert end("It missed 3.5 of them. PENDING: cost.") == 0
    assert end("It missed 1.2 of them.") == 2
    assert end("It missed 1.2 of them.", again=True) == 0


def test_list_rows_join_broken_codes_and_refuse_gaps():
    import make_lists

    class P:
        def __init__(self, rows):
            self.rows = rows

        def extract_tables(self):
            return [self.rows]
    rows = make_lists.page_rows(P([["S.No", "Product", "Batch No.", "Mfg", "Expiry", "Maker"], ["37.", "Dextro\nSyrup", "DEMT-\n242366B", "Nov-24", "Oct-26", "M/s X"], ["38", "Y", "TEG24004", "Dec-24", "Nov-26", "M/s Z"]]))
    assert [r["batch"] for r in rows] == ["DEMT-242366B", "TEG24004"] and rows[0]["expiry"] == "2026-10" and rows[0]["sno"] == "37"


def make_app(monkeypatch, tmp_path, truths, **kw):
    """The app with a stand-in reader that knows what is printed on each page it is sent, in this order."""
    spec = importlib.util.spec_from_file_location("server", ROOT / "app/server.py")
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    monkeypatch.setattr(srv, "STORE", tmp_path)
    from aushank.backends import WithWitness
    from aushank.backends.simulated import SimulatedReader
    from aushank.reader import Config, Reader
    app, seen = srv.App("simulated", recorded=False, system="v1"), {}
    app.lists = [ROOT / "data/registry/nsq_sample.csv"]                     # the real lists may be in place by now, and they change every month

    class Knows(SimulatedReader):
        def run(self, rs):
            for r in rs:
                r.meta["truth"] = truths[seen.setdefault(r.meta["doc_id"], len(seen))]
            return super().run(rs)

        def _rng(self, *parts):                                             # the app gives every picture a random name: without this, one run in a hundred would misread an expiry
            return super()._rng(*(seen.get(x, x) for x in parts))
    app.live = Reader(WithWitness(Knows(**{"char_error": 0.0, "drop_row": 0.0, **kw})), Config(use_witness=False))
    app.load_list()
    return srv, app


def png(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def test_app_answers(make_doc, reg, tmp_path, monkeypatch):
    doc, b, d = make_doc(71, "ruled", "clean_scan", n=4, plant=[reg.rows[60]])
    _, app = make_app(monkeypatch, tmp_path, [doc.truth])
    r = app.read(png(d.image))["pages"][0]
    hit = r["lines"][b.meta["planted"][0]]
    assert r["status"] == "stop" and hit["status"] == "stop" and hit["picture"].startswith("data:image/jpeg") and "June 2025" in r["coverage"]
    again = app.recheck()
    assert again["hits"] and app.status()["stored"] == 1 and not again["maybe_missing"]
    assert app.lookup(reg.rows[60].batch, reg.rows[60].expiry)["status"] == "stop" and app.lookup("ZZ99871", "")["status"] == "no_match"
    assert app.lookup("not readable", "")["status"] == "cannot_check"
    said = app.lookup(" ZZ99871 ", "soon")                                                                             # the answer names what it checked
    assert (said["batch"], said["expiry"], said["expiry_unclear"]) == ("ZZ99871", None, "soon") and app.lookup("ZZ99871", "04/27")["expiry"] == "2027-04"


@pytest.mark.parametrize("system", ["simple", "v1"])
def test_every_sample_bill_answers_from_its_recording(monkeypatch, tmp_path, system):
    """The demo is the first thing a judge opens. If this fails, a prompt or a setting has changed since the samples were recorded:
    run python scripts/make_samples.py (with the Patram server), or --backend simulated while there is no server."""
    spec = importlib.util.spec_from_file_location("server", ROOT / "app/server.py")
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    monkeypatch.setattr(srv, "STORE", tmp_path)
    app = srv.App("openai", recorded=True, system=system)
    for s in app.samples:                                                                       # the picture shown is the picture that was read
        assert hashlib.sha256((ROOT / "app/samples" / s["image"]).read_bytes()).hexdigest() == s["sha256"], s["id"]
    got = {s["id"]: app.read(b"", s["id"])["pages"][0] for s in app.samples}
    assert len(got) == 7 and all(p["lines"] for p in got.values()) and len({p["status"] for p in got.values()}) >= 2
    assert all(p["replayed"] and p.get("sheet", "").startswith("data:image/jpeg") == (system == "simple" or any(x["band"] for x in p["lines"])) for p in got.values())


def test_app_reads_every_page_of_a_pdf_and_explains_what_it_cannot_open(make_doc, reg, tmp_path, monkeypatch):
    from aushank import page
    a, b = make_doc(72, "ruled", "clean_scan", n=4), make_doc(73, "open", "clean_scan", n=5, plant=[reg.rows[61]])
    _, app = make_app(monkeypatch, tmp_path, [a[0].truth, b[0].truth])
    buf = io.BytesIO()
    a[2].image.convert("RGB").save(buf, "PDF", save_all=True, append_images=[b[2].image.convert("RGB")], resolution=200)
    r = app.read(buf.getvalue())
    assert r["of"] == 2 and [len(x["lines"]) for x in r["pages"]] == [4, 5] and r["pages"][1]["status"] == "stop"
    for junk in (b"%PDF-1.4 broken", b"PK\x03\x04 a zip file", b"", b"\x00\x00\x00\x18ftypheic" + b"0" * 64):
        with pytest.raises(page.NotAPage) as e:
            app.read(junk)
        assert "send" in str(e.value) and "BytesIO" not in str(e.value)


def test_app_says_when_a_photo_is_blurred_and_changes_no_answer(make_doc, reg, tmp_path, monkeypatch):
    from PIL import Image, ImageFilter
    doc, _, d = make_doc(75, "ruled", "clean_scan", n=4, plant=[reg.rows[60]])
    srv, app = make_app(monkeypatch, tmp_path, [doc.truth] * 3)
    soft = d.image.convert("RGB").filter(ImageFilter.GaussianBlur(3.2 * d.image.width / 1600))
    clear, blurred, gone = (app.read(png(x))["pages"][0] for x in (d.image, soft, d.image.convert("RGB").filter(ImageFilter.GaussianBlur(30)).point(lambda v: 160 + v // 8)))
    assert srv.BLURRED not in clear["warnings"] and blurred["warnings"][0] == srv.BLURRED
    assert gone["lines"] and gone["warnings"][0] == srv.BLURRED                                                        # lines read where no print is to be seen
    assert clear["status"] == blurred["status"] == "stop"
    assert srv.sharpness(Image.new("RGB", (900, 1200), "white")) is None


def test_app_never_answers_from_half_a_reading(make_doc, tmp_path, monkeypatch):
    """A server that is down, a page that gave nothing, and a page that may lack a line: none of them may look checked."""
    from aushank.schema import Completion
    doc, _, d = make_doc(74, "ruled", "clean_scan", n=6)
    _, app = make_app(monkeypatch, tmp_path, [doc.truth] * 4)
    inner = app.live.backend.inner
    whole = inner.run
    for view in ("f", "totals", "s0"):
        inner.run = lambda rs, v=view: [Completion("", error="RemoteDisconnected: gone") if r.meta["view"] == v else c for r, c in zip(rs, whole(rs))]
        if view == "s0":                                                     # strips are asked for only when the page look proves nothing
            inner.run = lambda rs: [Completion("", error="IncompleteRead") if r.meta["view"][0] == "s" else Completion("{}") if r.meta["view"] == "totals" else c for r, c in zip(rs, whole(rs))]
        with pytest.raises(RuntimeError, match="nothing was checked"):
            app.read(png(d.image))
    inner.run = lambda rs: [Completion("I cannot read this image.") for _ in rs]
    r = app.read(png(d.image))["pages"][0]
    assert r["status"] == "cannot_check" and not r["stored"] and app.recheck()["bills"] == 0
    inner.run = lambda rs: [Completion("{}") if r.meta["view"] == "totals" else c for r, c in zip(rs, whole(rs))]           # no totals, so nothing proves the count
    r = app.read(png(d.image))["pages"][0]
    assert r["status"] == "check" and "may be missing" in r["headline"].lower() and len(app.recheck()["maybe_missing"]) == 1


def test_a_new_list_finds_a_batch_on_a_bill_that_was_read_before(make_doc, reg, tmp_path, monkeypatch):
    doc, b, d = make_doc(75, "ruled", "clean_scan", n=5, plant=[reg.rows[60]])
    (tmp_path / "store").mkdir()
    srv, app = make_app(monkeypatch, tmp_path / "store", [doc.truth])
    old, new = tmp_path / "old.csv", ROOT / "data/registry/nsq_sample.csv"
    rows = new.read_text(encoding="utf-8").splitlines(keepends=True)
    old.write_text("".join(r for r in rows if reg.rows[60].batch not in r), encoding="utf-8")
    app.lists = [old]
    app.load_list()
    r = app.read(png(d.image))["pages"][0]
    assert r["status"] == "no_match" and not r["unread_numbers"] and not app.recheck()["hits"]
    app.lists = [new]
    hits = app.recheck()["hits"]
    assert [(h["new"], h["status"], h["index"]) for h in hits] == [(True, "stop", b.meta["planted"][0])] and hits[0]["bill"].startswith("Photo of ")


def test_an_unreachable_model_is_named_and_pages_already_read_are_kept(make_doc, tmp_path, monkeypatch):
    from aushank.backends import OpenAIBackend
    from aushank.schema import Completion
    a, b = make_doc(76, "ruled", "clean_scan", n=4), make_doc(77, "ruled", "clean_scan", n=4)
    srv, app = make_app(monkeypatch, tmp_path, [a[0].truth, b[0].truth])
    buf = io.BytesIO()
    a[2].image.convert("RGB").save(buf, "PDF", save_all=True, append_images=[b[2].image.convert("RGB")], resolution=200)
    inner = app.live.backend.inner
    whole = inner.run
    inner.run = lambda rs: [Completion("", error="HTTP 401: wrong key") if r.meta["doc_id"].endswith("-p2") else c for r, c in zip(rs, whole(rs))]
    one, two = app.read(buf.getvalue())["pages"]
    assert len(one["lines"]) == 4 and "nothing was checked" in two["error"] and "key" in two["error"] and two["status"] == "cannot_check" and app.status()["stored"] == 1
    app.probe = OpenAIBackend("http://127.0.0.1:9/v1", retries=1, timeout=2)
    with pytest.raises(srv.NoModel, match="No Patram server answers"):
        app.read(buf.getvalue())
    assert app.status()["model"]["state"] == "down"


def test_gaps_in_the_numbering_are_named():
    spec = importlib.util.spec_from_file_location("server", ROOT / "app/server.py")
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    assert srv.gaps(["1.", "2", None, "4", "6"]) == [3, 5] and srv.gaps(["1", "2", "2", "4"]) == [] and srv.gaps([]) == [] and srv.gaps(["1", "90"]) == []


def test_app_refuses_a_huge_file_in_words(make_doc, tmp_path, monkeypatch):
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer
    srv, app = make_app(monkeypatch, tmp_path, [])
    s = ThreadingHTTPServer(("127.0.0.1", 0), srv.handler(app))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"http://127.0.0.1:{s.server_port}/api/check", data=b"x" * (srv.LIMIT + 10**6), timeout=30)
        assert e.value.code == 413 and "larger than 25 MB" in json.loads(e.value.read())["error"]
    finally:
        s.shutdown()


def test_two_label_drafts_are_paired_by_what_is_printed():
    """OCR missed row 3. Paired by row number, every later row would show the wrong neighbour and row 3 would never be asked about."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import label_page
    names = ["DOLO 650", "AZEE 500", "PAN 40", "TELMA 40", "CALPOL 500", "OMEZ 20"]
    rows = [{"bill_id": "x", "line": str(k + 1), "sno": "", "product": n, "batch": f"AB{k}7{k}12", "expiry": "12/27", "qty": "10", "amount": f"{100 + 7 * k}.50", "source": "ocr"} for k, n in enumerate(names)]
    ocr = [dict(r, line=str(k + 1)) for k, r in enumerate(rows[:2] + rows[3:])]
    ocr.append({"bill_id": "x", "line": "6", "product": "PAN 40", "batch": "", "expiry": "", "qty": "", "amount": "", "source": "named by the public labels, not found by OCR"})
    ocr[3] = dict(ocr[3], batch="AB41412")                                                                              # and it misread one batch number
    for first in (ocr, ocr[:5]):                                                                                        # with and without the hint from the public labels
        got = label_page.merged(first, rows)
        assert sorted(r["product"] for r, _ in got) == sorted(names)
        by = {r["product"]: item for r, item in got}
        assert by["PAN 40"]["batch"] == rows[2]["batch"] and "second reader" in by["PAN 40"]["note"]
        assert by["CALPOL 500"]["batch"] == "" and "disagree" in by["CALPOL 500"]["note"] and by["CALPOL 500"]["expiry"] == "12/27"
        assert all(by[n]["batch"] and not by[n]["note"] for n in ("DOLO 650", "AZEE 500", "TELMA 40", "OMEZ 20"))
        assert len({r["line"] for r, _ in got}) == 6
    assert [r["product"] for r, _ in label_page.merged(ocr[:5], rows)] == names                                         # shown in the order of the page
    assert len(label_page.merged(ocr, [])) == 6


def test_a_label_that_was_added_last_costs_nobody_a_line():
    """Labels can be out of order, because a row that OCR missed is added at the end. A reader that found the row must still get it."""
    from aushank import mock
    from aushank.schema import Cell, ReadLine
    row = lambda k: ReadLine({"product": Cell(f"MED{k}X"), "batch": Cell(f"Q{k}{k}7{k}A"), "amount": Cell(f"{90 + k}.00")})                    # noqa: E731
    printed, shown = [row(k) for k in (1, 2, 4, 5, 6, 3)], [row(k) for k in (1, 2, 3, 4, 5, 6)]
    assert mock.pairs(printed, shown) == {0: 0, 1: 1, 2: 3, 3: 4, 4: 5, 5: 2}
    twice = [row(1), row(2), row(2)]
    assert mock.pairs(twice, twice) == {0: 0, 1: 1, 2: 2}                                                               # equal rows keep their order


def test_freeze_says_why_it_stops(tmp_path, bash):
    """Without checked blind labels it must say so and stop, not die in silence, and the way round must work. It locks the manifest, so the labels have to be in it."""
    import shutil
    (tmp_path / "data/bills").mkdir(parents=True)
    (tmp_path / "data/labels/draft2").mkdir(parents=True)
    for d in ("tools", "scripts", "docs"):
        (tmp_path / d).mkdir()
    for d in ("src", "configs"):
        shutil.copytree(ROOT / d, tmp_path / d, ignore=shutil.ignore_patterns("__pycache__"))
    for n in ("tools/locks.py", "tools/freeze.sh", "tools/py.sh", "scripts/label_page.py"):
        shutil.copy(ROOT / n, tmp_path / n)
    (tmp_path / ".gitignore").write_text("__pycache__/\n.pytest_cache/\nstate/\n", encoding="utf-8")
    (tmp_path / "docs/TEST_PLAN.md").write_text("plan", encoding="utf-8")
    (tmp_path / "evaluate.py").write_text("", encoding="utf-8")
    m, row = tmp_path / "data/bills/manifest.jsonl", {"doc_id": "blind-001", "split": "blind", "image": "images/x.png", "truth": {"lines": [], "published": []}}
    m.write_text(json.dumps(row) + "\n", encoding="utf-8")
    before = m.read_bytes()
    (tmp_path / "test_nothing.py").write_text("def test_x(): pass", encoding="utf-8")
    for c in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@example.org"], ["add", "-A"], ["commit", "-qm", "x"]):
        subprocess.run(["git", *c], cwd=tmp_path, check=True)
    env = {**{k: v for k, v in os.environ.items() if k not in ("ALLOW_UNCHECKED", "DRY")}, "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"}
    r = subprocess.run([bash, "tools/freeze.sh"], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode == 1 and "not checked by a person" in r.stdout and "ALLOW_UNCHECKED=1" in r.stdout and not (tmp_path / "LOCKS.json").exists()
    env["ALLOW_UNCHECKED"] = "1"
    (tmp_path / "data/labels/draft2/blind.csv").write_text("bill_id,line\n", encoding="utf-8")                          # a draft without rows: nothing would be tested
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "draft"], cwd=tmp_path, check=True)
    r = subprocess.run([bash, "tools/freeze.sh"], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode == 1 and "nothing to test" in r.stdout + r.stderr and m.read_bytes() == before and not (tmp_path / "LOCKS.json").exists()
    (tmp_path / "data/labels/draft2/blind.csv").write_text("bill_id,line,sno,product,batch,expiry,qty,amount,legible\nblind-001,1,1,Testamol 500,QX7731A,12/27,,,yes\n", encoding="utf-8")
    subprocess.run(["git", "commit", "-qam", "draft"], cwd=tmp_path, check=True)
    r = subprocess.run([bash, "tools/freeze.sh"], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", env={**env, "DRY": "1"})
    assert r.returncode == 0 and "DRY RUN" in r.stdout and m.read_bytes() == before and not (tmp_path / "LOCKS.json").exists(), r.stdout + r.stderr
    r = subprocess.run([bash, "tools/freeze.sh"], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode == 0 and "Frozen at" in r.stdout and (tmp_path / "LOCKS.json").exists(), r.stdout + r.stderr
    truth = json.loads(m.read_text(encoding="utf-8"))["truth"]
    assert truth["lines"][0]["batch"] == "QX7731A" and "NOT checked" in truth["labels"]
    assert subprocess.run(["git", "status", "--porcelain"], cwd=tmp_path, capture_output=True, text=True).stdout == ""
    r = subprocess.run([bash, "tools/freeze.sh"], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode == 1 and "frozen already" in r.stdout and (tmp_path / "LOCKS.json").exists()


def test_label_check_plants_mistakes_and_never_turns_one_into_a_label():
    """Rows on which two drafts agree come in groups. A planted mistake tests the person; whether it is noticed or not, the real row is asked about too."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import label_page
    todo = [{"n": i, "bill_id": "x", "line": str(i), "product": "P", "batch": f"AB{i:04d}8", "expiry": "12/27", "note": "", "agreed": True} for i in range(48)]
    todo += [{"n": 48, "bill_id": "x", "line": "48", "product": "P", "batch": "", "expiry": "", "note": "Drafts disagree", "agreed": False}]
    real, q, saved, seen, reload_ = {t["n"]: t["batch"] for t in todo}, label_page.Queue(todo, seed=3), [], [], True
    while (x := q.next())["kind"] != "end":
        if x["kind"] == "group":
            assert all(set(r) == {"n", "batch", "expiry", "product"} for r in x["rows"])                                 # the page gets no hint
            if reload_:                                                                                                  # a screen that was loaded again is asked once more at the end
                reload_ = False
                continue
            wrong = [k for k, r in enumerate(x["rows"]) if r["batch"] != real[r["n"]] and r["n"] % 2 or r["n"] == 7]     # misses every second planted one, and doubts row 7
            keep, planted = q.answer({"id": x["id"], "wrong": wrong, "seconds": 10})
        else:
            keep, planted = q.answer({"id": x["id"], "batch": "TYPED1", "expiry": "01/28", "legible": "yes", "seconds": 5})
        saved += keep
        seen += planted
    got = {r["n"]: a["batch"] for r, a in saved}
    assert len(seen) == 4 and sorted(got) == list(range(49)) and got[7] == got[48] == "TYPED1"
    assert all(got[n] == real[n] for n in got if n not in (7, 48))


def test_answers_from_the_phone_page_become_labels_and_planted_mistakes_do_not(tmp_path, monkeypatch, capsys):
    """The page does not know which rows were planted. --answers draws the same screens again, so it does."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import csv
    import label_page
    todo = [{"n": i, "bill_id": "x", "line": str(i), "product": "P", "batch": f"AB{i:04d}8", "expiry": "12/27", "note": "", "agreed": i < 24} for i in range(26)]
    draft = [{"bill_id": "x", "line": str(i), "sno": "", "product": "P", "batch": "", "expiry": "", "qty": "", "amount": ""} for i in range(26)]
    monkeypatch.setattr(label_page, "work", lambda split, done: (draft, [dict(t) for t in todo], "m1"))
    groups = label_page.Queue([dict(t) for t in todo]).groups
    real, got = {t["n"]: t["batch"] for t in todo}, {"split": "dev", "mark": "m1", "groups": {}, "ones": {"o0": ["TYPED1", "01/28", "yes", 5]}}
    planted = [(g, k) for g, rows in enumerate(groups) for k, r in enumerate(rows) if r["batch"] != real[r["n"]]]
    assert len(planted) == 2 and all(set(r) >= {"n", "batch"} for r in groups[0])
    for g, rows in enumerate(groups):
        got["groups"][str(g)] = [[planted[0][1]] if g == planted[0][0] else [], 10]                                     # notices the first planted one only
    out = tmp_path / "checked/dev.csv"
    label_page.take("dev", "Here they are: " + json.dumps(got), out)
    rows = {int(r["line"]): r for r in csv.DictReader(open(out, encoding="utf-8"))}
    assert sorted(rows) == list(range(25)) and rows[24]["batch"] == "TYPED1" and all(rows[i]["batch"] == real[i] for i in range(24))
    assert "25 rows saved, 0 kept from an earlier round, 1 still open, 1 of 2 planted mistakes noticed" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        label_page.take("dev", json.dumps({**got, "mark": "other"}), out)


def test_rows_let_through_together_with_the_planted_mistakes_do_not_count_as_checked(tmp_path, monkeypatch, capsys):
    """26 December: 0 of 11 noticed. What was typed row by row stays, the rest is asked again with other mistakes, and the first round stays on record."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import csv
    import label_page
    todo = [{"n": i, "bill_id": "x", "line": str(i), "product": "P", "batch": f"AB{i:04d}8", "expiry": "12/27", "note": "", "agreed": i < 24} for i in range(26)]
    draft = [{"bill_id": "x", "line": str(i), "sno": "", "product": "P", "batch": "", "expiry": "", "qty": "", "amount": ""} for i in range(26)]
    monkeypatch.setattr(label_page, "work", lambda split, done: (draft, [dict(t) for t in todo], "m1"))
    monkeypatch.setattr(label_page.data, "DATA", tmp_path)
    out = tmp_path / "labels/checked/dev.csv"
    first = {"split": "dev", "mark": "m1", "groups": {str(g): [[], 1] for g in range(6)}, "ones": {"o0": ["TYPED1", "01/28", "yes", 5], "o1": ["TYPED2", "01/28", "yes", 5]}}
    label_page.take("dev", json.dumps(first), out)
    read = lambda: {int(r["line"]): r["batch"] for r in csv.DictReader(open(out, encoding="utf-8"))}                      # noqa: E731
    assert read() == {24: "TYPED1", 25: "TYPED2"} and "do NOT count as checked" in capsys.readouterr().out and label_page.noticed("dev") == [False, False]
    q = label_page.rounds([dict(t) for t in todo], 2, "x:25")
    assert all(len(g) == 1 for g in q.groups) and [r["n"] for r in q.ones] == [25]
    second = {"split": "dev", "mark": "m1", "round": 2, "which": "x:25", "groups": {str(i): [[0] if g[0].get("planted") else [], 5] for i, g in enumerate(q.groups)}, "ones": {"o0": ["AGAIN", "01/28", "yes", 5]}}
    label_page.take("dev", json.dumps(second), out)
    got = read()
    assert len(got) == 26 and got[24] == "TYPED1" and got[25] == "AGAIN" and got[3] == todo[3]["batch"]
    assert label_page.noticed("dev") == [True, True] and "0 of 2 were noticed" in label_page.thrown_away("dev")
    assert label_page.contradicts(draft[3], {"batch": "TYPED1", "expiry": "02/28"}, [{"bill_id": "x", "line": "24", "batch": "TYPED1", "expiry": "01/28"}])
    assert not label_page.contradicts(draft[3], {"batch": "TYPED1", "expiry": "01/28"}, [{"bill_id": "x", "line": "24", "batch": "TYPED1", "expiry": "01/28"}])


def test_no_decision_without_labelled_bills(tmp_path, monkeypatch, capsys):
    if not (ROOT / "scripts/gate.py").exists():
        pytest.skip("the decision script is not part of the public copy")
    sys.path.insert(0, str(ROOT / "scripts"))
    import gate
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    (tmp_path / "results/gate").mkdir(parents=True)
    (tmp_path / "results/gate/summary.json").write_text('{"sets": {}, "benchmarks": {}}')                  # what a run without labels leaves
    assert gate.main() == 1 and "NO DECISION" in (said := capsys.readouterr().out) and "label_page.py dev --apply" in said and "plain OCR" not in said


def test_no_real_bill_goes_to_a_server_before_somebody_looked_at_the_masks(tmp_path, monkeypatch):
    import evaluate
    from aushank import data
    (tmp_path / "bills/images").mkdir(parents=True)
    (tmp_path / "bills/images/a.png").touch()
    monkeypatch.setattr(evaluate, "ROOT", tmp_path)
    monkeypatch.setattr(data, "DATA", tmp_path)
    monkeypatch.setattr(data, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["evaluate.py", "--live", "--tune-only", "--sets", "bills"])
    with pytest.raises(SystemExit, match="masks-ok"):
        evaluate.main()


def test_every_script_can_be_read_by_this_python():
    """One nested quotation mark had made scripts/real_readings.py unreadable for Python 3.10 and 3.11."""
    files = [p for d in ("src", "scripts", "app", "tools", ".claude/hooks") for p in (ROOT / d).rglob("*.py")] + [*ROOT.glob("*.py")]
    assert len(files) > 25
    for p in files:
        compile(p.read_text(encoding="utf-8"), str(p), "exec")


def test_doubt_curve_in_the_code_is_the_one_measured_on_public_readings():
    """The four constants in Channel come from a file that anyone can check, no tax number stands in it, and the stored figures are those of the script."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import real_readings as rr
    from aushank.channel import Channel
    from private_scan import check
    rows = rr.load()
    one, ch = rr.first(rows), Channel()
    a, b = rr.curve(rr.flat(one))
    assert len(rows) == 9367 and abs(a - ch.doubt_from) < 0.01 and abs(b - ch.doubt_slope) < 0.01
    c, d = rr.curve(rr.whole(one))
    assert abs(c - ch.another_from) < 0.01 and abs(d - ch.another_slope) < 0.01
    assert check(["data/public_readings/codes.jsonl.gz"]) == []
    s, stored = rr.slips(one)["GSTIN"], json.loads((ROOT / "results/public_readings.json").read_text(encoding="utf-8"))
    assert s["wrong"] == s["slips"] + s["another_text"] and s["slips_within_four_look_alike_pairs"] < s["slips_within_every_look_alike_pair"] < s["slips"] / 2
    assert stored["slips"]["GSTIN"]["slips"] == s["slips"] and stored["direct_count"]["wrong"] == 47


@pytest.mark.skipif(not (ROOT / "tools/publish.py").exists(), reason="not part of the public copy")
def test_the_texts_without_patram_are_whole_and_are_never_mixed_with_a_report(tmp_path, monkeypatch):
    import no_patram
    import publish
    for name, other in no_patram.TEXTS.items():
        text = no_patram.build((no_patram.BEFORE / Path(name).name).read_text(encoding="utf-8"), (ROOT / other).read_text(encoding="utf-8"))
        assert text.startswith("# Aushank") and no_patram.MARK in text and "same:" not in text and "PENDING" not in text
        assert "had no access to Patram" in text and "\u2014" not in text
        (tmp_path / name).parent.mkdir(exist_ok=True, parents=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    monkeypatch.setattr(publish, "ROOT", tmp_path)
    assert publish.mode(True) == "" and "--no-patram" in publish.mode(False)
    (tmp_path / "results").mkdir()
    (tmp_path / "results/summary.json").write_text('{"sets": {"bills": {}}}', encoding="utf-8")
    assert "holds a run" in publish.mode(True)
    (tmp_path / "README.md").write_text("# Aushank\n", encoding="utf-8")
    assert publish.mode(True) and publish.mode(False)                                          # one text of each kind: neither way


@pytest.mark.skipif(not (ROOT / "tools/publish.py").exists(), reason="not part of the public copy")
def test_the_copy_goes_only_into_a_new_folder_or_an_earlier_copy(tmp_path, monkeypatch):
    """Asks the check alone. publish.py itself is never started on a folder here."""
    import publish
    root, other = tmp_path / "work/repo", tmp_path / "other"
    root.mkdir(parents=True)
    other.mkdir()
    monkeypatch.setattr(publish, "ROOT", root)
    assert all(publish.not_there(d) for d in (root, root / "inside", root.parent, tmp_path))
    assert publish.not_there(tmp_path / "new") == publish.not_there(other) == ""
    (other / "letters.txt").write_text("keep", encoding="utf-8")
    assert "something else" in publish.not_there(other)
    for n in ("evaluate.py", "NOTICE.md"):
        (other / n).write_text("", encoding="utf-8")
    assert publish.not_there(other) == ""


@pytest.mark.skipif(not (ROOT / "tools/publish.py").exists(), reason="not part of the public copy")
def test_the_copy_names_no_program_that_it_does_not_hold():
    """A stranger follows README.md and serve/README.md word for word."""
    import publish
    held = set(sum(publish.chosen(), []))
    for name in ("README.md", "serve/README.md", "docs/no_patram/README.md", "results/README.md"):
        text = publish.text_of(name)
        asked = set(re.findall(r"(?<![\w/.~-])((?:tools|scripts|serve|app)/\w+\.(?:py|sh|ipynb|md))", text)) - {"scripts/serve_patram.sh"}        # that one is BharatGen's, inside their image
        assert asked and not asked - held, (name, asked - held)
