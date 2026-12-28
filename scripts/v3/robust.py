#!/usr/bin/env python3
"""V3, unchanged, on worse pictures of the 24 sealed invented sheets (docs/v3/ROBUST_PROTOCOL.md). Two parts, never mixed:
  simulated   v3/camera.py: the sheet itself, and five ways of getting worse in two strengths. No camera took part
  screen      a person photographs the sheets on a computer screen with a phone. A real camera, a real screen, and no paper

  .venv/bin/python scripts/v3/robust.py make             the 264 simulated pictures and their fingerprints, v3data/robust/seals.json. Refuses until protocol and code are committed
  .venv/bin/python scripts/v3/robust.py freeze           docs/v3/ROBUST_LOCKS.json. Its commit is the freeze
  .venv/bin/python scripts/v3/robust.py check
  .venv/bin/python scripts/v3/robust.py show             reviewer-package/photograph-the-screen.html
  .venv/bin/python scripts/v3/robust.py photos FOLDER    names the photographs by the mark on the sheet
  .venv/bin/python scripts/v3/robust.py read --until T   Patram reads block after block. Goes on where it stopped
  .venv/bin/python scripts/v3/robust.py score            once, results/v3/robust.json, never overwritten
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3")]

from v3 import camera                                                             # noqa: E402

HERE, LOCK, OUT = ROOT / "v3data/robust", ROOT / "docs/v3/ROBUST_LOCKS.json", ROOT / "results/v3/robust.json"
TAPE = ROOT / "v3data/recordings/v3-robust.jsonl"
CODE = ["docs/v3/ROBUST_PROTOCOL.md", "v3/camera.py", "scripts/v3/robust.py", "scripts/v3/print_score.py", "docs/v3/V3_LOCKS.json", "v3data/print/seals.json", "results/v3/robust_strengths.json"]
SEALS = "v3data/robust/seals.json"
SEED, SHEETS = 20274000, 24
BLOCKS = [("clean", "")] + [(k, "strong") for k in ("hand", "screen", "dark", "blur", "sent")] + [("photo", "screen")] + [(k, "mild") for k in ("hand", "screen", "dark", "blur", "sent")]      # the order of reading


def sha(f: str) -> str:
    return hashlib.sha256((ROOT / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def committed(*files: str) -> bool:
    return all(subprocess.run(["git", "ls-files", "--error-unmatch", f], cwd=ROOT, capture_output=True).returncode == 0 and subprocess.run(["git", "diff", "--quiet", "HEAD", "--", f], cwd=ROOT).returncode == 0 for f in files)


def must_fit() -> None:
    import v3_lock
    v3_lock.must_fit()
    if not LOCK.exists() or not committed(LOCK.relative_to(ROOT).as_posix()):
        sys.exit("REFUSED: docs/v3/ROBUST_LOCKS.json is not committed")
    want = json.loads(LOCK.read_text(encoding="utf-8"))["files"]
    if bad := [f for f in [*CODE, SEALS] if want.get(f) != sha(f)]:
        sys.exit("REFUSED: changed since the freeze: " + ", ".join(bad))


def name(sheet: int, kind: str, level: str) -> str:
    return f"r{sheet:02d}-{kind}" + (f"-{level}" if level else "")


def _make(k: int) -> list[dict]:
    from v3 import challenge
    img, _ = challenge.sheet(k)
    out = []
    for kind, level in BLOCKS:
        if kind != "photo":
            f = HERE / f"images/{name(k + 1, kind, level)}.jpg"
            camera.take(img, kind, level, SEED + k).save(f, quality=95)
            out.append({"doc_id": f.stem, "sheet": k + 1, "kind": kind, "level": level, "image": f"images/{f.name}", "file": hashlib.sha256(f.read_bytes()).hexdigest()})
    return out


def make() -> None:
    from concurrent.futures import ProcessPoolExecutor
    if not committed(*CODE):
        sys.exit("REFUSED: commit protocol, code and strengths first")
    if (ROOT / SEALS).exists():
        sys.exit("REFUSED: made already")
    (HERE / "images").mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(2) as pool:
        rows = [r for x in pool.map(_make, range(SHEETS)) for r in x]
    (ROOT / SEALS).write_text(json.dumps({"what": "simulated pictures of the 24 sealed sheets. Fingerprints of the files", "seed": SEED, "rows": rows}, indent=1), encoding="utf-8")
    print(f"{len(rows)} pictures of {SHEETS} sheets")


HTML = """<!doctype html><meta charset="utf-8"><title>Photograph the screen</title><style>html,body{margin:0;height:100%;background:#222;color:#eee;font:20px system-ui}#s{max-width:900px;margin:auto;padding:30px}#p{display:none;height:100%;align-items:center;justify-content:center}
#p img{max-width:100vw;max-height:100vh;background:#fff}button{font:inherit;padding:12px 20px}li{margin:8px 0}</style>
<div id="s"><h2>24 invented bills to photograph from this screen</h2><ol><li>Use a laptop or monitor, not a phone or tablet. Set its brightness to full.</li><li>Press Start. The page goes to full screen and shows one sheet.</li>
<li>Photograph it with your phone's normal camera. The whole white sheet must be in the picture, with the small black square at the upper right. Hold the phone by hand, as in daily work. No tripod, no scanner app, no zoom.</li>
<li>Press the space bar or the right arrow for the next sheet. One photo each. If a photo is so bad that you would take it again in a shop, take it again and send both.</li>
<li>Send all photos as original files, best in one zip file. Do not send them through a messenger that makes pictures smaller. Tell us the phone's model, and whether it was a laptop or a monitor.</li></ol><button onclick="go()">Start</button></div><div id="p"><img id="i"></div>
<script>const P=__P__;let n=0;const $=x=>document.getElementById(x);function draw(){$('i').src=P[n]}function go(){$('s').style.display='none';$('p').style.display='flex';n=0;draw();document.documentElement.requestFullscreen&&document.documentElement.requestFullscreen().catch(()=>{})}
function step(d){if($('p').style.display!=='flex')return;n+=d;if(n<0)n=0;if(n>=P.length){$('p').style.display='none';$('s').style.display='block';$('s').innerHTML='<h2>Done. Thank you.</h2><p>Please send the 24 photos.</p>';document.fullscreenElement&&document.exitFullscreen();return}draw()}
document.addEventListener('keydown',e=>{if([' ','ArrowRight','Enter'].includes(e.key)){e.preventDefault();step(1)}if(e.key==='ArrowLeft')step(-1)});$('p').onclick=()=>step(1)</script>"""


def show() -> None:
    """One sheet after another, as large as the window allows. A program checks that the mark can be read; nobody needs to look."""
    import numpy as np
    from v3 import challenge
    must_fit()
    pics = []
    for k in range(SHEETS):
        img, _ = challenge.sheet(k)
        a = np.asarray(img.convert("L"))
        ink = np.where((a[:challenge.MARK_AT[1][1] - 40] < 235).any(1))[0]        # down to the last printed line; the empty paper below it and the lower mark are left out, so that the print is larger
        img = img.crop((0, 60, img.width, int(ink[-1]) + 70))
        if challenge.sheet_number(img) != k + 1:
            sys.exit(f"sheet {k + 1}: the mark cannot be read")
        b = io.BytesIO()
        img.save(b, "PNG", optimize=True)
        pics.append("data:image/png;base64," + base64.b64encode(b.getvalue()).decode())
    f = ROOT / "reviewer-package/photograph-the-screen.html"
    f.parent.mkdir(exist_ok=True)
    f.write_text(HTML.replace("__P__", json.dumps(pics)), encoding="utf-8")
    print(f"{f.name}: {len(pics)} sheets, {f.stat().st_size / 1e6:.1f} MB, every mark can be read")


def photos(folder: Path) -> int:
    """The first photo of a sheet that shows its mark counts, in the order of the file names. Later ones are spare and counted. Saved again without place and time."""
    from aushank import page
    from v3 import challenge
    must_fit()
    if TAPE.exists() and "-photo-screen" in TAPE.read_text(encoding="utf-8"):
        sys.exit("REFUSED: photographs have been read already")
    rows, bad, spare = {}, [], 0
    (HERE / "images").mkdir(parents=True, exist_ok=True)
    for f in sorted(p for p in folder.rglob("*") if p.is_file() and not p.name.startswith(".")):
        try:
            img = page.load(f)
        except Exception as e:                                                    # noqa: BLE001: any file a person may send
            bad.append(f"{f.name}: {type(e).__name__}")
            continue
        n = challenge.sheet_number(img)
        if n is None and f.stem.upper().startswith("SHEET") and f.stem[5:].strip(" -_")[:2].isdigit():
            n = int(f.stem[5:].strip(" -_")[:2])
        if n is None or not 1 <= n <= SHEETS:
            bad.append(f"{f.name}: no mark could be read. Look at the number on the sheet and name the file SHEET07.jpg")
        elif n in rows:
            spare += 1
        else:
            to = HERE / f"images/{name(n, 'photo', 'screen')}.jpg"
            img.save(to, quality=95)
            rows[n] = {"doc_id": to.stem, "sheet": n, "kind": "photo", "level": "screen", "image": f"images/{to.name}", "file": hashlib.sha256(to.read_bytes()).hexdigest()}
    (HERE / "photos.json").write_text(json.dumps({"what": "photographs of the sheets on a screen", "spare": spare, "not_named": len(bad), "rows": [rows[k] for k in sorted(rows)]}, indent=1), encoding="utf-8")
    print(f"{len(rows)} of {SHEETS} sheets, {spare} spare, {len(bad)} not named. Commit v3data/robust/photos.json before they are read")
    print("\n".join(bad))
    return 1 if bad else 0


def pages() -> list[dict]:
    rows = json.loads((ROOT / SEALS).read_text(encoding="utf-8"))["rows"]
    if (HERE / "photos.json").exists():
        if not committed("v3data/robust/photos.json"):
            sys.exit("REFUSED: v3data/robust/photos.json is not committed")
        rows += json.loads((HERE / "photos.json").read_text(encoding="utf-8"))["rows"]
    rows.sort(key=lambda r: (BLOCKS.index((r["kind"], r["level"])), hashlib.sha256(f"aushank robust|{r['sheet']}".encode()).hexdigest()))
    for r in rows:
        if hashlib.sha256((HERE / r["image"]).read_bytes()).hexdigest() != r["file"]:
            sys.exit(f"REFUSED: {r['doc_id']} is not the picture whose fingerprint was kept")
    return rows


def read(until: str) -> int:
    must_fit()
    end = dt.datetime.fromisoformat(until).replace(tzinfo=dt.timezone.utc)
    os.environ.update(PATRAM_BASE_URL="http://localhost:8011/v1", PATRAM_CONCURRENCY="1", PATRAM_TIMEOUT="3600", PATRAM_PRECISION="8bit-cpu", PATRAM_GPU="none, 4 processor cores",
                      PATRAM_REVISION="02bef1fe7f87ee19288aacca852a7314567e3d96", PATRAM_MODEL_NAME="patram")
    from aushank import page
    from aushank.backends import Replay, WithWitness, make as server
    from aushank.reader import Doc, Reader
    from v3 import pipeline
    todo, inner, t0, wrong = pages(), WithWitness(server("openai")), time.time(), 0
    if "8bit-cpu" not in inner.identity or "SIMULATED" in inner.identity:
        sys.exit(f"REFUSED: the server calls itself {inner.identity}")
    for k, r in enumerate(todo, 1):
        if dt.datetime.now(dt.timezone.utc) >= end:
            print(f"the time is over before picture {k} of {len(todo)}")
            return 0
        src, tape = HERE / r["image"], Replay(inner, TAPE)
        try:
            bad = pipeline.read(tape, Doc(r["doc_id"], src, "v3-robust")).failed
            if min(page.straighten(page.load(src))[0].size) < pipeline.THIN:
                x = Reader(tape, pipeline.config())
                x.read([Doc(r["doc_id"], src, "asitis-robust")])
                bad = bad or x.failed
        finally:
            tape.close()
        wrong += bool(bad)
        print(f"{dt.datetime.now(dt.timezone.utc):%H:%M:%S} {k} of {len(todo)} done, {(time.time() - t0) / 60:.0f} min" + (", CALLS FAILED: the next start asks them again" if bad else ""), flush=True)
        if wrong > 5:
            print("STOPPED: calls keep failing")
            return 1
    return 2 if wrong else 0


def result(rows: list[dict], gone: list[str]) -> dict:
    """Rows as v3_score.one gives them, with sheet, kind and level. Only blocks that were read whole enter the tests; photographs stand apart."""
    import print_score
    block: dict = {}
    for r in rows:
        block.setdefault((r["kind"], r["level"]), []).append(r)
    whole = {b: x for b, x in block.items() if b[0] == "photo" or len(x) == SHEETS}
    worse = [r for b, x in whole.items() if b[0] in camera.KINDS for r in x]

    def tests(x: list[dict]) -> dict:
        r = print_score.result([{**y, "who": "-", "how": "-"} for y in x], [])
        return {"pictures": r["photos"], "sheets": r["sheets"], **{k: r["all_photos"][k] for k in ("recalls", "V3", "simple", "careful", "simple_at_equal_work", "rows_not_on_paper_shown")}, "tests_by_sheet": r["tests_by_sheet"]}
    out = {"what": __doc__.splitlines()[0], "not_read": gone, "blocks_not_whole": [" ".join(b).strip() for b in block if b not in whole],
           "simulated": tests(worse) if worse else None, "photographs_of_a_screen": tests(whole[("photo", "screen")]) if ("photo", "screen") in whole else "none were taken or read", "by_block": {}}
    for b in BLOCKS:
        if b in whole:
            x = whole[b]
            out["by_block"][" ".join(b).strip()] = {"pictures": len(x), "recalls": sum(r["recalls"] for r in x), **{z: {
                "slips": sum(r[z]["slips"] for r in x), "missed_in_all": sum(r[z]["missed"] for r in x), "rows_to_look_at": sum(r[z]["work"] for r in x), "pages_to_count": sum(r[z]["page_to_count"] for r in x)} for z in ("V3", "simple", "careful")}}
    return {**out, "pictures_one_by_one": rows}


def score() -> None:
    must_fit()
    if OUT.exists():
        sys.exit("REFUSED: scored already. The result stands")
    import make_challenge
    import v3_score as s
    from aushank.reader import Doc
    truth, tools, rows, gone = list(make_challenge.truths("print").values()), s.setting(), [], []
    for p in pages():
        r = s.one(Doc(p["doc_id"], HERE / p["image"]), truth[p["sheet"] - 1], TAPE, "v3-robust", "robust", tools)
        if r is None:
            gone.append(p["doc_id"])
        else:
            rows.append({**r, **{k: p[k] for k in ("sheet", "kind", "level")}})
    r = result(rows, gone)
    OUT.write_text(json.dumps(r, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in r.items() if k != "pictures_one_by_one"}, indent=1))


if __name__ == "__main__":
    what = (sys.argv[1:2] or [""])[0]
    if what == "make":
        make()
    elif what == "freeze":
        if LOCK.exists():
            sys.exit("frozen already")
        LOCK.write_text(json.dumps({"what": "freeze of the robustness test, before Patram or OCR read any of its pictures", "files": {f: sha(f) for f in [*CODE, SEALS]}}, indent=1), encoding="utf-8")
        print("made. Now commit it")
    elif what == "check":
        must_fit()
        print(f"robustness freeze: everything fits, {len(pages())} pictures")
    elif what == "show":
        show()
    elif what == "photos":
        sys.exit(photos(Path(sys.argv[2])))
    elif what == "read":
        sys.exit(read(sys.argv[sys.argv.index("--until") + 1]))
    elif what == "score":
        score()
    else:
        sys.exit(__doc__)
